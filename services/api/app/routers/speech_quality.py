from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import content_safety
from app.asr import (
    ASRError, ASRNotConfiguredError, ASRTimeoutError, transcribe_persian_audio,
)
from app.config import settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models import MediaAsset, User
from app.rate_limit import enforce_rate_limit
from app.speech_quality import PersianSpeechInput, evaluate_persian_speech

router = APIRouter(prefix="/quality/speech", tags=["speech-quality"])


@router.post("/preflight")
def speech_preflight(
    payload: PersianSpeechInput,
    user: User = Depends(get_current_user),
) -> dict:
    return {
        "owner_scope": "private",
        "user_id": str(user.id),
        **evaluate_persian_speech(payload),
    }


@router.post("/assets/{asset_id}/transcribe")
async def transcribe_speech_asset(
    asset_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Transcribe an approved audio or video asset owned by the authenticated user."""
    # ASR creates a text derivative of user media. Keep this transformation
    # fail-closed until media moderation can screen the source and its output.
    if not content_safety.NON_TEXT_MODERATION_READY:
        raise HTTPException(
            status_code=503,
            detail="تبدیل گفتار به متن تا آماده‌شدن کنترل ایمنی رسانه غیرفعال است.",
        )
    asset = db.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.owner_id == user.id
    ))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل رسانه پیدا نشد.")
    if asset.safety_status != "approved":
        raise HTTPException(status_code=423, detail="فایل صوتی تا تأیید بررسی ایمنی در قرنطینه است.")
    if not (asset.mime_type.startswith("audio/") or asset.mime_type.startswith("video/")):
        raise HTTPException(status_code=415, detail="فقط فایل صوتی یا ویدئویی قابل تبدیل به متن است.")
    # Local ASR is CPU-intensive; fail closed if Redis cannot enforce this limit.
    enforce_rate_limit(request, "persian-asr", user.id, 3, 600)
    root = Path(settings.media_storage_path).resolve()
    path = (root / asset.stored_filename).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=404, detail="محتوای فایل رسانه در دسترس نیست.")
    try:
        result = await transcribe_persian_audio(path, settings)
        report = evaluate_persian_speech(PersianSpeechInput(
            transcript=result["transcript"],
            duration_seconds=result["duration_seconds"],
            segments=result["segments"],
        ))
    except ASRNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ASRTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except ASRError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "asset_id": asset.id,
        "filename": asset.original_filename,
        "owner_scope": "private",
        "engine": result["engine"],
        "segments": result["segments"],
        "asr_verified": False,
        "notice": "متن به‌صورت خودکار تولید شده و برای اصلاح خطاهای احتمالی باید بازبینی شود.",
        **report,
    }
