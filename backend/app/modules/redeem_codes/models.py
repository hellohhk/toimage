import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index as SA_Index, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID


class RedeemCode(Base):
    """Single-use code that grants credits to one user."""

    __tablename__ = "redeem_codes"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    credit_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="unused", server_default="unused")
    used_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("credit_amount > 0", name="redeem_codes_credit_amount_positive"),
        CheckConstraint("status IN ('unused', 'used', 'disabled')", name="ck_redeem_codes_status"),
        SA_Index("idx_redeem_codes_status", "status"),
        SA_Index("idx_redeem_codes_used_by_user_id", "used_by_user_id"),
        SA_Index("idx_redeem_codes_expires_at", "expires_at"),
        SA_Index("idx_redeem_codes_created_at", "created_at"),
        SA_Index("idx_redeem_codes_created_by_admin_id", "created_by_admin_id"),
    )

    used_by_user: Mapped["User | None"] = relationship("User")
    created_by_admin: Mapped["AdminUser | None"] = relationship("AdminUser")

    def __repr__(self) -> str:
        return f"<RedeemCode {self.code} status={self.status} credits={self.credit_amount}>"
