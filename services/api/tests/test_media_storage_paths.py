from app.config import settings
from app.models import MediaAsset
from conftest import TestingSession
from test_health import register_and_login


PNG = b"\x89PNG\r\n\x1a\n" + (b"path-test-data" * 4)


def _uploaded_asset(client, monkeypatch, tmp_path, email):
    monkeypatch_path = tmp_path / "media"
    monkeypatch.setattr(settings, "media_storage_path", str(monkeypatch_path))
    token = register_and_login(client, email)
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("sample.png", PNG, "image/png")},
    )
    assert response.status_code == 201
    db = TestingSession()
    try:
        asset = db.get(MediaAsset, response.json()["id"])
        asset.safety_status = "approved"
        db.commit()
    finally:
        db.close()
    return token, response.json()["id"], monkeypatch_path


def test_download_rejects_database_path_traversal(client, monkeypatch, tmp_path):
    token, asset_id, media_dir = _uploaded_asset(
        client, monkeypatch, tmp_path, "media-path-traversal@example.com"
    )
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"must-not-be-served")

    db = TestingSession()
    try:
        asset = db.get(MediaAsset, asset_id)
        asset.stored_filename = "../outside.bin"
        db.commit()
    finally:
        db.close()

    response = client.get(
        f"/api/v1/media/{asset_id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert outside.read_bytes() == b"must-not-be-served"


def test_download_rejects_symlinked_stored_media(client, monkeypatch, tmp_path):
    token, asset_id, media_dir = _uploaded_asset(
        client, monkeypatch, tmp_path, "media-symlink-download@example.com"
    )
    outside = tmp_path / "outside-secret.bin"
    outside.write_bytes(b"private-outside-data")
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / "linked.bin").symlink_to(outside)

    db = TestingSession()
    try:
        asset = db.get(MediaAsset, asset_id)
        asset.stored_filename = "linked.bin"
        db.commit()
    finally:
        db.close()

    response = client.get(
        f"/api/v1/media/{asset_id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert outside.read_bytes() == b"private-outside-data"


def test_delete_does_not_follow_symlink_outside_media_directory(
    client, monkeypatch, tmp_path
):
    token, asset_id, media_dir = _uploaded_asset(
        client, monkeypatch, tmp_path, "media-symlink-delete@example.com"
    )
    outside = tmp_path / "outside-delete-target.bin"
    outside.write_bytes(b"keep-this-file")
    (media_dir / "linked-delete.bin").symlink_to(outside)

    db = TestingSession()
    try:
        asset = db.get(MediaAsset, asset_id)
        asset.stored_filename = "linked-delete.bin"
        db.commit()
    finally:
        db.close()

    response = client.delete(
        f"/api/v1/media/{asset_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 204
    assert outside.read_bytes() == b"keep-this-file"


def test_stored_media_path_rejects_non_local_names(monkeypatch, tmp_path):
    from app.routers.media import stored_media_path

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    for unsafe_name in ("../outside.bin", r"..\\outside.bin", "bad\x00name.bin", "", "."):
        assert stored_media_path(unsafe_name) is None
