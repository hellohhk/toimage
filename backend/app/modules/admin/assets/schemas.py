import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AdminAssetType = Literal["original", "reference", "mask", "result", "thumbnail"]


class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminAssetListFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: AdminAssetType | None = None
    user_id: uuid.UUID | None = None
    job_id: uuid.UUID | None = None
    mime_type: str | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminAssetDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = None


class AdminAssetListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    user_email: str | None = None
    type: str
    public_url: str | None = None
    width: int | None = None
    height: int | None = None
    mime_type: str
    file_size: int | None = None
    created_at: str


class AdminAssetListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminAssetListItem]
    pagination: Pagination


class AdminAssetUserPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None


class AdminAssetJobPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    status: str
    prompt: str
    role: str
    created_at: str


class AdminAssetPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    type: str
    storage_bucket: str
    storage_key: str
    public_url: str | None = None
    preview_url: str | None = None
    width: int | None = None
    height: int | None = None
    mime_type: str
    file_size: int | None = None
    checksum: str | None = None
    deleted_at: str | None = None
    deleted_by: str | None = None
    delete_reason: str | None = None
    created_at: str


class AdminAssetDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: AdminAssetPayload
    user: AdminAssetUserPayload | None = None
    jobs: list[AdminAssetJobPayload]
    preview_url: str | None = None


class AdminAssetDeleteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: AdminAssetPayload