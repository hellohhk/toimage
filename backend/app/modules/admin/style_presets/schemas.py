import uuid

from pydantic import BaseModel, ConfigDict, Field

_admin_style_preset_config = ConfigDict(extra="forbid")
STYLE_PRESET_KEY_PATTERN = r"^[a-z_]+$"


class AdminStylePresetListFilter(BaseModel):
    model_config = _admin_style_preset_config

    enabled: bool | None = None
    keyword: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminStylePresetCreateRequest(BaseModel):
    model_config = _admin_style_preset_config

    key: str = Field(min_length=1, max_length=64, pattern=STYLE_PRESET_KEY_PATTERN)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    prompt_suffix: str | None = None
    negative_prompt: str | None = None
    cover_url: str | None = None
    sort_order: int = 0
    enabled: bool = True


class AdminStylePresetUpdateRequest(BaseModel):
    model_config = _admin_style_preset_config

    key: str | None = Field(default=None, min_length=1, max_length=64, pattern=STYLE_PRESET_KEY_PATTERN)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    prompt_suffix: str | None = None
    negative_prompt: str | None = None
    cover_url: str | None = None
    sort_order: int | None = None
    enabled: bool | None = None


class Pagination(BaseModel):
    model_config = _admin_style_preset_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminStylePresetPayload(BaseModel):
    model_config = _admin_style_preset_config

    id: str
    key: str
    name: str
    description: str | None = None
    prompt_suffix: str | None = None
    negative_prompt: str | None = None
    cover_url: str | None = None
    sort_order: int
    enabled: bool
    created_at: str
    updated_at: str | None = None


class AdminStylePresetListResponse(BaseModel):
    model_config = _admin_style_preset_config

    items: list[AdminStylePresetPayload]
    pagination: Pagination


class AdminStylePresetResponse(BaseModel):
    model_config = _admin_style_preset_config

    style_preset: AdminStylePresetPayload