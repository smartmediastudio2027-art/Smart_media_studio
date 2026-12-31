from fastapi import HTTPException
from app.routers import generation as generation_routes
from test_health import register_and_login


def test_generation_job_intake_is_idempotent_and_private(client):
    owner_token = register_and_login(client, "generation-owner@example.com")
    other_token = register_and_login(client, "generation-other@example.com")
    owner_headers = {"Authorization": f"Bearer {owner_token}", "Idempotency-Key": "gen-request-0001"}
    other_headers = {"Authorization": f"Bearer {other_token}", "Idempotency-Key": "gen-request-0001"}

    project = client.post("/api/v1/projects", headers=owner_headers, json={"name": "پروژه تولید"}).json()
    payload = {
        "project_id": project["id"],
        "modality": "video",
        "prompt": "یک نمای سینمایی از شهر",
        "language": "fa",
    }

    first = client.post("/api/v1/generation-jobs", headers=owner_headers, json=payload)
    assert first.status_code == 202
    assert first.json()["status"] == "queued"
    assert first.json()["attempts"] == 0

    repeated = client.post("/api/v1/generation-jobs", headers=owner_headers, json=payload)
    assert repeated.status_code == 202
    assert repeated.json()["id"] == first.json()["id"]

    changed = {**payload, "prompt": "درخواست متفاوت"}
    conflict = client.post("/api/v1/generation-jobs", headers=owner_headers, json=changed)
    assert conflict.status_code == 409

    hidden = client.get(f"/api/v1/generation-jobs/{first.json()['id']}", headers=other_headers)
    assert hidden.status_code == 404
    assert client.get("/api/v1/generation-jobs", headers=other_headers).json() == []


def test_generation_job_requires_owned_project(client):
    token = register_and_login(client, "generation-no-project@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "gen-request-0002"}
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={"project_id": "missing", "modality": "image", "prompt": "یک تصویر"},
    )
    assert response.status_code == 404


def test_generation_job_submission_is_rate_limited(client, monkeypatch):
    token = register_and_login(client, "generation-rate-limit@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "gen-request-0003"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "پروژه محدودیت"}).json()

    def reject(*args, **kwargs):
        raise HTTPException(status_code=429, detail="rate limited")

    monkeypatch.setattr(generation_routes, "enforce_rate_limit", reject)
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={"project_id": project["id"], "modality": "image", "prompt": "یک تصویر"},
    )
    assert response.status_code == 429


def test_durable_queue_claim_and_expired_lease_recovery(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, recover_expired_jobs
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-worker@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-job-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "صف worker"}).json()
    payload = {
        "project_id": project["id"], "modality": "image",
        "prompt": "آزمون صف پایدار", "language": "fa",
    }
    response = client.post("/api/v1/generation-jobs", headers=headers, json=payload)
    assert response.status_code == 202
    job_id = response.json()["id"]

    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "worker-test-1", lease_seconds=30, now=now)
        assert claimed is not None
        assert claimed.id == job_id
        assert claimed.status == "running"
        assert claimed.attempts == 1
        assert claimed.claimed_by == "worker-test-1"
        assert claimed.lease_expires_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=30)
        assert claim_next_job(db, "worker-test-2", now=now) is None

        recovered = recover_expired_jobs(db, max_attempts=3, now=now + timedelta(seconds=31))
        assert recovered == 1
        refreshed = db.get(GenerationJob, job_id)
        assert refreshed.status == "queued"
        assert refreshed.claimed_by is None
        assert refreshed.lease_expires_at is None
    finally:
        db.close()


def test_expired_job_fails_after_attempt_budget(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, recover_expired_jobs
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-worker-limit@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-job-0002"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "صف محدود"}).json()
    client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "image", "prompt": "آزمون", "language": "fa",
    })
    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "worker-test", lease_seconds=5, max_attempts=1, now=now)
        assert claimed is not None
        assert recover_expired_jobs(db, max_attempts=1, now=now + timedelta(seconds=6)) == 1
        failed = db.get(GenerationJob, claimed.id)
        assert failed.status == "failed"
        assert failed.finished_at is not None
    finally:
        db.close()
