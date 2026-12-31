"""Authenticated, idempotent and rate-limited generation request intake."""
import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.content_safety import inspect_generation_request
from app.dependencies import get_current_user
from app.models import GenerationJob, Project, ProviderAttemptEvent, User
from app.rate_limit import enforce_rate_limit
from app.schemas import GenerationJobCreate, GenerationJobPublic

router = APIRouter(prefix="/generation-jobs", tags=["generation"])


def _fingerprint(payload: GenerationJobCreate) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@router.post("", response_model=GenerationJobPublic, status_code=status.HTTP_202_ACCEPTED)
def create_generation_job(
    payload: GenerationJobCreate,
    request: Request,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GenerationJob:
    enforce_rate_limit(request, "generation-submit", user.id, 10, 60)
    safety = inspect_generation_request(payload.modality, payload.prompt)
    if not safety.allowed:
        status_code = 503 if safety.category == "media_moderation_unavailable" else 422
        raise HTTPException(status_code=status_code, detail=safety.reason or "درخواست با سیاست ایمنی سازگار نیست.")

    project = db.scalar(select(Project).where(Project.id == payload.project_id, Project.owner_id == user.id))
    if project is None:
        raise HTTPException(status_code=404, detail="پروژه پیدا نشد.")

    fingerprint = _fingerprint(payload)
    existing = db.scalar(select(GenerationJob).where(
        GenerationJob.owner_id == user.id,
        GenerationJob.idempotency_key == idempotency_key,
    ))
    if existing is not None:
        if existing.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="این کلید قبلاً برای درخواست دیگری استفاده شده است.")
        return existing

    job = GenerationJob(
        owner_id=user.id,
        project_id=project.id,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        modality=payload.modality,
        prompt=payload.prompt,
        language=payload.language,
        output_format=payload.output_format,
        status="queued",
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raced = db.scalar(select(GenerationJob).where(
            GenerationJob.owner_id == user.id,
            GenerationJob.idempotency_key == idempotency_key,
        ))
        if raced is None or raced.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="کلید تکراری با درخواست متفاوت ثبت شده است.")
        return raced
    db.refresh(job)
    return job


@router.get("", response_model=list[GenerationJobPublic])
def list_generation_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(
        select(GenerationJob).where(GenerationJob.owner_id == user.id).order_by(GenerationJob.created_at.desc()).limit(100)
    ))


