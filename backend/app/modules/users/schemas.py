"""Pydantic schemas for the users module."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

UserStatus = Literal["active", "disabled", "banned", "deleted"]
VerificationTargetType = Literal["email", "phone"]
VerificationPurpose = Literal["register", "login", "reset_password"]
LoginType = Literal[
    "register_email_code",
    "email_password",
    "email_code",
    "refresh_token",
    "reset_password",
    "phone_code",
]


class UserResponse(BaseModel):
    """GET /v1/me response."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str | None
    phone: str | None = None
    nickname: str | None
    avatar_url: str | None
    status: UserStatus = "active"
    email_verified: bool = False
    phone_verified: bool = False
    last_login_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UserAuthProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str | None = None
    phone: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None
    status: UserStatus
    email_verified: bool
    phone_verified: bool
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RefreshTokenRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID
    token_hash: str
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime
    created_ip: str | None = None
    user_agent: str | None = None


class VerificationCodeRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    target: str
    target_type: VerificationTargetType
    code_hash: str
    purpose: VerificationPurpose
    expires_at: datetime
    consumed_at: datetime | None = None
    attempts: int = Field(ge=0, le=5)
    created_at: datetime
    created_ip: str | None = None


class LoginLogRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID | None = None
    login_type: LoginType
    identifier: str | None = None
    success: bool
    failure_reason: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime


class EmailRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    nickname: str | None = Field(default=None, max_length=80)


class EmailPasswordLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class SendVerificationCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = Field(min_length=3, max_length=320)
    target_type: VerificationTargetType
    purpose: VerificationPurpose


class PhoneCodeLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=3, max_length=32)
    code: str = Field(min_length=4, max_length=12)


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=16, max_length=2048)


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, min_length=16, max_length=2048)


class AuthTokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserAuthProfile


class SubscriptionEntitlement(BaseModel):
    """Nested subscription info in entitlements response."""

    model_config = ConfigDict(extra="forbid")

    active: bool = False
    product_id: str | None = None
    monthly_quota: int = 0
    used_quota: int = 0
    remaining_quota: int = 0
    current_period_end: datetime | None = None


class EntitlementsResponse(BaseModel):
    """GET /v1/me/entitlements response."""

    model_config = ConfigDict(extra="forbid")

    credit_balance: int
    subscription: SubscriptionEntitlement
