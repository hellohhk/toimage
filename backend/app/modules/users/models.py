import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index as SA_Index,
    Integer,
    Text,
    text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import GUID

USER_STATUS_VALUES = ("active", "disabled", "banned", "deleted")
VERIFICATION_TARGET_TYPE_VALUES = ("email", "phone")
VERIFICATION_PURPOSE_VALUES = ("register", "login", "reset_password")
LOGIN_TYPE_VALUES = (
    "register_email_code",
    "email_password",
    "email_code",
    "refresh_token",
    "reset_password",
    "phone_code",
)


class User(Base):
    """Application user account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4,
    )
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Deprecated compatibility fields: retained for historical phone accounts only.
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    nickname: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="active", server_default="active",
    )
    email_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )
    # Deprecated compatibility field: retained for historical phone accounts only.
    phone_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled', 'banned', 'deleted')",
            name="ck_users_status",
        ),
        CheckConstraint(
            "email IS NOT NULL OR phone IS NOT NULL",
            name="ck_users_email_or_phone",
        ),
        SA_Index("idx_users_email_unique", "email", unique=True, postgresql_where=text("email IS NOT NULL")),
        SA_Index("idx_users_phone_unique", "phone", unique=True, postgresql_where=text("phone IS NOT NULL")),
        SA_Index("idx_users_status", "status"),
        SA_Index("idx_users_last_login_at", "last_login_at"),
    )

    # ── Relations ────────────────────────────────────────────────────────────
    wallet: Mapped["CreditWallet"] = relationship(
        "CreditWallet", back_populates="user", uselist=False, cascade="all,delete-orphan",
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(
        "Subscription", back_populates="user", cascade="all,delete-orphan",
    )
    payments: Mapped[list["Payment"]] = relationship(
        "Payment", back_populates="user", cascade="all,delete-orphan",
    )
    assets: Mapped[list["Asset"]] = relationship(
        "Asset", back_populates="user", cascade="all,delete-orphan",
    )
    jobs: Mapped[list["Job"]] = relationship(
        "Job", back_populates="user", cascade="all,delete-orphan",
    )
    transactions: Mapped[list["CreditTransaction"]] = relationship(
        "CreditTransaction", back_populates="user", cascade="all,delete-orphan",
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="user", cascade="all,delete-orphan",
    )
    login_logs: Mapped[list["LoginLog"]] = relationship(
        "LoginLog", back_populates="user",
    )

    def __repr__(self) -> str:
        return f"<User {self.id} email={self.email} phone={self.phone} status={self.status}>"


class RefreshToken(Base):
    """Revocable refresh token record."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    created_ip: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        SA_Index("idx_refresh_tokens_user_id", "user_id"),
        SA_Index("idx_refresh_tokens_token_hash", "token_hash", unique=True),
        SA_Index("idx_refresh_tokens_expires_at", "expires_at"),
        SA_Index("idx_refresh_tokens_revoked_at", "revoked_at"),
    )

    user: Mapped[User] = relationship("User", back_populates="refresh_tokens")

    def __repr__(self) -> str:
        return f"<RefreshToken {self.id} user={self.user_id}>"


class VerificationCode(Base):
    """One-time verification code for phone or email flows."""

    __tablename__ = "verification_codes"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    target: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    created_ip: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("target_type IN ('phone', 'email')", name="ck_verification_codes_target_type"),
        CheckConstraint(
            "purpose IN ('register', 'login', 'reset_password')",
            name="ck_verification_codes_purpose",
        ),
        CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_verification_codes_attempts_range"),
        SA_Index("idx_verification_codes_target", "target"),
        SA_Index("idx_verification_codes_target_type", "target_type"),
        SA_Index("idx_verification_codes_purpose", "purpose"),
        SA_Index("idx_verification_codes_created_at", "created_at"),
        SA_Index("idx_verification_codes_expires_at", "expires_at"),
        SA_Index("idx_verification_codes_target_lookup", "target_type", "target", "purpose", "created_at"),
        SA_Index("idx_verification_codes_active_lookup", "target_type", "target", "purpose", "consumed_at", "expires_at"),
        SA_Index("idx_verification_codes_created_ip", "created_ip", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<VerificationCode {self.target_type}:{self.target} purpose={self.purpose}>"


class LoginLog(Base):
    """Login attempt audit log."""

    __tablename__ = "login_logs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    login_type: Mapped[str] = mapped_column(Text, nullable=False)
    identifier: Mapped[str | None] = mapped_column(Text, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "login_type IN ('register_email_code', 'email_password', 'email_code', 'refresh_token', 'reset_password', 'phone_code')",
            name="ck_login_logs_login_type",
        ),
        SA_Index("idx_login_logs_user_id", "user_id"),
        SA_Index("idx_login_logs_login_type", "login_type", "created_at"),
        SA_Index("idx_login_logs_identifier", "identifier", "created_at"),
        SA_Index("idx_login_logs_ip_address", "ip_address", "created_at"),
        SA_Index("idx_login_logs_created_at", "created_at"),
    )

    user: Mapped[User | None] = relationship("User", back_populates="login_logs")

    def __repr__(self) -> str:
        return f"<LoginLog {self.login_type} success={self.success}>"
