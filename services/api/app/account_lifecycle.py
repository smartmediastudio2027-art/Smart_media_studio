"""Transactional account lifecycle primitives."""

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import GenerationJob


def cancel_active_generation_jobs(
    db: Session,
    owner_id: str,
    *,
    reason: str = "Account deletion requested; generation cancelled.",
    now: datetime | None = None,
) -> int:
    """Fence queued/running jobs for an owner inside the caller's transaction.

    The caller must commit this update together with the account's deactivation
    or deletion marker. finish_job only accepts rows still in running state
    with a live lease, so a cancelled job cannot publish a late provider result.
    """
    if not owner_id or len(owner_id) > 36:
        raise ValueError("owner_id must contain 1..36 characters")
    if not reason or len(reason) > 500:
        raise ValueError("reason must contain 1..500 characters")
    current = now or datetime.now(timezone.utc)
    result = db.execute(
        update(GenerationJob)
        .where(
            GenerationJob.owner_id == owner_id,
            GenerationJob.status.in_(( "queued", "running" )),
        )
        .values(
            status="cancelled",
            finished_at=current,
            updated_at=current,
            claimed_by=None,
            claimed_at=None,
            lease_expires_at=None,
            last_error=reason,
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount or 0
