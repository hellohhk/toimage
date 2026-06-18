from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

REDACTED_VALUE = "***REDACTED***"

SENSITIVE_KEY_MARKERS = frozenset({
    "access_key",
    "apikey",
    "api_key",
    "authorization",
    "credential",
    "jwt",
    "password",
    "passwd",
    "private_key",
    "secret",
    "service_account",
    "token",
})

SENSITIVE_EXACT_KEYS = frozenset({
    "admin_jwt_secret",
    "google_play_service_account_json",
    "ios_app_store_shared_secret",
    "openai_api_key",
    "r2_access_key_id",
    "r2_secret_access_key",
    "secret_key",
    "supabase_jwt_secret",
    "supabase_service_role_key",
    "user_jwt_secret",
})


def normalize_key(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(".", "_")


def is_sensitive_key(key: str) -> bool:
    normalized = normalize_key(key)
    if normalized in SENSITIVE_EXACT_KEYS:
        return True
    return any(marker in normalized for marker in SENSITIVE_KEY_MARKERS)


def redact_sensitive_data(value: Any, *, parent_key: str | None = None) -> Any:
    if parent_key and is_sensitive_key(parent_key):
        return REDACTED_VALUE

    if isinstance(value, Mapping):
        return {
            str(key): redact_sensitive_data(item, parent_key=str(key))
            for key, item in value.items()
        }

    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [redact_sensitive_data(item) for item in value]

    return value