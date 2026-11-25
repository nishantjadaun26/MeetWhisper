"""Phase 1 and Phase 2 schema updates and performance indexes

Revision ID: 002_phase1_phase2
Revises: 001_initial
Create Date: 2026-11-25 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "002_phase1_phase2"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(inspector, table: str, column: str) -> bool:
    return any(c["name"] == column for c in inspector.get_columns(table))


def _has_table(inspector, table: str) -> bool:
    return table in inspector.get_table_names()


def _has_index(inspector, table: str, index_name: str) -> bool:
    return any(i["name"] == index_name for i in inspector.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if _has_table(inspector, "users"):
        if not _has_column(inspector, "users", "auth_provider"):
            op.add_column("users", sa.Column("auth_provider", sa.String(50), nullable=False, server_default="local"))
        if not _has_column(inspector, "users", "google_sub"):
            op.add_column("users", sa.Column("google_sub", sa.String(255), nullable=True))
        if not _has_column(inspector, "users", "avatar_url"):
            op.add_column("users", sa.Column("avatar_url", sa.String(512), nullable=True))
        if not _has_column(inspector, "users", "email_verified"):
            op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()))

    if _has_table(inspector, "meetings"):
        if not _has_column(inspector, "meetings", "user_id"):
            op.add_column("meetings", sa.Column("user_id", sa.String(36), nullable=True))
        if not _has_column(inspector, "meetings", "is_hidden"):
            op.add_column("meetings", sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()))
        if not _has_index(inspector, "meetings", "ix_meetings_user_id"):
            op.create_index("ix_meetings_user_id", "meetings", ["user_id"])

    if not _has_table(inspector, "refresh_tokens"):
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if not _has_table(inspector, "auth_tokens"):
        op.create_table(
            "auth_tokens",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
            sa.Column("purpose", sa.String(32), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if _has_table(inspector, "jobs") and not _has_index(inspector, "jobs", "ix_jobs_meeting_id"):
        op.create_index("ix_jobs_meeting_id", "jobs", ["meeting_id"])

    if _has_table(inspector, "transcript_segments") and not _has_index(inspector, "transcript_segments", "ix_transcript_segments_meeting_id"):
        op.create_index("ix_transcript_segments_meeting_id", "transcript_segments", ["meeting_id"])

    if _has_table(inspector, "topic_segments") and not _has_index(inspector, "topic_segments", "ix_topic_segments_meeting_id"):
        op.create_index("ix_topic_segments_meeting_id", "topic_segments", ["meeting_id"])

    # Create pgvector HNSW index when running on PostgreSQL
    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                "CREATE INDEX IF NOT EXISTS idx_topic_segments_embedding_hnsw "
                "ON topic_segments USING hnsw (embedding vector_cosine_ops);"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS idx_topic_segments_embedding_hnsw;"))
    op.drop_index("ix_topic_segments_meeting_id", table_name="topic_segments")
    op.drop_index("ix_transcript_segments_meeting_id", table_name="transcript_segments")
    op.drop_index("ix_jobs_meeting_id", table_name="jobs")
    op.drop_table("auth_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_meetings_user_id", table_name="meetings")
