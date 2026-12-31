import pytest

from app.budget import BudgetExceededError, reserve_max_cost
from app.job_queue import claim_next_job, finish_job
from app.models import BudgetReservation, UsageRecord, UserBudget
from conftest import TestingSession
from test_health import register_and_login


def _create_job(client, email, key, token=None):
    if token is None:
        token = register_and_login(client, email)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": key}
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "پروژه بودجه"}
    ).json()
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "image",
            "prompt": "تصویر آزمایشی",
            "language": "fa",
        },
    )
    assert response.status_code == 202
    return token, response.json()["id"]


def test_budget_api_is_private_and_zero_limit_blocks_paid_work(client):
    token = register_and_login(client, "budget-api@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    response = client.get("/api/v1/usage/budget", headers=headers)
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert response.json()["available_microusd"] == 0

    updated = client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 1_500_000},
    )
    assert updated.status_code == 200
    assert updated.json()["monthly_limit_microusd"] == 1_500_000

    other = register_and_login(client, "budget-api-other@example.com")
    other_response = client.get(
        "/api/v1/usage/budget",
        headers={"Authorization": f"Bearer {other}"},
    )
    assert other_response.json()["configured"] is False


def test_reservations_prevent_monthly_budget_overspend(client):
    token, job_one = _create_job(client, "budget-reserve@example.com", "budget-reserve-0001")
    _, job_two = _create_job(client, "budget-reserve@example.com", "budget-reserve-0002", token=token)
    owner_id = _owner_id("budget-reserve@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 500_000},
    ).status_code == 200

    db = TestingSession()
    try:
        assert claim_next_job(db, "budget-reserve-worker", job_id=job_one) is not None
        assert claim_next_job(db, "budget-reserve-worker", job_id=job_two) is not None
        reservation = reserve_max_cost(
            db, job_id=job_one, owner_id=owner_id,
            provider_id="paid-test-provider", max_cost_microusd=300_000,
        )
        assert reservation.status == "reserved"
        with pytest.raises(BudgetExceededError, match="would be exceeded"):
            reserve_max_cost(
                db, job_id=job_two, owner_id=owner_id,
                provider_id="paid-test-provider", max_cost_microusd=250_000,
            )
        budget = db.query(UserBudget).filter_by(owner_id=owner_id).one()
        assert budget.reserved_microusd == 300_000
    finally:
        db.close()

    status = client.get("/api/v1/usage/budget", headers=headers).json()
    assert status["reserved_microusd"] == 300_000
    assert status["available_microusd"] == 200_000


def test_actual_cost_settles_reservation_atomically_with_usage(client):
    token, job_id = _create_job(client, "budget-settle@example.com", "budget-settle-0001")
    owner_id = _owner_id("budget-settle@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 900_000},
    )
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "budget-test-worker", job_id=job_id)
        assert claimed is not None
        reserve_max_cost(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="paid-test-provider", max_cost_microusd=400_000,
        )
        assert finish_job(
            db, job_id, "budget-test-worker", succeeded=True,
            provider_id="paid-test-provider", provider_job_id="provider-job-1",
            usage_cost_microusd=275_000, usage_quantity=1, usage_unit="image",
        )
        reservation = db.query(BudgetReservation).filter_by(generation_job_id=job_id).one()
        budget = db.query(UserBudget).filter_by(owner_id=owner_id).one()
        usage = db.query(UsageRecord).filter_by(generation_job_id=job_id).one()
        assert reservation.status == "settled"
        assert reservation.actual_cost_microusd == 275_000
        assert budget.reserved_microusd == 0
        assert usage.cost_microusd == 275_000
    finally:
        db.close()


def test_actual_cost_above_reserved_maximum_rolls_back_job_and_ledger(client):
    token, job_id = _create_job(client, "budget-overrun@example.com", "budget-overrun-0001")
    owner_id = _owner_id("budget-overrun@example.com")
    client.put(
        "/api/v1/usage/budget",
        headers={"Authorization": f"Bearer {token}"},
        json={"monthly_limit_microusd": 900_000},
    )
    db = TestingSession()
    try:
        claimed = claim_next_job(db, "budget-overrun-worker", job_id=job_id)
        assert claimed is not None
        reserve_max_cost(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="paid-test-provider", max_cost_microusd=200_000,
        )
        with pytest.raises(ValueError, match="exceeded the reserved maximum"):
            finish_job(
                db, job_id, "budget-overrun-worker", succeeded=True,
                provider_id="paid-test-provider", provider_job_id="provider-job-2",
                usage_cost_microusd=200_001,
            )
        reservation = db.query(BudgetReservation).filter_by(generation_job_id=job_id).one()
        budget = db.query(UserBudget).filter_by(owner_id=owner_id).one()
        assert reservation.status == "reserved"
        assert budget.reserved_microusd == 200_000
        assert db.query(UsageRecord).filter_by(generation_job_id=job_id).count() == 0
    finally:
        db.close()


