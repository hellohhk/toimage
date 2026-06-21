"""add feature credit ledger fields

Revision ID: 010_feature_credit_config_ledger
Revises: 009_add_zpay_payment_platform
Create Date: 2026-06-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "010_feature_credit_config_ledger"
down_revision: Union[str, None] = "009_add_zpay_payment_platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("credit_transactions", sa.Column("feature_key", sa.Text(), nullable=True))
    op.add_column("credit_transactions", sa.Column("credit_cost", sa.Integer(), nullable=True))
    op.create_index(
        "idx_credit_transactions_feature_key",
        "credit_transactions",
        ["feature_key"],
    )


def downgrade() -> None:
    op.drop_index("idx_credit_transactions_feature_key", table_name="credit_transactions")
    op.drop_column("credit_transactions", "credit_cost")
    op.drop_column("credit_transactions", "feature_key")
