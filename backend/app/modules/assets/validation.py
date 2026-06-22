"""Validation helpers for uploaded image assets."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO

from fastapi import status
from PIL import Image, UnidentifiedImageError

from app.core.exceptions import (
    AppException,
    IMAGE_METADATA_MISMATCH,
    INVALID_FILE_SIZE,
    INVALID_IMAGE_CONTENT,
    INVALID_IMAGE_FORMAT,
)
from app.modules.assets.schemas import ALLOWED_MIME_TYPES, DEFAULT_MAX_FILE_SIZE

MAX_IMAGE_DIMENSION = 8192
MAX_IMAGE_PIXELS = MAX_IMAGE_DIMENSION * MAX_IMAGE_DIMENSION

MIME_TO_PIL_FORMAT = {
    "image/png": "PNG",
    "image/jpeg": "JPEG",
    "image/webp": "WEBP",
}


@dataclass(slots=True)
class ValidatedImageInfo:
    mime_type: str
    image_format: str
    width: int
    height: int
    mode: str
    size_bytes: int
    checksum: str


def validate_uploaded_image_bytes(
    data: bytes,
    *,
    declared_mime_type: str,
    asset_type: str,
    declared_width: int | None = None,
    declared_height: int | None = None,
    declared_file_size: int | None = None,
    declared_checksum: str | None = None,
) -> ValidatedImageInfo:
    if not data or len(data) > DEFAULT_MAX_FILE_SIZE:
        raise AppException(
            INVALID_FILE_SIZE,
            "File is empty or too large",
            status.HTTP_400_BAD_REQUEST,
        )

    if declared_file_size is not None and len(data) != declared_file_size:
        raise AppException(
            INVALID_FILE_SIZE,
            "Uploaded file size does not match the requested file size",
            status.HTTP_400_BAD_REQUEST,
        )

    expected_format = MIME_TO_PIL_FORMAT.get(declared_mime_type)
    if declared_mime_type not in ALLOWED_MIME_TYPES or expected_format is None:
        raise AppException(
            INVALID_IMAGE_FORMAT,
            f"Unsupported mime type '{declared_mime_type}'",
            status.HTTP_400_BAD_REQUEST,
        )

    try:
        Image.open(BytesIO(data)).verify()
        image = Image.open(BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppException(
            INVALID_IMAGE_CONTENT,
            "Uploaded file is not a valid image",
            status.HTTP_400_BAD_REQUEST,
        ) from exc

    image_format = (image.format or "").upper()
    if image_format != expected_format:
        raise AppException(
            IMAGE_METADATA_MISMATCH,
            "Uploaded image format does not match the declared MIME type",
            status.HTTP_400_BAD_REQUEST,
        )

    width, height = image.size
    if (
        width <= 0
        or height <= 0
        or width > MAX_IMAGE_DIMENSION
        or height > MAX_IMAGE_DIMENSION
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise AppException(
            IMAGE_METADATA_MISMATCH,
            "Image dimensions are invalid",
            status.HTTP_400_BAD_REQUEST,
        )

    if declared_width is not None and declared_height is not None:
        if width != declared_width or height != declared_height:
            raise AppException(
                IMAGE_METADATA_MISMATCH,
                "Uploaded image dimensions do not match the declared dimensions",
                status.HTTP_400_BAD_REQUEST,
            )

    if asset_type == "mask":
        if declared_mime_type != "image/png" or image_format != "PNG":
            raise AppException(
                INVALID_IMAGE_FORMAT,
                "Mask assets must be PNG images",
                status.HTTP_400_BAD_REQUEST,
            )
        if "A" not in image.getbands():
            raise AppException(
                INVALID_IMAGE_CONTENT,
                "Mask assets must include an alpha channel",
                status.HTTP_400_BAD_REQUEST,
            )

    checksum = hashlib.md5(data).hexdigest()
    if declared_checksum:
        expected_checksum = declared_checksum.strip().lower()
        if checksum != expected_checksum:
            raise AppException(
                IMAGE_METADATA_MISMATCH,
                "Uploaded image checksum does not match",
                status.HTTP_400_BAD_REQUEST,
            )

    return ValidatedImageInfo(
        mime_type=declared_mime_type,
        image_format=image_format,
        width=width,
        height=height,
        mode=image.mode,
        size_bytes=len(data),
        checksum=checksum,
    )
