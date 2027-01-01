"""Durable provider-aware worker.

The worker never claims a job unless an enabled adapter supports its modality
and language. With an empty registry it safely idles and preserves queued jobs.
"""
import asyncio
import logging
import os
import socket
import uuid
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from app.db import SessionLocal
from app.content_safety import inspect_generation_request, inspect_text
from app.config import settings
from app.budget import release_reservation, reserve_max_cost
from app.job_queue import claim_next_job, finish_job, recover_expired_jobs, renew_lease, retry_job
from app.models import GenerationJob, MediaAsset, ProviderAttemptEvent
from app.storage_quota import enforce_storage_quota
from app.storage_maintenance import cleanup_media_storage
from app.quality_control import validate_generated_text
from app.providers.base import (
    GenerationRequest,
    ProviderOutcomeUnknownError,
    ProviderRejectedError,
    ProviderUnavailableError,
)
from app.providers.orchestrator import GenerationOrchestrator
from app.providers.registry import provider_registry

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("smart-media-worker")
WORKER_ID = os.getenv("WORKER_ID", f"{socket.gethostname()}-{uuid.uuid4().hex[:12]}")
POLL_SECONDS = max(1, int(os.getenv("WORKER_POLL_SECONDS", "5")))
LEASE_SECONDS = max(30, int(os.getenv("WORKER_LEASE_SECONDS", "120")))
MAX_ATTEMPTS = max(1, int(os.getenv("WORKER_MAX_ATTEMPTS", "3")))
MEDIA_CLEANUP_INTERVAL_SECONDS = max(3600, int(os.getenv("MEDIA_CLEANUP_INTERVAL_SECONDS", "86400")))
MEDIA_CLEANUP_GRACE_SECONDS = max(3600, int(os.getenv("MEDIA_CLEANUP_GRACE_SECONDS", "86400")))


def _worker_slot_count(*, ollama_enabled: bool, configured: str | None = None) -> int:
    """Keep local small-model inference serialized; cap general workers at five."""
    if ollama_enabled:
        return 1
    raw = os.getenv("WORKER_CONCURRENCY", "5") if configured is None else configured
    return min(5, max(1, int(raw)))


WORKER_CONCURRENCY = _worker_slot_count(ollama_enabled=settings.ollama_enabled)
orchestrator = GenerationOrchestrator(
    provider_registry,
    max_concurrent_jobs=WORKER_CONCURRENCY,
    provider_timeout_seconds=settings.ollama_timeout_seconds if settings.ollama_enabled else 90.0,
)


def _persist_provider_event(job_id: str, owner_id: str, event: dict) -> None:
    """Persist only bounded identifiers and exception class, never prompt or raw error text."""
    allowed_types = {"attempt_started", "succeeded", "transient_failure", "outcome_unknown", "budget_denied"}
    event_type = event.get("event_type")
    provider_id = event.get("provider_id")
    attempt_number = event.get("attempt_number")
    if event_type not in allowed_types or not isinstance(provider_id, str) or not provider_id:
        return
    if not isinstance(attempt_number, int) or isinstance(attempt_number, bool) or attempt_number < 1:
        return
    duration_ms = event.get("duration_ms")
    if duration_ms is not None and (not isinstance(duration_ms, int) or isinstance(duration_ms, bool) or duration_ms < 0):
        duration_ms = None
    error_type = event.get("error_type")
    if not isinstance(error_type, str) or not error_type.isidentifier():
        error_type = None
    with SessionLocal() as db:
        db.add(ProviderAttemptEvent(
            generation_job_id=job_id,
            owner_id=owner_id,
            provider_id=provider_id[:80],
            event_type=event_type,
            attempt_number=attempt_number,
            duration_ms=duration_ms,
            error_type=error_type[:80] if error_type else None,
        ))
        db.commit()


def _worker_media_directory() -> Path:
    """Create a private storage root without traversing symlinked components."""
    configured = Path(settings.media_storage_path).expanduser()
    root = Path(os.path.abspath(configured))
    if any(component.is_symlink() for component in (root, *root.parents)):
        raise ValueError("Media storage path must not traverse symlinks.")
    root.mkdir(parents=True, exist_ok=True)
    resolved = root.resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError("Media storage path is not a directory.")
    return resolved


