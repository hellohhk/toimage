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


def normalize_grsai_base_url(base_url: str | None) -> str:
    value = (base_url or "").strip()
    if not value:
        return ""

    endpoint_suffix = "/v1/api/generate"
    parts = urlsplit(value)
    if parts.scheme in {"http", "https"} and parts.netloc:
        path = parts.path.rstrip("/")
        if path.lower().endswith(endpoint_suffix):
            path = path[: -len(endpoint_suffix)].rstrip("/")
        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))

    value = value.rstrip("/")
    if value.lower().endswith(endpoint_suffix):
        value = value[: -len(endpoint_suffix)].rstrip("/")
    return value
