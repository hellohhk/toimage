import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminUserListFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = None
    is_banned: bool | None = None
    has_subscription: bool | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class UserBanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = None
    banned_until: datetime | None = None


class UserUnbanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = None


class UserAdjustCreditsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: int
    reason: str
    idempotency_key: str = Field(min_length=8, max_length=128)


class AdminUserListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None
    credit_balance: int
    subscription_status: str | None = None
    is_banned: bool
    total_jobs: int
    created_at: str


class AdminUserListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminUserListItem]
    pagination: Pagination


class SubscriptionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    platform: str
    product_id: str
    status: str
    monthly_quota: int
    used_quota: int
    remaining_quota: int
    current_period_start: str
    current_period_end: str


class BanPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    reason: str | None = None
    banned_by: str | None = None
    banned_until: str | None = None
    active: bool
    created_at: str


class JobStatsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_jobs: int
    succeeded_jobs: int
    failed_jobs: int
    processing_jobs: int


class AdminUserJobItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    status: str
    prompt: str
    credits_cost: int
    subscription_quota_used: int
    credits_used: int
    created_at: str
    updated_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class AdminCreditTransactionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    amount: int
    balance_after: int
    related_job_id: str | None = None
    related_payment_id: str | None = None
    related_redeem_code_id: str | None = None
    feature_key: str | None = None
    credit_cost: int | None = None
    description: str | None = None
    created_at: str


class AdminUserDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: AdminUserListItem
    wallet: dict[str, Any]
    current_subscription: SubscriptionPayload | None = None
    job_stats: JobStatsPayload
    recent_jobs: list[AdminUserJobItem]
    recent_transactions: list[AdminCreditTransactionItem]
    ban_status: BanPayload | None = None


class AdminUserJobsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminUserJobItem]
    pagination: Pagination


class AdminUserTransactionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminCreditTransactionItem]
    pagination: Pagination


class UserBanResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    is_banned: bool
    ban: BanPayload | None = None


class UserAdjustCreditsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    balance: int
    transaction: AdminCreditTransactionItem