def _persist_text_output(db, owner_id: str, job_id: str, output_text: str) -> tuple[MediaAsset, Path]:
    encoded = output_text.encode("utf-8")
    if not encoded or len(encoded) > 2_000_000:
        raise ValueError("Generated text output is empty or exceeds the 2 MB limit.")
    media_root = _worker_media_directory()
    stored_name = f"{uuid4().hex}.txt"
    output_path = media_root / stored_name
    temporary_path = media_root / f".{stored_name}.part"
    enforce_storage_quota(db, owner_id, len(encoded))
    try:
        # Exclusive creation prevents following or overwriting a pre-existing link.
        descriptor = os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as destination:
            destination.write(encoded)
            destination.flush()
            os.fsync(destination.fileno())
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    asset = MediaAsset(
        owner_id=owner_id,
        original_filename=f"generation-{job_id[:8]}.txt",
        stored_filename=stored_name,
        mime_type="text/plain",
        size_bytes=len(encoded),
        safety_status="approved",
    )
    db.add(asset)
    db.flush()
    return asset, output_path


def _renew_job_lease(job_id: str) -> bool:
    with SessionLocal() as db:
        return renew_lease(db, job_id, WORKER_ID, lease_seconds=LEASE_SECONDS)


async def _lease_heartbeat(
    job_id: str,
    stop: asyncio.Event,
    lost: asyncio.Event,
    *,
    interval_seconds: float | None = None,
) -> None:
    """Keep long provider calls leased; stop acting if ownership is lost."""
    interval = interval_seconds or max(5, LEASE_SECONDS / 3)
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
            return
        except TimeoutError:
            pass
        renewed = await asyncio.to_thread(_renew_job_lease, job_id)
        if not renewed:
            lost.set()
            logger.error("Worker %s lost lease for job %s", WORKER_ID, job_id)
            return


def _eligible_job_id() -> str | None:
    with SessionLocal() as db:
        jobs = db.scalars(
            select(GenerationJob)
            .where(GenerationJob.status == "queued")
            .order_by(GenerationJob.created_at.asc())
            .limit(100)
        )
        for job in jobs:
            if (
                provider_registry.candidates(job.modality, job.language, "primary")
                or provider_registry.candidates(job.modality, job.language, "standby")
            ):
                return job.id
        return None


