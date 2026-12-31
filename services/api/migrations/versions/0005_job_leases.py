"""Add durable worker claim and lease metadata.

Revision ID: 0005_job_leases
Revises: 0004_generation_jobs
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_job_leases"
down_revision = "0004_generation_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("generation_jobs", sa.Column("claimed_by", sa.String(length=120), nullable=True))
    op.add_column("generation_jobs", sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("generation_jobs", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("generation_jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("generation_jobs", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_generation_jobs_lease_expires_at", "generation_jobs", ["lease_expires_at"])
    op.create_index("ix_generation_jobs_next_attempt_at", "generation_jobs", ["next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_generation_jobs_next_attempt_at", table_name="generation_jobs")
    op.drop_index("ix_generation_jobs_lease_expires_at", table_name="generation_jobs")
    op.drop_column("generation_jobs", "finished_at")
    op.drop_column("generation_jobs", "next_attempt_at")
    op.drop_column("generation_jobs", "lease_expires_at")
    op.drop_column("generation_jobs", "claimed_at")
    op.drop_column("generation_jobs", "claimed_by")
