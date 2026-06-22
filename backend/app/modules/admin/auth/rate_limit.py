"""Redis-backed rate limiting for Admin login."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import ADMIN_LOGIN_RATE_LIMITED, AppException
from app.core.logging import get_logger
from app.core.redis import get_redis

logger = get_logger(__name__)


@dataclass(slots=True)
class RateLimitDecision:
    limited: bool
    retry_after_seconds: int = 0


class AdminLoginRateLimiter:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def check_before_login(self, *, email: str, ip_address: str) -> None:
        await self._with_redis(
            self._check_before_login,
            email=self._normalize_email(email),
            ip_address=self._normalize_ip(ip_address),
        )

    async def record_failure(self, *, email: str, ip_address: str) -> None:
        await self._with_redis(
            self._record_failure,
            email=self._normalize_email(email),
            ip_address=self._normalize_ip(ip_address),
        )

    async def record_success(self, *, email: str, ip_address: str) -> None:
        await self._with_redis(
            self._record_success,
            email=self._normalize_email(email),
            ip_address=self._normalize_ip(ip_address),
        )

    async def _check_before_login(self, redis, *, email: str, ip_address: str) -> None:
        ip_key = self._ip_attempt_key(ip_address)
        ip_lock_key = self._ip_lock_key(ip_address)
        email_lock_key = self._email_ip_lock_key(email, ip_address)

        await self._raise_if_locked(redis, ip_lock_key)
        await self._raise_if_locked(redis, email_lock_key)

        attempts = await self._increment_with_ttl(
            redis,
            ip_key,
            self.settings.admin_login_rate_limit_window_seconds,
        )
        if attempts > self.settings.admin_login_rate_limit_max_per_ip:
            await redis.set(ip_lock_key, "1", ex=self.settings.admin_login_lock_seconds)
            self._raise_limited(self.settings.admin_login_lock_seconds)

    async def _record_failure(self, redis, *, email: str, ip_address: str) -> None:
        failure_key = self._email_ip_failure_key(email, ip_address)
        lock_key = self._email_ip_lock_key(email, ip_address)
        failures = await self._increment_with_ttl(
            redis,
            failure_key,
            self.settings.admin_login_rate_limit_window_seconds,
        )
        if failures >= self.settings.admin_login_rate_limit_max_per_email_ip:
            await redis.set(lock_key, "1", ex=self.settings.admin_login_lock_seconds)
            self._raise_limited(self.settings.admin_login_lock_seconds)

    async def _record_success(self, redis, *, email: str, ip_address: str) -> None:
        await redis.delete(
            self._email_ip_failure_key(email, ip_address),
            self._email_ip_lock_key(email, ip_address),
        )

    async def _with_redis(self, callback, **kwargs) -> None:
        try:
            redis = await get_redis()
            await callback(redis, **kwargs)
        except AppException:
            raise
        except Exception as exc:
            env = self.settings.app_env.strip().lower()
            if env in {"production", "prod"}:
                raise AppException(
                    "ADMIN_LOGIN_RATE_LIMIT_UNAVAILABLE",
                    "Admin login rate limiter is unavailable",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from exc
            logger.warning(
                "admin_login_rate_limiter_unavailable",
                error_type=type(exc).__name__,
                error_message=str(exc),
            )

    async def _raise_if_locked(self, redis, key: str) -> None:
        if await redis.exists(key):
            ttl = int(await redis.ttl(key) or 0)
            self._raise_limited(max(ttl, 1))

    @staticmethod
    async def _increment_with_ttl(redis, key: str, ttl_seconds: int) -> int:
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, ttl_seconds)
        return count

    @staticmethod
    def _normalize_email(email: str) -> str:
        return email.strip().lower()

    @staticmethod
    def _normalize_ip(ip_address: str) -> str:
        return ip_address.strip() or "unknown"

    @staticmethod
    def _digest(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def _email_ip_failure_key(self, email: str, ip_address: str) -> str:
        return f"admin:login:fail:{self._digest(email)}:{self._digest(ip_address)}"

    def _email_ip_lock_key(self, email: str, ip_address: str) -> str:
        return f"admin:login:lock:email_ip:{self._digest(email)}:{self._digest(ip_address)}"

    def _ip_attempt_key(self, ip_address: str) -> str:
        return f"admin:login:attempt:ip:{self._digest(ip_address)}"

    def _ip_lock_key(self, ip_address: str) -> str:
        return f"admin:login:lock:ip:{self._digest(ip_address)}"

    @staticmethod
    def _raise_limited(retry_after_seconds: int) -> None:
        raise AppException(
            ADMIN_LOGIN_RATE_LIMITED,
            "Too many admin login attempts. Please try again later.",
            status.HTTP_429_TOO_MANY_REQUESTS,
            extra={"retry_after_seconds": retry_after_seconds},
        )
