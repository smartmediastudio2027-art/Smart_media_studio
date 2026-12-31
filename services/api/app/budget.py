"""Atomic monthly spending limits and per-job maximum-cost reservations.

Amounts are integer micro-USD. Paid dispatch must reserve a provider-guaranteed
maximum before submission; estimates that are not hard upper bounds are rejected
by policy and must never be treated as safe reservations.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BudgetReservation, GenerationJob, UsageRecord, UserBudget, utcnow


class BudgetExceededError(ValueError):
    pass


def current_month_start(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    return datetime(current.year, current.month, 1, tzinfo=timezone.utc)


def set_monthly_budget(db: Session, owner_id: str, limit_microusd: int) -> UserBudget:
    if limit_microusd < 0:
        raise ValueError("Monthly budget cannot be negative.")
    budget = db.scalar(select(UserBudget).where(UserBudget.owner_id == owner_id).with_for_update())
    if budget is None:
        budget = UserBudget(owner_id=owner_id, monthly_limit_microusd=limit_microusd, reserved_microusd=0)
        db.add(budget)
    else:
        used = int(db.scalar(
            select(func.coalesce(func.sum(UsageRecord.cost_microusd), 0)).where(
                UsageRecord.owner_id == owner_id,
                UsageRecord.recorded_at >= current_month_start(),
            )
        ) or 0)
        if used + budget.reserved_microusd > limit_microusd:
            raise BudgetExceededError("New monthly limit is below already used plus reserved funds.")
        budget.monthly_limit_microusd = limit_microusd
    db.commit()
    db.refresh(budget)
    return budget


def reserve_max_cost(
    db: Session,
    *,
    job_id: str,
    owner_id: str,
    provider_id: str,
    max_cost_microusd: int,
) -> BudgetReservation:
    if max_cost_microusd < 0 or not provider_id or len(provider_id) > 80:
        raise ValueError("A nonnegative maximum cost and valid provider are required.")
    job = db.scalar(select(GenerationJob).where(
        GenerationJob.id == job_id, GenerationJob.owner_id == owner_id
    ))
    if job is None:
        raise ValueError("Generation job does not belong to this user.")
    if job.status != "running":
        raise ValueError("Budget can only be reserved for a claimed, running generation job.")
    existing = db.scalar(select(BudgetReservation).where(
        BudgetReservation.generation_job_id == job_id
    ).with_for_update())
    if existing is not None:
        if existing.owner_id != owner_id:
            raise ValueError("A conflicting reservation already exists for this job.")
        if existing.status == "reserved":
            if existing.provider_id == provider_id and existing.reserved_microusd == max_cost_microusd:
                return existing
            raise ValueError("An active reservation already exists for this job.")
        if existing.status != "released":
            raise ValueError("A settled or held reservation cannot be reused.")

    budget = db.scalar(
        select(UserBudget).where(UserBudget.owner_id == owner_id).with_for_update()
    )
    if budget is None:
        raise BudgetExceededError("No monthly spending limit is configured; paid dispatch is blocked.")
    used = int(db.scalar(
        select(func.coalesce(func.sum(UsageRecord.cost_microusd), 0)).where(
            UsageRecord.owner_id == owner_id,
            UsageRecord.recorded_at >= current_month_start(),
        )
    ) or 0)
    if used + budget.reserved_microusd + max_cost_microusd > budget.monthly_limit_microusd:
        raise BudgetExceededError("Monthly spending limit would be exceeded; paid dispatch is blocked.")

    if existing is not None:
        reservation = existing
        reservation.provider_id = provider_id
        reservation.reserved_microusd = max_cost_microusd
        reservation.actual_cost_microusd = None
        reservation.status = "reserved"
        reservation.created_at = utcnow()
        reservation.settled_at = None
    else:
        reservation = BudgetReservation(
            id=str(uuid4()), generation_job_id=job_id, owner_id=owner_id,
            provider_id=provider_id, reserved_microusd=max_cost_microusd,
            status="reserved",
        )
        db.add(reservation)
    budget.reserved_microusd += max_cost_microusd
    db.commit()
    db.refresh(reservation)
    return reservation


def release_reservation(db: Session, *, job_id: str, owner_id: str) -> bool:
    job = db.scalar(select(GenerationJob).where(GenerationJob.id == job_id, GenerationJob.owner_id == owner_id))
    if job is None or job.status != "failed":
        raise ValueError("Only a failed job with an ambiguous provider outcome can be reconciled.")
    reservation = db.scalar(
        select(BudgetReservation).where(
            BudgetReservation.generation_job_id == job_id,
            BudgetReservation.owner_id == owner_id,
            BudgetReservation.status == "reserved",
        ).with_for_update()
    )
    if reservation is None:
        return False
    budget = db.scalar(select(UserBudget).where(UserBudget.owner_id == owner_id).with_for_update())
    if budget is None or budget.reserved_microusd < reservation.reserved_microusd:
        raise RuntimeError("Budget reservation accounting is inconsistent.")
    budget.reserved_microusd -= reservation.reserved_microusd
    reservation.status = "released"
    reservation.settled_at = utcnow()
    db.commit()
    return True


def settle_reservation(db: Session, *, job_id: str, owner_id: str, provider_id: str, actual_cost_microusd: int) -> bool:
    if actual_cost_microusd < 0:
        raise ValueError("Actual cost cannot be negative.")
    reservation = db.scalar(
        select(BudgetReservation).where(
            BudgetReservation.generation_job_id == job_id,
            BudgetReservation.owner_id == owner_id,
        ).with_for_update()
    )
    if reservation is None:
        if actual_cost_microusd == 0:
            return False
        raise BudgetExceededError("Paid result has no prior budget reservation; reconciliation required.")
    if reservation.status == "settled":
        if reservation.actual_cost_microusd == actual_cost_microusd:
            return False
        raise ValueError("Conflicting actual cost for an already settled reservation.")
    if reservation.status != "reserved" or reservation.provider_id != provider_id:
        raise ValueError("Reservation is not active or provider does not match.")
    if actual_cost_microusd > reservation.reserved_microusd:
        raise BudgetExceededError("Provider actual cost exceeded its guaranteed maximum; manual reconciliation required.")
    budget = db.scalar(select(UserBudget).where(UserBudget.owner_id == owner_id).with_for_update())
    if budget is None or budget.reserved_microusd < reservation.reserved_microusd:
        raise RuntimeError("Budget reservation accounting is inconsistent.")
    budget.reserved_microusd -= reservation.reserved_microusd
    reservation.actual_cost_microusd = actual_cost_microusd
    reservation.status = "settled"
    reservation.settled_at = utcnow()
    db.commit()
    return True


def reconcile_reservation(
    db: Session,
    *,
    job_id: str,
    owner_id: str,
    provider_id: str,
    actual_cost_microusd: int,
) -> bool:
    """Settle an ambiguous provider outcome after the owner verifies provider billing."""
    if actual_cost_microusd < 0 or not provider_id or len(provider_id) > 80:
        raise ValueError("A valid provider and nonnegative actual cost are required.")
    reservation = db.scalar(
        select(BudgetReservation).where(
            BudgetReservation.generation_job_id == job_id,
            BudgetReservation.owner_id == owner_id,
        ).with_for_update()
    )
    if reservation is None:
        raise ValueError("No reservation exists for this job.")
    if reservation.status == "settled":
        if reservation.provider_id == provider_id and reservation.actual_cost_microusd == actual_cost_microusd:
            return False
        raise ValueError("This reservation was already reconciled with different details.")
    if reservation.status != "reserved" or reservation.provider_id != provider_id:
        raise ValueError("Reservation is not pending or provider does not match.")
    if actual_cost_microusd > reservation.reserved_microusd:
        raise BudgetExceededError("Reported cost exceeds the reserved maximum; support review is required.")

    budget = db.scalar(
        select(UserBudget).where(UserBudget.owner_id == owner_id).with_for_update()
    )
    if budget is None or budget.reserved_microusd < reservation.reserved_microusd:
        raise RuntimeError("Budget reservation accounting is inconsistent.")
    existing_usage = db.scalar(
        select(UsageRecord).where(UsageRecord.generation_job_id == job_id)
    )
    if existing_usage is not None:
        raise ValueError("Usage was already recorded; manual review is required.")

    budget.reserved_microusd -= reservation.reserved_microusd
    reservation.actual_cost_microusd = actual_cost_microusd
    reservation.status = "settled"
    reservation.settled_at = utcnow()
    db.add(UsageRecord(
        generation_job_id=job_id,
        owner_id=owner_id,
        provider_id=provider_id,
        cost_microusd=actual_cost_microusd,
        quantity=1,
        unit="reconciled_request",
    ))
    db.commit()
    return True
