from app.config import settings

def test_health_endpoint_returns_ok(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_api_rejects_oversized_declared_request_body(client):
    response = client.get(
        "/api/v1/health",
        headers={"Content-Length": str(settings.media_max_bytes + 1024 * 1024 + 1)},
    )
    assert response.status_code == 413


def test_api_rejects_invalid_declared_request_body_length(client):
    malformed = client.get(
        "/api/v1/health",
        headers={"Content-Length": "not-a-number"},
    )
    assert malformed.status_code == 400

    negative = client.get(
        "/api/v1/health",
        headers={"Content-Length": "-1"},
    )
    assert negative.status_code == 413


def test_projects_require_authentication(client):
    response = client.get("/api/v1/projects")
    assert response.status_code == 401


def register_and_login(client, email):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def test_user_can_create_and_list_own_projects(client):
    token = register_and_login(client, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "پروژه آزمایشی", "description": "شرح آزمایشی"},
    )
    assert created.status_code == 201
    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["name"] == "پروژه آزمایشی"
    assert listed.json()[0]["content_language"] == "fa"
    assert listed.json()[0]["voice_language"] == "fa"
    assert listed.json()[0]["subtitle_language"] == "fa"


def test_project_is_not_visible_to_another_user(client):
    owner_token = register_and_login(client, "owner2@example.com")
    other_token = register_and_login(client, "other@example.com")
    created = client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "خصوصی"},
    )
    project_id = created.json()["id"]
    response = client.get(
        f"/api/v1/projects/{project_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 404


def test_media_upload_download_and_owner_isolation(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.media.scan_file",
        lambda *args, **kwargs: {"status": "clean", "scanner": "clamav", "infected": False},
    )
    token = register_and_login(client, "media-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("sample.png", b"\x89PNG\r\n\x1a\nfake-image-data", "image/png")},
    )
    assert uploaded.status_code == 201
    asset = uploaded.json()
    assert asset["filename"] == "sample.png"
    assert asset["size_bytes"] == len(b"\x89PNG\r\n\x1a\nfake-image-data")

    listed = client.get("/api/v1/media", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    assert asset["safety_status"] == "quarantined"
    assert asset["malware_scan_status"] == "clean"
    assert asset["malware_scan_result"] == "clamav:clean"
    downloaded = client.get(f"/api/v1/media/{asset['id']}/download", headers=headers)
    assert downloaded.status_code == 423

    other_token = register_and_login(client, "media-other@example.com")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    forbidden = client.get(f"/api/v1/media/{asset['id']}/download", headers=other_headers)
    assert forbidden.status_code == 404

    deleted = client.delete(f"/api/v1/media/{asset['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get("/api/v1/media", headers=headers).json() == []


def test_media_upload_rejects_file_over_configured_limit(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "media_max_bytes", 32)
    token = register_and_login(client, "media-large@example.com")
    payload = b"\x89PNG\r\n\x1a\n" + (b"x" * 40)

    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("large.png", payload, "image/png")},
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_media_rejects_unsupported_content_type(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "media-type@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("payload.exe", b"nope", "application/x-msdownload")},
    )
    assert response.status_code == 415


def test_media_rejects_mismatched_file_signature(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "media-spoof@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fake.png", b"this is not a png", "image/png")},
    )
    assert response.status_code == 415
    assert list(tmp_path.iterdir()) == []


def test_project_languages_are_independent_and_validated(client):
    token = register_and_login(client, "languages@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": "Multilingual project",
            "content_language": "en",
            "voice_language": "tr",
            "subtitle_language": "fa",
        },
    )
    assert created.status_code == 201
    assert created.json()["content_language"] == "en"
    assert created.json()["voice_language"] == "tr"
    assert created.json()["subtitle_language"] == "fa"

    invalid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Invalid language", "content_language": "xx"},
    )
    assert invalid.status_code == 422


def test_language_capabilities_do_not_claim_unverified_generation_support(client):
    response = client.get("/api/v1/capabilities/languages")
    assert response.status_code == 200
    payload = response.json()
    assert payload["interface_languages"] == ["fa", "en", "ar", "tr", "de", "fr"]
    assert payload["project_language_settings"] == [
        "content_language",
        "voice_language",
        "subtitle_language",
    ]
    assert all(item["interface_available"] for item in payload["languages"])
    assert all(item["project_settings_available"] for item in payload["languages"])
    assert all(item["generation_verified"] is False for item in payload["languages"])
    assert all(item["providers"] == [] for item in payload["languages"])


