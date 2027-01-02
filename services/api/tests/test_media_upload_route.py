import pytest

from app.config import settings
from app.models import MediaAsset
from conftest import TestingSession
from test_health import register_and_login


PNG = b"\x89PNG\r\n\x1a\n" + (b"test-image-data" * 4)


def test_clean_malware_scan_never_approves_uploaded_media(client, monkeypatch, tmp_path):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes, "scan_file",
        lambda path, **kwargs: {"status": "clean", "scanner": "clamav", "infected": False},
    )
    token = register_and_login(client, "upload-clean-quarantine@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["malware_scan_status"] == "clean"
    assert payload["safety_status"] == "quarantined"
    assert client.get(
        f"/api/v1/media/{payload['id']}/download",
        headers={"Authorization": f"Bearer {token}"},
    ).status_code == 423

    db = TestingSession()
    try:
        asset = db.get(MediaAsset, payload["id"])
        assert asset is not None
        assert asset.safety_status == "quarantined"
        assert asset.safety_checked_at is None
    finally:
        db.close()


def test_unavailable_malware_scanner_does_not_block_quarantine_storage(client, monkeypatch, tmp_path):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))

    def unavailable(*args, **kwargs):
        raise media_routes.MalwareScanError("scanner unavailable")

    monkeypatch.setattr(media_routes, "scan_file", unavailable)
    token = register_and_login(client, "upload-scanner-unavailable@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 201
    assert response.json()["malware_scan_status"] == "error"
    assert response.json()["safety_status"] == "quarantined"
    assert len(list(tmp_path.iterdir())) == 1


def test_upload_rejects_mime_signature_mismatch_and_removes_partial_file(client, monkeypatch, tmp_path):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "upload-signature-mismatch@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fake.png", b"not-a-png", "image/png")},
    )

    assert response.status_code == 415
    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()


def test_infected_malware_result_is_recorded_but_never_approves_media(client, monkeypatch, tmp_path):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes, "scan_file",
        lambda path, **kwargs: {"status": "infected", "scanner": "clamav", "infected": True},
    )
    token = register_and_login(client, "upload-infected-quarantine@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 201
    assert response.json()["malware_scan_status"] == "infected"
    assert response.json()["safety_status"] == "quarantined"


def test_upload_size_limit_removes_partial_file_and_creates_no_asset(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "media_max_bytes", len(PNG) - 1)
    token = register_and_login(client, "upload-size-limit@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()


def test_unexpected_malware_scanner_failure_removes_upload_and_creates_no_asset(
    client, monkeypatch, tmp_path
):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))

    def broken_scanner(*args, **kwargs):
        raise RuntimeError("unexpected scanner failure")

    monkeypatch.setattr(media_routes, "scan_file", broken_scanner)
    token = register_and_login(client, "upload-scanner-crash@example.com")

    with pytest.raises(RuntimeError, match="unexpected scanner failure"):
        client.post(
            "/api/v1/media",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("picture.png", PNG, "image/png")},
        )

    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()


@pytest.mark.parametrize(
    "scanner_result",
    [
        {"status": "unknown", "scanner": "clamav", "infected": False},
        {"status": "clean", "scanner": "other", "infected": False},
        {"status": "clean", "scanner": "clamav", "infected": True},
        {"status": "infected", "scanner": "clamav", "infected": False},
    ],
)
def test_malformed_malware_scanner_result_is_recorded_as_error_and_stays_quarantined(
    client, monkeypatch, tmp_path, scanner_result
):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(media_routes, "scan_file", lambda *args, **kwargs: scanner_result)
    token = register_and_login(client, "upload-malformed-scanner@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 201
    assert response.json()["malware_scan_status"] == "error"
    assert response.json()["safety_status"] == "quarantined"


def test_upload_enforces_size_limit_after_first_stream_chunk(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "media_max_bytes", 1_500_000)
    token = register_and_login(client, "upload-stream-limit@example.com")
    large_png = b"\x89PNG\r\n\x1a\n" + (b"x" * 2_000_000)

    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("large.png", large_png, "image/png")},
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()


def test_upload_quota_rejection_removes_stored_file_and_creates_no_asset(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "media_user_quota_bytes", len(PNG) - 1)
    token = register_and_login(client, "upload-quota-cleanup@example.com")

    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("picture.png", PNG, "image/png")},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "storage_quota_exceeded"
    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()


def test_upload_removes_file_when_database_commit_fails(client, monkeypatch, tmp_path):
    from sqlalchemy.orm import Session

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "upload-commit-cleanup@example.com")

    def fail_commit(self):
        raise RuntimeError("simulated database commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated database commit failure"):
        client.post(
            "/api/v1/media",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("picture.png", PNG, "image/png")},
        )

    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
    finally:
        db.close()
