"""Pydantic schemas for the jobs module."""

from datetime import datetime
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


# ─── Shared config ────────────────────────────────────────────────────────────────

_job_config = ConfigDict(protected_namespaces=(), extra="forbid")

_QUALITY_OPTIONS = ("standard", "high")
_ASPECT_RATIO_OPTIONS = ("1:1", "16:9", "9:16", "4:3", "3:4")
_FORMAT_OPTIONS = ("png", "jpeg", "webp")


# ─── Common fields mixin ────────────────────────────────────────────────────────

class _JobBaseRequest(BaseModel):
    model_config = _job_config

    prompt: str = Field(..., min_length=1, max_length=4000)
    prompt_blocks: dict | None = None
    feature_key: str | None = Field(None, max_length=64)
    negative_prompt: str | None = Field(None, max_length=2000)
    aspect_ratio: str = Field("1:1")
    image_size: str = Field("1024x1024")
    quality: str = Field("high")
    output_format: str = Field("png")
    result_count: int = Field(1, ge=1, le=4)


# ─── Text-to-image ──────────────────────────────────────────────────────────────

class TextToImageRequest(_JobBaseRequest):
    """POST /v1/jobs/text-to-image"""

    style_preset: str | None = Field(None, max_length=64)


# ─── Image-to-image ──────────────────────────────────────────────────────────────

class ImageToImageRequest(_JobBaseRequest):
    """POST /v1/jobs/image-to-image"""

    reference_asset_id: UUID | None = Field(
        None,
        description="Legacy single reference image asset UUID",
    )
    reference_asset_ids: list[UUID] | None = Field(
        None,
        min_length=1,
        max_length=4,
        description="Reference image asset UUIDs, up to 4 for the app UI",
    )
    reference_strength: float = Field(0.75, ge=0.0, le=1.0, description="How strongly to follow the reference (0–1)")

    @model_validator(mode="after")
    def normalize_reference_assets(self) -> "ImageToImageRequest":
        ids = self.reference_asset_ids
        if ids is None:
            ids = [self.reference_asset_id] if self.reference_asset_id is not None else []
        if not ids:
            raise ValueError("At least one reference image is required")
        if len(ids) > 4:
            raise ValueError("At most 4 reference images are supported")
        if len(set(ids)) != len(ids):
            raise ValueError("Reference images must be unique")
        self.reference_asset_ids = ids
        self.reference_asset_id = ids[0]
        return self


class OldPhotoRestoreRequest(BaseModel):
    """POST /v1/jobs/old-photo-restore"""

    model_config = _job_config

    image_asset_id: UUID = Field(..., description="UUID of the uploaded old photo")
    feature_key: str | None = Field(None, max_length=64)
    image_size: str = Field("1024x1024")
    quality: str = Field("high")
    output_format: str = Field("png")
    result_count: int = Field(1, ge=1, le=1)


# ─── Edit-image ─────────────────────────────────────────────────────────────────────────────

class EditImageRequest(BaseModel):
    """POST /v1/jobs/edit-image"""

    model_config = _job_config

    original_asset_id: UUID = Field(
        ...,
        validation_alias=AliasChoices("image_asset_id", "original_asset_id"),
        description="UUID of the image to edit",
    )
    mask_asset_id: UUID = Field(..., description="UUID of the mask asset (RGBA PNG)")
    prompt: str = Field(..., min_length=1, max_length=4000)
    prompt_blocks: dict | None = None
    feature_key: str | None = Field(None, max_length=64)
    negative_prompt: str | None = Field(None, max_length=2000)
    image_size: str = Field("auto", validation_alias=AliasChoices("size", "image_size"))
    quality: str = Field("medium")
    output_format: str = Field("png")
    result_count: int = Field(1, ge=1, le=4)


# ─── Response ─────────────────────────────────────────────────────────────────

class JobAssetResponse(BaseModel):
    """Asset metadata attached to a job."""

    model_config = _job_config

    asset_id: UUID
    role: str
    public_url: str | None = None
    width: int | None = None
    height: int | None = None
    mime_type: str | None = None
    file_size: int | None = None
    sort_order: int = 0
    deleted: bool = False
    display_message: str | None = None


class JobResponse(BaseModel):
    """GET /v1/jobs/{id} response."""

    model_config = _job_config

    id: UUID
    type: str
    status: str
    prompt: str
    negative_prompt: str | None
    model_name: str
    aspect_ratio: str | None
    image_size: str | None
    quality: str | None
    output_format: str | None
    result_count: int
    credits_cost: int
    subscription_quota_used: int
    credits_used: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime | None = None
    queued_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    metadata: dict | None = None
    result_asset_ids: list[UUID] = Field(default_factory=list)
    input_assets: list[JobAssetResponse] = Field(default_factory=list)
    output_assets: list[JobAssetResponse] = Field(default_factory=list)


class JobCostEstimate(BaseModel):
    """GET /v1/jobs/estimate-cost response."""

    model_config = ConfigDict(extra="forbid")

    job_type: str
    feature_key: str | None = None
    feature_name: str | None = None
    result_count: int
    quality: str
    estimated_cost: int
    enabled: bool = True
