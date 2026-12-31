"""Add monthly user budgets and per-job maximum-cost reservations.

Revision ID: 0007_user_budgets
Revises: 0006_usage_ledger
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_user_budgets"
down_revision = "0006_usage_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_budgets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("owner_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("monthly_limit_microusd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reserved_microusd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("monthly_limit_microusd >= 0", name="ck_user_budget_limit_nonnegative"),
        sa.CheckConstraint("reserved_microusd >= 0", name="ck_user_budget_reserved_nonnegative"),
        sa.UniqueConstraint("owner_id", name="uq_user_budget_owner"),
    )
    op.create_index("ix_user_budgets_owner_id", "user_budgets", ["owner_id"])
    op.create_table(
        "budget_reservations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("generation_job_id", sa.String(length=36), sa.ForeignKey("generation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("reserved_microusd", sa.BigInteger(), nullable=False),
        sa.Column("actual_cost_microusd", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="reserved"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("reserved_microusd >= 0", name="ck_budget_reservation_nonnegative"),
        sa.CheckConstraint("actual_cost_microusd IS NULL OR actual_cost_microusd >= 0", name="ck_budget_actual_nonnegative"),
        sa.UniqueConstraint("generation_job_id", name="uq_budget_reservation_job"),
    )
    op.create_index("ix_budget_reservations_generation_job_id", "budget_reservations", ["generation_job_id"])
    op.create_index("ix_budget_reservations_owner_id", "budget_reservations", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_budget_reservations_owner_id", table_name="budget_reservations")
    op.drop_index("ix_budget_reservations_generation_job_id", table_name="budget_reservations")
    op.drop_table("budget_reservations")
    op.drop_index("ix_user_budgets_owner_id", table_name="user_budgets")
    op.drop_table("user_budgets")
