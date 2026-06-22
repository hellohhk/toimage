from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from PIL import Image

from app.core.config import Settings
from app.core.exceptions import ADMIN_LOGIN_RATE_LIMITED, AppException
from app.modules.admin.auth.rate_limit import AdminLoginRateLimiter
from app.modules.assets.validation import validate_uploaded_image_bytes


def _png_bytes(*, size=(32, 32), mode="RGBA") -> bytes:
    image = Image.new(mode, size, (255, 255, 255, 255) if mode == "RGBA" else (255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _valid_production_settings(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "prod-app-secret-123456",
        "admin_jwt_secret": "prod-admin-jwt-secret-123456",
        "user_jwt_secret": "prod-user-jwt-secret-123456",
        "config_encryption_key": "prod-config-encryption-key",
        "database_url": "postgresql+asyncpg://app:strong-db-pass@db.suixinimage.test:5432/image_app",
        "redis_url": "redis://redis.suixinimage.test:6379/0",
        "celery_broker_url": "redis://redis.suixinimage.test:6379/0",
        "celery_result_backend": "redis://redis.suixinimage.test:6379/0",
        "r2_account_id": "prod-r2-account",
        "r2_access_key_id": "prod-r2-access-key",
        "r2_secret_access_key": "prod-r2-secret-key",
        "r2_bucket": "image-app-prod",
        "r2_public_base_url": "https://cdn.suixinimage.test",
        "cors_origins": "https://web.suixinimage.test,https://admin.suixinimage.test",
        "api_public_base_url": "https://api.suixinimage.test",
    }
    values.update(overrides)
    return Settings(**values)


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        value = int(self.store.get(key, "0")) + 1
        self.store[key] = str(value)
        return value

    async def expire(self, key: str, ttl_seconds: int) -> bool:
        self.ttls[key] = ttl_seconds
        return True

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return True

    async def exists(self, key: str) -> int:
        return int(key in self.store)

    async def ttl(self, key: str) -> int:
        return self.ttls.get(key, -1)

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            if key in self.store:
                deleted += 1
            self.store.pop(key, None)
            self.ttls.pop(key, None)
        return deleted


def _limiter(**overrides) -> AdminLoginRateLimiter:
    limiter = AdminLoginRateLimiter()
    values = {
        "app_env": "testing",
        "admin_login_rate_limit_window_seconds": 900,
        "admin_login_rate_limit_max_per_ip": 20,
        "admin_login_rate_limit_max_per_email_ip": 5,
        "admin_login_lock_seconds": 900,
    }
    values.update(overrides)
    limiter.settings = SimpleNamespace(**values)
    return limiter


class TestUploadImageValidation:
    def test_mask_upload_requires_png_with_alpha(self):
        with pytest.raises(AppException) as exc_info:
            validate_uploaded_image_bytes(
                _png_bytes(mode="RGB"),
                declared_mime_type="image/png",
                asset_type="mask",
                declared_width=32,
                declared_height=32,
            )

        assert exc_info.value.code == "INVALID_IMAGE_CONTENT"

    def test_declared_mime_must_match_real_format(self):
        jpeg_buffer = BytesIO()
        Image.new("RGB", (32, 32), (255, 255, 255)).save(jpeg_buffer, format="JPEG")

        with pytest.raises(AppException) as exc_info:
            validate_uploaded_image_bytes(
                jpeg_buffer.getvalue(),
                declared_mime_type="image/png",
                asset_type="original",
                declared_width=32,
                declared_height=32,
            )

        assert exc_info.value.code == "IMAGE_METADATA_MISMATCH"

    def test_declared_dimensions_must_match_real_dimensions(self):
        with pytest.raises(AppException) as exc_info:
            validate_uploaded_image_bytes(
                _png_bytes(size=(32, 32)),
                declared_mime_type="image/png",
                asset_type="original",
                declared_width=64,
                declared_height=64,
            )

        assert exc_info.value.code == "IMAGE_METADATA_MISMATCH"


class TestAdminLoginRateLimiter:
    async def test_email_ip_failure_limit_returns_429(self):
        redis = FakeRedis()
        limiter = _limiter()

        with patch("app.modules.admin.auth.rate_limit.get_redis", AsyncMock(return_value=redis)):
            for _ in range(4):
                await limiter.record_failure(email="admin@example.com", ip_address="203.0.113.10")

            with pytest.raises(AppException) as exc_info:
                await limiter.record_failure(email="admin@example.com", ip_address="203.0.113.10")

        assert exc_info.value.status_code == 429
        assert exc_info.value.code == ADMIN_LOGIN_RATE_LIMITED
        assert exc_info.value.extra["retry_after_seconds"] == 900

    async def test_ip_attempt_limit_returns_429_on_next_attempt(self):
        redis = FakeRedis()
        limiter = _limiter(admin_login_rate_limit_max_per_ip=2)

        with patch("app.modules.admin.auth.rate_limit.get_redis", AsyncMock(return_value=redis)):
            await limiter.check_before_login(email="admin@example.com", ip_address="203.0.113.11")
            await limiter.check_before_login(email="admin@example.com", ip_address="203.0.113.11")

            with pytest.raises(AppException) as exc_info:
                await limiter.check_before_login(email="admin@example.com", ip_address="203.0.113.11")

        assert exc_info.value.status_code == 429
        assert exc_info.value.code == ADMIN_LOGIN_RATE_LIMITED

    async def test_success_clears_email_ip_failures(self):
        redis = FakeRedis()
        limiter = _limiter()

        with patch("app.modules.admin.auth.rate_limit.get_redis", AsyncMock(return_value=redis)):
            for _ in range(4):
                await limiter.record_failure(email="admin@example.com", ip_address="203.0.113.12")
            await limiter.record_success(email="admin@example.com", ip_address="203.0.113.12")
            for _ in range(4):
                await limiter.record_failure(email="admin@example.com", ip_address="203.0.113.12")

        failure_key = limiter._email_ip_failure_key("admin@example.com", "203.0.113.12")
        assert redis.store[failure_key] == "4"

    async def test_production_redis_failure_fails_closed(self):
        limiter = _limiter(app_env="production")

        with patch("app.modules.admin.auth.rate_limit.get_redis", AsyncMock(side_effect=RuntimeError("down"))):
            with pytest.raises(AppException) as exc_info:
                await limiter.check_before_login(email="admin@example.com", ip_address="203.0.113.13")

        assert exc_info.value.status_code == 503
        assert exc_info.value.code == "ADMIN_LOGIN_RATE_LIMIT_UNAVAILABLE"

    async def test_testing_redis_failure_fails_open(self):
        limiter = _limiter(app_env="testing")

        with patch("app.modules.admin.auth.rate_limit.get_redis", AsyncMock(side_effect=RuntimeError("down"))):
            await limiter.check_before_login(email="admin@example.com", ip_address="203.0.113.14")


class TestProductionConfigValidation:
    def test_valid_production_config_passes(self):
        settings = _valid_production_settings()

        assert settings.app_env == "production"

    def test_production_requires_api_public_base_url(self):
        with pytest.raises(ValueError, match="API_PUBLIC_BASE_URL"):
            _valid_production_settings(api_public_base_url="")

    def test_production_rejects_localhost_cors_origin(self):
        with pytest.raises(ValueError, match="CORS_ORIGINS"):
            _valid_production_settings(cors_origins="https://localhost")

    def test_production_rejects_http_public_base_url(self):
        with pytest.raises(ValueError, match="API_PUBLIC_BASE_URL"):
            _valid_production_settings(api_public_base_url="http://api.suixinimage.test")

    def test_production_rejects_placeholder_r2_url(self):
        with pytest.raises(ValueError, match="R2_PUBLIC_BASE_URL"):
            _valid_production_settings(r2_public_base_url="https://cdn.yourdomain.com")
