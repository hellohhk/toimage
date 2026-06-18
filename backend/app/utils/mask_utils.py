from io import BytesIO
from typing import Tuple, Optional
from PIL import Image
import numpy as np


def validate_mask(mask_content: bytes, original_width: int, original_height: int) -> bool:
    """Validate that a mask image matches the original image dimensions and is in RGBA mode."""
    try:
        mask = Image.open(BytesIO(mask_content))
        if mask.mode not in ("L", "LA", "RGBA"):
            return False
        return mask.size == (original_width, original_height)
    except Exception:
        return False


def create_mask_from_stroke(
    original_width: int,
    original_height: int,
    strokes: list[dict],
) -> bytes:
    """
    Create a mask image from stroke data.

    Args:
        original_width: Width of the original image
        original_height: Height of the original image
        strokes: List of stroke dicts with keys: points, brush_size
                 Each point is [x, y] in normalized coordinates (0-1)

    Returns:
        PNG bytes of the RGBA mask image.
        Transparent areas = regions to edit
        Opaque areas = regions to preserve
    """
    img = Image.new("RGBA", (original_width, original_height), (0, 0, 0, 0))
    pixels = img.load()

    for stroke in strokes:
        points = stroke.get("points", [])
        brush_size = stroke.get("brush_size", 10)

        for i in range(len(points) - 1):
            x1, y1 = int(points[i][0] * original_width), int(points[i][1] * original_height)
            x2, y2 = int(points[i + 1][0] * original_width), int(points[i + 1][1] * original_height)
            draw_line(pixels, x1, y1, x2, y2, brush_size, original_width, original_height)

    output = BytesIO()
    img.save(output, format="PNG")
    return output.getvalue()


def draw_line(pixels, x1: int, y1: int, x2: int, y2: int, brush_size: int, width: int, height: int):
    """Draw an anti-aliased line on the pixel buffer."""
    dx = abs(x2 - x1)
    dy = abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    err = dx - dy

    radius = brush_size // 2
    while True:
        for dy_offset in range(-radius, radius + 1):
            for dx_offset in range(-radius, radius + 1):
                nx, ny = x1 + dx_offset, y1 + dy_offset
                if 0 <= nx < width and 0 <= ny < height:
                    dist = (dx_offset ** 2 + dy_offset ** 2) ** 0.5
                    alpha = max(0, min(255, int(255 * (1 - dist / radius)))) if radius > 0 else 255
                    if alpha > 0:
                        pixels[nx, ny] = (0, 0, 0, alpha)

        if x1 == x2 and y1 == y2:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x1 += sx
        if e2 < dx:
            err += dx
            y1 += sy


def invert_mask(mask_content: bytes) -> bytes:
    """Invert a mask: transparent becomes opaque and vice versa."""
    mask = Image.open(BytesIO(mask_content))
    if mask.mode == "L":
        inverted = mask.point(lambda p: 255 - p)
    elif mask.mode == "RGBA":
        r, g, b, a = mask.split()
        a_inverted = a.point(lambda p: 255 - p)
        inverted = Image.merge("RGBA", (r, g, b, a_inverted))
    elif mask.mode == "LA":
        l, a = mask.split()
        a_inverted = a.point(lambda p: 255 - p)
        inverted = Image.merge("LA", (l, a_inverted))
    else:
        inverted = mask

    output = BytesIO()
    inverted.save(output, format="PNG")
    return output.getvalue()


def get_mask_coverage(mask_content: bytes) -> float:
    """Calculate what percentage of the mask is transparent (editable area)."""
    mask = Image.open(BytesIO(mask_content))
    if mask.mode == "L":
        pixels = list(mask.getdata())
        total = len(pixels)
        editable = sum(1 for p in pixels if p > 0)
    elif mask.mode == "RGBA":
        pixels = list(mask.getdata())
        total = len(pixels)
        editable = sum(1 for p in pixels if p[3] > 0)
    elif mask.mode == "LA":
        pixels = list(mask.getdata())
        total = len(pixels)
        editable = sum(1 for p in pixels if p[1] > 0)
    else:
        return 0.0
    return editable / total if total > 0 else 0.0
