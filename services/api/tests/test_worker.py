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
            "modality": "text",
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


def test_persist_text_output_creates_owner_private_utf8_asset(client, monkeypatch, tmp_path):
    from app import worker
    from app.models import MediaAsset
    from conftest import TestingSession

    token = register_and_login(client, "worker-output@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))
    db = TestingSession()
    try:
        user = db.query(__import__("app.models", fromlist=["User"]).User).filter_by(
            email="worker-output@example.com"
        ).one()
        asset, output_path = worker._persist_text_output(
            db, user.id, "job-12345678", "سلام، این یک خروجی آزمایشی است."
        )
        db.commit()
        saved = db.get(MediaAsset, asset.id)
        assert saved is not None
        assert saved.owner_id == user.id
        assert saved.mime_type == "text/plain"
        assert saved.original_filename == "generation-job-1234.txt"
        assert output_path.read_text(encoding="utf-8") == "سلام، این یک خروجی آزمایشی است."
        assert saved.size_bytes == output_path.stat().st_size
    finally:
        db.close()


def test_persist_text_output_rejects_empty_or_oversized_content(client, monkeypatch, tmp_path):
    from app import worker
    from conftest import TestingSession
    from app.models import User

    token = register_and_login(client, "worker-output-limit@example.com")
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))
    db = TestingSession()
    try:
        user = db.query(User).filter_by(email="worker-output-limit@example.com").one()
        for value in ("", "x" * 2_000_001):
            try:
                worker._persist_text_output(db, user.id, "job-limit", value)
                assert False, "invalid output should be rejected"
            except ValueError:
                pass
        assert list(tmp_path.iterdir()) == []
    finally:
        db.close()


def test_worker_completes_text_job_and_persists_private_download(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app import worker
    from app.models import GenerationJob
    from app.providers.base import GenerationResult, ProviderDescriptor
    from app.providers.registry import ProviderRegistry
    from conftest import TestingSession

    token = register_and_login(client, "worker-text-result@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-text-output-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "تولید متن"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"],
        "modality": "text",
        "prompt": "یک سناریوی فارسی بساز",
        "language": "fa",
    })
    assert response.status_code == 202
    job_id = response.json()["id"]

    class FakeProvider:
        descriptor = ProviderDescriptor(
            provider_id="test-local-text",
            display_name="Test local text",
            modalities=("text",),
            supported_languages=("fa",),
            pricing_model="free",
            commercial_use_verified=True,
            enabled=True,
            tier="primary",
        )

    class FakeOrchestrator:
        async def submit(self, request, **kwargs):
            return GenerationResult(
                provider_id="test-local-text",
                provider_job_id="test-response-1",
                status="succeeded",
                output_text="متن فارسی تولیدشده",
                cost_microusd=0,
                usage_quantity=12,
                usage_unit="tokens",
            )

    registry = ProviderRegistry()
    registry.register(FakeProvider())
    monkeypatch.setattr(worker, "provider_registry", registry)
    monkeypatch.setattr(worker, "orchestrator", FakeOrchestrator())
    monkeypatch.setattr(worker, "SessionLocal", TestingSession)
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))

    assert asyncio.run(worker.process_one_job()) is True

    db = TestingSession()
    try:
        job = db.get(GenerationJob, job_id)
        assert job.status == "succeeded"
        assert job.provider_id == "test-local-text"
        assert job.output_asset_id
        asset_id = job.output_asset_id
        from app.models import MediaAsset
        asset = db.get(MediaAsset, asset_id)
        assert asset is not None and asset.owner_id == job.owner_id
        stored_path = tmp_path / asset.stored_filename
        assert stored_path.read_text(encoding="utf-8") == "متن فارسی تولیدشده"
    finally:
        db.close()

    downloaded = client.get(f"/api/v1/media/{asset_id}/download", headers=headers)
    assert downloaded.status_code == 200
    assert downloaded.content.decode("utf-8") == "متن فارسی تولیدشده"


