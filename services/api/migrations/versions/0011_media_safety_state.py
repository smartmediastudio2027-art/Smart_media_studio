"""Add fail-closed moderation state to uploaded media.

Revision ID: 0011_media_safety_state
Revises: 0010_account_deletion_request
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_media_safety_state"
down_revision = "0010_account_deletion_request"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing files are deliberately quarantined; never silently trust legacy uploads.
    op.add_column(
        "media_assets",
        sa.Column("safety_status", sa.String(20), nullable=False, server_default="quarantined"),
    )
    op.add_column(
        "media_assets",
        sa.Column("safety_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_media_assets_safety_status",
        "media_assets",
        "safety_status IN ('quarantined', 'scanning', 'approved', 'rejected', 'scan_error')",
    )
    op.create_index("ix_media_assets_safety_status", "media_assets", ["safety_status"])


def downgrade() -> None:
    op.drop_index("ix_media_assets_safety_status", table_name="media_assets")
    op.drop_constraint("ck_media_assets_safety_status", "media_assets", type_="check")
    op.drop_column("media_assets", "safety_checked_at")
    op.drop_column("media_assets", "safety_status")
