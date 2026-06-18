from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException

CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED = "CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED"
CONFIG_DECRYPTION_FAILED = "CONFIG_DECRYPTION_FAILED"


def has_config_encryption_key() -> bool:
    return bool(get_settings().config_encryption_key.strip())


def _require_config_encryption_key() -> str:
    key = get_settings().config_encryption_key.strip()
    if not key:
        raise AppException(
            CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED,
            "CONFIG_ENCRYPTION_KEY is required to save secure config",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return key


@lru_cache(maxsize=16)
def _fernet_for_key(raw_key: str) -> Fernet:
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_config_value(plaintext: str) -> str:
    fernet = _fernet_for_key(_require_config_encryption_key())
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_config_value(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    fernet = _fernet_for_key(_require_config_encryption_key())
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise AppException(
            CONFIG_DECRYPTION_FAILED,
            "Secure config cannot be decrypted; check CONFIG_ENCRYPTION_KEY",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def mask_secret_tail(secret: str) -> str:
    if not secret:
        return ""
    suffix = secret[-4:] if len(secret) >= 4 else secret
    if secret.startswith("sk-"):
        return f"sk-****{suffix}"
    if len(secret) <= 4:
        return "****"
    return f"****{suffix}"