def test_worker_slot_count_serializes_local_ollama_and_caps_general_workers(monkeypatch):
    from app import worker

    assert worker._worker_slot_count(ollama_enabled=True, configured="5") == 1
    assert worker._worker_slot_count(ollama_enabled=False, configured="5") == 5
    assert worker._worker_slot_count(ollama_enabled=False, configured="99") == 5
    assert worker._worker_slot_count(ollama_enabled=False, configured="0") == 1


def test_media_cleanup_removes_only_old_unreferenced_uuid_files(client, tmp_path):
    import os
    import time
    from app.models import MediaAsset, User
    from app.storage_maintenance import cleanup_media_storage
    from conftest import TestingSession

    register_and_login(client, "media-cleanup@example.com")
    db = TestingSession()
    try:
        owner = db.query(User).filter_by(email="media-cleanup@example.com").one()
        retained = tmp_path / ("a" * 32 + ".bin")
        orphan = tmp_path / ("b" * 32 + ".bin")
        recent_orphan = tmp_path / ("c" * 32 + ".txt")
        stale_temp = tmp_path / ("." + "d" * 32 + ".mp4.part")
        unknown = tmp_path / "manual-notes.txt"
        for path in (retained, orphan, recent_orphan, stale_temp, unknown):
            path.write_bytes(b"payload")
        db.add(MediaAsset(
            owner_id=owner.id,
            original_filename="retained.bin",
            stored_filename=retained.name,
            mime_type="application/octet-stream",
            size_bytes=7,
        ))
        db.commit()
        old = time.time() - 90000
        os.utime(orphan, (old, old))
        os.utime(stale_temp, (old, old))

        result = cleanup_media_storage(db, tmp_path, grace_period_seconds=86400)

        assert result == {
            "orphan_files": 1,
            "temporary_files": 1,
            "bytes_reclaimed": 14,
        }
        assert retained.exists()
        assert recent_orphan.exists()
        assert unknown.exists()
        assert not orphan.exists()
        assert not stale_temp.exists()
    finally:
        db.close()


def test_media_cleanup_dry_run_and_minimum_grace_period(client, tmp_path):
    import os
    import time
    import pytest
    from app.storage_maintenance import cleanup_media_storage
    from conftest import TestingSession

    register_and_login(client, "media-cleanup-dry@example.com")
    path = tmp_path / ("e" * 32 + ".mp4")
    path.write_bytes(b"dry-run")
    old = time.time() - 90000
    os.utime(path, (old, old))
    db = TestingSession()
    try:
        result = cleanup_media_storage(
            db, tmp_path, grace_period_seconds=86400, dry_run=True
        )
        assert result["orphan_files"] == 1
        assert path.exists()
        with pytest.raises(ValueError):
            cleanup_media_storage(db, tmp_path, grace_period_seconds=60)
    finally:
        db.close()



def test_worker_rejects_persian_text_without_persian_script_before_delivery(client, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app import worker
    from app.models import GenerationJob
    from app.providers.base import GenerationResult, ProviderDescriptor
    from app.providers.registry import ProviderRegistry
    from conftest import TestingSession

    token = register_and_login(client, "worker-qc-reject@example.com")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "worker-qc-reject-0001"}
    project = client.post("/api/v1/projects", headers=headers, json={"name": "کنترل کیفیت"}).json()
    response = client.post("/api/v1/generation-jobs", headers=headers, json={
        "project_id": project["id"], "modality": "text",
        "prompt": "متن فارسی تولید کن", "language": "fa",
    })
    assert response.status_code == 202
    job_id = response.json()["id"]

    class FakeProvider:
        descriptor = ProviderDescriptor(
            provider_id="test-local-text", display_name="Test local text",
            modalities=("text",), supported_languages=("fa",), pricing_model="free",
            commercial_use_verified=True, enabled=True, tier="primary",
        )

    class FakeOrchestrator:
        async def submit(self, request, **kwargs):
            return GenerationResult(
                provider_id="test-local-text", provider_job_id="qc-reject-1",
                status="succeeded", output_text="This output is English only.",
                cost_microusd=0, usage_quantity=5, usage_unit="tokens",
            )

    registry = ProviderRegistry()
    registry.register(FakeProvider())
    monkeypatch.setattr(worker, "provider_registry", registry)
    monkeypatch.setattr(worker, "orchestrator", FakeOrchestrator())
    monkeypatch.setattr(worker, "SessionLocal", TestingSession)
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))

    assert asyncio.run(worker.process_one_job()) is True
    db = TestingSession()
    try:
        job = db.get(GenerationJob, job_id)
        assert job.status == "failed"
        assert job.output_asset_id is None
        assert "persian_script" in job.last_error
        assert list(tmp_path.iterdir()) == []
    finally:
        db.close()


