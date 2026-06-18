from io import BytesIO
from typing import Tuple, Optional
from PIL import Image
import hashlib


def validate_image_format(content: bytes, allowed_formats: list[str] = None) -> bool:
    """Validate that the content is a valid image in the allowed formats."""
    if allowed_formats is None:
        allowed_formats = ["PNG", "JPEG", "WEBP"]

    try:
        img = Image.open(BytesIO(content))
        return img.format in allowed_formats
    except Exception:
        return False


def get_image_info(content: bytes) -> dict:
    """Get image metadata: format, size, mode."""
    img = Image.open(BytesIO(content))
    return {
        "format": img.format,
        "width": img.width,
        "height": img.height,
        "mode": img.mode,
        "size_bytes": len(content),
    }


def resize_image(content: bytes, max_width: int, max_height: int) -> bytes:
    """Resize image to fit within max dimensions, maintaining aspect ratio."""
    img = Image.open(BytesIO(content))
    img.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
    output = BytesIO()
    img.save(output, format=img.format or "PNG")
    return output.getvalue()


def generate_thumbnail(content: bytes, size: Tuple[int, int] = (256, 256)) -> bytes:
    """Generate a thumbnail from image content."""
    img = Image.open(BytesIO(content))
    img.thumbnail(size, Image.Resampling.LANCZOS)
    output = BytesIO()
    img.save(output, format="PNG")
    return output.getvalue()


def calculate_md5(content: bytes) -> str:
    """Calculate MD5 checksum of content."""
    return hashlib.md5(content).hexdigest()


def validate_image_dimensions(width: int, height: int, max_pixels: int = 4096 * 4096) -> bool:
    """Validate image dimensions are within acceptable range."""
    return 0 < width <= 4096 and 0 < height <= 4096 and width * height <= max_pixels


def compress_image(content: bytes, quality: int = 85, max_size_kb: int = 5120) -> bytes:
    """Compress image if it exceeds max_size_kb."""
    if len(content) <= max_size_kb * 1024:
        return content

    img = Image.open(BytesIO(content))
    output = BytesIO()
    img.save(output, format=img.format or "JPEG", quality=quality, optimize=True)
    return output.getvalue()
