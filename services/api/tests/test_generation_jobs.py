import pytest
from fastapi import HTTPException
from app import content_safety
from app.routers import generation as generation_routes
from test_health import register_and_login


@pytest.fixture(autouse=True)
def enable_test_media_moderator(monkeypatch):
    # Queue/ownership tests isolate their subject; dedicated safety tests verify
    # the production default remains fail-closed when no moderator is present.
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)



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
    assert first.json()["prompt"] == payload["prompt"]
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



def test_generation_job_summary_is_owner_scoped_and_counts_statuses(client):
    owner_token = register_and_login(client, "generation-summary-owner@example.com")
    other_token = register_and_login(client, "generation-summary-other@example.com")
    headers = {"Authorization": f"Bearer {owner_token}", "Idempotency-Key": "summary-job-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "گزارش صف"}).json()
    first = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "درخواست اول", "language": "fa",
    })
    second_headers = {**headers, "Idempotency-Key": "summary-job-0002"}
    second = client.post("/api/v1/generation-jobs", headers=second_headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "درخواست دوم", "language": "fa",
    })
    assert first.status_code == 202 and second.status_code == 202

    from conftest import TestingSession
    db = TestingSession()
    try:
        job = db.get(generation_routes.GenerationJob, second.json()["id"])
        assert job is not None
        # Test the durable status aggregation without involving provider execution.
        job.status = "failed"
        job.last_error = "Provider temporarily unavailable."
        db.commit()
    finally:
        db.close()

    summary = client.get("/api/v1/generation-jobs/summary", headers={"Authorization": f"Bearer {owner_token}"})
    assert summary.status_code == 200
    assert summary.json() == {
        "total": 2,
        "by_status": {"queued": 1, "running": 0, "succeeded": 0, "failed": 1},
        "retrying": 0,
        "failure_categories": {
            "provider_unavailable": 1,
            "provider_rejected": 0,
            "lease_expired": 0,
            "safety_blocked": 0,
            "quality_check": 0,
            "other": 0,
        },
    }
    other = client.get("/api/v1/generation-jobs/summary", headers={"Authorization": f"Bearer {other_token}"})
    assert other.status_code == 200
    assert other.json() == {
        "total": 0,
        "by_status": {"queued": 0, "running": 0, "succeeded": 0, "failed": 0},
        "retrying": 0,
        "failure_categories": {
            "provider_unavailable": 0,
            "provider_rejected": 0,
            "lease_expired": 0,
            "safety_blocked": 0,
            "quality_check": 0,
            "other": 0,
        },
    }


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

        recovery_time = now + timedelta(seconds=31)
        recovered = recover_expired_jobs(db, max_attempts=3, now=recovery_time)
        assert recovered == 1
        refreshed = db.get(GenerationJob, job_id)
        assert refreshed.status == "queued"
        assert refreshed.claimed_by is None
        assert refreshed.lease_expires_at is None
        assert refreshed.next_attempt_at.replace(tzinfo=timezone.utc) == recovery_time + timedelta(seconds=5)
        # The recovered job cannot be claimed before its backoff expires.
        assert claim_next_job(db, "worker-too-early", now=recovery_time + timedelta(seconds=4)) is None
        retried = claim_next_job(db, "worker-retry", now=recovery_time + timedelta(seconds=5))
        assert retried is not None and retried.id == job_id
        assert retried.attempts == 2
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


def test_worker_renews_and_finishes_only_its_live_lease(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, finish_job, renew_lease
    from app.models import GenerationJob, MediaAsset
    from conftest import TestingSession

    token = register_and_login(client, "generation-worker-ownership@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-job-0003"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "کنترل مالکیت worker"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "آزمون مالکیت", "language": "fa",
    })
    job_id = response.json()["id"]
    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "worker-owner", lease_seconds=10, now=now)
        assert claimed is not None and claimed.id == job_id
        assert renew_lease(db, job_id, "worker-owner", lease_seconds=20, now=now + timedelta(seconds=5))
        assert not renew_lease(db, job_id, "worker-intruder", lease_seconds=20, now=now + timedelta(seconds=6))
        assert not finish_job(db, job_id, "worker-intruder", succeeded=True, now=now + timedelta(seconds=7))
        job = db.get(GenerationJob, job_id)
        asset = MediaAsset(
            owner_id=job.owner_id,
            original_filename="generated-test.txt",
            stored_filename="generated-test.txt",
            mime_type="text/plain",
            size_bytes=12,
        )
        db.add(asset)
        db.flush()
        assert finish_job(
            db, job_id, "worker-owner", succeeded=True,
            provider_id="test-provider", provider_job_id="provider-job-1",
            output_asset_id=asset.id,
            now=now + timedelta(seconds=8),
        )
        finished = db.get(GenerationJob, job_id)
        assert finished.status == "succeeded"
        assert finished.provider_id == "test-provider"
        assert finished.provider_job_id == "provider-job-1"
        assert finished.output_asset_id == asset.id
        assert finished.finished_at is not None
        assert finished.claimed_by is None
    finally:
        db.close()


def test_worker_cannot_finish_after_lease_expiry(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, finish_job
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-worker-expired@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-job-0004"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "قفل منقضی"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "آزمون انقضا", "language": "fa",
    })
    job_id = response.json()["id"]
    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        assert claim_next_job(db, "worker-expired", lease_seconds=5, now=now) is not None
        assert not finish_job(db, job_id, "worker-expired", succeeded=True, now=now + timedelta(seconds=6))
        assert db.get(GenerationJob, job_id).status == "running"
    finally:
        db.close()


