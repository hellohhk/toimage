"""add zpay payment platform

Revision ID: 009_add_zpay_payment_platform
Revises: 008_add_brush_mask_asset_roles
Create Date: 2026-06-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "009_add_zpay_payment_platform"
down_revision: Union[str, None] = "008_add_brush_mask_asset_roles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE payment_platform ADD VALUE IF NOT EXISTS 'zpay'")
    op.create_index(
        "idx_payments_platform_order_id_unique",
        "payments",
        ["platform", "order_id"],
        unique=True,
        postgresql_where=sa.text("order_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("idx_payments_platform_order_id_unique", table_name="payments")
    # PostgreSQL enum values cannot be safely removed while data may reference them.
