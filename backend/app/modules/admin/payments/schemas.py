import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PaymentPlatform = Literal["ios", "android", "wechat", "web", "admin", "zpay"]

_admin_payment_config = ConfigDict(extra="forbid")


class Pagination(BaseModel):
    model_config = _admin_payment_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminPaymentListFilter(BaseModel):
    model_config = _admin_payment_config

    platform: PaymentPlatform | None = None
    product_id: str | None = None
    user_id: uuid.UUID | None = None
    verified: bool | None = None
    transaction_id: str | None = None
    order_id: str | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminPaymentUserPayload(BaseModel):
    model_config = _admin_payment_config

    id: str
    email: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None


class AdminPaymentPayload(BaseModel):
    model_config = _admin_payment_config

    id: str
    user_id: str
    platform: str
    product_id: str
    order_id: str | None = None
    transaction_id: str | None = None
    purchase_token: str | None = None
    amount_cents: int | None = None
    currency: str | None = None
    credits_granted: int
    subscription_granted: bool
    verified: bool
    verified_at: str | None = None
    created_at: str
    raw_receipt_summary: dict[str, Any] | None = None


class AdminPaymentListItem(BaseModel):
    model_config = _admin_payment_config

    id: str
    user_id: str
    user_email: str | None = None
    platform: str
    product_id: str
    order_id: str | None = None
    transaction_id: str | None = None
    amount_cents: int | None = None
    currency: str | None = None
    credits_granted: int
    subscription_granted: bool
    verified: bool
    created_at: str
    verified_at: str | None = None


class AdminCreditTransactionPayload(BaseModel):
    model_config = _admin_payment_config

    id: str
    type: str
    amount: int
    balance_after: int
    related_job_id: str | None = None
    related_payment_id: str | None = None
    feature_key: str | None = None
    credit_cost: int | None = None
    description: str | None = None
    created_at: str


class AdminPaymentSubscriptionPayload(BaseModel):
    model_config = _admin_payment_config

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


class AdminPaymentListResponse(BaseModel):
    model_config = _admin_payment_config

    items: list[AdminPaymentListItem]
    pagination: Pagination


class AdminPaymentDetailResponse(BaseModel):
    model_config = _admin_payment_config

    payment: AdminPaymentPayload
    user: AdminPaymentUserPayload | None = None
    credit_transactions: list[AdminCreditTransactionPayload]
    subscriptions: list[AdminPaymentSubscriptionPayload]


class AdminPaymentRecheckResponse(BaseModel):
    model_config = _admin_payment_config

    payment: AdminPaymentPayload
    status: str
    message: str
    rechecked: bool = False


class AdminPaymentRepairGrantResponse(BaseModel):
    model_config = _admin_payment_config

    payment: AdminPaymentPayload
    repaired: bool
    already_granted: bool
    credit_transaction: AdminCreditTransactionPayload | None = None
    subscription: AdminPaymentSubscriptionPayload | None = None
    message: str