async def process_one_job() -> bool:
    with SessionLocal() as db:
        recover_expired_jobs(db, max_attempts=MAX_ATTEMPTS)
        eligible_id = _eligible_job_id()
        if eligible_id is None:
            return False
        job = claim_next_job(db, WORKER_ID, lease_seconds=LEASE_SECONDS, max_attempts=MAX_ATTEMPTS, job_id=eligible_id)
        if job is None:
            return False
        job_id = job.id
        job_owner_id = job.owner_id
        request = GenerationRequest(
            project_id=job.project_id,
            modality=job.modality,
            prompt=job.prompt,
            language=job.language,
            output_format=job.output_format,
        )

    safety = inspect_generation_request(request.modality, request.prompt)
    if not safety.allowed:
        with SessionLocal() as db:
            finish_job(db, job_id, WORKER_ID, succeeded=False, error=safety.reason or "Blocked by content safety policy.")
        logger.warning("Generation job %s blocked by content safety gate (%s)", job_id, safety.category)
        return True

    heartbeat_stop = asyncio.Event()
    lease_lost = asyncio.Event()
    heartbeat_task = asyncio.create_task(_lease_heartbeat(job_id, heartbeat_stop, lease_lost))
    try:
        def _reserve(provider_id: str, maximum: int) -> None:
            with SessionLocal() as budget_db:
                reserve_max_cost(
                    budget_db,
                    job_id=job_id,
                    owner_id=job_owner_id,
                    provider_id=provider_id,
                    max_cost_microusd=maximum,
                )

        def _release(provider_id: str) -> None:
            with SessionLocal() as budget_db:
                release_reservation(budget_db, job_id=job_id, owner_id=job_owner_id)

        async def reserve_callback(provider_id: str, maximum: int) -> None:
            await asyncio.to_thread(_reserve, provider_id, maximum)

        async def release_callback(provider_id: str) -> None:
            await asyncio.to_thread(_release, provider_id)

        async def event_callback(event: dict) -> None:
            try:
                await asyncio.to_thread(_persist_provider_event, job_id, job_owner_id, event)
            except Exception:
                logger.exception("Could not persist provider telemetry for job %s", job_id)

        result = await orchestrator.submit(
            request,
            reserve_budget=reserve_callback,
            release_budget=release_callback,
            event_callback=event_callback,
        )
    except ProviderOutcomeUnknownError as exc:
        if lease_lost.is_set():
            return True
        with SessionLocal() as db:
            finish_job(db, job_id, WORKER_ID, succeeded=False, error=f"Outcome unknown; manual reconciliation required: {exc}")
        logger.exception("Provider outcome unknown for job %s; automatic retry suppressed", job_id)
        return True
    except ProviderRejectedError as exc:
        if lease_lost.is_set():
            return True
        with SessionLocal() as db:
            finish_job(db, job_id, WORKER_ID, succeeded=False, error=str(exc))
        logger.warning("Provider rejected job %s", job_id)
        return True
    except (ProviderUnavailableError, ConnectionError) as exc:
        if lease_lost.is_set():
            return True
        with SessionLocal() as db:
            retry_job(db, job_id, WORKER_ID, max_attempts=MAX_ATTEMPTS, error=str(exc))
        logger.warning("Provider temporarily unavailable for job %s", job_id)
        return True
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        if lease_lost.is_set():
            return True
        with SessionLocal() as db:
            retry_job(db, job_id, WORKER_ID, max_attempts=MAX_ATTEMPTS, error=f"Unexpected worker error: {type(exc).__name__}")
        logger.exception("Unexpected worker error for job %s", job_id)
        return True
    finally:
        heartbeat_stop.set()
        await heartbeat_task

    if lease_lost.is_set():
        return True

    output_path: Path | None = None
    try:
        with SessionLocal() as db:
            output_asset_id = None
            if result.output_text is not None:
                output_safety = inspect_text(result.output_text)
                if not output_safety.allowed:
                    finish_job(
                        db, job_id, WORKER_ID, succeeded=False,
                        error=output_safety.reason or "Generated output blocked by content safety policy.",
                        provider_id=result.provider_id,
                        provider_job_id=result.provider_job_id,
                        usage_cost_microusd=result.cost_microusd,
                        usage_quantity=result.usage_quantity,
                        usage_unit=result.usage_unit,
                    )
                    logger.warning("Generated output for job %s blocked by content safety gate (%s)", job_id, output_safety.category)
                    return True
                if request.modality == "text":
                    qc_report = validate_generated_text(result.output_text, request.language)
                    if not qc_report["passed"]:
                        failed_checks = ", ".join(item["code"] for item in qc_report["checks"] if not item["passed"])
                        finish_job(
                            db, job_id, WORKER_ID, succeeded=False,
                            error=f"Output rejected by automatic quality gate: {failed_checks}",
                            provider_id=result.provider_id,
                            provider_job_id=result.provider_job_id,
                            usage_cost_microusd=result.cost_microusd,
                            usage_quantity=result.usage_quantity,
                            usage_unit=result.usage_unit,
                        )
                        logger.warning("Generated text for job %s rejected by QC: %s", job_id, failed_checks)
                        return True
                asset, output_path = _persist_text_output(db, job_owner_id, job_id, result.output_text)
                output_asset_id = asset.id
            elif request.modality == "text" and result.status == "succeeded":
                raise ValueError("Text provider reported success without a text output.")

            finished = finish_job(
                db, job_id, WORKER_ID,
                succeeded=result.status == "succeeded",
                error=None if result.status == "succeeded" else "Provider returned a non-success status.",
                provider_id=result.provider_id,
                provider_job_id=result.provider_job_id,
                output_asset_id=output_asset_id,
                usage_cost_microusd=result.cost_microusd,
                usage_quantity=result.usage_quantity,
                usage_unit=result.usage_unit,
            )
            if not finished:
                db.rollback()
                if output_path is not None:
                    output_path.unlink(missing_ok=True)
    except Exception:
        if output_path is not None:
            output_path.unlink(missing_ok=True)
        raise
    return True


def _run_media_cleanup() -> dict[str, int]:
    with SessionLocal() as db:
        return cleanup_media_storage(
            db,
            Path(settings.media_storage_path),
            grace_period_seconds=MEDIA_CLEANUP_GRACE_SECONDS,
        )


async def _media_cleanup_loop() -> None:
    """Run conservative cleanup once at startup and then daily."""
    while True:
        try:
            result = await asyncio.to_thread(_run_media_cleanup)
            logger.info("Media cleanup completed: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Media cleanup failed; worker processing will continue")
        await asyncio.sleep(MEDIA_CLEANUP_INTERVAL_SECONDS)


async def _worker_loop(slot: int) -> None:
    logger.info("Worker slot %s started", slot)
    while True:
        try:
            processed = await process_one_job()
            if not processed:
                await asyncio.sleep(POLL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Worker slot %s polling cycle failed", slot)
            await asyncio.sleep(POLL_SECONDS)


async def main() -> None:
    logger.info(
        "Worker %s started with %s concurrent slots; registered providers: %s",
        WORKER_ID,
        WORKER_CONCURRENCY,
        provider_registry.counts(),
    )
    await asyncio.gather(
        *(_worker_loop(slot) for slot in range(1, WORKER_CONCURRENCY + 1)),
        _media_cleanup_loop(),
    )


if __name__ == "__main__":
    asyncio.run(main())
