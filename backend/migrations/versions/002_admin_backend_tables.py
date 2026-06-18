"""add admin backend tables

Revision ID: 002_admin_backend_tables
Revises: 001_initial
Create Date: 2026-06-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "002_admin_backend_tables"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "admin_roles",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("name", name="admin_roles_name_key"),
    )

    op.create_table(
        "admin_permissions",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("module", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("code", name="admin_permissions_code_key"),
    )

    op.create_table(
        "admin_users",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("nickname", sa.Text(), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column(
            "role_id",
            sa.UUID(),
            sa.ForeignKey("admin_roles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("email", name="admin_users_email_key"),
    )

    op.create_table(
        "admin_role_permissions",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "role_id",
            sa.UUID(),
            sa.ForeignKey("admin_roles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "permission_id",
            sa.UUID(),
            sa.ForeignKey("admin_permissions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint(
            "role_id",
            "permission_id",
            name="admin_role_permissions_role_permission_unique",
        ),
    )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "admin_user_id",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=True),
        sa.Column("target_id", sa.UUID(), nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("before_data", postgresql.JSONB(), nullable=True),
        sa.Column("after_data", postgresql.JSONB(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "app_configs",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("config_key", sa.Text(), nullable=False),
        sa.Column("config_value", postgresql.JSONB(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_by",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("config_key", name="app_configs_config_key_key"),
    )

    op.create_table(
        "style_presets",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("prompt_suffix", sa.Text(), nullable=True),
        sa.Column("negative_prompt", sa.Text(), nullable=True),
        sa.Column("cover_url", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("key", name="style_presets_key_key"),
    )

    op.create_table(
        "app_announcements",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False, server_default="all"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "user_bans",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "banned_by",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("banned_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_index("idx_admin_permissions_module", "admin_permissions", ["module"])
    op.create_index("idx_admin_users_role_id", "admin_users", ["role_id"])
    op.create_index("idx_admin_users_status", "admin_users", ["status"])
    op.create_index("idx_admin_role_permissions_role_id", "admin_role_permissions", ["role_id"])
    op.create_index("idx_admin_role_permissions_permission_id", "admin_role_permissions", ["permission_id"])
    op.create_index("idx_admin_audit_logs_admin_user_id", "admin_audit_logs", ["admin_user_id"])
    op.create_index("idx_admin_audit_logs_action", "admin_audit_logs", ["action"])
    op.create_index("idx_admin_audit_logs_target", "admin_audit_logs", ["target_type", "target_id"])
    op.create_index("idx_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"])
    op.create_index("idx_app_configs_updated_by", "app_configs", ["updated_by"])
    op.create_index("idx_style_presets_enabled", "style_presets", ["enabled"])
    op.create_index("idx_style_presets_sort_order", "style_presets", ["sort_order"])
    op.create_index("idx_app_announcements_platform", "app_announcements", ["platform"])
    op.create_index("idx_app_announcements_enabled", "app_announcements", ["enabled"])
    op.create_index("idx_app_announcements_start_end", "app_announcements", ["start_at", "end_at"])
    op.create_index("idx_app_announcements_created_by", "app_announcements", ["created_by"])
    op.create_index("idx_user_bans_user_id", "user_bans", ["user_id"])
    op.create_index("idx_user_bans_banned_by", "user_bans", ["banned_by"])
    op.create_index("idx_user_bans_active", "user_bans", ["active"])
    op.create_index("idx_user_bans_banned_until", "user_bans", ["banned_until"])


def downgrade() -> None:
    op.drop_index("idx_user_bans_banned_until", table_name="user_bans")
    op.drop_index("idx_user_bans_active", table_name="user_bans")
    op.drop_index("idx_user_bans_banned_by", table_name="user_bans")
    op.drop_index("idx_user_bans_user_id", table_name="user_bans")
    op.drop_index("idx_app_announcements_created_by", table_name="app_announcements")
    op.drop_index("idx_app_announcements_start_end", table_name="app_announcements")
    op.drop_index("idx_app_announcements_enabled", table_name="app_announcements")
    op.drop_index("idx_app_announcements_platform", table_name="app_announcements")
    op.drop_index("idx_style_presets_sort_order", table_name="style_presets")
    op.drop_index("idx_style_presets_enabled", table_name="style_presets")
    op.drop_index("idx_app_configs_updated_by", table_name="app_configs")
    op.drop_index("idx_admin_audit_logs_created_at", table_name="admin_audit_logs")
    op.drop_index("idx_admin_audit_logs_target", table_name="admin_audit_logs")
    op.drop_index("idx_admin_audit_logs_action", table_name="admin_audit_logs")
    op.drop_index("idx_admin_audit_logs_admin_user_id", table_name="admin_audit_logs")
    op.drop_index("idx_admin_role_permissions_permission_id", table_name="admin_role_permissions")
    op.drop_index("idx_admin_role_permissions_role_id", table_name="admin_role_permissions")
    op.drop_index("idx_admin_users_status", table_name="admin_users")
    op.drop_index("idx_admin_users_role_id", table_name="admin_users")
    op.drop_index("idx_admin_permissions_module", table_name="admin_permissions")

    op.drop_table("user_bans")
    op.drop_table("app_announcements")
    op.drop_table("style_presets")
    op.drop_table("app_configs")
    op.drop_table("admin_audit_logs")
    op.drop_table("admin_role_permissions")
    op.drop_table("admin_users")
    op.drop_table("admin_permissions")
    op.drop_table("admin_roles")