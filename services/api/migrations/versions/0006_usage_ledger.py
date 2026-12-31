"""Create idempotent provider usage ledger.

Revision ID: 0006_usage_ledger
Revises: 0005_job_leases
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_usage_ledger"
down_revision = "0005_job_leases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "generation_job_id",
            sa.String(length=36),
            sa.ForeignKey("generation_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("cost_microusd", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("quantity", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("unit", sa.String(length=30), nullable=False, server_default="request"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cost_microusd >= 0", name="ck_usage_cost_nonnegative"),
        sa.CheckConstraint("quantity >= 0", name="ck_usage_quantity_nonnegative"),
        sa.UniqueConstraint("generation_job_id", name="uq_usage_record_generation_job"),
    )
    op.create_index("ix_usage_records_generation_job_id", "usage_records", ["generation_job_id"])
    op.create_index("ix_usage_records_owner_id", "usage_records", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_usage_records_owner_id", table_name="usage_records")
    op.drop_index("ix_usage_records_generation_job_id", table_name="usage_records")
    op.drop_table("usage_records")
