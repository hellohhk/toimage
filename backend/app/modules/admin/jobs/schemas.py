import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_admin_job_config = ConfigDict(protected_namespaces=(), extra="forbid")


class Pagination(BaseModel):
    model_config = _admin_job_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminJobListFilter(BaseModel):
    model_config = _admin_job_config

    type: str | None = None
    status: str | None = None
    user_id: uuid.UUID | None = None
    keyword: str | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminJobListItem(BaseModel):
    model_config = _admin_job_config

    id: str
    user_id: str
    user_email: str | None = None
    type: str
    status: str
    prompt: str
    thumbnail_url: str | None = None
    credits_cost: int
    credits_used: int
    subscription_quota_used: int
    created_at: str
    finished_at: str | None = None
    error_message: str | None = None


class AdminJobListResponse(BaseModel):
    model_config = _admin_job_config

    items: list[AdminJobListItem]
    pagination: Pagination


class AdminJobAssetPayload(BaseModel):
    model_config = _admin_job_config

    id: str
    role: str
    type: str
    public_url: str | None = None
    width: int | None = None
    height: int | None = None
    mime_type: str | None = None
    file_size: int | None = None
    sort_order: int
    created_at: str | None = None


class AdminJobEventPayload(BaseModel):
    model_config = _admin_job_config

    id: str
    event_type: str
    message: str | None = None
    payload: dict | None = None
    created_at: str


class AdminJobUserPayload(BaseModel):
    model_config = _admin_job_config

    id: str
    email: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None


class AdminJobBillingPayload(BaseModel):
    model_config = _admin_job_config

    credits_cost: int
    credits_used: int
    subscription_quota_used: int
    refunded: bool


class AdminJobPayload(BaseModel):
    model_config = _admin_job_config

    id: str
    user_id: str
    type: str
    status: str
    prompt: str
    negative_prompt: str | None = None
    model_name: str
    aspect_ratio: str | None = None
    image_size: str | None = None
    quality: str | None = None
    output_format: str | None = None
    result_count: int
    credits_cost: int
    subscription_quota_used: int
    credits_used: int
    error_code: str | None = None
    error_message: str | None = None
    openai_request_id: str | None = None
    openai_usage: dict | None = None
    metadata: dict | None = None
    queued_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    created_at: str
    updated_at: str | None = None


class AdminJobDetailResponse(BaseModel):
    model_config = _admin_job_config

    job: AdminJobPayload
    input_assets: list[AdminJobAssetPayload]
    mask_asset: AdminJobAssetPayload | None = None
    reference_assets: list[AdminJobAssetPayload]
    output_assets: list[AdminJobAssetPayload]
    job_events: list[AdminJobEventPayload]
    user: AdminJobUserPayload | None = None
    billing: AdminJobBillingPayload
    openai_usage: dict | None = None


class AdminJobActionResponse(BaseModel):
    model_config = _admin_job_config

    job: AdminJobPayload
    new_job: AdminJobPayload | None = None
    refunded: bool = False
    refund: dict[str, Any] | None = None