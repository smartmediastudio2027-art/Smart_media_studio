from pathlib import Path
from uuid import uuid4
import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import content_safety
from app.config import settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models import MediaAsset, User, utcnow
from app.malware_scan import MalwareScanError, scan_file
from app.quality_control import probe_media, verify_media_integrity
from app.rate_limit import enforce_rate_limit
from app.storage_quota import enforce_storage_quota
from app.subtitle_render import build_srt, render_subtitles, render_trimmed_video

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_TYPES = {
    "image/jpeg", "image/png", "image/webp",
    "video/mp4", "video/webm",
    "audio/mpeg", "audio/wav", "audio/ogg",
}
CHUNK_SIZE = 1024 * 1024


class SubtitleCueInput(BaseModel):
    start_seconds: float = Field(ge=0, le=86400)
    end_seconds: float = Field(gt=0, le=86400)
    text: str = Field(min_length=1, max_length=4000)


class BurnSubtitlesInput(BaseModel):
    cues: list[SubtitleCueInput] = Field(min_length=1, max_length=1000)

class TrimVideoInput(BaseModel):
    start_seconds: float = Field(ge=0, le=36000)
    end_seconds: float = Field(gt=0, le=36000)




def valid_signature(mime_type: str, header: bytes) -> bool:
    signatures = {
        "image/jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
        "image/png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
        "video/mp4": lambda data: len(data) >= 8 and data[4:8] == b"ftyp",
        "video/webm": lambda data: data.startswith(b"\x1a\x45\xdf\xa3"),
        "audio/mpeg": lambda data: data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xff and data[1] & 0xe0 == 0xe0),
        "audio/wav": lambda data: data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        "audio/ogg": lambda data: data.startswith(b"OggS"),
    }
    return signatures[mime_type](header)


def media_directory() -> Path:
    directory = Path(settings.media_storage_path).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def stored_media_path(stored_filename: str) -> Path | None:
    """Resolve a stored media name only when it remains a regular file in storage."""
    if (
        not isinstance(stored_filename, str)
        or not stored_filename
        or Path(stored_filename).name != stored_filename
        or stored_filename in {".", ".."}
        or "\\" in stored_filename
        or "\x00" in stored_filename
    ):
        return None
    root = media_directory()
    candidate = root / stored_filename
    # Never follow a symlink, including one that resolves back inside storage.
    if candidate.is_symlink():
        return None
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if resolved.parent != root or not resolved.is_file():
        return None
    return resolved


def public_asset(asset: MediaAsset) -> dict:
    return {
        "id": asset.id,
        "filename": asset.original_filename,
        "mime_type": asset.mime_type,
        "size_bytes": asset.size_bytes,
        "safety_status": asset.safety_status,
        "safety_checked_at": asset.safety_checked_at,
        "malware_scan_status": asset.malware_scan_status,
        "malware_scan_result": asset.malware_scan_result,
        "malware_scanned_at": asset.malware_scanned_at,
        "created_at": asset.created_at,
    }


@router.get("/storage")
def media_storage_usage(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    used = db.scalar(
        select(func.coalesce(func.sum(MediaAsset.size_bytes), 0)).where(
            MediaAsset.owner_id == user.id
        )
    ) or 0
    quota = settings.media_user_quota_bytes
    return {
        "used_bytes": int(used),
        "quota_bytes": int(quota),
        "remaining_bytes": max(0, int(quota) - int(used)),
        "usage_percent": round(min(100, int(used) / quota * 100), 2) if quota > 0 else 100,
    }


@router.get("")
def list_media(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    assets = db.scalars(
        select(MediaAsset).where(MediaAsset.owner_id == user.id).order_by(MediaAsset.created_at.desc())
    )
    return [public_asset(asset) for asset in assets]


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_media(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    # Apply the per-user/IP budget before copying the parsed upload into permanent storage.
    enforce_rate_limit(request, "media-upload", user.id, 20, 600)
    mime_type = (file.content_type or "").lower()
    if mime_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="نوع فایل پشتیبانی نمی‌شود.")

    original = (file.filename or "media-file").replace("\\", "/").split("/")[-1]
    original = "".join(char for char in original if char.isprintable()).strip()[:255] or "media-file"
    stored_name = f"{uuid4().hex}.bin"
    target = media_directory() / stored_name
    size = 0

    try:
        with target.open("xb") as destination:
            first_chunk = await file.read(CHUNK_SIZE)
            if not first_chunk or not valid_signature(mime_type, first_chunk[:16]):
                raise HTTPException(status_code=415, detail="محتوای فایل با نوع اعلام‌شده مطابقت ندارد.")
            size += len(first_chunk)
            if size > settings.media_max_bytes:
                raise HTTPException(status_code=413, detail="حجم فایل از سقف مجاز بیشتر است.")
            destination.write(first_chunk)
            while chunk := await file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > settings.media_max_bytes:
                    raise HTTPException(status_code=413, detail="حجم فایل از سقف مجاز بیشتر است.")
                destination.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="فایل خالی است.")

        enforce_storage_quota(db, user.id, size)
        # Malware scanning is independent from content moderation. A clean result
        # never approves media; every upload remains quarantined until moderation.
        try:
            malware_result = await asyncio.to_thread(
                scan_file, target, max_bytes=settings.media_max_bytes
            )
            malware_status = malware_result.get("status") if isinstance(malware_result, dict) else None
            infected = malware_result.get("infected") if isinstance(malware_result, dict) else None
            if (
                malware_status not in {"clean", "infected"}
                or not isinstance(infected, bool)
                or infected != (malware_status == "infected")
                or malware_result.get("scanner") != "clamav"
            ):
                raise MalwareScanError("Local malware scanner returned an invalid result.")
            malware_summary = f"clamav:{malware_status}"
        except MalwareScanError:
            malware_status = "error"
            malware_summary = "clamav:unavailable_or_error"
        asset = MediaAsset(
            owner_id=user.id,
            original_filename=original,
            stored_filename=stored_name,
            mime_type=mime_type,
            size_bytes=size,
            malware_scan_status=malware_status,
            malware_scan_result=malware_summary,
            malware_scanned_at=utcnow(),
        )
        db.add(asset)
        db.flush()
        db.refresh(asset)
        response_payload = public_asset(asset)
        db.commit()
        return response_payload
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@router.get("/{asset_id}/download")
def download_media(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    asset = db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == user.id))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    if asset.safety_status != "approved":
        raise HTTPException(status_code=423, detail="این فایل تا تأیید بررسی ایمنی در قرنطینه است.")
    path = stored_media_path(asset.stored_filename)
    if path is None:
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=asset.original_filename,
        content_disposition_type="attachment",
    )


