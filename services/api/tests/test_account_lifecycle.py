from datetime import datetime, timezone

from app.job_queue import claim_next_job, finish_job
from app.account_lifecycle import cancel_active_generation_jobs
from app.models import GenerationJob
from conftest import TestingSession
from test_health import register_and_login


def test_account_lifecycle_cancels_queued_and_running_jobs_and_fences_worker(client):
    token = register_and_login(client, "account-lifecycle@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "account-life-0001"}
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "آزمون چرخه عمر حساب"}
    ).json()

    first = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text",
        "prompt": "کار در حال اجرا", "language": "fa",
    })
    second_headers = {**headers, "Idempotency-Key": "account-life-0002"}
    second = client.post("/api/v1/generation-jobs", headers=second_headers, json={
        "project_id": project["id"], "modality": "text",
        "prompt": "کار در صف", "language": "fa",
    })
    assert first.status_code == 202 and second.status_code == 202
    running_id, queued_id = first.json()["id"], second.json()["id"]

    db = TestingSession()
    try:
        owner_id = db.get(GenerationJob, running_id).owner_id
        claimed = claim_next_job(db, "account-delete-worker", job_id=running_id)
        assert claimed is not None and claimed.status == "running"

        cancelled_at = datetime.now(timezone.utc)
        assert cancel_active_generation_jobs(
            db, owner_id, now=cancelled_at
        ) == 2
        db.commit()

        running = db.get(GenerationJob, running_id)
        queued = db.get(GenerationJob, queued_id)
        assert running.status == "cancelled"
        assert queued.status == "cancelled"
        assert running.claimed_by is None
        assert running.lease_expires_at is None
        assert running.finished_at is not None

        # A delayed provider response from the former worker cannot finish
        # or publish a result after the account's jobs have been cancelled.
        assert not finish_job(
            db, running_id, "account-delete-worker", succeeded=True
        )
        assert db.get(GenerationJob, running_id).status == "cancelled"
    finally:
        db.close()
