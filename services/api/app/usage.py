"""Idempotent provider usage accounting with mandatory budget settlement."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BudgetReservation, GenerationJob, UsageRecord, UserBudget, utcnow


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
    """Record actual usage once and settle its reservation in one transaction."""
    if cost_microusd < 0 or quantity < 0:
        raise ValueError("Usage cost and quantity cannot be negative.")
    if not provider_id or len(provider_id) > 80:
        raise ValueError("A valid provider ID is required.")
    if not unit or len(unit) > 30:
        raise ValueError("A valid usage unit is required.")

    job = db.scalar(select(GenerationJob).where(
        GenerationJob.id == job_id, GenerationJob.owner_id == owner_id
    ))
    if job is None:
        raise ValueError("Generation job does not belong to the supplied owner.")
    if job.provider_id != provider_id:
        raise ValueError("Usage provider does not match the generation job.")

    existing = db.scalar(select(UsageRecord).where(UsageRecord.generation_job_id == job_id))
    if existing is not None:
        same = (
            existing.owner_id == owner_id and existing.provider_id == provider_id
            and existing.cost_microusd == cost_microusd
            and existing.quantity == quantity and existing.unit == unit
        )
        if same:
            return False
        raise ValueError("Conflicting usage was already recorded for this generation job.")

    reservation = db.scalar(select(BudgetReservation).where(
        BudgetReservation.generation_job_id == job_id,
        BudgetReservation.owner_id == owner_id,
    ).with_for_update())
    if reservation is not None and reservation.status == "released" and cost_microusd == 0:
        reservation = None
    if cost_microusd > 0 and reservation is None:
        raise ValueError("Paid usage has no prior budget reservation; reconciliation required.")
    if reservation is not None:
        if reservation.status != "reserved" or reservation.provider_id != provider_id:
            raise ValueError("Budget reservation is inactive or provider does not match.")
        if cost_microusd > reservation.reserved_microusd:
            raise ValueError("Provider actual cost exceeded the reserved maximum; manual reconciliation required.")
        budget = db.scalar(select(UserBudget).where(
            UserBudget.owner_id == owner_id
        ).with_for_update())
        if budget is None or budget.reserved_microusd < reservation.reserved_microusd:
            raise RuntimeError("Budget reservation accounting is inconsistent.")
        budget.reserved_microusd -= reservation.reserved_microusd
        reservation.actual_cost_microusd = cost_microusd
        reservation.status = "settled"
        reservation.settled_at = utcnow()

    db.add(UsageRecord(
        generation_job_id=job_id,
        owner_id=owner_id,
        provider_id=provider_id,
        cost_microusd=cost_microusd,
        quantity=quantity,
        unit=unit,
    ))
    db.commit()
    return True
