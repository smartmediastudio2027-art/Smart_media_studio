"""Private, owner-scoped usage summaries."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import UsageRecord, User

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
