"""Phase C: share links, multi-language, library tags/folder, webhooks, and plans

Revision ID: 005_phase_c_features
Revises: 004_phase_a_job_celery_id
Create Date: 2026-11-25 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "005_phase_c_features"
down_revision: Union[str, None] = "004_phase_a_job_celery_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(inspector, table: str, column: str) -> bool:
    return any(c["name"] == column for c in inspector.get_columns(table))


def _has_table(inspector, table: str) -> bool:
    return table in inspector.get_table_names()


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _has_column(inspector, "users", "plan"):
        op.add_column("users", sa.Column("plan", sa.String(20), nullable=False, server_default="free"))
    if not _has_column(inspector, "users", "webhook_url"):
        op.add_column("users", sa.Column("webhook_url", sa.String(512), nullable=True))
    if not _has_column(inspector, "users", "webhook_secret"):
        op.add_column("users", sa.Column("webhook_secret", sa.String(128), nullable=True))

    if not _has_column(inspector, "meetings", "detected_language"):
        op.add_column("meetings", sa.Column("detected_language", sa.String(32), nullable=True))
    if not _has_column(inspector, "meetings", "tags_json"):
        op.add_column("meetings", sa.Column("tags_json", sa.JSON(), nullable=True))
    if not _has_column(inspector, "meetings", "folder"):
        op.add_column("meetings", sa.Column("folder", sa.String(100), nullable=True))

    if not _has_table(inspector, "share_links"):
        op.create_table(
            "share_links",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("meeting_id", sa.String(36), sa.ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("token", sa.String(96), nullable=False, unique=True, index=True),
            sa.Column("include_audio", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("share_links")
    op.drop_column("meetings", "folder")
    op.drop_column("meetings", "tags_json")
    op.drop_column("meetings", "detected_language")
    op.drop_column("users", "webhook_secret")
    op.drop_column("users", "webhook_url")
    op.drop_column("users", "plan")
