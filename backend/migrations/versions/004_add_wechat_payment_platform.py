"""add wechat payment platform

Revision ID: 004_add_wechat_payment_platform
Revises: 003_asset_soft_delete
Create Date: 2026-06-17

"""
from typing import Sequence, Union

from alembic import op

revision: str = "004_add_wechat_payment_platform"
down_revision: Union[str, None] = "003_asset_soft_delete"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE payment_platform ADD VALUE IF NOT EXISTS 'wechat'")


def downgrade() -> None:
    # PostgreSQL cannot drop enum values directly without rebuilding dependent columns.
    pass