@router.get("/summary")
def get_generation_job_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Return owner-scoped durable queue counts without exposing prompts or job identifiers."""
    rows = db.execute(
        select(GenerationJob.status, func.count(GenerationJob.id))
        .where(GenerationJob.owner_id == user.id)
        .group_by(GenerationJob.status)
    ).all()
    counts = {"queued": 0, "running": 0, "succeeded": 0, "failed": 0}
    for job_status, count in rows:
        if job_status in counts:
            counts[job_status] = int(count)
    failed_errors = db.scalars(
        select(GenerationJob.last_error).where(
            GenerationJob.owner_id == user.id,
            GenerationJob.status == "failed",
        )
    ).all()
    failure_categories = {
        "provider_unavailable": 0, "provider_rejected": 0, "lease_expired": 0,
        "safety_blocked": 0, "quality_check": 0, "other": 0,
    }
    for raw_error in failed_errors:
        error = (raw_error or "").casefold()
        if "lease expired" in error:
            category = "lease_expired"
        elif "provider temporarily unavailable" in error or "timeout" in error or "unavailable" in error:
            category = "provider_unavailable"
        elif "provider rejected" in error or "rejected" in error:
            category = "provider_rejected"
        elif "safety" in error or "blocked" in error:
            category = "safety_blocked"
        elif "quality" in error or "validation" in error:
            category = "quality_check"
        else:
            category = "other"
        failure_categories[category] += 1

    retrying = db.scalar(select(func.count(GenerationJob.id)).where(
        GenerationJob.owner_id == user.id,
        GenerationJob.status == "queued",
        GenerationJob.attempts > 0,
    )) or 0
    return {
        "total": sum(counts.values()),
        "by_status": counts,
        "retrying": int(retrying),
        "failure_categories": failure_categories,
    }


@router.get("/provider-metrics")
def get_provider_metrics(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Aggregate durable provider telemetry for the authenticated owner only."""
    rows = db.execute(
        select(
            ProviderAttemptEvent.provider_id,
            ProviderAttemptEvent.event_type,
            func.count(ProviderAttemptEvent.id),
            func.avg(ProviderAttemptEvent.duration_ms),
            func.sum(case(
                (ProviderAttemptEvent.attempt_number > 1, 1),
                else_=0,
            )),
        )
        .where(ProviderAttemptEvent.owner_id == user.id)
        .group_by(ProviderAttemptEvent.provider_id, ProviderAttemptEvent.event_type)
    ).all()

    metrics: dict[str, dict] = {}
    for provider_id, event_type, count, average_duration, later_attempts in rows:
        item = metrics.setdefault(provider_id, {
            "attempts_started": 0,
            "successes": 0,
            "transient_failures": 0,
            "unknown_outcomes": 0,
            "budget_denials": 0,
            "failover_attempt_events": 0,
            "average_duration_ms": None,
        })
        if event_type == "attempt_started":
            item["attempts_started"] += int(count)
            item["failover_attempt_events"] += int(later_attempts or 0)
        elif event_type == "succeeded":
            item["successes"] += int(count)
        elif event_type == "transient_failure":
            item["transient_failures"] += int(count)
        elif event_type == "outcome_unknown":
            item["unknown_outcomes"] += int(count)
        elif event_type == "budget_denied":
            item["budget_denials"] += int(count)
        if average_duration is not None:
            previous_count = item.get("_duration_count", 0)
            previous_total = item.get("_duration_total", 0.0)
            item["_duration_count"] = previous_count + int(count)
            item["_duration_total"] = previous_total + float(average_duration) * int(count)

    for item in metrics.values():
        duration_count = item.pop("_duration_count", 0)
        duration_total = item.pop("_duration_total", 0.0)
        if duration_count:
            item["average_duration_ms"] = round(duration_total / duration_count, 1)
        measured = item["successes"] + item["transient_failures"] + item["unknown_outcomes"]
        item["measured_success_rate_percent"] = (
            round(100 * item["successes"] / measured, 1) if measured else None
        )

    return {
        "providers": [
            {"provider_id": provider_id, **values}
            for provider_id, values in sorted(metrics.items())
        ],
        "data_source": "durable_provider_attempt_events",
        "notice": "Metrics cover recorded attempts only; they do not represent provider-wide uptime or unrecorded outages.",
    }


@router.get("/{job_id}/provider-events")
def get_generation_job_provider_events(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return minimal provider-attempt telemetry only to the owning user."""
    job = db.scalar(select(GenerationJob).where(
        GenerationJob.id == job_id,
        GenerationJob.owner_id == user.id,
    ))
    if job is None:
        raise HTTPException(status_code=404, detail="درخواست تولید پیدا نشد.")
    events = db.scalars(
        select(ProviderAttemptEvent)
        .where(
            ProviderAttemptEvent.generation_job_id == job_id,
            ProviderAttemptEvent.owner_id == user.id,
        )
        .order_by(ProviderAttemptEvent.created_at.asc())
        .limit(100)
    ).all()
    return {
        "job_id": job_id,
        "events": [
            {
                "provider_id": event.provider_id,
                "event_type": event.event_type,
                "attempt_number": event.attempt_number,
                "duration_ms": event.duration_ms,
                "error_type": event.error_type,
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ],
    }


@router.get("/{job_id}", response_model=GenerationJobPublic)
def get_generation_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.scalar(select(GenerationJob).where(GenerationJob.id == job_id, GenerationJob.owner_id == user.id))
    if job is None:
        raise HTTPException(status_code=404, detail="درخواست تولید پیدا نشد.")
    return job
