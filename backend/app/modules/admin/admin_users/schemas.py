import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

_admin_user_config = ConfigDict(extra="forbid")
AdminAccountStatus = Literal["active", "disabled"]


class AdminUserListFilter(BaseModel):
    model_config = _admin_user_config

    keyword: str | None = None
    status: AdminAccountStatus | None = None
    role_id: uuid.UUID | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminUserCreateRequest(BaseModel):
    model_config = _admin_user_config

    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    nickname: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=1024)
    role_id: uuid.UUID


class AdminUserUpdateRequest(BaseModel):
    model_config = _admin_user_config

    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=256)
    nickname: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=1024)
    role_id: uuid.UUID | None = None


class Pagination(BaseModel):
    model_config = _admin_user_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminRoleBrief(BaseModel):
    model_config = _admin_user_config

    id: str
    name: str
    description: str | None = None


class AdminUserPayload(BaseModel):
    model_config = _admin_user_config

    id: str
    email: str
    nickname: str | None = None
    avatar_url: str | None = None
    role_id: str
    role: AdminRoleBrief
    status: str
    last_login_at: str | None = None
    created_at: str
    updated_at: str


class AdminUserListResponse(BaseModel):
    model_config = _admin_user_config

    items: list[AdminUserPayload]
    pagination: Pagination


class AdminUserResponse(BaseModel):
    model_config = _admin_user_config

    admin_user: AdminUserPayload