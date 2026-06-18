import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, Boolean, DateTime, JSON
from sqlalchemy import ForeignKey
from sqlalchemy import Index as SA_Index
from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID, PaymentPlatformEnum


class Payment(Base):
    """Payment / purchase record for IAP and web purchases."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    platform: Mapped[str] = mapped_column(PaymentPlatformEnum, nullable=False)
    product_id: Mapped[str] = mapped_column(Text, nullable=False)
    order_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    purchase_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    credits_granted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    subscription_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_receipt: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        SA_Index("idx_payments_user_id", "user_id"),
        SA_Index("idx_payments_transaction_id", "transaction_id"),
        SA_Index(
            "idx_payments_platform_order_id_unique",
            "platform",
            "order_id",
            unique=True,
            postgresql_where=(order_id.is_not(None)),
        ),
    )

    user: Mapped["User"] = relationship("User", back_populates="payments")

    def __repr__(self) -> str:
        return f"<Payment {self.id} platform={self.platform} verified={self.verified}>"
