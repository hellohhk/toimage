"""add redeem codes

Revision ID: 012_add_redeem_codes
Revises: 011_add_old_photo_restore_job_type
Create Date: 2026-06-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "012_add_redeem_codes"
down_revision: Union[str, None] = "011_add_old_photo_restore_job_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE credit_transaction_type ADD VALUE IF NOT EXISTS 'redeem_code'")

    op.add_column("credit_transactions", sa.Column("related_redeem_code_id", sa.UUID(), nullable=True))
    op.create_index(
        "idx_credit_transactions_related_redeem_code_id",
        "credit_transactions",
        ["related_redeem_code_id"],
    )

    op.create_table(
        "redeem_codes",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("credit_amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="unused"),
        sa.Column("used_by_user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column(
            "created_by_admin_id",
            sa.UUID(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.CheckConstraint("credit_amount > 0", name="redeem_codes_credit_amount_positive"),
        sa.CheckConstraint("status IN ('unused', 'used', 'disabled')", name="ck_redeem_codes_status"),
        sa.UniqueConstraint("code", name="redeem_codes_code_key"),
    )
    op.create_index("idx_redeem_codes_status", "redeem_codes", ["status"])
    op.create_index("idx_redeem_codes_used_by_user_id", "redeem_codes", ["used_by_user_id"])
    op.create_index("idx_redeem_codes_expires_at", "redeem_codes", ["expires_at"])
    op.create_index("idx_redeem_codes_created_at", "redeem_codes", ["created_at"])
    op.create_index("idx_redeem_codes_created_by_admin_id", "redeem_codes", ["created_by_admin_id"])

    permissions = [
        ("redeem_codes:view", "View redeem codes", "redeem_codes"),
        ("redeem_codes:create", "Create redeem codes", "redeem_codes"),
        ("redeem_codes:disable", "Disable redeem codes", "redeem_codes"),
    ]
    for code, name, module in permissions:
        op.execute(
            sa.text(
                """
                INSERT INTO admin_permissions (code, name, module)
                VALUES (:code, :name, :module)
                ON CONFLICT (code) DO NOTHING
                """
            ).bindparams(code=code, name=name, module=module)
        )

    op.execute(
        """
        INSERT INTO admin_role_permissions (role_id, permission_id)
        SELECT roles.id, permissions.id
        FROM admin_roles AS roles
        CROSS JOIN admin_permissions AS permissions
        WHERE roles.name IN ('super_admin', 'finance')
          AND permissions.code IN ('redeem_codes:view', 'redeem_codes:create', 'redeem_codes:disable')
        ON CONFLICT ON CONSTRAINT admin_role_permissions_role_permission_unique DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO admin_role_permissions (role_id, permission_id)
        SELECT roles.id, permissions.id
        FROM admin_roles AS roles
        CROSS JOIN admin_permissions AS permissions
        WHERE roles.name = 'support'
          AND permissions.code = 'redeem_codes:view'
        ON CONFLICT ON CONSTRAINT admin_role_permissions_role_permission_unique DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM admin_role_permissions WHERE permission_id IN (SELECT id FROM admin_permissions WHERE module = 'redeem_codes')")
    op.execute("DELETE FROM admin_permissions WHERE module = 'redeem_codes'")
    op.drop_index("idx_redeem_codes_created_by_admin_id", table_name="redeem_codes")
    op.drop_index("idx_redeem_codes_created_at", table_name="redeem_codes")
    op.drop_index("idx_redeem_codes_expires_at", table_name="redeem_codes")
    op.drop_index("idx_redeem_codes_used_by_user_id", table_name="redeem_codes")
    op.drop_index("idx_redeem_codes_status", table_name="redeem_codes")
    op.drop_table("redeem_codes")
    op.drop_index("idx_credit_transactions_related_redeem_code_id", table_name="credit_transactions")
    op.drop_column("credit_transactions", "related_redeem_code_id")
    # PostgreSQL cannot remove enum values without recreating the type.
