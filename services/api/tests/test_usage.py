import pytest

from app.budget import reserve_max_cost, set_monthly_budget
from app.job_queue import claim_next_job, finish_job
from app.models import UsageRecord
from app.usage import record_provider_usage
from conftest import TestingSession
from test_health import register_and_login


def _completed_job(client, email, key):
    token = register_and_login(client, email)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": key}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "هزینه آزمایشی"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"],
        "modality": "image",
        "prompt": "آزمون ثبت هزینه",
        "language": "fa",
    })
    assert response.status_code == 202
    db = TestingSession()
    try:
        set_monthly_budget(db, _owner_id(client, email), 5_000_000)
        claimed = claim_next_job(db, "usage-test-worker")
        assert claimed is not None
        reserve_max_cost(
            db, job_id=claimed.id, owner_id=_owner_id(client, email),
            provider_id="verified-free-test-provider", max_cost_microusd=1_000_000,
        )
        assert finish_job(
            db, claimed.id, "usage-test-worker", succeeded=True,
            provider_id="verified-free-test-provider",
            provider_job_id="provider-job-usage-test",
        )
    finally:
        db.close()
    return token, response.json()["id"]


def test_provider_usage_is_recorded_once_and_identical_replay_is_safe(client):
    _, job_id = _completed_job(client, "usage-once@example.com", "usage-job-once-0001")
    db = TestingSession()
    try:
        assert record_provider_usage(
            db, job_id=job_id, owner_id=_owner_id(client, "usage-once@example.com"),
            provider_id="verified-free-test-provider", cost_microusd=125000,
            quantity=3, unit="image",
        ) is True
        assert record_provider_usage(
            db, job_id=job_id, owner_id=_owner_id(client, "usage-once@example.com"),
            provider_id="verified-free-test-provider", cost_microusd=125000,
            quantity=3, unit="image",
        ) is False
        records = db.query(UsageRecord).filter_by(generation_job_id=job_id).all()
        assert len(records) == 1
        assert records[0].cost_microusd == 125000
        assert records[0].quantity == 3
    finally:
        db.close()


def _owner_id(client, email):
    from app.models import User
    db = TestingSession()
    try:
        return db.query(User).filter_by(email=email).one().id
    finally:
        db.close()


def test_provider_usage_rejects_conflicting_duplicate_and_negative_cost(client):
    _, job_id = _completed_job(client, "usage-conflict@example.com", "usage-job-conflict-0001")
    owner_id = _owner_id(client, "usage-conflict@example.com")
    db = TestingSession()
    try:
        assert record_provider_usage(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="verified-free-test-provider", cost_microusd=100,
        )
        with pytest.raises(ValueError, match="Conflicting usage"):
            record_provider_usage(
                db, job_id=job_id, owner_id=owner_id,
                provider_id="verified-free-test-provider", cost_microusd=101,
            )
        with pytest.raises(ValueError, match="cannot be negative"):
            record_provider_usage(
                db, job_id=job_id, owner_id=owner_id,
                provider_id="verified-free-test-provider", cost_microusd=-1,
            )
    finally:
        db.close()


def test_provider_usage_requires_matching_job_owner_and_provider(client):
    _, job_id = _completed_job(client, "usage-owner@example.com", "usage-job-owner-0001")
    owner_id = _owner_id(client, "usage-owner@example.com")
    db = TestingSession()
    try:
        with pytest.raises(ValueError, match="does not belong"):
            record_provider_usage(
                db, job_id=job_id, owner_id="another-user",
                provider_id="verified-free-test-provider", cost_microusd=10,
            )
        with pytest.raises(ValueError, match="does not match"):
            record_provider_usage(
                db, job_id=job_id, owner_id=owner_id,
                provider_id="different-provider", cost_microusd=10,
            )
    finally:
        db.close()


