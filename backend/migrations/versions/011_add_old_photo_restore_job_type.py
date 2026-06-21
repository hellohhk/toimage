"""add old photo restore job type

Revision ID: 011_add_old_photo_restore_job_type
Revises: 010_feature_credit_config_ledger
Create Date: 2026-06-21

"""
from typing import Sequence, Union

from alembic import op

revision: str = "011_add_old_photo_restore_job_type"
down_revision: Union[str, None] = "010_feature_credit_config_ledger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE job_type ADD VALUE IF NOT EXISTS 'old_photo_restore'")


def downgrade() -> None:
    # PostgreSQL cannot remove enum values without recreating the type. Keep the
    # value on downgrade to avoid rewriting existing job rows.
    pass
