from app.models import GenerationJob, ProviderAttemptEvent
from test_health import register_and_login
from conftest import TestingSession


def test_provider_events_are_owner_scoped_and_do_not_expose_prompt(client):
    token = register_and_login(client, "provider-events-owner@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "provider-events-job-0001",
    }
    project = client.post("/api/v1/projects", headers=headers, json={"name": "رخداد موتور"}).json()
    created = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text",
        "prompt": "متن محرمانه نباید در گزارش رخداد باشد", "language": "fa",
    })
    assert created.status_code == 202
    job_id = created.json()["id"]

    db = TestingSession()
    try:
        job = db.get(GenerationJob, job_id)
        db.add(ProviderAttemptEvent(
            generation_job_id=job.id, owner_id=job.owner_id,
            provider_id="local-test", event_type="transient_failure",
            attempt_number=1, duration_ms=125, error_type="ProviderUnavailableError",
        ))
        db.commit()
    finally:
        db.close()

    response = client.get(f"/api/v1/generation-jobs/{job_id}/provider-events", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == job_id
    assert body["events"][0]["provider_id"] == "local-test"
    assert body["events"][0]["duration_ms"] == 125
    assert "prompt" not in body["events"][0]
    assert "متن محرمانه" not in response.text

    other = register_and_login(client, "provider-events-other@example.com")
    denied = client.get(
        f"/api/v1/generation-jobs/{job_id}/provider-events",
        headers={"Authorization": f"Bearer {other}"},
    )
    assert denied.status_code == 404


def test_provider_metrics_aggregate_only_current_users_durable_events(client):
    token = register_and_login(client, "provider-metrics-owner@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "provider-metrics-job-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "گزارش موتور"}).json()
    created = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "test", "language": "fa",
    })
    assert created.status_code == 202

    db = TestingSession()
    try:
        job = db.get(GenerationJob, created.json()["id"])
        db.add_all([
            ProviderAttemptEvent(generation_job_id=job.id, owner_id=job.owner_id, provider_id="engine-a",
                event_type="attempt_started", attempt_number=1, duration_ms=None),
            ProviderAttemptEvent(generation_job_id=job.id, owner_id=job.owner_id, provider_id="engine-a",
                event_type="transient_failure", attempt_number=1, duration_ms=120, error_type="TimeoutError"),
            ProviderAttemptEvent(generation_job_id=job.id, owner_id=job.owner_id, provider_id="engine-b",
                event_type="attempt_started", attempt_number=2, duration_ms=None),
            ProviderAttemptEvent(generation_job_id=job.id, owner_id=job.owner_id, provider_id="engine-b",
                event_type="succeeded", attempt_number=2, duration_ms=240),
        ])
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/generation-jobs/provider-metrics", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    by_id = {item["provider_id"]: item for item in payload["providers"]}
    assert by_id["engine-a"]["transient_failures"] == 1
    assert by_id["engine-a"]["measured_success_rate_percent"] == 0.0
    assert by_id["engine-b"]["successes"] == 1
    assert by_id["engine-b"]["measured_success_rate_percent"] == 100.0
    assert by_id["engine-b"]["average_duration_ms"] == 240.0
    assert by_id["engine-b"]["failover_attempt_events"] == 1
    assert payload["data_source"] == "durable_provider_attempt_events"

    other = register_and_login(client, "provider-metrics-other@example.com")
    hidden = client.get("/api/v1/generation-jobs/provider-metrics",
        headers={"Authorization": f"Bearer {other}"})
    assert hidden.status_code == 200
    assert hidden.json()["providers"] == []
