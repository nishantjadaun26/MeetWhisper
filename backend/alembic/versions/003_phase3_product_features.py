"""Phase 3 product features: speaker map, edited flags

Revision ID: 003_phase3_product_features
Revises: 002_phase1_phase2
Create Date: 2026-11-25 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "003_phase3_product_features"
down_revision: Union[str, None] = "002_phase1_phase2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(inspector, table: str, column: str) -> bool:
    return any(c["name"] == column for c in inspector.get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _has_column(inspector, "meetings", "speaker_map_json"):
        op.add_column("meetings", sa.Column("speaker_map_json", sa.JSON(), nullable=True))

    if not _has_column(inspector, "transcript_segments", "is_edited"):
        op.add_column(
            "transcript_segments",
            sa.Column("is_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if not _has_column(inspector, "meeting_analyses", "edited_fields_json"):
        op.add_column("meeting_analyses", sa.Column("edited_fields_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("meeting_analyses", "edited_fields_json")
    op.drop_column("transcript_segments", "is_edited")
    op.drop_column("meetings", "speaker_map_json")
