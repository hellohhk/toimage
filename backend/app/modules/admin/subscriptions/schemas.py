import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SubscriptionPlatform = Literal["ios", "android", "wechat", "web", "admin"]
SubscriptionStatus = Literal["active", "expired", "canceled", "grace_period", "refunded"]

_admin_subscription_config = ConfigDict(extra="forbid")


class Pagination(BaseModel):
    model_config = _admin_subscription_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminSubscriptionListFilter(BaseModel):
    model_config = _admin_subscription_config

    platform: SubscriptionPlatform | None = None
    product_id: str | None = None
    user_id: uuid.UUID | None = None
    status: SubscriptionStatus | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminSubscriptionUserPayload(BaseModel):
    model_config = _admin_subscription_config

    id: str
    email: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None


class AdminSubscriptionPayload(BaseModel):
    model_config = _admin_subscription_config

    id: str
    user_id: str
    platform: str
    product_id: str
    status: str
    monthly_quota: int
    used_quota: int
    remaining_quota: int
    current_period_start: str
    current_period_end: str
    original_transaction_id: str | None = None
    latest_transaction_id: str | None = None
    created_at: str
    updated_at: str | None = None


class AdminSubscriptionListItem(AdminSubscriptionPayload):
    model_config = _admin_subscription_config

    user_email: str | None = None


class AdminSubscriptionPaymentPayload(BaseModel):
    model_config = _admin_subscription_config

    id: str
    platform: str
    product_id: str
    order_id: str | None = None
    transaction_id: str | None = None
    amount_cents: int | None = None
    currency: str | None = None
    verified: bool
    credits_granted: int
    subscription_granted: bool
    created_at: str
    verified_at: str | None = None


class AdminSubscriptionListResponse(BaseModel):
    model_config = _admin_subscription_config

    items: list[AdminSubscriptionListItem]
    pagination: Pagination


class AdminSubscriptionDetailResponse(BaseModel):
    model_config = _admin_subscription_config

    subscription: AdminSubscriptionPayload
    user: AdminSubscriptionUserPayload | None = None
    payments: list[AdminSubscriptionPaymentPayload]