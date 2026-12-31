"""Conservative cleanup for abandoned files in the private media volume.

Only UUID-named application files are eligible. Database-backed assets are
always retained; unknown files and symlinks are deliberately ignored.
"""
import re
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MediaAsset

_UUID = re.compile(r"^[0-9a-f]{32}\.(?:bin|txt|mp4)$")
_TEMP = re.compile(r"^(?:\.[0-9a-f]{32}\.(?:bin|txt|mp4)\.part|[0-9a-f]{32}\.srt)$")


def cleanup_media_storage(
    db: Session,
    media_root: Path,
    *,
    grace_period_seconds: int = 86_400,
    now: float | None = None,
    dry_run: bool = False,
) -> dict[str, int]:
    """Remove only old, unreferenced application files after a safety grace period.

    The caller should run this as a maintenance task, not in request handling.
    """
    if grace_period_seconds < 3_600:
        raise ValueError("grace_period_seconds must be at least one hour")
    root = media_root.resolve()
    if not root.exists() or not root.is_dir():
        return {"orphan_files": 0, "temporary_files": 0, "bytes_reclaimed": 0}
    referenced = set(db.scalars(select(MediaAsset.stored_filename)).all())
    cutoff = (time.time() if now is None else now) - grace_period_seconds
    orphan_files = 0
    temporary_files = 0
    bytes_reclaimed = 0

    for path in root.iterdir():
        try:
            if path.is_symlink() or not path.is_file():
                continue
            name = path.name
            is_orphan = bool(_UUID.fullmatch(name)) and name not in referenced
            is_temporary = bool(_TEMP.fullmatch(name))
            if not (is_orphan or is_temporary):
                continue
            stat = path.stat(follow_symlinks=False)
            if stat.st_mtime > cutoff:
                continue
            if not dry_run:
                path.unlink()
            if is_orphan:
                orphan_files += 1
            else:
                temporary_files += 1
            bytes_reclaimed += stat.st_size
        except FileNotFoundError:
            # Another cleanup/normal request won the race.
            continue
        except OSError:
            # One locked or inaccessible file must not stop maintenance.
            continue

    return {
        "orphan_files": orphan_files,
        "temporary_files": temporary_files,
        "bytes_reclaimed": bytes_reclaimed,
    }
