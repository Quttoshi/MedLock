"""medical_reports.record_check: whether an upload looked like a medical record before it was recorded

Revision ID: b5e7c1a94d36
Revises: a1f6c3e8d527
Create Date: 2026-12-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b5e7c1a94d36"
down_revision: Union[str, None] = "a1f6c3e8d527"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable and without a default: existing reports stay NULL, which counts as recorded.
    op.add_column("medical_reports", sa.Column("record_check", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("medical_reports", "record_check")