def test_expired_job_backoff_increases_on_second_retry(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, recover_expired_jobs
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-backoff@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-backoff-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "آزمون تأخیر افزایشی"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "آزمون backoff", "language": "fa",
    })
    job_id = response.json()["id"]
    start = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        first = claim_next_job(db, "worker-backoff-1", lease_seconds=5, now=start)
        assert first is not None and first.id == job_id
        first_recovery = start + timedelta(seconds=6)
        assert recover_expired_jobs(db, now=first_recovery) == 1
        first_retry = first_recovery + timedelta(seconds=5)
        second = claim_next_job(db, "worker-backoff-2", lease_seconds=5, now=first_retry)
        assert second is not None and second.attempts == 2

        second_recovery = first_retry + timedelta(seconds=6)
        assert recover_expired_jobs(db, now=second_recovery) == 1
        refreshed = db.get(GenerationJob, job_id)
        expected_retry = second_recovery + timedelta(seconds=15)
        assert refreshed.next_attempt_at.replace(tzinfo=timezone.utc) == expected_retry
        assert claim_next_job(db, "worker-backoff-early", now=expected_retry - timedelta(seconds=1)) is None
        third = claim_next_job(db, "worker-backoff-3", now=expected_retry)
        assert third is not None and third.attempts == 3
    finally:
        db.close()



def test_recovered_job_fences_out_previous_worker_after_reclaim(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, finish_job, recover_expired_jobs, renew_lease
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-worker-fencing@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-fence-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "آزمون حصار worker"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "آزمون مالکیت قدیمی", "language": "fa",
    })
    assert response.status_code == 202
    job_id = response.json()["id"]
    start = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        first = claim_next_job(db, "worker-old", lease_seconds=5, now=start)
        assert first is not None and first.id == job_id

        recovered_at = start + timedelta(seconds=6)
        assert recover_expired_jobs(db, now=recovered_at) == 1
        retry_at = recovered_at + timedelta(seconds=5)
        second = claim_next_job(db, "worker-new", lease_seconds=30, now=retry_at)
        assert second is not None and second.id == job_id
        assert second.claimed_by == "worker-new"
        assert second.attempts == 2

        # A delayed first worker must not extend or overwrite the new owner's lease.
        assert not renew_lease(db, job_id, "worker-old", lease_seconds=60, now=retry_at + timedelta(seconds=1))
        assert not finish_job(db, job_id, "worker-old", succeeded=True, now=retry_at + timedelta(seconds=2))
        current = db.get(GenerationJob, job_id)
        assert current.status == "running"
        assert current.claimed_by == "worker-new"
        assert current.finished_at is None

        assert finish_job(db, job_id, "worker-new", succeeded=True, now=retry_at + timedelta(seconds=3))
        assert db.get(GenerationJob, job_id).status == "succeeded"
    finally:
        db.close()


def test_worker_retry_release_is_lease_fenced_and_uses_backoff(client):
    from datetime import datetime, timedelta, timezone
    from app.job_queue import claim_next_job, retry_job
    from app.models import GenerationJob
    from conftest import TestingSession

    token = register_and_login(client, "generation-retry-release@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-retry-release-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "آزمون بازگردانی صف"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text", "prompt": "آزمون retry", "language": "fa",
    })
    job_id = response.json()["id"]
    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "worker-retry-owner", lease_seconds=30, now=now)
        assert claimed is not None and claimed.id == job_id
        assert not retry_job(db, job_id, "wrong-worker", now=now + timedelta(seconds=1))
        assert retry_job(db, job_id, "worker-retry-owner", now=now + timedelta(seconds=2), error="temporary outage")
        refreshed = db.get(GenerationJob, job_id)
        assert refreshed.status == "queued"
        assert refreshed.next_attempt_at.replace(tzinfo=timezone.utc) == now + timedelta(seconds=7)
        assert refreshed.claimed_by is None
        assert refreshed.last_error == "temporary outage"
    finally:
        db.close()



def test_generation_api_rejects_explicit_sexual_prompt_before_queueing(client):
    token = register_and_login(client, "generation-safety@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "safety-job-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "پروژه ایمنی"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"],
        "modality": "video",
        "prompt": "یک فیلم سکسی بساز",
        "language": "fa",
    })
    assert response.status_code == 422
    assert client.get("/api/v1/generation-jobs", headers=headers).json() == []



@pytest.mark.parametrize("modality", ["image", "video", "audio"])
def test_generation_api_blocks_every_non_text_modality_when_moderation_is_unavailable(client, monkeypatch, modality):
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)
    token = register_and_login(client, f"generation-media-{modality}@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": f"media-safe-{modality}-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "کنترل رسانه"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"],
        "modality": modality,
        "prompt": "یک محتوای آموزشی درباره معماری",
        "language": "fa",
    })
    assert response.status_code == 503
    assert client.get("/api/v1/generation-jobs", headers=headers).json() == []


def test_non_text_generation_is_rejected_before_job_creation_when_moderation_unavailable(client, monkeypatch):
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", False)
    monkeypatch.setattr(generation_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    token = register_and_login(client, "generation-safety-block@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "safety-block-0001"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "پروژه کنترل ایمنی"},
    ).json()

    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "video",
            "prompt": "یک منظره طبیعی با نور صبحگاهی",
            "language": "fa",
        },
    )

    assert response.status_code == 503
    assert "کنترل ایمنی" in response.json()["detail"]
    assert client.get("/api/v1/generation-jobs", headers=headers).json() == []
