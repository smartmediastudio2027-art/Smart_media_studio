import pytest

from app.budget import reserve_max_cost
from app.job_queue import claim_next_job, finish_job
from app.models import BudgetReservation, UsageRecord, UserBudget
from conftest import TestingSession
from test_health import register_and_login


def _make_pending_job(client, email):
    token = register_and_login(client, email)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "reconcile-test-key-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "Reconcile"}).json()
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={"project_id": project["id"], "modality": "image", "prompt": "test", "language": "fa"},
    )
    assert response.status_code == 202
    job_id = response.json()["id"]
    budget = client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 1_000_000},
    )
    assert budget.status_code == 200
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "reconcile-worker", job_id=job_id)
        assert claimed is not None
        from app.models import User
        owner_id = db.query(User).filter_by(email=email).one().id
        reserve_max_cost(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="paid-provider", max_cost_microusd=400_000,
        )
        assert finish_job(
            db, job_id, "reconcile-worker", succeeded=False,
            provider_id="paid-provider", error="Provider outcome unknown; verify billing.",
        )
    finally:
        db.close()
    return token, job_id


def test_reconciliation_requires_explicit_billing_confirmation_and_settles(client):
    token, job_id = _make_pending_job(client, "reconcile-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    pending = client.get("/api/v1/usage/reconciliation", headers=headers)
    assert pending.status_code == 200
    assert pending.json()["items"][0]["job_id"] == job_id

    rejected = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-provider",
            "actual_cost_microusd": 0,
            "confirmed_from_provider_billing": False,
        },
    )
    assert rejected.status_code == 400

    response = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-provider",
            "actual_cost_microusd": 125_000,
            "confirmed_from_provider_billing": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["reconciled"] is True

    db = TestingSession()
    try:
        reservation = db.query(BudgetReservation).filter_by(generation_job_id=job_id).one()
        budget = db.query(UserBudget).filter_by(owner_id=reservation.owner_id).one()
        usage = db.query(UsageRecord).filter_by(generation_job_id=job_id).one()
        assert reservation.status == "settled"
        assert reservation.actual_cost_microusd == 125_000
        assert budget.reserved_microusd == 0
        assert usage.cost_microusd == 125_000
    finally:
        db.close()


def test_reconciliation_is_owner_scoped_and_rejects_over_reserved_cost(client):
    token, job_id = _make_pending_job(client, "reconcile-private@example.com")
    other = register_and_login(client, "reconcile-other@example.com")
    other_headers = {"Authorization": f"Bearer {other}"}
    denied = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=other_headers,
        json={
            "provider_id": "paid-provider",
            "actual_cost_microusd": 100_000,
            "confirmed_from_provider_billing": True,
        },
    )
    assert denied.status_code == 409

    headers = {"Authorization": f"Bearer {token}"}
    overrun = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-provider",
            "actual_cost_microusd": 400_001,
            "confirmed_from_provider_billing": True,
        },
    )
    assert overrun.status_code == 409
