from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models import GenerationJob, MediaAsset, User
from app.rate_limit import enforce_rate_limit
from app.quality_control import (
    QualityInput, analyze_media_signals, evaluate_quality, probe_media, verify_media_integrity,
)

router = APIRouter(prefix="/quality", tags=["quality"])


@router.post("/preflight")
def quality_preflight(
    payload: QualityInput,
    job_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if job_id:
        job = db.scalar(select(GenerationJob).where(
            GenerationJob.id == job_id, GenerationJob.owner_id == user.id
        ))
        if job is None:
            raise HTTPException(status_code=404, detail="درخواست تولید پیدا نشد.")
        if job.modality != payload.modality:
            raise HTTPException(status_code=422, detail="نوع رسانه با درخواست تولید مطابقت ندارد.")
    return {"job_id": job_id, "owner_scope": "private", **evaluate_quality(payload)}


@router.post("/assets/{asset_id}")
def quality_check_asset(
    asset_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    asset = db.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.owner_id == user.id
    ))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    enforce_rate_limit(request, "media-health-check", user.id, 5, 600)
    if asset.mime_type.startswith("image/"):
        modality = "image"
    elif asset.mime_type.startswith("video/"):
        modality = "video"
    elif asset.mime_type.startswith("audio/"):
        modality = "audio"
    else:
        raise HTTPException(status_code=415, detail="نوع رسانه پشتیبانی نمی‌شود.")
    root = Path(settings.media_storage_path).resolve()
    path = (root / asset.stored_filename).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")
    try:
        measured = probe_media(path, modality)
        integrity_report = verify_media_integrity(path, modality, measured.duration_seconds)
        signal_report = None
        if modality in {"video", "audio"}:
            signal_report = analyze_media_signals(path, modality, measured.duration_seconds or 0)
            for key, value in signal_report["checks"].items():
                setattr(measured, key, value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "asset_id": asset.id,
        "filename": asset.original_filename,
        "owner_scope": "private",
        **evaluate_quality(measured),
        "file_integrity": integrity_report,
        "signal_analysis": signal_report,
    }
