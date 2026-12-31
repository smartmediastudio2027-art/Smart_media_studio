from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models import MediaAsset, User

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_TYPES = {
    "image/jpeg", "image/png", "image/webp",
    "video/mp4", "video/webm",
    "audio/mpeg", "audio/wav", "audio/ogg",
}
CHUNK_SIZE = 1024 * 1024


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


def public_asset(asset: MediaAsset) -> dict:
    return {
        "id": asset.id,
        "filename": asset.original_filename,
        "mime_type": asset.mime_type,
        "size_bytes": asset.size_bytes,
        "created_at": asset.created_at,
    }


@router.get("")
def list_media(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    assets = db.scalars(
        select(MediaAsset).where(MediaAsset.owner_id == user.id).order_by(MediaAsset.created_at.desc())
    )
    return [public_asset(asset) for asset in assets]


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_media(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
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

        asset = MediaAsset(
            owner_id=user.id,
            original_filename=original,
            stored_filename=stored_name,
            mime_type=mime_type,
            size_bytes=size,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return public_asset(asset)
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
    path = media_directory() / asset.stored_filename
    if not path.is_file():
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
    if not asset.mime_type.startswith("video/"):
        raise HTTPException(status_code=415, detail="پیش‌نمایش فقط برای فایل ویدئویی فعال است.")
    path = media_directory() / asset.stored_filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="محتوای فایل در دسترس نیست.")
    return FileResponse(
        path,
        media_type=asset.mime_type,
        filename=asset.original_filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    asset = db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == user.id))
    if asset is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    path = media_directory() / asset.stored_filename
    db.delete(asset)
    db.commit()
    path.unlink(missing_ok=True)