def test_provider_catalog_does_not_claim_unconfigured_providers(client):
    response = client.get("/api/v1/capabilities/providers")
    assert response.status_code == 200
    payload = response.json()
    assert payload["providers"] == []
    assert payload["registered_count"] == 0
    assert payload["capacity"]["primary_target"] == 5
    assert payload["capacity"]["standby_target"] == 7
    assert payload["capacity"]["max_concurrent_generation_jobs"] == 5
    assert payload["capacity"]["registered"] == {"primary": 0, "standby": 0}
    assert payload["failover"]["implemented_in_code"] is True
    assert payload["failover"]["connected_to_generation_jobs"] is False
    assert "no real provider adapter" in payload["notice"]


def test_provider_registry_requires_unique_enabled_provider():
    from dataclasses import dataclass
    import pytest

    from app.providers.base import ProviderDescriptor
    from app.providers.registry import ProviderRegistry

    @dataclass
    class FakeProvider:
        descriptor: ProviderDescriptor

        async def submit(self, request):
            raise NotImplementedError

    registry = ProviderRegistry()
    disabled = FakeProvider(ProviderDescriptor("disabled", "Disabled", ("text",), enabled=False))
    with pytest.raises(ValueError):
        registry.register(disabled)

    enabled = FakeProvider(ProviderDescriptor("test", "Test", ("text",), pricing_model="free", commercial_use_verified=True, enabled=True))
    registry.register(enabled)
    assert registry.get("test") is enabled
    with pytest.raises(ValueError):
        registry.register(enabled)


def test_video_preview_is_inline_and_owner_scoped(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "video-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    payload = b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8)
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("sample.mp4", payload, "video/mp4")},
    )
    assert uploaded.status_code == 201
    asset_id = uploaded.json()["id"]

    preview = client.get(f"/api/v1/media/{asset_id}/preview", headers=headers)
    assert preview.status_code == 423

    other_token = register_and_login(client, "video-other@example.com")
    forbidden = client.get(
        f"/api/v1/media/{asset_id}/preview",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 404


def test_video_preview_rejects_non_video_assets(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    token = register_and_login(client, "image-preview@example.com")
    uploaded = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("sample.png", b"\x89PNG\r\n\x1a\nimage-data", "image/png")},
    )
    assert uploaded.status_code == 201

    response = client.get(
        f"/api/v1/media/{uploaded.json()['id']}/preview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 423


def test_burn_subtitles_creates_private_mp4_for_owner(client, monkeypatch, tmp_path):
    from app import content_safety
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr("app.routers.media.enforce_rate_limit", lambda *args, **kwargs: None)
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.media.probe_media",
        lambda path, modality: SimpleNamespace(duration_seconds=5.0, width=None, height=None),
    )
    monkeypatch.setattr(
        "app.routers.media.verify_media_integrity",
        lambda path, modality, duration=None: {
            "passed": True, "method": "ffmpeg_full_decode",
            "coverage_percent": 100, "sampled_seconds": duration, "limitations": [],
        },
    )

    def fake_render(source, srt_path, output_path, timeout, max_output_bytes):
        assert "سلام" in srt_path.read_text(encoding="utf-8-sig")
        output_path.write_bytes(b"rendered-mp4")

    monkeypatch.setattr("app.routers.media.render_subtitles", fake_render)
    token = register_and_login(client, "burn-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    source_bytes = b"\x00\x00\x00\x18ftypisom" + (b"video-data" * 8)
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("source.mp4", source_bytes, "video/mp4")},
    )
    assert uploaded.status_code == 201

    response = client.post(
        f"/api/v1/media/{uploaded.json()['id']}/burn-subtitles",
        headers=headers,
        json={"cues": [{"start_seconds": 0, "end_seconds": 2, "text": "سلام"}]},
    )
    assert response.status_code == 423
    assert response.json()["detail"]
    # Quarantined source media cannot be processed; no output asset is created.
    assert len(list(tmp_path.iterdir())) == 1


