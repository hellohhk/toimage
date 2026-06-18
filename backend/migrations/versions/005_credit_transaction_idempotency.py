"""add credit transaction idempotency key

Revision ID: 005_credit_tx_idempotency
Revises: 004_add_wechat_payment_platform
Create Date: 2026-06-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "005_credit_tx_idempotency"
down_revision: Union[str, None] = "004_add_wechat_payment_platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("credit_transactions", sa.Column("idempotency_key", sa.Text(), nullable=True))
    op.create_index(
        "idx_credit_transactions_idempotency_key",
        "credit_transactions",
        ["type", "idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("idx_credit_transactions_idempotency_key", table_name="credit_transactions")
    op.drop_column("credit_transactions", "idempotency_key")