import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AnnouncementPlatform = Literal["all", "ios", "android", "web", "wechat"]
AnnouncementDisplayType = Literal["modal", "silent"]
AnnouncementStatus = Literal["draft", "published", "archived"]
_admin_announcement_config = ConfigDict(extra="forbid")


class AdminAnnouncementListFilter(BaseModel):
    model_config = _admin_announcement_config

    platform: AnnouncementPlatform | None = None
    enabled: bool | None = None
    display_type: AnnouncementDisplayType | None = None
    status: AnnouncementStatus | None = None
    keyword: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminAnnouncementCreateRequest(BaseModel):
    model_config = _admin_announcement_config

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    platform: AnnouncementPlatform = "all"
    enabled: bool = True
    display_type: AnnouncementDisplayType = "silent"
    status: AnnouncementStatus | None = None
    priority: int = Field(default=0, ge=0, le=100000)
    cover_url: str | None = Field(default=None, max_length=2048)
    start_at: datetime | None = None
    end_at: datetime | None = None
    published_at: datetime | None = None


class AdminAnnouncementUpdateRequest(BaseModel):
    model_config = _admin_announcement_config

    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1)
    platform: AnnouncementPlatform | None = None
    enabled: bool | None = None
    display_type: AnnouncementDisplayType | None = None
    status: AnnouncementStatus | None = None
    priority: int | None = Field(default=None, ge=0, le=100000)
    cover_url: str | None = Field(default=None, max_length=2048)
    start_at: datetime | None = None
    end_at: datetime | None = None
    published_at: datetime | None = None
    archived_at: datetime | None = None


class Pagination(BaseModel):
    model_config = _admin_announcement_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminAnnouncementPayload(BaseModel):
    model_config = _admin_announcement_config

    id: str
    title: str
    content: str
    platform: str
    enabled: bool
    display_type: str
    status: str
    priority: int
    cover_url: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    published_at: str | None = None
    archived_at: str | None = None
    created_by: str | None = None
    created_at: str
    updated_at: str | None = None


class AdminAnnouncementListResponse(BaseModel):
    model_config = _admin_announcement_config

    items: list[AdminAnnouncementPayload]
    pagination: Pagination


class AdminAnnouncementResponse(BaseModel):
    model_config = _admin_announcement_config

    announcement: AdminAnnouncementPayload


class AdminAnnouncementUploadImageResponse(BaseModel):
    model_config = _admin_announcement_config

    url: str