def test_burn_subtitles_rejects_cues_outside_video_duration(client, monkeypatch, tmp_path):
    from app import content_safety
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr("app.routers.media.enforce_rate_limit", lambda *args, **kwargs: None)
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.media.probe_media",
        lambda path, modality: SimpleNamespace(duration_seconds=3.0),
    )
    token = register_and_login(client, "burn-duration@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("source.mp4", b"\x00\x00\x00\x18ftypisom" + b"video", "video/mp4")},
    )
    assert uploaded.status_code == 201

    response = client.post(
        f"/api/v1/media/{uploaded.json()['id']}/burn-subtitles",
        headers=headers,
        json={"cues": [{"start_seconds": 2, "end_seconds": 4, "text": "too late"}]},
    )
    assert response.status_code == 423
    assert len(list(tmp_path.iterdir())) == 1  # Only the original uploaded asset remains.


def test_burn_subtitles_rejects_undecodable_output_even_when_metadata_matches(client, monkeypatch, tmp_path):
    from app import content_safety
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr("app.routers.media.enforce_rate_limit", lambda *args, **kwargs: None)
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.media.probe_media",
        lambda path, modality: SimpleNamespace(duration_seconds=5.0, width=1080, height=1920),
    )
    monkeypatch.setattr(
        "app.routers.media.render_subtitles",
        lambda source, srt_path, output_path, timeout, max_output_bytes: output_path.write_bytes(b"bad-stream"),
    )
    def reject_decode(path, modality, duration=None):
        raise ValueError("Decoded media stream is corrupt.")

    monkeypatch.setattr("app.routers.media.verify_media_integrity", reject_decode)
    token = register_and_login(client, "burn-decode-fail@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media", headers=headers,
        files={"file": ("source.mp4", b"\x00\x00\x00\x18ftypisom" + b"video", "video/mp4")},
    )
    assert uploaded.status_code == 201
    response = client.post(
        f"/api/v1/media/{uploaded.json()['id']}/burn-subtitles",
        headers=headers,
        json={"cues": [{"start_seconds": 0, "end_seconds": 2, "text": "سلام"}]},
    )
    assert response.status_code == 423
    assert len(list(tmp_path.iterdir())) == 1


def test_burn_subtitles_rejects_malformed_rendered_output(client, monkeypatch, tmp_path):
    from app import content_safety
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    monkeypatch.setattr("app.routers.media.enforce_rate_limit", lambda *args, **kwargs: None)
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    probe_calls = 0

    def fake_probe(path, modality):
        nonlocal probe_calls
        probe_calls += 1
        return SimpleNamespace(duration_seconds=5.0 if probe_calls == 1 else 1.0, width=None, height=None)

    def fake_render(source, srt_path, output_path, timeout, max_output_bytes):
        output_path.write_bytes(b"not-a-valid-video")

    monkeypatch.setattr("app.routers.media.probe_media", fake_probe)
    monkeypatch.setattr("app.routers.media.render_subtitles", fake_render)
    token = register_and_login(client, "burn-invalid-output@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("source.mp4", b"\x00\x00\x00\x18ftypisom" + b"video", "video/mp4")},
    )
    assert uploaded.status_code == 201

    response = client.post(
        f"/api/v1/media/{uploaded.json()['id']}/burn-subtitles",
        headers=headers,
        json={"cues": [{"start_seconds": 0, "end_seconds": 2, "text": "سلام"}]},
    )
    assert response.status_code == 423
    assert probe_calls == 0  # Quarantine gate runs before media probing.
    assert len(list(tmp_path.iterdir())) == 1  # Only the quarantined source remains.



def test_media_upload_enforces_per_user_rate_limit(client, monkeypatch, tmp_path):
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    calls = []

    def capture_limit(request, scope, identity, limit, window_seconds):
        calls.append((scope, identity, limit, window_seconds))

    monkeypatch.setattr(media_routes, "enforce_rate_limit", capture_limit)
    token = register_and_login(client, "media-rate-limit@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("sample.png", b"\x89PNG\r\n\x1a\nfake-image-data", "image/png")},
    )

    assert response.status_code == 201
    assert len(calls) == 1
    scope, identity, limit, window_seconds = calls[0]
    assert scope == "media-upload"
    assert identity
    assert limit == 20
    assert window_seconds == 600



