"""Link completed generation jobs to private output assets.

Revision ID: 0008_generation_output_asset
Revises: 0007_user_budgets
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_generation_output_asset"
down_revision = "0007_user_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "generation_jobs",
        sa.Column("output_asset_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_generation_jobs_output_asset_id_media_assets",
        "generation_jobs",
        "media_assets",
        ["output_asset_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_generation_jobs_output_asset_id",
        "generation_jobs",
        ["output_asset_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_generation_jobs_output_asset_id", table_name="generation_jobs")
    op.drop_constraint(
        "fk_generation_jobs_output_asset_id_media_assets",
        "generation_jobs",
        type_="foreignkey",
    )
    op.drop_column("generation_jobs", "output_asset_id")
