"""Pydantic schemas for the billing module."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ─── Product schemas ──────────────────────────────────────────────────────────

class CreditProductResponse(BaseModel):
    """Credit pack product in GET /v1/billing/products."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    name: str
    credits: int
    price_cents: int | None
    currency: str | None


class SubscriptionProductResponse(BaseModel):
    """Subscription product in GET /v1/billing/products."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    name: str
    monthly_quota: int
    price_cents: int | None
    currency: str | None


class ProductsResponse(BaseModel):
    """GET /v1/billing/products response body."""

    model_config = ConfigDict(extra="forbid")

    credit_products: list[CreditProductResponse]
    subscription_products: list[SubscriptionProductResponse]


class CreditTransactionResponse(BaseModel):
    """Credit ledger item in GET /v1/billing/credit-transactions."""

    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    amount: int
    delta: int
    balance_after: int
    description: str | None
    related_job_id: str | None
    related_payment_id: str | None
    related_redeem_code_id: str | None = None
    feature_key: str | None = None
    credit_cost: int | None = None
    created_at: datetime


# ─── IAP Verify request schemas ─────────────────────────────────────────────

class IapVerifyRequest(BaseModel):
    """POST /v1/billing/{ios,android}/verify — shared body."""

    model_config = ConfigDict(extra="forbid")

    store: str = Field(..., description="app_store | google_play; app_store is disabled unless iOS payments are enabled")
    product_id: str = Field(..., description="App Store product ID or Google Play product ID")
    transaction_id: str = Field(..., description="Store transaction / order ID")
    purchase_token: str | None = Field(
        default=None,
        description="Server-side purchase token from the store receipt / purchase data",
    )
    order_id: str | None = Field(default=None, description="Google Play order ID")
    transaction_date: str | None = Field(
        default=None,
        description="ISO-8601 transaction timestamp from the store",
    )


# ─── IAP Verify response schemas ─────────────────────────────────────────────

class EntitlementsPayload(BaseModel):
    """Contents of the 'entitlements' field in verify responses."""

    model_config = ConfigDict(extra="forbid")

    credit_balance: int
    subscription_active: bool = False
    subscription_plan: str | None = None
    subscription_remaining: int = 0


class IapVerifyResponse(BaseModel):
    """POST /v1/billing/{ios,android}/verify response body."""

    model_config = ConfigDict(extra="forbid")

    success: bool
    error_code: str | None = None
    error_message: str | None = None
    new_credit_balance: int | None = None
    entitlements: EntitlementsPayload | None = None


class ZpayCreateOrderRequest(BaseModel):
    """POST /v1/billing/zpay/create-order request."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=255)
    pay_type: str = Field(default="alipay", min_length=1, max_length=32)
    payment_mode: str = Field(default="page", pattern="^(page|api)$")


class ZpayCreateOrderResponse(BaseModel):
    """POST /v1/billing/zpay/create-order response."""

    model_config = ConfigDict(extra="forbid")

    order_id: str
    out_trade_no: str
    pay_url: str
    payment_mode: str = "page"
    qr_code_url: str | None = None


class BillingOrderStatusResponse(BaseModel):
    """GET /v1/billing/orders/{order_id} response."""

    model_config = ConfigDict(extra="forbid")

    order_id: str
    out_trade_no: str | None
    provider: str
    product_id: str
    status: str
    amount_cents: int | None
    currency: str | None
    paid_at: str | None
    created_at: str
