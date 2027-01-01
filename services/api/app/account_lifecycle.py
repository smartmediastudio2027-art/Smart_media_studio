"""Transactional account lifecycle primitives."""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, update

from sqlalchemy.orm import Session

from app.models import GenerationJob, MediaAsset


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



def purge_account_media(
    db: Session,
    owner_id: str,
    media_root: Path,
) -> dict[str, int]:
    """Delete an inactive account's media files and rows, safely and retryably.

    Files are removed before their database rows. If unlink fails, that asset
    remains in the database so a later maintenance retry can try again. Missing
    files are treated as already removed. Only direct regular files under the
    configured media root are eligible; symlinks and path-like names are kept.
    The caller owns the transaction and must commit the row deletions.
    """
    if not owner_id or len(owner_id) > 36:
        raise ValueError("owner_id must contain 1..36 characters")
    root = media_root.resolve()
    if not root.exists() or not root.is_dir():
        return {"deleted_assets": 0, "failed_assets": 0, "bytes_reclaimed": 0}

    assets = db.scalars(
        select(MediaAsset).where(MediaAsset.owner_id == owner_id)
    ).all()
    deleted_assets = 0
    failed_assets = 0
    bytes_reclaimed = 0

    for asset in assets:
        name = asset.stored_filename
        if not name or Path(name).name != name or name in {".", ".."}:
            failed_assets += 1
            continue
        candidate = root / name
        try:
            if candidate.is_symlink():
                failed_assets += 1
                continue
            resolved = candidate.resolve(strict=False)
            if resolved.parent != root:
                failed_assets += 1
                continue
            if candidate.exists():
                stat = candidate.stat(follow_symlinks=False)
                if not candidate.is_file():
                    failed_assets += 1
                    continue
                candidate.unlink()
                bytes_reclaimed += stat.st_size
            db.delete(asset)
            deleted_assets += 1
        except OSError:
            failed_assets += 1

    return {
        "deleted_assets": deleted_assets,
        "failed_assets": failed_assets,
        "bytes_reclaimed": bytes_reclaimed,
    }
