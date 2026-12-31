"""Integrity-checked optional download for the local Persian ASR model."""
from hashlib import sha256
from pathlib import Path
import os
import tempfile
from urllib.request import Request, urlopen

MODEL_URL = "https://huggingface.co/armantee/whisper-base-persian-ggml/resolve/main/ggml-base-persian-q8_0.bin"
MODEL_FILENAME = "ggml-base-persian-q8_0.bin"
MODEL_BYTES = 81_768_602
MODEL_SHA256 = "a8bcb0746be5c9741ba8d1c87c89cccb6fa1452e7878275071f5165a7c43f4a7"
MAX_DOWNLOAD_BYTES = MODEL_BYTES


def verify_model(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size != MODEL_BYTES:
        return False
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == MODEL_SHA256


def download_model(destination: Path) -> Path:
    """Download only the pinned-size model and atomically install after SHA-256 verification."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if verify_model(destination):
            return destination
        raise FileExistsError("A model file already exists but does not match the trusted checksum.")

    request = Request(MODEL_URL, headers={"User-Agent": "SmartMediaStudio-ASR-ModelSetup/1.0"})
    temporary_path = None
    digest = sha256()
    total = 0
    try:
        with urlopen(request, timeout=30) as response:
            declared_length = response.headers.get("Content-Length")
            if declared_length and int(declared_length) != MODEL_BYTES:
                raise ValueError("The model server reported an unexpected file size.")
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".persian-asr-", suffix=".part",
                dir=destination.parent, delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise ValueError("The model download exceeded the allowed size.")
                    digest.update(chunk)
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())

        if total != MODEL_BYTES or digest.hexdigest() != MODEL_SHA256:
            raise ValueError("The downloaded model failed size or SHA-256 verification.")
        temporary_path.replace(destination)
        return destination
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
