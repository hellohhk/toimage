"""Validation helpers for brush-mask image editing jobs."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, UnidentifiedImageError

IMAGE_EDIT_MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024


class EditImageValidationError(ValueError):
    """Raised when an edit-image input pair is invalid."""


@dataclass(frozen=True)
class EditImageValidationResult:
    original_width: int
    original_height: int
    mask_width: int
    mask_height: int
    mask_mode: str
    mask_alpha_min: int
    mask_alpha_max: int


def ensure_model_file_size(label: str, file_size: int | None) -> None:
    if file_size is not None and file_size > IMAGE_EDIT_MAX_FILE_SIZE_BYTES:
        max_mb = IMAGE_EDIT_MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise EditImageValidationError(f"{label} exceeds model file size limit of {max_mb} MB")


def _open_image(data: bytes, label: str) -> Image.Image:
    try:
        image = Image.open(BytesIO(data))
        image.load()
        return image
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise EditImageValidationError(f"{label} is not a valid image") from exc


def validate_brush_mask_pair(original_bytes: bytes, mask_bytes: bytes) -> EditImageValidationResult:
    """Validate original image and RGBA PNG mask bytes for brush-mask editing."""
    ensure_model_file_size("Original image", len(original_bytes))
    ensure_model_file_size("Mask image", len(mask_bytes))

    with _open_image(original_bytes, "Original image") as original, _open_image(mask_bytes, "Mask image") as mask:
        if mask.format != "PNG":
            raise EditImageValidationError("Mask must be a PNG image")

        if "A" not in mask.getbands():
            raise EditImageValidationError("Mask PNG must include an alpha channel")

        original_width, original_height = original.size
        mask_width, mask_height = mask.size
        if (original_width, original_height) != (mask_width, mask_height):
            raise EditImageValidationError(
                f"Mask dimensions ({mask_width}x{mask_height}) must match original "
                f"({original_width}x{original_height})"
            )

        alpha_min, alpha_max = mask.getchannel("A").getextrema()
        return EditImageValidationResult(
            original_width=original_width,
            original_height=original_height,
            mask_width=mask_width,
            mask_height=mask_height,
            mask_mode=mask.mode,
            mask_alpha_min=int(alpha_min),
            mask_alpha_max=int(alpha_max),
        )
