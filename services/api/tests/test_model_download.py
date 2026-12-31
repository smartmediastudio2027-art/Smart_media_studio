from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest

from app import model_download


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = BytesIO(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.payload.read(size)


def configure_small_model(monkeypatch, payload=b"model"):
    monkeypatch.setattr(model_download, "MODEL_BYTES", len(payload))
    monkeypatch.setattr(model_download, "MODEL_SHA256", sha256(payload).hexdigest())
    monkeypatch.setattr(model_download, "MAX_DOWNLOAD_BYTES", len(payload))


def test_download_model_verifies_checksum_and_installs_atomically(monkeypatch, tmp_path):
    payload = b"verified-model"
    configure_small_model(monkeypatch, payload)
    monkeypatch.setattr(model_download, "urlopen", lambda *args, **kwargs: FakeResponse(payload))
    destination = tmp_path / "models" / "model.bin"

    result = model_download.download_model(destination)

    assert result == destination
    assert destination.read_bytes() == payload
    assert model_download.verify_model(destination)
    assert list(destination.parent.iterdir()) == [destination]


def test_download_model_rejects_corrupt_payload_and_removes_partial_file(monkeypatch, tmp_path):
    configure_small_model(monkeypatch, b"expected")
    monkeypatch.setattr(model_download, "urlopen", lambda *args, **kwargs: FakeResponse(b"corrupt!"))
    destination = tmp_path / "model.bin"

    with pytest.raises(ValueError, match="verification"):
        model_download.download_model(destination)

    assert not destination.exists()
    assert list(tmp_path.iterdir()) == []


def test_download_model_refuses_to_overwrite_existing_unverified_file(monkeypatch, tmp_path):
    configure_small_model(monkeypatch, b"trusted")
    destination = tmp_path / "model.bin"
    destination.write_bytes(b"untrusted")

    with pytest.raises(FileExistsError):
        model_download.download_model(destination)

    assert destination.read_bytes() == b"untrusted"


def test_download_model_skips_existing_verified_model(monkeypatch, tmp_path):
    payload = b"already-here"
    configure_small_model(monkeypatch, payload)
    destination = tmp_path / "model.bin"
    destination.write_bytes(payload)
    monkeypatch.setattr(
        model_download, "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network should not be used")),
    )

    assert model_download.download_model(destination) == destination
