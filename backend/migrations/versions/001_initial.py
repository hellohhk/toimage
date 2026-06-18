"""Initial migration

Revision ID: 001_initial
Revises:
Create Date: 2026-06-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ENUM types
    job_type = postgresql.ENUM(
        "text_to_image", "image_to_image", "multi_image_fusion", "edit_image",
        name="job_type", create_type=False
    )
    job_type.create(op.get_bind(), checkfirst=True)

    job_status = postgresql.ENUM(
        "pending", "queued", "processing", "succeeded", "failed", "canceled", "refunded",
        name="job_status", create_type=False
    )
    job_status.create(op.get_bind(), checkfirst=True)

    asset_type = postgresql.ENUM(
        "original", "reference", "mask", "result", "thumbnail",
        name="asset_type", create_type=False
    )
    asset_type.create(op.get_bind(), checkfirst=True)

    asset_role = postgresql.ENUM(
        "input", "reference", "mask", "output", "thumbnail",
        name="asset_role", create_type=False
    )
    asset_role.create(op.get_bind(), checkfirst=True)

    credit_transaction_type = postgresql.ENUM(
        "recharge", "consume", "refund", "subscription_grant", "admin_adjust",
        name="credit_transaction_type", create_type=False
    )
    credit_transaction_type.create(op.get_bind(), checkfirst=True)

    payment_platform = postgresql.ENUM(
        "ios", "android", "web", "admin",
        name="payment_platform", create_type=False
    )
    payment_platform.create(op.get_bind(), checkfirst=True)

    subscription_status = postgresql.ENUM(
        "active", "expired", "canceled", "grace_period", "refunded",
        name="subscription_status", create_type=False
    )
    subscription_status.create(op.get_bind(), checkfirst=True)

    # Create tables
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("nickname", sa.Text(), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "credit_wallets",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("user_id", name="credit_wallets_user_unique"),
        sa.CheckConstraint("balance >= 0", name="credit_wallets_balance_non_negative"),
    )

    op.create_table(
        "assets",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", postgresql.ENUM("original", "reference", "mask", "result", "thumbnail", name="asset_type", create_type=False), nullable=False),
        sa.Column("storage_bucket", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("public_url", sa.Text(), nullable=True),
        sa.Column("mime_type", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("checksum", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.CheckConstraint("width IS NULL OR width > 0", name="assets_size_valid"),
    )

    op.create_table(
        "jobs",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", postgresql.ENUM("text_to_image", "image_to_image", "multi_image_fusion", "edit_image", name="job_type", create_type=False), nullable=False),
        sa.Column("status", postgresql.ENUM("pending", "queued", "processing", "succeeded", "failed", "canceled", "refunded", name="job_status", create_type=False), nullable=False, server_default="pending"),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("negative_prompt", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=False, server_default="gpt-image-2"),
        sa.Column("aspect_ratio", sa.Text(), server_default="1:1"),
        sa.Column("image_size", sa.Text(), server_default="1024x1024"),
        sa.Column("quality", sa.Text(), server_default="high"),
        sa.Column("output_format", sa.Text(), server_default="png"),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("credits_cost", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("subscription_quota_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credits_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("openai_request_id", sa.Text(), nullable=True),
        sa.Column("openai_usage", postgresql.JSONB(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.CheckConstraint("result_count >= 1", name="jobs_result_count_valid"),
        sa.CheckConstraint("credits_cost >= 0", name="jobs_credits_cost_valid"),
    )

    op.create_table(
        "job_assets",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.UUID(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", sa.UUID(), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", postgresql.ENUM("input", "reference", "mask", "output", "thumbnail", name="asset_role", create_type=False), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "job_events",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.UUID(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "credit_transactions",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("wallet_id", sa.UUID(), sa.ForeignKey("credit_wallets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", postgresql.ENUM("recharge", "consume", "refund", "subscription_grant", "admin_adjust", name="credit_transaction_type", create_type=False), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("related_job_id", sa.UUID(), nullable=True),
        sa.Column("related_payment_id", sa.UUID(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", postgresql.ENUM("ios", "android", "web", "admin", name="payment_platform", create_type=False), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("status", postgresql.ENUM("active", "expired", "canceled", "grace_period", "refunded", name="subscription_status", create_type=False), nullable=False, server_default="active"),
        sa.Column("monthly_quota", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_quota", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_transaction_id", sa.Text(), nullable=True),
        sa.Column("latest_transaction_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.CheckConstraint("monthly_quota >= 0", name="subscriptions_quota_valid"),
        sa.CheckConstraint("used_quota >= 0", name="subscriptions_used_quota_valid"),
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", postgresql.ENUM("ios", "android", "web", "admin", name="payment_platform", create_type=False), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("order_id", sa.Text(), nullable=True),
        sa.Column("transaction_id", sa.Text(), nullable=True),
        sa.Column("purchase_token", sa.Text(), nullable=True),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.Text(), nullable=True),
        sa.Column("credits_granted", sa.Integer(), server_default="0"),
        sa.Column("subscription_granted", sa.Boolean(), server_default="false"),
        sa.Column("raw_receipt", postgresql.JSONB(), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "products",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("platform", postgresql.ENUM("ios", "android", "web", "admin", name="payment_platform", create_type=False), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("product_type", sa.Text(), nullable=False),
        sa.Column("credits", sa.Integer(), server_default="0"),
        sa.Column("monthly_quota", sa.Integer(), server_default="0"),
        sa.Column("price_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("platform", "product_id", name="products_product_id_platform_unique"),
    )

    # Create indexes
    op.create_index("idx_assets_user_id", "assets", ["user_id"])
    op.create_index("idx_assets_type", "assets", ["type"])
    op.create_index("idx_jobs_user_id", "jobs", ["user_id"])
    op.create_index("idx_jobs_status", "jobs", ["status"])
    op.create_index("idx_jobs_type", "jobs", ["type"])
    op.create_index("idx_jobs_created_at", "jobs", ["created_at"], postgresql_using="btree")
    op.create_index("idx_job_assets_job_id", "job_assets", ["job_id"])
    op.create_index("idx_job_assets_asset_id", "job_assets", ["asset_id"])
    op.create_index("idx_job_events_job_id", "job_events", ["job_id"])
    op.create_index("idx_credit_transactions_user_id", "credit_transactions", ["user_id"])
    op.create_index("idx_credit_transactions_related_job_id", "credit_transactions", ["related_job_id"])
    op.create_index("idx_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("idx_subscriptions_status", "subscriptions", ["status"])
    op.create_index("idx_payments_user_id", "payments", ["user_id"])
    op.create_index("idx_payments_transaction_id", "payments", ["transaction_id"])


def downgrade() -> None:
    op.drop_table("products")
    op.drop_table("payments")
    op.drop_table("subscriptions")
    op.drop_table("credit_transactions")
    op.drop_table("job_events")
    op.drop_table("job_assets")
    op.drop_table("jobs")
    op.drop_table("assets")
    op.drop_table("credit_wallets")
    op.drop_table("users")

    op.execute("DROP TYPE IF EXISTS subscription_status")
    op.execute("DROP TYPE IF EXISTS payment_platform")
    op.execute("DROP TYPE IF EXISTS credit_transaction_type")
    op.execute("DROP TYPE IF EXISTS asset_role")
    op.execute("DROP TYPE IF EXISTS asset_type")
    op.execute("DROP TYPE IF EXISTS job_status")
    op.execute("DROP TYPE IF EXISTS job_type")
