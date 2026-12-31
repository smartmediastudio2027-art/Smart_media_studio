"""Add independent content, voice and subtitle languages to projects.

Revision ID: 0003_project_languages
Revises: 0002_media_assets
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_project_languages"
down_revision = "0002_media_assets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("content_language", sa.String(length=5), nullable=False, server_default="fa"))
    op.add_column("projects", sa.Column("voice_language", sa.String(length=5), nullable=False, server_default="fa"))
    op.add_column("projects", sa.Column("subtitle_language", sa.String(length=5), nullable=False, server_default="fa"))


def downgrade() -> None:
    op.drop_column("projects", "subtitle_language")
    op.drop_column("projects", "voice_language")
    op.drop_column("projects", "content_language")
