from app.models import MediaAsset
from conftest import TestingSession
from test_health import register_and_login


def test_trim_route_fails_closed_even_for_approved_video(client, monkeypatch, tmp_path):
    from app.config import settings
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
        assets = db.query(MediaAsset).filter(MediaAsset.owner_id == asset.owner_id).all()
        assert len(assets) == 1
    finally:
        db.close()


def test_trim_route_rejects_non_positive_or_overlong_ranges(client):
    token = register_and_login(client, "trim-range-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    # Request schema validation runs before route processing and must reject
    # invalid numeric bounds without creating any media.
    for payload in (
        {"start_seconds": 5, "end_seconds": 5},
        {"start_seconds": 0, "end_seconds": 36001},
    ):
        response = client.post(
            "/api/v1/media/not-a-real-asset/trim",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 422
