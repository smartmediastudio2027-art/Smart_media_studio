"""Concurrency-safe per-user media storage quota checks."""
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import MediaAsset, User


def enforce_storage_quota(db: Session, owner_id: str, additional_bytes: int) -> int:
    """Lock the owner row, then check committed assets plus the pending write.

    The row lock serializes concurrent writers for one owner on PostgreSQL.
    The caller must keep this transaction open through its asset commit.
    """
    if additional_bytes < 0:
        raise ValueError("additional_bytes must not be negative")
    owner = db.scalar(select(User).where(User.id == owner_id).with_for_update())
    if owner is None:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    current = db.scalar(
        select(func.coalesce(func.sum(MediaAsset.size_bytes), 0)).where(
            MediaAsset.owner_id == owner_id
        )
    ) or 0
    quota = settings.media_user_quota_bytes
    if current + additional_bytes > quota:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "storage_quota_exceeded",
                "message": "سهمیه فضای ذخیره‌سازی حساب شما تکمیل شده است.",
                "used_bytes": int(current),
                "requested_bytes": int(additional_bytes),
                "quota_bytes": int(quota),
            },
        )
    return int(current)
