import asyncio

from app.providers.registry import ProviderRegistry
from test_health import register_and_login


def test_worker_preserves_queued_job_when_no_provider_is_registered(client, monkeypatch):
    from app import worker
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "worker-no-provider@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "worker-no-provider-0001",
    }
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "صف بدون موتور"}
    ).json()
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "video",
            "prompt": "درخواست منتظر موتور",
            "language": "fa",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["id"]

    monkeypatch.setattr(worker, "SessionLocal", TestingSession)
    monkeypatch.setattr(worker, "provider_registry", ProviderRegistry())

    assert asyncio.run(worker.process_one_job()) is False

    db = TestingSession()
    try:
        job = db.get(GenerationJob, job_id)
        assert job is not None
        assert job.status == "queued"
        assert job.attempts == 0
        assert job.claimed_by is None
    finally:
        db.close()
