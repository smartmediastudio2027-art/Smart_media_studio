from app.config import settings
from app.models import MediaAsset
from conftest import TestingSession
from test_health import register_and_login

def test_trim_route_fails_closed_even_for_approved_video(client, monkeypatch, tmp_path):
    from app import content_safety

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)

    token = register_and_login(client, "trim-safety-gate@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    # The upload path checks the MP4 container signature; the media gate
    # must reject the trim request before attempting to probe this fixture.
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("source.mp4", b"\x00\x00\x00\x18ftypisomfixture", "video/mp4")},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        asset = db.get(MediaAsset, asset_id)
        assert asset is not None
        asset.safety_status = "approved"
        owner_id = asset.owner_id
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=headers,
        json={"start_seconds": 0, "end_seconds": 5},
    )
    assert response.status_code == 503
    assert "کنترل ایمنی رسانه" in response.json()["detail"]

    db = TestingSession()
    try:
        # No derived clip may be created while non-text moderation is unavailable.
        assets = db.query(MediaAsset).filter(MediaAsset.owner_id == owner_id).all()
        assert len(assets) == 1
    finally:
        db.close()

def test_trim_route_rejects_non_positive_or_overlong_ranges(client, monkeypatch):
    from app import content_safety

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    token = register_and_login(client, "trim-range-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    # Request schema validation runs before route processing and must reject
    # invalid numeric bounds without creating any media.
    for payload in (
        {"start_seconds": 0, "end_seconds": 0},
        {"start_seconds": 0, "end_seconds": 36001},
        {"start_seconds": 0, "end_seconds": 601},
    ):
        response = client.post(
            "/api/v1/media/not-a-real-asset/trim",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 422

def test_trim_route_creates_verified_private_clip_for_approved_owner(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app import content_safety
    from app.routers import media as media_routes

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes,
        "probe_media",
        lambda path, modality: SimpleNamespace(
            duration_seconds=12.0,
            width=1080, height=1920,
        ),
    )
    monkeypatch.setattr(
        media_routes,
        "verify_media_integrity",
        lambda path, modality, duration=None: {"passed": True},
    )

    def fake_render(source, output, start, end, timeout, max_output_bytes):
        assert start == 2
        assert end == 7
        output.write_bytes(b"verified-trimmed-mp4")

    monkeypatch.setattr(media_routes, "render_trimmed_video", fake_render)

    token = register_and_login(client, "trim-success@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": (
            "source.mp4",
            b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        source = db.get(MediaAsset, asset_id)
        source.safety_status = "approved"
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=headers,
        json={"start_seconds": 2, "end_seconds": 7},
    )
    assert response.status_code == 201
    result = response.json()
    assert result["mime_type"] == "video/mp4"
    assert result["safety_status"] == "quarantined"
    assert result["filename"] == "source.trimmed.mp4"
    # A derived file must remain quarantined and unavailable for download.
    blocked_download = client.get(
        f"/api/v1/media/{result['id']}/download", headers=headers
    )
    assert blocked_download.status_code == 423
    db = TestingSession()
    try:
        stored = db.get(MediaAsset, result["id"])
        assert stored is not None
        assert (tmp_path / stored.stored_filename).read_bytes() == b"verified-trimmed-mp4"
    finally:
        db.close()

def test_trim_route_is_owner_scoped_and_rejects_quarantined_source(client, monkeypatch, tmp_path):
    from app import content_safety

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    owner_token = register_and_login(client, "trim-owner-scope@example.com")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=owner_headers,
        files={"file": (
            "source.mp4",
            b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    other_token = register_and_login(client, "trim-other-owner@example.com")
    other_response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"start_seconds": 0, "end_seconds": 2},
    )
    assert other_response.status_code == 404

    quarantined_response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=owner_headers,
        json={"start_seconds": 0, "end_seconds": 2},
    )
    assert quarantined_response.status_code == 423
    assert len(list(tmp_path.iterdir())) == 1

def test_trim_route_removes_partial_output_when_ffmpeg_fails(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app import content_safety
    from app.routers import media as media_routes

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes,
        "probe_media",
        lambda path, modality: SimpleNamespace(
            duration_seconds=12.0, width=1080, height=1920
        ),
    )

    def failed_render(source, output, start, end, timeout, max_output_bytes):
        output.write_bytes(b"partial-output")
        raise RuntimeError("simulated ffmpeg failure")

    monkeypatch.setattr(media_routes, "render_trimmed_video", failed_render)
    token = register_and_login(client, "trim-cleanup@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": (
            "source.mp4",
            b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        source = db.get(MediaAsset, asset_id)
        source.safety_status = "approved"
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=headers,
        json={"start_seconds": 1, "end_seconds": 4},
    )
    assert response.status_code == 422
    assert len(list(tmp_path.iterdir())) == 1



def test_trim_route_rejects_range_beyond_source_duration(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app import content_safety
    from app.routers import media as media_routes

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes,
        "probe_media",
        lambda path, modality: SimpleNamespace(
            duration_seconds=10.0, width=1080, height=1920
        ),
    )
    token = register_and_login(client, "trim-source-duration@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": (
            "source.mp4",
            b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        source = db.get(MediaAsset, asset_id)
        source.safety_status = "approved"
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=headers,
        json={"start_seconds": 5, "end_seconds": 11},
    )
    assert response.status_code == 422
    assert len(list(tmp_path.iterdir())) == 1


def test_trim_route_removes_output_when_database_commit_fails(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from sqlalchemy.orm import Session
    from app import content_safety
    from app.routers import media as media_routes

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes,
        "probe_media",
        lambda path, modality: SimpleNamespace(
            duration_seconds=12.0, width=1080, height=1920
        ),
    )
    monkeypatch.setattr(
        media_routes,
        "verify_media_integrity",
        lambda path, modality, duration=None: {"passed": True},
    )

    def fake_render(source, output, start, end, timeout, max_output_bytes):
        output.write_bytes(b"rendered-but-not-committed")

    monkeypatch.setattr(media_routes, "render_trimmed_video", fake_render)
    token = register_and_login(client, "trim-commit-cleanup@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": (
            "source.mp4",
            b"\\x00\\x00\\x00\\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        source = db.get(MediaAsset, asset_id)
        source.safety_status = "approved"
        db.commit()
    finally:
        db.close()

    def fail_commit(self):
        raise RuntimeError("simulated database commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    response = client.post(
        f"/api/v1/media/{asset_id}/trim",
        headers=headers,
        json={"start_seconds": 1, "end_seconds": 4},
    )

    assert response.status_code == 422
    assert len(list(tmp_path.iterdir())) == 1
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 1
    finally:
        db.close()


def test_burn_subtitles_removes_output_and_srt_when_database_commit_fails(
    client, monkeypatch, tmp_path
):
    from types import SimpleNamespace
    from sqlalchemy.orm import Session
    from app import content_safety
    from app.routers import media as media_routes

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        media_routes,
        "probe_media",
        lambda path, modality: SimpleNamespace(
            duration_seconds=12.0, width=1080, height=1920
        ),
    )
    monkeypatch.setattr(
        media_routes,
        "verify_media_integrity",
        lambda path, modality, duration=None: {"passed": True},
    )

    def fake_render(source, srt, output, timeout, max_output_bytes):
        assert srt.is_file()
        output.write_bytes(b"rendered-subtitled-video")

    monkeypatch.setattr(media_routes, "render_subtitles", fake_render)
    token = register_and_login(client, "subtitle-commit-cleanup@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": (
            "source.mp4",
            b"\\x00\\x00\\x00\\x18ftypisom" + (b"video-data" * 8),
            "video/mp4",
        )},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    db = TestingSession()
    try:
        source = db.get(MediaAsset, asset_id)
        source.safety_status = "approved"
        db.commit()
    finally:
        db.close()

    def fail_commit(self):
        raise RuntimeError("simulated database commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    response = client.post(
        f"/api/v1/media/{asset_id}/burn-subtitles",
        headers=headers,
        json={"cues": [
            {"start_seconds": 0, "end_seconds": 2, "text": "آزمایش زیرنویس"}
        ]},
    )

    assert response.status_code == 422
    assert len(list(tmp_path.iterdir())) == 1
    assert all(path.suffix != ".srt" for path in tmp_path.iterdir())
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 1
    finally:
        db.close()
