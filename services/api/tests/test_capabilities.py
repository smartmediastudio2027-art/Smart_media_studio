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
    assert payload["failover"]["connected_to_generation_jobs"] is False
    assert "no real provider adapter" in payload["notice"]
    assert payload["spending_safety"]["paid_providers_enabled"] is False
