"""Real PostgreSQL concurrency checks for atomic job claiming.

The regular unit suite uses SQLite; this module runs only when CI supplies
TEST_DATABASE_URL pointing at a disposable PostgreSQL database.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.job_queue import claim_next_job
from app.models import GenerationJob, Project, User


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL, reason="TEST_DATABASE_URL is not configured"
)


def test_two_workers_cannot_claim_the_same_job_concurrently():
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    suffix = str(uuid4())
    owner_id = str(uuid4())
    project_id = str(uuid4())
    job_id = str(uuid4())

    try:
        with Session() as db:
            db.add(User(id=owner_id, email=f"{suffix}@example.test", password_hash="test"))
            db.add(Project(id=project_id, owner_id=owner_id, name="concurrency-test"))
            db.add(
                GenerationJob(
                    id=job_id,
                    owner_id=owner_id,
                    project_id=project_id,
                    idempotency_key=f"key-{suffix}",
                    request_fingerprint="a" * 64,
                    modality="image",
                    prompt="concurrency test",
                    language="fa",
                    status="queued",
                    attempts=0,
                )
            )
            db.commit()

        barrier = Barrier(2)

        def claim(worker_id):
            with Session() as db:
                barrier.wait(timeout=10)
                job = claim_next_job(db, worker_id, job_id=job_id)
                return job.claimed_by if job else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, ["worker-a", "worker-b"]))

        assert sorted(value for value in results if value is not None) in (
            ["worker-a"],
            ["worker-b"],
        )
        assert results.count(None) == 1

        with Session() as db:
            job = db.get(GenerationJob, job_id)
            assert job.status == "running"
            assert job.claimed_by in {"worker-a", "worker-b"}
            assert job.attempts == 1
    finally:
        with Session() as db:
            db.query(GenerationJob).filter_by(id=job_id).delete()
            db.query(Project).filter_by(id=project_id).delete()
            db.query(User).filter_by(id=owner_id).delete()
            db.commit()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