def test_generated_text_quality_gate_rejects_empty_controls_and_non_persian_fa():
    from app.quality_control import validate_generated_text

    assert validate_generated_text("", "fa")["passed"] is False
    assert validate_generated_text("English only", "fa")["passed"] is False
    assert validate_generated_text("متن فارسی\x00ناامن", "fa")["passed"] is False
    assert validate_generated_text("سلام، متن فارسی", "fa")["passed"] is True
    assert validate_generated_text("Hello world", "en")["passed"] is True



def test_worker_blocks_obfuscated_explicit_sexual_output_before_persisting(client, monkeypatch, tmp_path):
    from app import worker
    from app.models import GenerationJob
    from app.providers.base import GenerationResult, ProviderDescriptor
    from app.providers.registry import ProviderRegistry
    from conftest import TestingSession

    token = register_and_login(client, "worker-output-safety@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "worker-output-safety-0001",
    }
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "آزمون ایمنی خروجی"}
    ).json()
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "text",
            "prompt": "یک متن آموزشی عمومی تولید کن",
            "language": "fa",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["id"]

    class FakeProvider:
        descriptor = ProviderDescriptor(
            provider_id="test-local-output-safety",
            display_name="Test local output safety",
            modalities=("text",),
            supported_languages=("fa",),
            pricing_model="free",
            commercial_use_verified=True,
            enabled=True,
            tier="primary",
        )

    class FakeOrchestrator:
        async def submit(self, request, **kwargs):
            return GenerationResult(
                provider_id="test-local-output-safety",
                provider_job_id="unsafe-output-1",
                status="succeeded",
                output_text="پــــورن",
                cost_microusd=0,
                usage_quantity=4,
                usage_unit="tokens",
            )

    registry = ProviderRegistry()
    registry.register(FakeProvider())
    monkeypatch.setattr(worker, "provider_registry", registry)
    monkeypatch.setattr(worker, "orchestrator", FakeOrchestrator())
    monkeypatch.setattr(worker, "SessionLocal", TestingSession)
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))

    assert asyncio.run(worker.process_one_job()) is True

    db = TestingSession()
    try:
        job = db.get(GenerationJob, job_id)
        assert job is not None
        assert job.status == "failed"
        assert job.output_asset_id is None
        assert "سیاست ایمنی" in (job.last_error or "")
        assert list(tmp_path.iterdir()) == []
    finally:
        db.close()


