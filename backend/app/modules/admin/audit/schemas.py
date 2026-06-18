import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AdminAuditLogFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_user_id: uuid.UUID | None = None
    action: str | None = None
    target_type: str | None = None
    target_id: uuid.UUID | None = None
    created_at_start: datetime | None = None
    created_at_end: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminAuditLogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    admin_user_id: str | None = None
    action: str
    target_type: str | None = None
    target_id: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    before_data: dict | None = None
    after_data: dict | None = None
    metadata: dict | None = None
    created_at: str


class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminAuditLogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminAuditLogItem]
    pagination: Pagination