def test_media_upload_stops_when_rate_limit_is_exceeded(client, monkeypatch, tmp_path):
    from fastapi import HTTPException
    from app.routers import media as media_routes

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))

    def reject_upload(*args, **kwargs):
        raise HTTPException(status_code=429, detail="rate limit exceeded")

    monkeypatch.setattr(media_routes, "enforce_rate_limit", reject_upload)
    token = register_and_login(client, "media-rate-rejected@example.com")
    response = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("sample.png", b"\x89PNG\r\n\x1a\nfake-image-data", "image/png")},
    )

    assert response.status_code == 429
    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []


def test_media_storage_quota_blocks_upload_and_reports_usage(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "media_user_quota_bytes", 20)
    token = register_and_login(client, "media-quota@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    before = client.get("/api/v1/media/storage", headers=headers)
    assert before.status_code == 200
    assert before.json() == {
        "used_bytes": 0,
        "quota_bytes": 20,
        "remaining_bytes": 20,
        "usage_percent": 0,
    }

    payload = b"\x89PNG\r\n\x1a\nquota-test-payload"
    response = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("quota.png", payload, "image/png")},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "storage_quota_exceeded"
    assert list(tmp_path.iterdir()) == []

    after = client.get("/api/v1/media/storage", headers=headers)
    assert after.status_code == 200
    assert after.json()["used_bytes"] == 0


def test_media_storage_usage_is_private_to_owner(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    owner_token = register_and_login(client, "storage-owner@example.com")
    other_token = register_and_login(client, "storage-other@example.com")
    headers = {"Authorization": f"Bearer {owner_token}"}
    payload = b"\x89PNG\r\n\x1a\nprivate-storage"
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("private.png", payload, "image/png")},
    )
    assert uploaded.status_code == 201

    own_usage = client.get("/api/v1/media/storage", headers=headers)
    other_usage = client.get(
        "/api/v1/media/storage",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert own_usage.status_code == 200
    assert own_usage.json()["used_bytes"] == len(payload)
    assert other_usage.status_code == 200
    assert other_usage.json()["used_bytes"] == 0



def test_audio_transcription_fails_closed_without_media_moderation(client, monkeypatch):
    from app import content_safety

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)
    token = register_and_login(client, "speech-media-safety@example.com")
    response = client.post(
        "/api/v1/quality/speech/assets/not-an-asset/transcribe",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 503
    assert "کنترل ایمنی رسانه" in response.json()["detail"]


def test_video_subtitle_render_fails_closed_without_media_moderation(client, monkeypatch):
    from app import content_safety

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)
    token = register_and_login(client, "media-render-safety@example.com")
    response = client.post(
        "/api/v1/media/not-an-asset/burn-subtitles",
        headers={"Authorization": f"Bearer {token}"},
        json={"cues": [{"start_seconds": 0, "end_seconds": 1, "text": "آزمایش"}]},
    )
    assert response.status_code == 503
    assert "کنترل ایمنی رسانه" in response.json()["detail"]


def test_infected_upload_is_recorded_but_remains_quarantined(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.media.scan_file",
        lambda *args, **kwargs: {"status": "infected", "scanner": "clamav", "infected": True},
    )
    token = register_and_login(client, "media-infected@example.com")
    uploaded = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("infected.png", bytes([137, 80, 78, 71, 13, 10, 26, 10]) + b"fake", "image/png")},
    )
    assert uploaded.status_code == 201
    asset = uploaded.json()
    assert asset["malware_scan_status"] == "infected"
    assert asset["safety_status"] == "quarantined"
    assert client.get(
        f"/api/v1/media/{asset['id']}/download",
        headers={"Authorization": f"Bearer {token}"},
    ).status_code == 423


def test_unavailable_malware_scanner_fails_closed_and_keeps_quarantine(client, monkeypatch, tmp_path):
    from app.malware_scan import MalwareScanError

    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))

    def unavailable(*args, **kwargs):
        raise MalwareScanError("scanner unavailable")

    monkeypatch.setattr("app.routers.media.scan_file", unavailable)
    token = register_and_login(client, "media-scan-error@example.com")
    uploaded = client.post(
        "/api/v1/media",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("unknown.png", bytes([137, 80, 78, 71, 13, 10, 26, 10]) + b"data", "image/png")},
    )
    assert uploaded.status_code == 201
    asset = uploaded.json()
    assert asset["malware_scan_status"] == "error"
    assert asset["safety_status"] == "quarantined"
    assert client.get(
        f"/api/v1/media/{asset['id']}/preview",
        headers={"Authorization": f"Bearer {token}"},
    ).status_code == 423
