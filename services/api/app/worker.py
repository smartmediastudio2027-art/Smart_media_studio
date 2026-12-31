"""Durable provider-aware worker.

The worker never claims a job unless an enabled adapter supports its modality
and language. With an empty registry it safely idles and preserves queued jobs.
"""
import asyncio
import logging
import os
import socket
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.job_queue import claim_next_job, finish_job, recover_expired_jobs, retry_job
from app.models import GenerationJob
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
orchestrator = GenerationOrchestrator(provider_registry)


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
        request = GenerationRequest(
            project_id=job.project_id,
            modality=job.modality,
            prompt=job.prompt,
            language=job.language,
            output_format=job.output_format,
        )

    try:
        result = await orchestrator.submit(request)
    except ProviderOutcomeUnknownError as exc:
        # A provider may have accepted the request. Never retry or fail over
        # automatically because that could create duplicate paid work.
        with SessionLocal() as db:
            finish_job(db, job_id, WORKER_ID, succeeded=False, error=f"Outcome unknown; manual reconciliation required: {exc}")
        logger.exception("Provider outcome unknown for job %s; automatic retry suppressed", job_id)
        return True
    except ProviderRejectedError as exc:
        with SessionLocal() as db:
            finish_job(db, job_id, WORKER_ID, succeeded=False, error=str(exc))
        logger.warning("Provider rejected job %s", job_id)
        return True
    except (ProviderUnavailableError, ConnectionError) as exc:
        with SessionLocal() as db:
            retry_job(db, job_id, WORKER_ID, max_attempts=MAX_ATTEMPTS, error=str(exc))
        logger.warning("Provider temporarily unavailable for job %s", job_id)
        return True
    except asyncio.CancelledError:
        # Leave the lease intact; recovery will safely requeue it after expiry.
        raise
    except Exception as exc:
        with SessionLocal() as db:
            retry_job(db, job_id, WORKER_ID, max_attempts=MAX_ATTEMPTS, error=f"Unexpected worker error: {type(exc).__name__}")
        logger.exception("Unexpected worker error for job %s", job_id)
        return True

    with SessionLocal() as db:
        finish_job(
            db, job_id, WORKER_ID,
            succeeded=result.status == "succeeded",
            error=None if result.status == "succeeded" else "Provider returned a non-success status.",
            provider_id=result.provider_id,
            provider_job_id=result.provider_job_id,
        )
    return True


async def main() -> None:
    logger.info("Worker %s started; registered providers: %s", WORKER_ID, provider_registry.counts())
    while True:
        try:
            processed = await process_one_job()
            if not processed:
                await asyncio.sleep(POLL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Worker polling cycle failed")
            await asyncio.sleep(POLL_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
