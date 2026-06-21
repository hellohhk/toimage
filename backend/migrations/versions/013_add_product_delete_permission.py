"""add product delete permission

Revision ID: 013_add_product_delete_permission
Revises: 012_add_redeem_codes
Create Date: 2026-06-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "013_add_product_delete_permission"
down_revision: Union[str, None] = "012_add_redeem_codes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO admin_permissions (code, name, module)
            VALUES ('products:delete', 'Delete products', 'products')
            ON CONFLICT (code) DO NOTHING
            """
        )
    )
    op.execute(
        """
        INSERT INTO admin_role_permissions (role_id, permission_id)
        SELECT roles.id, permissions.id
        FROM admin_roles AS roles
        CROSS JOIN admin_permissions AS permissions
        WHERE roles.name = 'super_admin'
          AND permissions.code = 'products:delete'
        ON CONFLICT ON CONSTRAINT admin_role_permissions_role_permission_unique DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM admin_role_permissions
        WHERE permission_id IN (
            SELECT id FROM admin_permissions WHERE code = 'products:delete'
        )
        """
    )
    op.execute("DELETE FROM admin_permissions WHERE code = 'products:delete'")
