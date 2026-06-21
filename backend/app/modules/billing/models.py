import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, Boolean, DateTime
from sqlalchemy import ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy import Index as SA_Index
from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID, CreditTransactionTypeEnum, PaymentPlatformEnum, SubscriptionStatusEnum


# ─── CreditWallet ──────────────────────────────────────────────────────────────

class CreditWallet(Base):
    """Per-user credit balance."""

    __tablename__ = "credit_wallets"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True,
    )
    balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("balance >= 0", name="credit_wallets_balance_non_negative"),
    )

    user: Mapped["User"] = relationship("User", back_populates="wallet")
    transactions: Mapped[list["CreditTransaction"]] = relationship(
        "CreditTransaction", back_populates="wallet", cascade="all,delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<CreditWallet user={self.user_id} balance={self.balance}>"


# ─── CreditTransaction ──────────────────────────────────────────────────────────

class CreditTransaction(Base):
    """Immutable credit ledger entry — amount > 0 adds credits, < 0 deducts."""

    __tablename__ = "credit_transactions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("credit_wallets.id", ondelete="CASCADE"), nullable=False,
    )
    type: Mapped[str] = mapped_column(CreditTransactionTypeEnum, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    related_job_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    related_payment_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    related_redeem_code_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    feature_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    credit_cost: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        SA_Index("idx_credit_transactions_user_id", "user_id"),
        SA_Index("idx_credit_transactions_related_job_id", "related_job_id"),
        SA_Index("idx_credit_transactions_related_payment_id", "related_payment_id"),
        SA_Index("idx_credit_transactions_related_redeem_code_id", "related_redeem_code_id"),
        SA_Index("idx_credit_transactions_feature_key", "feature_key"),
        SA_Index("idx_credit_transactions_idempotency_key", "type", "idempotency_key", unique=True),
    )

    user: Mapped["User"] = relationship("User", back_populates="transactions")
    wallet: Mapped["CreditWallet"] = relationship("CreditWallet", back_populates="transactions")

    def __repr__(self) -> str:
        return f"<CreditTransaction {self.type} {self.amount} balance_after={self.balance_after}>"


# ─── Subscription ──────────────────────────────────────────────────────────────

class Subscription(Base):
    """User subscription record per platform."""

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    platform: Mapped[str] = mapped_column(PaymentPlatformEnum, nullable=False)
    product_id: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(SubscriptionStatusEnum, nullable=False, default="active")
    monthly_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    original_transaction_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_transaction_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("monthly_quota >= 0", name="subscriptions_quota_valid"),
        CheckConstraint("used_quota >= 0", name="subscriptions_used_quota_valid"),
        SA_Index("idx_subscriptions_user_id", "user_id"),
        SA_Index("idx_subscriptions_status", "status"),
    )

    user: Mapped["User"] = relationship("User", back_populates="subscriptions")

    def __repr__(self) -> str:
        return f"<Subscription {self.id} status={self.status} quota={self.monthly_quota}>"

    @property
    def remaining_quota(self) -> int:
        return max(0, self.monthly_quota - self.used_quota)


# ─── Product ───────────────────────────────────────────────────────────────────

class Product(Base):
    """In-app purchase product definition."""

    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    platform: Mapped[str] = mapped_column(PaymentPlatformEnum, nullable=False)
    product_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    product_type: Mapped[str] = mapped_column(Text, nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    monthly_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        CheckConstraint("credits >= 0", name="products_credits_non_negative"),
        CheckConstraint("monthly_quota >= 0", name="products_quota_non_negative"),
        UniqueConstraint("platform", "product_id", name="products_product_id_platform_unique"),
    )

    def __repr__(self) -> str:
        return f"<Product {self.product_id} type={self.product_type} credits={self.credits}>"
