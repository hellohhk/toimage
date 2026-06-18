"""add user auth tables

Revision ID: 006_user_auth_tables
Revises: 005_credit_tx_idempotency
Create Date: 2026-06-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_user_auth_tables"
down_revision: Union[str, None] = "005_credit_tx_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.add_column("users", sa.Column("phone", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("password_hash", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
    )
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "users",
        sa.Column("phone_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))

    op.create_check_constraint(
        "ck_users_status",
        "users",
        "status IN ('active', 'disabled', 'banned', 'deleted')",
    )
    op.execute(
        "ALTER TABLE users "
        "ADD CONSTRAINT ck_users_email_or_phone "
        "CHECK (email IS NOT NULL OR phone IS NOT NULL) NOT VALID"
    )

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique "
        "ON users (email) WHERE email IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone_unique "
        "ON users (phone) WHERE phone IS NOT NULL"
    )
    op.create_index("idx_users_status", "users", ["status"])
    op.create_index("idx_users_last_login_at", "users", ["last_login_at"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_users_updated_at ON users")
    op.execute(
        """
        CREATE TRIGGER trg_users_updated_at
        BEFORE UPDATE ON users
        FOR EACH ROW
        EXECUTE FUNCTION set_updated_at()
        """
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("created_ip", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
    )
    op.create_index("idx_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("idx_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("idx_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])
    op.create_index("idx_refresh_tokens_revoked_at", "refresh_tokens", ["revoked_at"])

    op.create_table(
        "verification_codes",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("created_ip", sa.Text(), nullable=True),
        sa.CheckConstraint("target_type IN ('phone', 'email')", name="ck_verification_codes_target_type"),
        sa.CheckConstraint(
            "purpose IN ('login', 'register', 'bind_phone', 'reset_password')",
            name="ck_verification_codes_purpose",
        ),
        sa.CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_verification_codes_attempts_range"),
    )
    op.create_index(
        "idx_verification_codes_target_lookup",
        "verification_codes",
        ["target_type", "target", "purpose", "created_at"],
    )
    op.create_index(
        "idx_verification_codes_active_lookup",
        "verification_codes",
        ["target_type", "target", "purpose", "consumed_at", "expires_at"],
    )
    op.create_index(
        "idx_verification_codes_created_ip",
        "verification_codes",
        ["created_ip", "created_at"],
    )

    op.create_table(
        "login_logs",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("login_type", sa.Text(), nullable=False),
        sa.Column("identifier", sa.Text(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.CheckConstraint(
            "login_type IN ('email_password', 'phone_code', 'refresh_token')",
            name="ck_login_logs_login_type",
        ),
    )
    op.create_index("idx_login_logs_user_id", "login_logs", ["user_id"])
    op.create_index("idx_login_logs_login_type", "login_logs", ["login_type", "created_at"])
    op.create_index("idx_login_logs_identifier", "login_logs", ["identifier", "created_at"])
    op.create_index("idx_login_logs_ip_address", "login_logs", ["ip_address", "created_at"])
    op.create_index("idx_login_logs_created_at", "login_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_login_logs_created_at", table_name="login_logs")
    op.drop_index("idx_login_logs_ip_address", table_name="login_logs")
    op.drop_index("idx_login_logs_identifier", table_name="login_logs")
    op.drop_index("idx_login_logs_login_type", table_name="login_logs")
    op.drop_index("idx_login_logs_user_id", table_name="login_logs")
    op.drop_table("login_logs")

    op.drop_index("idx_verification_codes_created_ip", table_name="verification_codes")
    op.drop_index("idx_verification_codes_active_lookup", table_name="verification_codes")
    op.drop_index("idx_verification_codes_target_lookup", table_name="verification_codes")
    op.drop_table("verification_codes")

    op.drop_index("idx_refresh_tokens_revoked_at", table_name="refresh_tokens")
    op.drop_index("idx_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("idx_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_index("idx_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.execute("DROP TRIGGER IF EXISTS trg_users_updated_at ON users")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at()")

    op.execute("DROP INDEX IF EXISTS idx_users_last_login_at")
    op.execute("DROP INDEX IF EXISTS idx_users_status")
    op.execute("DROP INDEX IF EXISTS idx_users_phone_unique")
    op.execute("DROP INDEX IF EXISTS idx_users_email_unique")
    op.drop_constraint("ck_users_email_or_phone", "users", type_="check")
    op.drop_constraint("ck_users_status", "users", type_="check")

    op.drop_column("users", "last_login_at")
    op.drop_column("users", "phone_verified")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "status")
    op.drop_column("users", "password_hash")
    op.drop_column("users", "phone")