def test_worker_removes_generated_file_when_final_database_commit_fails(
    client, monkeypatch, tmp_path
):
    from sqlalchemy.orm import Session
    from app import worker
    from app.models import GenerationJob, MediaAsset
    from app.providers.base import GenerationResult, ProviderDescriptor
    from app.providers.registry import ProviderRegistry
    from conftest import TestingSession

    token = register_and_login(client, "worker-commit-cleanup@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "worker-commit-cleanup-0001",
    }
    project = client.post(
        "/api/v1/projects", headers=headers, json={"name": "آزمون ثبت خروجی"}
    ).json()
    response = client.post(
        "/api/v1/generation-jobs",
        headers=headers,
        json={
            "project_id": project["id"],
            "modality": "text",
            "prompt": "یک متن آموزشی کوتاه و روشن تولید کن",
            "language": "fa",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["id"]

    class FakeProvider:
        descriptor = ProviderDescriptor(
            provider_id="test-local-commit-cleanup",
            display_name="Test local commit cleanup",
            modalities=("text",),
            supported_languages=("fa",),
            pricing_model="free",
            commercial_use_verified=True,
            enabled=True,
            tier="primary",
        )

    class FakeOrchestrator:
        async def submit(self, request, **kwargs):
            return GenerationResult(
                provider_id="test-local-commit-cleanup",
                provider_job_id="commit-cleanup-1",
                status="succeeded",
                output_text="سلام، این یک متن آموزشی معتبر برای آزمون تولید متن است.",
                cost_microusd=0,
                usage_quantity=8,
                usage_unit="tokens",
            )

    registry = ProviderRegistry()
    registry.register(FakeProvider())
    monkeypatch.setattr(worker, "provider_registry", registry)
    monkeypatch.setattr(worker, "orchestrator", FakeOrchestrator())
    monkeypatch.setattr(worker, "SessionLocal", TestingSession)
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path))

    original_commit = Session.commit

    def fail_asset_commit(self):
        if any(isinstance(item, MediaAsset) for item in self.identity_map.values()):
            raise RuntimeError("simulated generated asset commit failure")
        return original_commit(self)

    monkeypatch.setattr(Session, "commit", fail_asset_commit)
    with pytest.raises(RuntimeError, match="generated asset commit failure"):
        asyncio.run(worker.process_one_job())

    assert list(tmp_path.iterdir()) == []
    db = TestingSession()
    try:
        assert db.query(MediaAsset).count() == 0
        job = db.get(GenerationJob, job_id)
        assert job is not None
        assert job.status == "running"
        assert job.output_asset_id is None
    finally:
        db.close()


def test_worker_rejects_symlinked_media_storage_root(client, monkeypatch, tmp_path):
    from app import worker
    from conftest import TestingSession
    from app.models import User

    token = register_and_login(client, "worker-symlink-root@example.com")
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path / "linked"))
    (tmp_path / "real").mkdir()
    (tmp_path / "linked").symlink_to(tmp_path / "real", target_is_directory=True)
    db = TestingSession()
    try:
        user = db.query(User).filter_by(email="worker-symlink-root@example.com").one()
        import pytest
        with pytest.raises(ValueError, match="symlinks"):
            worker._persist_text_output(db, user.id, "job-symlink", "سلام، خروجی امن")
        assert list((tmp_path / "real").iterdir()) == []
    finally:
        db.close()


def test_worker_does_not_follow_preexisting_temporary_output_symlink(
    client, monkeypatch, tmp_path
):
    from types import SimpleNamespace
    from app import worker
    from app.models import User
    from conftest import TestingSession
    import pytest

    token = register_and_login(client, "worker-temp-link@example.com")
    monkeypatch.setattr(worker.settings, "media_storage_path", str(tmp_path / "storage"))
    storage = tmp_path / "storage"
    storage.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep this file", encoding="utf-8")
    monkeypatch.setattr(worker, "uuid4", lambda: SimpleNamespace(hex="fixed-output-name"))
    (storage / ".fixed-output-name.txt.part").symlink_to(outside)

    db = TestingSession()
    try:
        user = db.query(User).filter_by(email="worker-temp-link@example.com").one()
        with pytest.raises(FileExistsError):
            worker._persist_text_output(
                db, user.id, "job-temp-link", "متن خروجی آزمایشی معتبر"
            )
        assert outside.read_text(encoding="utf-8") == "keep this file"
        assert not (storage / "fixed-output-name.txt").exists()
    finally:
        db.close()
