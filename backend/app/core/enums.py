"""PostgreSQL enum types and SQLAlchemy type decorators."""

import uuid

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import UUID, JSONB, ENUM as PGEnum
from sqlalchemy.types import TypeDecorator, CHAR


class GUID(TypeDecorator):
    """Platform-independent UUID type — uses PostgreSQL UUID when available."""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(32))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return value
        if isinstance(value, uuid.UUID):
            return value.hex
        return uuid.UUID(value).hex

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(value)


# ─── Enum values ───────────────────────────────────────────────────────────────

JOB_TYPE_VALUES = (
    "text_to_image",
    "image_to_image",
    "multi_image_fusion",
    "edit_image",
    "old_photo_restore",
)

JOB_STATUS_VALUES = (
    "pending",
    "queued",
    "processing",
    "succeeded",
    "failed",
    "canceled",
    "refunded",
)

ASSET_TYPE_VALUES = (
    "original",
    "reference",
    "mask",
    "result",
    "thumbnail",
)

ASSET_ROLE_VALUES = (
    "input",
    "input_image",
    "input_mask",
    "reference",
    "mask",
    "output",
    "output_image",
    "thumbnail",
)

CREDIT_TRANSACTION_TYPE_VALUES = (
    "recharge",
    "consume",
    "refund",
    "subscription_grant",
    "admin_adjust",
    "redeem_code",
)

PAYMENT_PLATFORM_VALUES = (
    "ios",
    "android",
    "wechat",
    "web",
    "admin",
    "zpay",
)

SUBSCRIPTION_STATUS_VALUES = (
    "active",
    "expired",
    "canceled",
    "grace_period",
    "refunded",
)


# ─── SQLAlchemy ENUM types (maps to PostgreSQL enum, creates nothing) ───────────

AssetTypeEnum = PGEnum(
    *ASSET_TYPE_VALUES,
    name="asset_type",
    create_type=False,
    inherit_schema=True,
)

AssetRoleEnum = PGEnum(
    *ASSET_ROLE_VALUES,
    name="asset_role",
    create_type=False,
    inherit_schema=True,
)

JobTypeEnum = PGEnum(
    *JOB_TYPE_VALUES,
    name="job_type",
    create_type=False,
    inherit_schema=True,
)

JobStatusEnum = PGEnum(
    *JOB_STATUS_VALUES,
    name="job_status",
    create_type=False,
    inherit_schema=True,
)

CreditTransactionTypeEnum = PGEnum(
    *CREDIT_TRANSACTION_TYPE_VALUES,
    name="credit_transaction_type",
    create_type=False,
    inherit_schema=True,
)

PaymentPlatformEnum = PGEnum(
    *PAYMENT_PLATFORM_VALUES,
    name="payment_platform",
    create_type=False,
    inherit_schema=True,
)

SubscriptionStatusEnum = PGEnum(
    *SUBSCRIPTION_STATUS_VALUES,
    name="subscription_status",
    create_type=False,
    inherit_schema=True,
)


# ─── Backwards-compatible aliases for existing code ────────────────────────────

ASSET_TYPE = ASSET_TYPE_VALUES
ASSET_ROLE = ASSET_ROLE_VALUES
JOB_TYPE = JOB_TYPE_VALUES
JOB_STATUS = JOB_STATUS_VALUES
CREDIT_TRANSACTION_TYPE = CREDIT_TRANSACTION_TYPE_VALUES
PAYMENT_PLATFORM = PAYMENT_PLATFORM_VALUES
SUBSCRIPTION_STATUS = SUBSCRIPTION_STATUS_VALUES
