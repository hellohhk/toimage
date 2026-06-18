from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit


def normalize_openai_compatible_base_url(base_url: str | None) -> str:
    value = (base_url or "").strip()
    if not value:
        return ""

    parts = urlsplit(value)
    if parts.scheme in {"http", "https"} and parts.netloc:
        path = parts.path.rstrip("/")
        if not path:
            path = "/v1"
        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))

    return value.rstrip("/")