@router.get("/{asset_id}/preview")
def preview_media(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve an owner-scoped media asset inline for the authenticated studio preview."""
    asset = db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == user.id))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    if asset.safety_status != "approved":
        raise HTTPException(status_code=423, detail="این فایل تا تأیید بررسی ایمنی در قرنطینه است.")
    if not asset.mime_type.startswith("video/"):
        raise HTTPException(status_code=415, detail="پیش‌نمایش فقط برای فایل ویدئویی فعال است.")
    path = stored_media_path(asset.stored_filename)
    if path is None:
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")
    return FileResponse(
        path,
        media_type=asset.mime_type,
        filename=asset.original_filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{asset_id}/trim", status_code=status.HTTP_201_CREATED)
async def trim_video(
    asset_id: str,
    payload: TrimVideoInput,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a private, bounded MP4 clip from an approved owner-scoped video."""
    enforce_rate_limit(request, "video-trim", user.id, 3, 600)
    if not content_safety.NON_TEXT_MODERATION_READY:
        raise HTTPException(
            status_code=503,
            detail="پردازش و خروجی ویدئویی تا آماده‌شدن کنترل ایمنی رسانه غیرفعال است.",
        )
    if payload.end_seconds <= payload.start_seconds or payload.end_seconds - payload.start_seconds > 600:
        raise HTTPException(status_code=422, detail="بازه برش باید مثبت و حداکثر ۱۰ دقیقه باشد.")
    asset = db.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.owner_id == user.id
    ))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل ویدئویی پیدا نشد.")
    if asset.safety_status != "approved":
        raise HTTPException(status_code=423, detail="فایل ورودی هنوز تأیید ایمنی نشده است.")
    if not asset.mime_type.startswith("video/"):
        raise HTTPException(status_code=415, detail="فقط فایل ویدئویی قابل برش است.")

    root = media_directory()
    source = stored_media_path(asset.stored_filename)
    if source is None:
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")

    output_name = f"{uuid4().hex}.mp4"
    output_path = root / output_name
    try:
        measured = await asyncio.to_thread(probe_media, source, "video")
        duration = measured.duration_seconds or 0
        if duration <= 0 or duration > 36000 or payload.end_seconds > duration + 0.05:
            raise HTTPException(status_code=422, detail="زمان برش باید داخل مدت ویدئوی اصلی باشد.")
        await asyncio.to_thread(
            render_trimmed_video, source, output_path,
            payload.start_seconds, payload.end_seconds, 600, settings.media_max_bytes,
        )
        output_size = output_path.stat().st_size
        rendered = await asyncio.to_thread(probe_media, output_path, "video")
        rendered_duration = rendered.duration_seconds or 0
        expected_duration = payload.end_seconds - payload.start_seconds
        if rendered_duration <= 0 or abs(rendered_duration - expected_duration) > max(1.0, expected_duration * 0.03):
            raise RuntimeError("Trimmed video duration does not match the requested range.")
        if measured.width and measured.height and rendered.width and rendered.height:
            if (rendered.width, rendered.height) != (measured.width, measured.height):
                raise RuntimeError("Trimmed video dimensions do not match the source.")
        await asyncio.to_thread(verify_media_integrity, output_path, "video", rendered_duration)
        enforce_storage_quota(db, user.id, output_size)
        result = MediaAsset(
            owner_id=user.id,
            original_filename=f"{Path(asset.original_filename).stem[:220]}.trimmed.mp4",
            stored_filename=output_name,
            mime_type="video/mp4",
            size_bytes=output_size,
        )
        db.add(result)
        db.flush()
        db.refresh(result)
        response_payload = public_asset(result)
        db.commit()
        return response_payload
    except HTTPException:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise
    except TimeoutError as exc:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=504, detail="برش ویدئو بیش از زمان مجاز طول کشید.") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="ساخت کلیپ ناموفق بود؛ فایل ورودی را بررسی کنید.") from exc
    except BaseException:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise


