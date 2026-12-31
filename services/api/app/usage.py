"""Idempotent accounting for provider-reported actual usage."""
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import GenerationJob, UsageRecord


def record_provider_usage(
    db: Session,
    *,
    job_id: str,
    owner_id: str,
    provider_id: str,
    cost_microusd: int,
    quantity: int = 0,
    unit: str = "request",
) -> bool:
    """Record actual cost once per job. Return False for an identical replay."""
    if cost_microusd < 0 or quantity < 0:
        raise ValueError("Usage cost and quantity cannot be negative.")
    if not provider_id or len(provider_id) > 80:
        raise ValueError("A valid provider ID is required.")
    if not unit or len(unit) > 30:
        raise ValueError("A valid usage unit is required.")

    job = db.scalar(
        select(GenerationJob).where(
            GenerationJob.id == job_id,
            GenerationJob.owner_id == owner_id,
        )
    )
    if job is None:
        raise ValueError("Generation job does not belong to the supplied owner.")
    if job.provider_id != provider_id:
        raise ValueError("Usage provider does not match the generation job.")

    existing = db.scalar(select(UsageRecord).where(UsageRecord.generation_job_id == job_id))
    if existing is not None:
        same = (
            existing.owner_id == owner_id
            and existing.provider_id == provider_id
            and existing.cost_microusd == cost_microusd
            and existing.quantity == quantity
            and existing.unit == unit
        )
        if same:
            return False
        raise ValueError("Conflicting usage was already recorded for this generation job.")

    db.add(
        UsageRecord(
            generation_job_id=job_id,
            owner_id=owner_id,
            provider_id=provider_id,
            cost_microusd=cost_microusd,
            quantity=quantity,
            unit=unit,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raced = db.scalar(select(UsageRecord).where(UsageRecord.generation_job_id == job_id))
        if raced is not None and (
            raced.owner_id == owner_id
            and raced.provider_id == provider_id
            and raced.cost_microusd == cost_microusd
            and raced.quantity == quantity
            and raced.unit == unit
        ):
            return False
        raise ValueError("Conflicting usage was concurrently recorded for this generation job.")
    return True
