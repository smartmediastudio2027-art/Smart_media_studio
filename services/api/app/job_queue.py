"""Database-backed job claiming and lease recovery.

Provider execution is deliberately separate: these primitives do not dispatch jobs.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, or_, select, update
from sqlalchemy.orm import Session

from app.models import BudgetReservation, GenerationJob, UsageRecord, UserBudget


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def claim_next_job(
    db: Session,
    worker_id: str,
    *,
    lease_seconds: int = 120,
    max_attempts: int = 3,
    job_id: str | None = None,
    now: datetime | None = None,
) -> GenerationJob | None:
    """Atomically claim one eligible queued job; PostgreSQL uses SKIP LOCKED."""
    if not worker_id or len(worker_id) > 120:
        raise ValueError("worker_id must contain 1..120 characters")
    if lease_seconds < 1 or max_attempts < 1:
        raise ValueError("lease_seconds and max_attempts must be positive")

    current = now or utcnow()
    eligible = (
        (GenerationJob.status == "queued")
        & (GenerationJob.attempts < max_attempts)
        & (or_(GenerationJob.next_attempt_at.is_(None), GenerationJob.next_attempt_at <= current))
    )
    statement = select(GenerationJob).where(eligible, *([GenerationJob.id == job_id] if job_id else [])).order_by(
        GenerationJob.created_at.asc(), GenerationJob.id.asc()
    ).limit(1)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        statement = statement.with_for_update(skip_locked=True)

    job = db.scalar(statement)
    if job is None:
        return None

    # The row lock makes this transition exclusive on PostgreSQL. Conditional
    # update also protects against stale reads on other supported test dialects.
    result = db.execute(
        update(GenerationJob)
        .where(GenerationJob.id == job.id, GenerationJob.status == "queued")
        .values(
            status="running",
            attempts=GenerationJob.attempts + 1,
            claimed_by=worker_id,
            claimed_at=current,
            lease_expires_at=current + timedelta(seconds=lease_seconds),
            updated_at=current,
        )
    )
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return db.get(GenerationJob, job.id)


def recover_expired_jobs(
    db: Session,
    *,
    max_attempts: int = 3,
    now: datetime | None = None,
) -> int:
    """Atomically requeue expired leases or fail jobs that exhausted retries."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    current = now or utcnow()
    expired = (
        (GenerationJob.status == "running")
        & GenerationJob.lease_expires_at.is_not(None)
        & (GenerationJob.lease_expires_at <= current)
    )
    common = {
        "claimed_by": None,
        "claimed_at": None,
        "lease_expires_at": None,
        "updated_at": current,
    }
    failed = db.execute(
        update(GenerationJob)
        .where(expired, GenerationJob.attempts >= max_attempts)
        .values(
            **common,
            status="failed",
            finished_at=current,
            last_error="Worker lease expired; maximum attempts reached.",
        )
        .execution_options(synchronize_session=False)
    )
    # Exponential backoff prevents a broken provider or worker from causing
    # a hot retry loop. Compute timestamps in SQL so each row uses its own
    # attempt count while recovery remains an atomic bulk update.
    retry_at = case(
        (GenerationJob.attempts <= 1, current + timedelta(seconds=5)),
        (GenerationJob.attempts == 2, current + timedelta(seconds=15)),
        (GenerationJob.attempts == 3, current + timedelta(seconds=30)),
        else_=current + timedelta(seconds=60),
    )
    requeued = db.execute(
        update(GenerationJob)
        .where(expired, GenerationJob.attempts < max_attempts)
        .values(
            **common,
            status="queued",
            next_attempt_at=retry_at,
            last_error="Worker lease expired; returned to queue with backoff.",
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return (failed.rowcount or 0) + (requeued.rowcount or 0)


def renew_lease(
    db: Session,
    job_id: str,
    worker_id: str,
    *,
    lease_seconds: int = 120,
    now: datetime | None = None,
) -> bool:
    """Extend a live lease only while it is still owned by this worker."""
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be positive")
    current = now or utcnow()
    result = db.execute(
        update(GenerationJob)
        .where(
            GenerationJob.id == job_id,
            GenerationJob.status == "running",
            GenerationJob.claimed_by == worker_id,
            GenerationJob.lease_expires_at > current,
        )
        .values(lease_expires_at=current + timedelta(seconds=lease_seconds), updated_at=current)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1


def finish_job(
    db: Session,
    job_id: str,
    worker_id: str,
    *,
    succeeded: bool,
    error: str | None = None,
    provider_id: str | None = None,
    provider_job_id: str | None = None,
    output_asset_id: str | None = None,
    usage_cost_microusd: int | None = None,
    usage_quantity: int = 0,
    usage_unit: str = "request",
    now: datetime | None = None,
) -> bool:
    """Finish a live job and persist reported usage in the same transaction."""

    current = now or utcnow()
    values = {
        "status": "succeeded" if succeeded else "failed",
        "finished_at": current,
        "updated_at": current,
        "claimed_by": None,
        "claimed_at": None,
        "lease_expires_at": None,
        "last_error": None if succeeded else (error or "Worker reported failure."),
    }
    if provider_id is not None:
        values["provider_id"] = provider_id
    if provider_job_id is not None:
        values["provider_job_id"] = provider_job_id
    if output_asset_id is not None:
        values["output_asset_id"] = output_asset_id
    result = db.execute(
        update(GenerationJob)
        .where(
            GenerationJob.id == job_id,
            GenerationJob.status == "running",
            GenerationJob.claimed_by == worker_id,
            GenerationJob.lease_expires_at > current,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return False

    if usage_cost_microusd is not None:
        if usage_cost_microusd < 0 or usage_quantity < 0:
            db.rollback()
            raise ValueError("Usage cost and quantity cannot be negative.")
        if not provider_id or len(provider_id) > 80 or not usage_unit or len(usage_unit) > 30:
            db.rollback()
            raise ValueError("Valid provider and usage unit are required for usage accounting.")
        reservation = db.scalar(
            select(BudgetReservation).where(
                BudgetReservation.generation_job_id == job_id
            ).with_for_update()
        )
        if reservation is not None and reservation.status == "released" and usage_cost_microusd == 0:
            reservation = None
        if reservation is None and usage_cost_microusd > 0:
            db.rollback()
            raise ValueError("Paid usage has no prior budget reservation; reconciliation required.")
        if reservation is not None:
            if reservation.status != "reserved" or reservation.provider_id != provider_id:
                db.rollback()
                raise ValueError("Budget reservation is inactive or provider does not match.")
            if usage_cost_microusd > reservation.reserved_microusd:
                db.rollback()
                raise ValueError("Provider actual cost exceeded the reserved maximum; manual reconciliation required.")
            budget = db.scalar(
                select(UserBudget).where(
                    UserBudget.owner_id == reservation.owner_id
                ).with_for_update()
            )
            if budget is None or budget.reserved_microusd < reservation.reserved_microusd:
                db.rollback()
                raise RuntimeError("Budget reservation accounting is inconsistent.")
            budget.reserved_microusd -= reservation.reserved_microusd
            reservation.actual_cost_microusd = usage_cost_microusd
            reservation.status = "settled"
            reservation.settled_at = current

        existing = db.scalar(
            select(UsageRecord).where(UsageRecord.generation_job_id == job_id)
        )
        if existing is None:
            job = db.get(GenerationJob, job_id)
            db.add(
                UsageRecord(
                    generation_job_id=job_id,
                    owner_id=job.owner_id,
                    provider_id=provider_id,
                    cost_microusd=usage_cost_microusd,
                    quantity=usage_quantity,
                    unit=usage_unit,
                )
            )
        elif not (
            existing.provider_id == provider_id
            and existing.cost_microusd == usage_cost_microusd
            and existing.quantity == usage_quantity
            and existing.unit == usage_unit
        ):
            db.rollback()
            raise ValueError("Conflicting usage was already recorded for this generation job.")

    db.commit()
    return True


def retry_job(
    db: Session,
    job_id: str,
    worker_id: str,
    *,
    max_attempts: int = 3,
    now: datetime | None = None,
    error: str = "Provider temporarily unavailable.",
) -> bool:
    """Release a live worker lease for a bounded, delayed retry."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    current = now or utcnow()
    attempt = db.scalar(
        select(GenerationJob.attempts).where(
            GenerationJob.id == job_id,
            GenerationJob.status == "running",
            GenerationJob.claimed_by == worker_id,
            GenerationJob.lease_expires_at > current,
        )
    )
    if attempt is None:
        return False
    if attempt >= max_attempts:
        values = {
            "status": "failed", "finished_at": current, "updated_at": current,
            "claimed_by": None, "claimed_at": None, "lease_expires_at": None,
            "last_error": error[:2000],
        }
    else:
        delay = {1: 5, 2: 15, 3: 30}.get(attempt, 60)
        values = {
            "status": "queued", "next_attempt_at": current + timedelta(seconds=delay),
            "updated_at": current, "claimed_by": None, "claimed_at": None,
            "lease_expires_at": None, "last_error": error[:2000],
        }
    result = db.execute(
        update(GenerationJob)
        .where(
            GenerationJob.id == job_id,
            GenerationJob.status == "running",
            GenerationJob.claimed_by == worker_id,
            GenerationJob.lease_expires_at > current,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1
