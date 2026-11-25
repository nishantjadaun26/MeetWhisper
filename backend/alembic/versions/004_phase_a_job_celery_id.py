"""Phase A: add celery_task_id to jobs

Revision ID: 004_phase_a_job_celery_id
Revises: 003_phase3_product_features
Create Date: 2026-11-25 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "004_phase_a_job_celery_id"
down_revision: Union[str, None] = "003_phase3_product_features"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(inspector, table: str, column: str) -> bool:
    return any(c["name"] == column for c in inspector.get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not _has_column(inspector, "jobs", "celery_task_id"):
        op.add_column("jobs", sa.Column("celery_task_id", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "celery_task_id")
