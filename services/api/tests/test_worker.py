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


def test_worker_heartbeat_renews_live_lease_until_stopped(monkeypatch):
    from app import worker

    calls = []

    def renew(job_id):
        calls.append(job_id)
        return True

    monkeypatch.setattr(worker, "_renew_job_lease", renew)

    async def run():
        stop = asyncio.Event()
        lost = asyncio.Event()
        task = asyncio.create_task(
            worker._lease_heartbeat("job-heartbeat", stop, lost, interval_seconds=0.01)
        )
        await asyncio.sleep(0.035)
        stop.set()
        await task
        assert not lost.is_set()

    asyncio.run(run())
    assert len(calls) >= 2
    assert set(calls) == {"job-heartbeat"}


def test_worker_heartbeat_stops_when_lease_is_lost(monkeypatch):
    from app import worker

    monkeypatch.setattr(worker, "_renew_job_lease", lambda job_id: False)

    async def run():
        stop = asyncio.Event()
        lost = asyncio.Event()
        await worker._lease_heartbeat(
            "job-lost-lease", stop, lost, interval_seconds=0.01
        )
        assert lost.is_set()

    asyncio.run(run())
