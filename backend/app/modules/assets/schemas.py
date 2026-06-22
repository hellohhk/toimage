"""Pydantic schemas for the assets module."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ALLOWED_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
DEFAULT_MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


class CreateUploadURLRequest(BaseModel):
    """POST /v1/assets/upload-url body."""

    model_config = ConfigDict(extra="forbid")

    type: str = Field(..., description="Asset type: original | reference | mask")
    mime_type: str = Field(..., description="MIME type of the file")
    file_size: int = Field(..., gt=0, le=DEFAULT_MAX_FILE_SIZE, description="File size in bytes")
    filename: str = Field(..., min_length=1, max_length=255, description="Original filename")

    @field_validator("mime_type")
    @classmethod
    def validate_mime_type(cls, v: str) -> str:
        if v not in ALLOWED_MIME_TYPES:
            raise ValueError(f"Unsupported mime type '{v}'. Allowed: {', '.join(sorted(ALLOWED_MIME_TYPES))}")
        return v

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        allowed = {"original", "reference", "mask"}
        if v not in allowed:
            raise ValueError(f"Unsupported asset type '{v}'. Allowed: {', '.join(sorted(allowed))}")
        return v

    @model_validator(mode="after")
    def validate_type_mime_pair(self) -> "CreateUploadURLRequest":
        if self.type == "mask" and self.mime_type != "image/png":
            raise ValueError("Mask assets must be PNG images")
        return self


class CreateUploadURLResponse(BaseModel):
    """POST /v1/assets/upload-url response."""

    model_config = ConfigDict(extra="forbid")

    upload_url: str
    asset_id: UUID
    storage_key: str


class ConfirmUploadRequest(BaseModel):
    """POST /v1/assets/confirm body."""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    width: int = Field(..., gt=0, le=8192)
    height: int = Field(..., gt=0, le=8192)
    checksum: str | None = Field(None, max_length=64, description="Optional MD5 hex digest")


class ConfirmUploadResponse(BaseModel):
    """POST /v1/assets/confirm response."""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    public_url: str
    width: int | None = None
    height: int | None = None
    file_size: int | None = None


class DirectUploadResponse(BaseModel):
    """POST /v1/assets/upload response."""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    public_url: str
    width: int | None = None
    height: int | None = None
    file_size: int | None = None


class AssetResponse(BaseModel):
    """GET /v1/assets/{asset_id} response."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    type: str
    public_url: str | None
    width: int | None
    height: int | None
    mime_type: str
    file_size: int | None
    checksum: str | None
    created_at: str
