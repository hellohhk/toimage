from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_admin_config_config = ConfigDict(extra="forbid")


class AdminConfigListFilter(BaseModel):
    model_config = _admin_config_config

    keyword: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=100)


class AdminConfigUpdateRequest(BaseModel):
    model_config = _admin_config_config

    value: Any
    description: str | None = None


class AccountCreationConfigUpdateRequest(BaseModel):
    model_config = _admin_config_config

    initial_credits: int = Field(default=0, ge=0, le=1_000_000)


class AccountCreationConfigResponse(BaseModel):
    model_config = _admin_config_config

    initial_credits: int


class OldPhotoRestoreConfigUpdateRequest(BaseModel):
    model_config = _admin_config_config

    prompt: str = Field(..., min_length=1, max_length=4000)

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        prompt = value.strip()
        if not prompt:
            raise ValueError("Prompt must not be blank")
        return prompt


class OldPhotoRestoreConfigResponse(BaseModel):
    model_config = _admin_config_config

    prompt: str
    default_prompt: str
    is_default: bool


class Pagination(BaseModel):
    model_config = _admin_config_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminConfigPayload(BaseModel):
    model_config = _admin_config_config

    key: str
    value: Any
    description: str | None = None
    updated_by: str | None = None
    created_at: str
    updated_at: str | None = None


class AdminConfigListResponse(BaseModel):
    model_config = _admin_config_config

    items: list[AdminConfigPayload]
    pagination: Pagination


class AdminConfigResponse(BaseModel):
    model_config = _admin_config_config

    config: AdminConfigPayload
