"""Private, owner-scoped usage summaries."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import UsageRecord, User, UserBudget
from app.budget import BudgetExceededError, set_monthly_budget

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/summary")
def get_usage_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

    total_cost = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.cost_microusd), 0)).where(
            UsageRecord.owner_id == user.id,
            UsageRecord.recorded_at >= month_start,
        )
    )
    total_records = db.scalar(
        select(func.count(UsageRecord.id)).where(
            UsageRecord.owner_id == user.id,
            UsageRecord.recorded_at >= month_start,
        )
    )
    provider_rows = db.execute(
        select(
            UsageRecord.provider_id,
            func.sum(UsageRecord.cost_microusd),
            func.count(UsageRecord.id),
        )
        .where(
            UsageRecord.owner_id == user.id,
            UsageRecord.recorded_at >= month_start,
        )
        .group_by(UsageRecord.provider_id)
        .order_by(UsageRecord.provider_id)
    ).all()

    return {
        "period": "current_month",
        "currency": "USD",
        "cost_unit": "microusd",
        "total_cost_microusd": int(total_cost or 0),
        "record_count": int(total_records or 0),
        "providers": [
            {
                "provider_id": provider_id,
                "cost_microusd": int(cost or 0),
                "record_count": int(count),
            }
            for provider_id, cost, count in provider_rows
        ],
        "notice": "Actual provider-reported usage only; this is not a forecast, budget limit, or invoice.",
    }


class BudgetUpdate(BaseModel):
    monthly_limit_microusd: int = Field(ge=0, le=10_000_000_000_000)


@router.get("/budget")
def get_monthly_budget(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    budget = db.scalar(select(UserBudget).where(UserBudget.owner_id == user.id))
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    used = int(db.scalar(
        select(func.coalesce(func.sum(UsageRecord.cost_microusd), 0)).where(
            UsageRecord.owner_id == user.id, UsageRecord.recorded_at >= month_start
        )
    ) or 0)
    limit = budget.monthly_limit_microusd if budget else 0
    reserved = budget.reserved_microusd if budget else 0
    return {
        "currency": "USD",
        "cost_unit": "microusd",
        "monthly_limit_microusd": limit,
        "used_microusd": used,
        "reserved_microusd": reserved,
        "available_microusd": max(0, limit - used - reserved),
        "configured": budget is not None,
        "paid_dispatch_policy": "blocked_without_budget_and_provider_guaranteed_maximum_quote",
    }


@router.put("/budget")
def update_monthly_budget(
    payload: BudgetUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        budget = set_monthly_budget(db, user.id, payload.monthly_limit_microusd)
    except BudgetExceededError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "currency": "USD",
        "cost_unit": "microusd",
        "monthly_limit_microusd": budget.monthly_limit_microusd,
        "reserved_microusd": budget.reserved_microusd,
        "configured": True,
    }
