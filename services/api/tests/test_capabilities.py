from app.config import settings
from app.providers.registry import provider_registry


def test_provider_capabilities_report_registered_engines_not_capacity_targets(client, monkeypatch):
    monkeypatch.setattr(provider_registry, "list_descriptors", lambda: [])
    monkeypatch.setattr(provider_registry, "counts", lambda: {"primary": 0, "standby": 0})
    monkeypatch.setattr(settings, "ollama_enabled", False)

    response = client.get("/api/v1/capabilities/providers")

    assert response.status_code == 200
    payload = response.json()
    assert payload["registered_count"] == 0
    assert payload["providers"] == []
    assert payload["capacity"]["primary_target"] == 5
    assert payload["capacity"]["standby_target"] == 7
    assert payload["capacity"]["registered"] == {"primary": 0, "standby": 0}
    assert payload["runtime_observability"]["health_probe_supported"] is False
    assert payload["runtime_observability"]["registered_primary"] == 0
    assert payload["runtime_observability"]["registered_standby"] == 0
    assert payload["runtime_observability"]["unfilled_primary_slots"] == 5
    assert payload["runtime_observability"]["unfilled_standby_slots"] == 7
    assert payload["failover"]["connected_to_generation_jobs"] is False
    assert "no real provider adapter" in payload["notice"]
    assert payload["spending_safety"]["paid_providers_enabled"] is False


def test_safety_capabilities_are_transparent_and_fail_closed(client, monkeypatch):
    from app import content_safety

    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)
    response = client.get("/api/v1/capabilities/safety")

    assert response.status_code == 200
    payload = response.json()
    assert payload["policy"]["explicit_sexual_content"] == "prohibited"
    assert payload["policy"]["sexual_content_involving_minors"] == "prohibited"
    assert payload["moderation"]["text_filter_is_semantic"] is False
    assert payload["moderation"]["image_video_audio_ready"] is False
    assert payload["moderation"]["image_video_audio_generation_enabled"] is False
    assert payload["moderation"]["media_transformations_enabled"] is False
    assert payload["moderation"]["audio_transcription_enabled"] is False
    assert payload["moderation"]["subtitle_rendering_enabled"] is False
    assert payload["moderation"]["fail_closed_when_media_moderation_unavailable"] is True
    assert payload["moderation"]["hosted_paid_moderation_enabled"] is False