def _owner_id(email):
    from app.models import User
    db = TestingSession()
    try:
        return db.query(User).filter_by(email=email).one().id
    finally:
        db.close()


def test_ambiguous_reservation_reconciliation_requires_billing_confirmation_and_is_private(client):
    from app.models import GenerationJob

    token, job_id = _create_job(
        client, "budget-reconcile-owner@example.com", "budget-reconcile-0001"
    )
    owner_id = _owner_id("budget-reconcile-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 800_000},
    ).status_code == 200

    db = TestingSession()
    try:
        claimed = claim_next_job(db, "budget-reconcile-worker", job_id=job_id)
        assert claimed is not None
        reserve_max_cost(
            db,
            job_id=job_id,
            owner_id=owner_id,
            provider_id="paid-test-provider",
            max_cost_microusd=300_000,
        )
        failed = db.get(GenerationJob, job_id)
        failed.status = "failed"
        failed.last_error = "provider outcome unknown; verify billing"
        db.commit()
    finally:
        db.close()

    pending = client.get("/api/v1/usage/reconciliation", headers=headers)
    assert pending.status_code == 200
    assert len(pending.json()["items"]) == 1
    assert pending.json()["items"][0]["job_id"] == job_id
    assert pending.json()["items"][0]["reserved_microusd"] == 300_000

    other = register_and_login(client, "budget-reconcile-other@example.com")
    hidden = client.get(
        "/api/v1/usage/reconciliation",
        headers={"Authorization": f"Bearer {other}"},
    )
    assert hidden.status_code == 200
    assert hidden.json()["items"] == []

    unconfirmed = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-test-provider",
            "actual_cost_microusd": 120_000,
            "confirmed_from_provider_billing": False,
        },
    )
    assert unconfirmed.status_code == 400

    reconciled = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-test-provider",
            "actual_cost_microusd": 120_000,
            "confirmed_from_provider_billing": True,
        },
    )
    assert reconciled.status_code == 200
    assert reconciled.json() == {"reconciled": True, "changed": True}

    replay = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-test-provider",
            "actual_cost_microusd": 120_000,
            "confirmed_from_provider_billing": True,
        },
    )
    assert replay.status_code == 200
    assert replay.json()["changed"] is False

    db = TestingSession()
    try:
        reservation = db.query(BudgetReservation).filter_by(
            generation_job_id=job_id
        ).one()
        budget = db.query(UserBudget).filter_by(owner_id=owner_id).one()
        usage = db.query(UsageRecord).filter_by(generation_job_id=job_id).one()
        assert reservation.status == "settled"
        assert reservation.actual_cost_microusd == 120_000
        assert budget.reserved_microusd == 0
        assert usage.cost_microusd == 120_000
        assert usage.provider_id == "paid-test-provider"
    finally:
        db.close()

    assert client.get("/api/v1/usage/reconciliation", headers=headers).json()["items"] == []


def test_ambiguous_reconciliation_rejects_cost_above_reserved_maximum(client):
    from app.models import GenerationJob

    token, job_id = _create_job(
        client, "budget-reconcile-over@example.com", "budget-reconcile-over-0001"
    )
    owner_id = _owner_id("budget-reconcile-over@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/v1/usage/budget",
        headers=headers,
        json={"monthly_limit_microusd": 800_000},
    )
    db = TestingSession()
    try:
        assert claim_next_job(db, "budget-reconcile-over-worker", job_id=job_id) is not None
        reserve_max_cost(
            db, job_id=job_id, owner_id=owner_id,
            provider_id="paid-test-provider", max_cost_microusd=200_000,
        )
        db.get(GenerationJob, job_id).status = "failed"
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/usage/reconciliation/{job_id}",
        headers=headers,
        json={
            "provider_id": "paid-test-provider",
            "actual_cost_microusd": 200_001,
            "confirmed_from_provider_billing": True,
        },
    )
    assert response.status_code == 409
    db = TestingSession()
    try:
        reservation = db.query(BudgetReservation).filter_by(
            generation_job_id=job_id
        ).one()
        budget = db.query(UserBudget).filter_by(owner_id=owner_id).one()
        assert reservation.status == "reserved"
        assert budget.reserved_microusd == 200_000
        assert db.query(UsageRecord).filter_by(generation_job_id=job_id).count() == 0
    finally:
        db.close()
