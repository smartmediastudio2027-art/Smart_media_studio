from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import GenerationJob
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
