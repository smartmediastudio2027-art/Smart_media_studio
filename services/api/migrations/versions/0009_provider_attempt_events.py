"""Persist minimal provider-attempt telemetry.

Revision ID: 0009_provider_attempt_events
Revises: 0008_generation_output_asset
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_provider_attempt_events"
down_revision = "0008_generation_output_asset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_attempt_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("generation_job_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_type", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempt_number >= 1", name="ck_provider_event_attempt_positive"),
        sa.CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="ck_provider_event_duration_nonnegative"),
        sa.ForeignKeyConstraint(["generation_job_id"], ["generation_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provider_attempt_events_owner_created", "provider_attempt_events", ["owner_id", "created_at"])
    op.create_index("ix_provider_attempt_events_job_created", "provider_attempt_events", ["generation_job_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_provider_attempt_events_job_created", table_name="provider_attempt_events")
    op.drop_index("ix_provider_attempt_events_owner_created", table_name="provider_attempt_events")
    op.drop_table("provider_attempt_events")
