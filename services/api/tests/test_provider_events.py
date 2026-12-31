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
