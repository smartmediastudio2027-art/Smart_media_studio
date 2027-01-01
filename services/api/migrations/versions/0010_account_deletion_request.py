"""Track when an account deletion request disables an account.

Revision ID: 0010_account_deletion_request
Revises: 0009_provider_attempt_events
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_account_deletion_request"
down_revision = "0009_provider_attempt_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "deletion_requested_at")