@router.post("/{asset_id}/burn-subtitles", status_code=status.HTTP_201_CREATED)
async def burn_subtitles(
    asset_id: str,
    payload: BurnSubtitlesInput,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Render edited Persian subtitle cues into a private MP4 using local FFmpeg."""
    enforce_rate_limit(request, "subtitle-render", user.id, 3, 600)
    # Subtitle burn-in creates a new video file. Do not let this editing path
    # bypass the same fail-closed media gate used by generation jobs.
    if not content_safety.NON_TEXT_MODERATION_READY:
        raise HTTPException(
            status_code=503,
            detail="پردازش و خروجی ویدئویی تا آماده‌شدن کنترل ایمنی رسانه غیرفعال است.",
        )
    asset = db.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.owner_id == user.id
    ))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    if asset.safety_status != "approved":
        raise HTTPException(status_code=423, detail="فایل ورودی هنوز تأیید ایمنی نشده است.")
    if not asset.mime_type.startswith("video/"):
        raise HTTPException(status_code=415, detail="فقط فایل ویدئویی قابل پردازش است.")

    root = media_directory()
    source = stored_media_path(asset.stored_filename)
    if source is None:
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")

    try:
        srt_content = build_srt([cue.model_dump() for cue in payload.cues])
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    output_name = f"{uuid4().hex}.mp4"
    output_path = root / output_name
    srt_path = root / f"{uuid4().hex}.srt"
    try:
        measured = await asyncio.to_thread(probe_media, source, "video")
        duration = measured.duration_seconds or 0
        if duration <= 0 or duration > 600:
            raise HTTPException(status_code=422, detail="مدت ویدئو باید حداکثر ۱۰ دقیقه باشد.")
        if any(cue.end_seconds > duration + 0.05 for cue in payload.cues):
            raise HTTPException(status_code=422, detail="زمان زیرنویس از مدت ویدئو بیشتر است.")
        srt_path.write_text(srt_content, encoding="utf-8-sig")
        await asyncio.to_thread(render_subtitles, source, srt_path, output_path, 600, settings.media_max_bytes)
        output_size = output_path.stat().st_size
        if output_size > settings.media_max_bytes:
            raise HTTPException(status_code=413, detail="حجم خروجی از سقف مجاز بیشتر است.")

        # Never publish a render merely because FFmpeg exited successfully:
        # independently probe the output and compare it with the source metadata.
        rendered = await asyncio.to_thread(probe_media, output_path, "video")
        rendered_duration = rendered.duration_seconds or 0
        duration_tolerance = max(1.0, duration * 0.02)
        if rendered_duration <= 0 or abs(rendered_duration - duration) > duration_tolerance:
            raise RuntimeError("Rendered video duration does not match the source.")
        if (
            measured.width and measured.height and rendered.width and rendered.height
            and (rendered.width != measured.width or rendered.height != measured.height)
        ):
            raise RuntimeError("Rendered video dimensions do not match the source.")
        # Probe metadata alone can miss truncated or undecodable media streams.
        await asyncio.to_thread(verify_media_integrity, output_path, "video", rendered_duration)

        enforce_storage_quota(db, user.id, output_size)
        result = MediaAsset(
            owner_id=user.id,
            original_filename=f"{Path(asset.original_filename).stem[:220]}.subtitled.mp4",
            stored_filename=output_name,
            mime_type="video/mp4",
            size_bytes=output_size,
        )
        db.add(result)
        db.flush()
        db.refresh(result)
        response_payload = public_asset(result)
        db.commit()
        return response_payload
    except HTTPException:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise
    except TimeoutError as exc:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=504, detail="ساخت ویدئوی زیرنویس‌دار بیش از زمان مجاز طول کشید.") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="ساخت خروجی ناموفق بود؛ فایل ورودی و فونت را بررسی کنید.") from exc
    except BaseException:
        db.rollback()
        output_path.unlink(missing_ok=True)
        raise
    finally:
        srt_path.unlink(missing_ok=True)


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    asset = db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == user.id))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    path = stored_media_path(asset.stored_filename)
    db.delete(asset)
    db.commit()
    if path is not None:
        path.unlink(missing_ok=True)
