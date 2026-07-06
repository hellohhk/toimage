"""enhance announcements

Revision ID: 014_enhance_announcements
Revises: 013_add_product_delete_permission
Create Date: 2026-06-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "014_enhance_announcements"
down_revision: Union[str, None] = "013_add_product_delete_permission"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "app_announcements",
        sa.Column("display_type", sa.Text(), nullable=False, server_default="silent"),
    )
    op.add_column(
        "app_announcements",
        sa.Column("status", sa.Text(), nullable=False, server_default="published"),
    )
    op.add_column(
        "app_announcements",
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("app_announcements", sa.Column("cover_url", sa.Text(), nullable=True))
    op.add_column("app_announcements", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("app_announcements", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))

    op.execute(
        """
        UPDATE app_announcements
        SET
            status = CASE WHEN enabled THEN 'published' ELSE 'archived' END,
            published_at = CASE WHEN enabled THEN COALESCE(start_at, created_at) ELSE published_at END,
            archived_at = CASE WHEN enabled THEN archived_at ELSE COALESCE(end_at, updated_at, created_at) END
        """
    )

    op.create_index("idx_app_announcements_display_type", "app_announcements", ["display_type"])
    op.create_index("idx_app_announcements_status", "app_announcements", ["status"])
    op.create_index("idx_app_announcements_published_at", "app_announcements", ["published_at"])
    op.create_index("idx_app_announcements_priority", "app_announcements", ["priority"])

    op.create_table(
        "announcement_reads",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "announcement_id",
            sa.UUID(),
            sa.ForeignKey("app_announcements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("announcement_id", "user_id", name="announcement_reads_announcement_user_unique"),
    )
    op.create_index("idx_announcement_reads_user_id", "announcement_reads", ["user_id"])
    op.create_index("idx_announcement_reads_announcement_id", "announcement_reads", ["announcement_id"])


def downgrade() -> None:
    op.drop_index("idx_announcement_reads_announcement_id", table_name="announcement_reads")
    op.drop_index("idx_announcement_reads_user_id", table_name="announcement_reads")
    op.drop_table("announcement_reads")

    op.drop_index("idx_app_announcements_priority", table_name="app_announcements")
    op.drop_index("idx_app_announcements_published_at", table_name="app_announcements")
    op.drop_index("idx_app_announcements_status", table_name="app_announcements")
    op.drop_index("idx_app_announcements_display_type", table_name="app_announcements")

    op.drop_column("app_announcements", "archived_at")
    op.drop_column("app_announcements", "published_at")
    op.drop_column("app_announcements", "cover_url")
    op.drop_column("app_announcements", "priority")
    op.drop_column("app_announcements", "status")
    op.drop_column("app_announcements", "display_type")
