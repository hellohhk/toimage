"""add brush mask job asset roles

Revision ID: 008_add_brush_mask_asset_roles
Revises: 007_auth_email_constraints
Create Date: 2026-06-18

"""
from typing import Sequence, Union

from alembic import op

revision: str = "008_add_brush_mask_asset_roles"
down_revision: Union[str, None] = "007_auth_email_constraints"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE asset_role ADD VALUE IF NOT EXISTS 'input_image'")
    op.execute("ALTER TYPE asset_role ADD VALUE IF NOT EXISTS 'input_mask'")
    op.execute("ALTER TYPE asset_role ADD VALUE IF NOT EXISTS 'output_image'")


def downgrade() -> None:
    # PostgreSQL enum values cannot be safely removed while data may reference them.
    pass