def test_usage_summary_is_private_and_reports_actual_recorded_cost(client):
    owner_token, job_id = _completed_job(
        client, "usage-summary-owner@example.com", "usage-summary-job-0001"
    )
    owner_id = _owner_id(client, "usage-summary-owner@example.com")
    db = TestingSession()
    try:
        assert record_provider_usage(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="verified-free-test-provider", cost_microusd=245000,
            quantity=2, unit="image",
        )
    finally:
        db.close()

    owner_response = client.get(
        "/api/v1/usage/summary",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert owner_response.status_code == 200
    data = owner_response.json()
    assert data["currency"] == "USD"
    assert data["total_cost_microusd"] == 245000
    assert data["record_count"] == 1
    assert data["providers"][0]["provider_id"] == "verified-free-test-provider"

    other_token = register_and_login(client, "usage-summary-other@example.com")
    other_response = client.get(
        "/api/v1/usage/summary",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert other_response.status_code == 200
    assert other_response.json()["total_cost_microusd"] == 0
    assert other_response.json()["record_count"] == 0


def test_job_completion_and_actual_usage_commit_atomically(client):
    from app.job_queue import claim_next_job
    from app.models import GenerationJob

    token = register_and_login(client, "usage-atomic@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "usage-atomic-job-0001"}
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "ثبت اتمی هزینه"}
    ).json()
    created = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "image",
            "prompt": "تصویر آزمایشی",
            "language": "fa",
        },
    )
    assert created.status_code == 202
    job_id = created.json()["id"]

    db = TestingSession()
    try:
        claimed = claim_next_job(db, "usage-atomic-worker")
        assert claimed is not None and claimed.id == job_id
        set_monthly_budget(db, claimed.owner_id, 500_000)
        reserve_max_cost(
            db, job_id=job_id, owner_id=claimed.owner_id,
            provider_id="verified-free-test-provider", max_cost_microusd=100_000,
        )
        assert finish_job(
            db,
            job_id,
            "usage-atomic-worker",
            succeeded=True,
            provider_id="verified-free-test-provider",
            provider_job_id="atomic-provider-job-1",
            usage_cost_microusd=87500,
            usage_quantity=1,
            usage_unit="image",
        )
        job = db.get(GenerationJob, job_id)
        usage = db.query(UsageRecord).filter_by(generation_job_id=job_id).one()
        assert job.status == "succeeded"
        assert job.provider_id == "verified-free-test-provider"
        assert usage.owner_id == job.owner_id
        assert usage.cost_microusd == 87500
        assert usage.quantity == 1
        assert usage.unit == "image"
    finally:
        db.close()


def test_invalid_usage_rolls_back_job_completion(client):
    from app.job_queue import claim_next_job
    from app.models import GenerationJob

    token = register_and_login(client, "usage-atomic-rollback@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "usage-atomic-rollback-0001",
    }
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "آزمون بازگشت تراکنش"}
    ).json()
    created = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "image",
            "prompt": "آزمون هزینه نامعتبر",
            "language": "fa",
        },
    )
    job_id = created.json()["id"]

    db = TestingSession()
    try:
        claimed = claim_next_job(db, "usage-rollback-worker")
        assert claimed is not None and claimed.id == job_id
        with pytest.raises(ValueError, match="cannot be negative"):
            finish_job(
                db,
                job_id,
                "usage-rollback-worker",
                succeeded=True,
                provider_id="verified-free-test-provider",
                usage_cost_microusd=-1,
            )
        with pytest.raises(ValueError, match="Valid provider"):
            finish_job(
                db,
                job_id,
                "usage-rollback-worker",
                succeeded=True,
                provider_id="p" * 81,
                usage_cost_microusd=1,
            )
        job = db.get(GenerationJob, job_id)
        assert job.status == "running"
        assert job.claimed_by == "usage-rollback-worker"
        assert db.query(UsageRecord).filter_by(generation_job_id=job_id).count() == 0
    finally:
        db.close()
