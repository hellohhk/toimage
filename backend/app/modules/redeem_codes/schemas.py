from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RedeemCodeStatus = Literal["unused", "used", "disabled", "expired"]

_redeem_config = ConfigDict(extra="forbid", populate_by_name=True)


class RedeemCodeGenerateRequest(BaseModel):
    model_config = _redeem_config

    count: int = Field(ge=1, le=500)
    credit_amount: int = Field(alias="creditAmount", ge=1)
    expires_at: datetime | None = Field(default=None, alias="expiresAt")
    remark: str | None = Field(default=None, max_length=500)

    @field_validator("remark")
    @classmethod
    def clean_remark(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("expires_at")
    @classmethod
    def ensure_expires_at_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class RedeemCodeListFilter(BaseModel):
    model_config = _redeem_config

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, alias="pageSize", ge=1, le=100)
    status: RedeemCodeStatus | None = None
    keyword: str | None = Field(default=None, max_length=100)
    expires_at_start: datetime | None = Field(default=None, alias="expiresAtStart")
    expires_at_end: datetime | None = Field(default=None, alias="expiresAtEnd")
    created_at_start: datetime | None = Field(default=None, alias="createdAtStart")
    created_at_end: datetime | None = Field(default=None, alias="createdAtEnd")

    @field_validator("expires_at_start", "expires_at_end", "created_at_start", "created_at_end")
    @classmethod
    def ensure_filter_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class RedeemCodePayload(BaseModel):
    model_config = _redeem_config

    id: str
    code: str
    credit_amount: int = Field(alias="creditAmount")
    status: RedeemCodeStatus
    raw_status: str = Field(alias="rawStatus")
    used_by_user_id: str | None = Field(default=None, alias="usedByUserId")
    used_by_user_email: str | None = Field(default=None, alias="usedByUserEmail")
    used_at: str | None = Field(default=None, alias="usedAt")
    expires_at: str | None = Field(default=None, alias="expiresAt")
    remark: str | None = None
    created_by_admin_id: str | None = Field(default=None, alias="createdByAdminId")
    created_at: str = Field(alias="createdAt")
    updated_at: str | None = Field(default=None, alias="updatedAt")


class Pagination(BaseModel):
    model_config = _redeem_config

    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    total_pages: int = Field(alias="totalPages")


class RedeemCodeListResponse(BaseModel):
    model_config = _redeem_config

    items: list[RedeemCodePayload]
    pagination: Pagination


class RedeemCodeGenerateResponse(BaseModel):
    model_config = _redeem_config

    items: list[RedeemCodePayload]


class RedeemCodeRedeemRequest(BaseModel):
    model_config = _redeem_config

    code: str = Field(min_length=1, max_length=64)


class RedeemCodeRedeemResponse(BaseModel):
    model_config = _redeem_config

    success: bool = True
    credit_amount: int = Field(alias="creditAmount")
    new_credit_balance: int = Field(alias="newCreditBalance")
    message: str
