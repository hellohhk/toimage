import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProductPlatform = Literal["ios", "android", "wechat", "web", "admin", "zpay"]
ProductType = Literal["credit_pack", "subscription"]

_admin_product_config = ConfigDict(extra="forbid")


class AdminProductListFilter(BaseModel):
    model_config = _admin_product_config

    platform: ProductPlatform | None = None
    product_type: ProductType | None = None
    active: bool | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AdminProductCreateRequest(BaseModel):
    model_config = _admin_product_config

    platform: ProductPlatform
    product_id: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    product_type: ProductType
    credits: int = Field(default=0, ge=0)
    monthly_quota: int = Field(default=0, ge=0)
    price_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=1, max_length=16)
    active: bool = True

    @model_validator(mode="after")
    def validate_grant_amount(self):
        if self.product_type == "credit_pack" and self.credits <= 0:
            raise ValueError("credit_pack requires credits > 0")
        if self.product_type == "subscription" and self.monthly_quota <= 0:
            raise ValueError("subscription requires monthly_quota > 0")
        return self


class AdminProductUpdateRequest(BaseModel):
    model_config = _admin_product_config

    product_id: str | None = Field(default=None, min_length=1, max_length=255)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    product_type: ProductType | None = None
    credits: int | None = Field(default=None, ge=0)
    monthly_quota: int | None = Field(default=None, ge=0)
    price_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=1, max_length=16)
    active: bool | None = None


class Pagination(BaseModel):
    model_config = _admin_product_config

    page: int
    page_size: int
    total: int
    total_pages: int


class AdminProductPayload(BaseModel):
    model_config = _admin_product_config

    id: str
    platform: str
    product_id: str
    name: str
    product_type: str
    credits: int
    monthly_quota: int
    price_cents: int | None = None
    currency: str | None = None
    active: bool
    created_at: str


class AdminProductListResponse(BaseModel):
    model_config = _admin_product_config

    items: list[AdminProductPayload]
    pagination: Pagination


class AdminProductResponse(BaseModel):
    model_config = _admin_product_config

    product: AdminProductPayload


class AdminProductDeleteResponse(BaseModel):
    model_config = _admin_product_config

    product: AdminProductPayload
