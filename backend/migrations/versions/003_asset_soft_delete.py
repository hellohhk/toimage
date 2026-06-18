"""add asset soft delete fields

Revision ID: 003_asset_soft_delete
Revises: 002_admin_backend_tables
Create Date: 2026-06-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003_asset_soft_delete"
down_revision: Union[str, None] = "002_admin_backend_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("assets", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "assets",
        sa.Column(
            "deleted_by",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("assets", sa.Column("delete_reason", sa.Text(), nullable=True))
    op.create_index("idx_assets_deleted_at", "assets", ["deleted_at"])
    op.create_index("idx_assets_deleted_by", "assets", ["deleted_by"])


def downgrade() -> None:
    op.drop_index("idx_assets_deleted_by", table_name="assets")
    op.drop_index("idx_assets_deleted_at", table_name="assets")
    op.drop_column("assets", "delete_reason")
    op.drop_column("assets", "deleted_by")
    op.drop_column("assets", "deleted_at")