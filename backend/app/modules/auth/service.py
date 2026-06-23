from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppException, USER_BANNED, USER_DISABLED, USER_UNAUTHORIZED
from app.modules.auth.security import (
    create_user_access_token,
    generate_code,
    generate_refresh_token,
    hash_code,
    hash_password,
    hash_refresh_token,
    verify_code,
    verify_password,
)
from app.modules.admin.configs.service import AdminConfigService
from app.modules.admin.configs.secure_service import AdminSecureConfigService
from app.modules.admin.configs.secure_mail import SmtpMailer, SmtpRuntimeConfig
from app.modules.auth.sms import SmsProvider, get_sms_provider
from app.modules.users.models import LoginLog, RefreshToken, User, VerificationCode
from app.modules.users.schemas import AuthTokenResponse, UserAuthProfile
from app.repositories.billing import BillingRepository

VERIFICATION_CODE_RATE_LIMITED = "VERIFICATION_CODE_RATE_LIMITED"
VERIFICATION_CODE_INVALID = "VERIFICATION_CODE_INVALID"
VERIFICATION_CODE_EXPIRED = "VERIFICATION_CODE_EXPIRED"
VERIFICATION_CODE_TOO_MANY_ATTEMPTS = "VERIFICATION_CODE_TOO_MANY_ATTEMPTS"
EMAIL_ALREADY_EXISTS = "EMAIL_ALREADY_EXISTS"
PHONE_AUTH_DISABLED = "PHONE_AUTH_DISABLED"
INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
INVALID_CODE = "INVALID_CODE"
CODE_EXPIRED = "CODE_EXPIRED"
VERIFICATION_CODE_EMAIL_HOURLY_LIMIT = 5
VERIFICATION_CODE_IP_HOURLY_LIMIT = 20


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_user_profile(user: User) -> UserAuthProfile:
    return UserAuthProfile(
        id=user.id,
        email=user.email,
        phone=user.phone,
        nickname=user.nickname,
        avatar_url=user.avatar_url,
        status=user.status,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@dataclass(frozen=True)
class IssuedTokenPair:
    access_token: str
    refresh_token: str
    refresh_token_record: RefreshToken


class AuthService:
    def __init__(self, session: AsyncSession, sms_provider: SmsProvider | None = None) -> None:
        self.session = session
        self.sms_provider = sms_provider or get_sms_provider()

    async def send_email_code(
        self,
        *,
        email: str,
        purpose: str,
        created_ip: str | None = None,
    ) -> None:
        normalized_email = email.strip().lower()
        if purpose == "register":
            existing = await self.get_user_by_email(normalized_email)
            if existing is not None:
                raise AppException(EMAIL_ALREADY_EXISTS, "Email is already registered", status.HTTP_409_CONFLICT)
        elif purpose == "login":
            existing = await self.get_user_by_email(normalized_email)
            if existing is None:
                raise AppException(INVALID_CREDENTIALS, "Invalid credentials", status.HTTP_401_UNAUTHORIZED)

        await self.create_verification_code(
            target=normalized_email,
            target_type="email",
            purpose=purpose,
            created_ip=created_ip,
        )

    async def register_email_code(
        self,
        *,
        email: str,
        code: str,
        password: str,
        nickname: str | None = None,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        normalized_email = email.strip().lower()
        existing = await self.get_user_by_email(normalized_email)
        if existing is not None:
            raise AppException(EMAIL_ALREADY_EXISTS, "Email is already registered", status.HTTP_409_CONFLICT)

        await self.consume_verification_code(
            target=normalized_email,
            target_type="email",
            purpose="register",
            code=code,
        )

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            nickname=nickname,
            status="active",
            email_verified=True,
        )
        self.session.add(user)
        await self.session.flush()
        await self._initialize_new_user_wallet(user.id)
        user.last_login_at = utc_now()
        await self.session.flush()
        await self.log_login(
            login_type="register_email_code",
            success=True,
            user_id=user.id,
            identifier=normalized_email,
            ip_address=created_ip,
            user_agent=user_agent,
        )
        await self.session.refresh(user)
        return await self.build_auth_response(
            user,
            created_ip=created_ip,
            user_agent=user_agent,
        )

    async def login_email(
        self,
        *,
        email: str,
        password: str,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        normalized_email = email.strip().lower()
        user = await self.get_user_by_email(normalized_email)
        if user is None or not user.password_hash or not verify_password(password, user.password_hash):
            await self.log_login(
                login_type="email_password",
                success=False,
                identifier=normalized_email,
                failure_reason="invalid_credentials",
                ip_address=created_ip,
                user_agent=user_agent,
            )
            raise AppException(INVALID_CREDENTIALS, "邮箱或密码错误", status.HTTP_401_UNAUTHORIZED)

        try:
            self.ensure_user_can_authenticate(user)
        except AppException as exc:
            await self.log_login(
                login_type="email_password",
                success=False,
                user_id=user.id,
                identifier=normalized_email,
                failure_reason=exc.code,
                ip_address=created_ip,
                user_agent=user_agent,
            )
            raise

        user.last_login_at = utc_now()
        await self.session.flush()
        await self.log_login(
            login_type="email_password",
            success=True,
            user_id=user.id,
            identifier=normalized_email,
            ip_address=created_ip,
            user_agent=user_agent,
        )
        await self.session.refresh(user)
        return await self.build_auth_response(
            user,
            created_ip=created_ip,
            user_agent=user_agent,
        )

    async def login_email_code(
        self,
        *,
        email: str,
        code: str,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        normalized_email = email.strip().lower()
        user = await self.get_user_by_email(normalized_email)
        if user is None:
            await self.log_login(
                login_type="email_code",
                success=False,
                identifier=normalized_email,
                failure_reason="invalid_credentials",
                ip_address=created_ip,
                user_agent=user_agent,
            )
            raise AppException(INVALID_CREDENTIALS, "Invalid credentials", status.HTTP_401_UNAUTHORIZED)

        try:
            self.ensure_user_can_authenticate(user)
            await self.consume_verification_code(
                target=normalized_email,
                target_type="email",
                purpose="login",
                code=code,
            )
        except AppException as exc:
            await self.log_login(
                login_type="email_code",
                success=False,
                user_id=user.id,
                identifier=normalized_email,
                failure_reason=exc.code,
                ip_address=created_ip,
                user_agent=user_agent,
            )
            raise

        user.email_verified = True
        user.last_login_at = utc_now()
        await self.session.flush()
        await self.log_login(
            login_type="email_code",
            success=True,
            user_id=user.id,
            identifier=normalized_email,
            ip_address=created_ip,
            user_agent=user_agent,
        )
        await self.session.refresh(user)
        return await self.build_auth_response(
            user,
            created_ip=created_ip,
            user_agent=user_agent,
        )

    async def send_phone_code(
        self,
        *,
        phone: str,
        purpose: str,
        created_ip: str | None = None,
    ) -> None:
        raise AppException(PHONE_AUTH_DISABLED, "手机号登录已停用", status.HTTP_410_GONE)

    async def login_phone(
        self,
        *,
        phone: str,
        code: str,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        raise AppException(PHONE_AUTH_DISABLED, "手机号登录已停用", status.HTTP_410_GONE)

    async def refresh_login(
        self,
        *,
        refresh_token: str,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        record: RefreshToken | None = None
        try:
            record = await self.validate_refresh_token(refresh_token)
            user = await self.session.get(User, record.user_id)
            if user is None:
                record.revoked_at = utc_now()
                await self.session.flush()
                raise AppException(USER_UNAUTHORIZED, "User not found", status.HTTP_401_UNAUTHORIZED)
            self.ensure_user_can_authenticate(user)
            record.revoked_at = utc_now()
            await self.session.flush()
            response = await self.build_auth_response(
                user,
                created_ip=created_ip,
                user_agent=user_agent,
            )
            await self.log_login(
                login_type="refresh_token",
                success=True,
                user_id=user.id,
                ip_address=created_ip,
                user_agent=user_agent,
            )
            return response
        except AppException as exc:
            await self.log_login(
                login_type="refresh_token",
                success=False,
                user_id=record.user_id if record is not None else None,
                failure_reason=exc.code,
                ip_address=created_ip,
                user_agent=user_agent,
            )
            raise

    async def get_user_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_by_phone(self, phone: str) -> User | None:
        stmt = select(User).where(User.phone == phone.strip()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _initialize_new_user_wallet(self, user_id: uuid.UUID) -> None:
        billing = BillingRepository(self.session)
        wallet = await billing.create_wallet_if_not_exists(user_id)
        initial_credits = await AdminConfigService(self.session).get_account_creation_initial_credits()
        if initial_credits > 0:
            wallet.balance += initial_credits
            await billing._record_transaction(
                user_id=user_id,
                wallet_id=wallet.id,
                tx_type="admin_adjust",
                amount=initial_credits,
                balance_after=wallet.balance,
                description="New user initial credits",
                idempotency_key=f"new_user_initial_credits:{user_id}",
            )
            await self.session.flush()

    async def create_token_pair(
        self,
        user: User,
        *,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedTokenPair:
        settings = get_settings()
        refresh_token = generate_refresh_token()
        refresh_record = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_token),
            expires_at=utc_now() + timedelta(days=settings.user_refresh_token_expire_days),
            created_ip=created_ip,
            user_agent=user_agent,
        )
        self.session.add(refresh_record)
        await self.session.flush()
        return IssuedTokenPair(
            access_token=create_user_access_token(user),
            refresh_token=refresh_token,
            refresh_token_record=refresh_record,
        )

    async def build_auth_response(
        self,
        user: User,
        *,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        token_pair = await self.create_token_pair(
            user,
            created_ip=created_ip,
            user_agent=user_agent,
        )
        return AuthTokenResponse(
            access_token=token_pair.access_token,
            refresh_token=token_pair.refresh_token,
            user=build_user_profile(user),
        )

    async def get_refresh_token_record(self, refresh_token: str) -> RefreshToken | None:
        token_hash = hash_refresh_token(refresh_token)
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def validate_refresh_token(self, refresh_token: str) -> RefreshToken:
        record = await self.get_refresh_token_record(refresh_token)
        now = utc_now()
        if record is None:
            raise AppException(USER_UNAUTHORIZED, "Invalid refresh token", status.HTTP_401_UNAUTHORIZED)
        if record.revoked_at is not None:
            raise AppException(USER_UNAUTHORIZED, "Refresh token has been revoked", status.HTTP_401_UNAUTHORIZED)
        if record.expires_at <= now:
            raise AppException(USER_UNAUTHORIZED, "Refresh token has expired", status.HTTP_401_UNAUTHORIZED)
        return record

    async def revoke_refresh_token(self, refresh_token: str) -> bool:
        record = await self.get_refresh_token_record(refresh_token)
        if record is None:
            return False
        if record.revoked_at is None:
            record.revoked_at = utc_now()
            await self.session.flush()
        return True

    async def rotate_refresh_token(
        self,
        refresh_token: str,
        *,
        created_ip: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        record = await self.validate_refresh_token(refresh_token)
        user = await self.session.get(User, record.user_id)
        if user is None:
            record.revoked_at = utc_now()
            await self.session.flush()
            raise AppException(USER_UNAUTHORIZED, "User not found", status.HTTP_401_UNAUTHORIZED)

        self.ensure_user_can_authenticate(user)
        record.revoked_at = utc_now()
        await self.session.flush()
        return await self.build_auth_response(
            user,
            created_ip=created_ip,
            user_agent=user_agent,
        )

    def ensure_user_can_authenticate(self, user: User) -> None:
        if user.status == "disabled":
            raise AppException(USER_DISABLED, "User is disabled", status.HTTP_403_FORBIDDEN)
        if user.status == "banned":
            raise AppException(USER_BANNED, "User is banned", status.HTTP_403_FORBIDDEN)
        if user.status == "deleted":
            raise AppException(USER_UNAUTHORIZED, "User not found", status.HTTP_401_UNAUTHORIZED)

    async def create_verification_code(
        self,
        *,
        target: str,
        target_type: str,
        purpose: str,
        created_ip: str | None = None,
    ) -> VerificationCode:
        settings = get_settings()
        normalized_target = target.strip().lower() if target_type == "email" else target.strip()
        await self._ensure_code_resend_allowed(
            target=normalized_target,
            target_type=target_type,
            purpose=purpose,
        )
        await self._ensure_target_hourly_send_limit_allowed(
            target=normalized_target,
            target_type=target_type,
            purpose=purpose,
        )
        await self._ensure_ip_send_limit_allowed(created_ip)

        code = generate_code()
        record = VerificationCode(
            target=normalized_target,
            target_type=target_type,
            code_hash=hash_code(code),
            purpose=purpose,
            expires_at=utc_now() + timedelta(minutes=settings.sms_code_expire_minutes),
            created_ip=created_ip,
        )
        self.session.add(record)
        await self.session.flush()

        if target_type == "phone":
            await self.sms_provider.send_code(normalized_target, code, purpose)
        if target_type == "email":
            await self._send_email_verification_code(
                email=normalized_target,
                code=code,
                purpose=purpose,
            )
        return record

    async def consume_verification_code(
        self,
        *,
        target: str,
        target_type: str,
        purpose: str,
        code: str,
    ) -> VerificationCode:
        normalized_target = target.strip().lower() if target_type == "email" else target.strip()
        record = await self._get_latest_usable_code(
            target=normalized_target,
            target_type=target_type,
            purpose=purpose,
        )
        now = utc_now()
        if record is None:
            raise AppException(VERIFICATION_CODE_INVALID, "Invalid verification code", status.HTTP_400_BAD_REQUEST)
        if record.expires_at <= now:
            raise AppException(VERIFICATION_CODE_EXPIRED, "Verification code has expired", status.HTTP_400_BAD_REQUEST)
        if record.attempts >= 5:
            raise AppException(
                VERIFICATION_CODE_TOO_MANY_ATTEMPTS,
                "Too many verification attempts",
                status.HTTP_400_BAD_REQUEST,
            )
        if not verify_code(code, record.code_hash):
            record.attempts += 1
            await self.session.flush()
            if record.attempts >= 5:
                raise AppException(
                    VERIFICATION_CODE_TOO_MANY_ATTEMPTS,
                    "Too many verification attempts",
                    status.HTTP_400_BAD_REQUEST,
                )
            raise AppException(VERIFICATION_CODE_INVALID, "Invalid verification code", status.HTTP_400_BAD_REQUEST)

        record.consumed_at = now
        await self.session.flush()
        return record

    async def _consume_phone_login_code(self, *, phone: str, code: str) -> VerificationCode:
        first_error: AppException | None = None
        for purpose in ("login", "register"):
            try:
                return await self.consume_verification_code(
                    target=phone,
                    target_type="phone",
                    purpose=purpose,
                    code=code,
                )
            except AppException as exc:
                if exc.code in {VERIFICATION_CODE_INVALID, VERIFICATION_CODE_EXPIRED}:
                    first_error = first_error or exc
                    continue
                raise
        if first_error is not None:
            raise first_error
        raise AppException(VERIFICATION_CODE_INVALID, "Invalid verification code", status.HTTP_400_BAD_REQUEST)

    async def _ensure_code_resend_allowed(
        self,
        *,
        target: str,
        target_type: str,
        purpose: str,
    ) -> None:
        settings = get_settings()
        threshold = utc_now() - timedelta(seconds=settings.sms_code_resend_interval_seconds)
        stmt = (
            select(VerificationCode.id)
            .where(
                VerificationCode.target == target,
                VerificationCode.target_type == target_type,
                VerificationCode.created_at >= threshold,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise AppException(
                VERIFICATION_CODE_RATE_LIMITED,
                "Verification code was sent too recently",
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

    async def _ensure_target_hourly_send_limit_allowed(
        self,
        *,
        target: str,
        target_type: str,
        purpose: str,
    ) -> None:
        if target_type != "email":
            return
        threshold = utc_now() - timedelta(hours=1)
        stmt = (
            select(func.count())
            .select_from(VerificationCode)
            .where(
                VerificationCode.target == target,
                VerificationCode.target_type == target_type,
                VerificationCode.created_at >= threshold,
            )
        )
        result = await self.session.execute(stmt)
        send_count = int(result.scalar() or 0)
        if send_count >= VERIFICATION_CODE_EMAIL_HOURLY_LIMIT:
            raise AppException(
                VERIFICATION_CODE_RATE_LIMITED,
                "Too many verification codes requested for this email",
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

    async def _ensure_ip_send_limit_allowed(self, created_ip: str | None) -> None:
        if not created_ip:
            return
        threshold = utc_now() - timedelta(hours=1)
        stmt = (
            select(func.count())
            .select_from(VerificationCode)
            .where(
                VerificationCode.created_ip == created_ip,
                VerificationCode.created_at >= threshold,
            )
        )
        result = await self.session.execute(stmt)
        send_count = int(result.scalar() or 0)
        if send_count >= VERIFICATION_CODE_IP_HOURLY_LIMIT:
            raise AppException(
                VERIFICATION_CODE_RATE_LIMITED,
                "Too many verification codes requested from this IP",
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

    async def _send_email_verification_code(
        self,
        *,
        email: str,
        code: str,
        purpose: str,
    ) -> None:
        settings = get_settings()
        runtime = await AdminSecureConfigService(self.session).get_smtp_internal()
        if not runtime.enabled:
            app_env = settings.app_env.strip().lower()
            if app_env in {"development", "dev"}:
                # Development-only fallback; never returned to clients.
                import logging

                logging.getLogger(__name__).info(
                    "Mock email verification code",
                    extra={"email": email, "purpose": purpose, "code": code},
                )
                return
            if app_env in {"test", "testing"}:
                return
            raise AppException("SMTP_NOT_CONFIGURED", "SMTP config is not configured", status.HTTP_500_INTERNAL_SERVER_ERROR)
        mailer = SmtpMailer(SmtpRuntimeConfig.from_internal(runtime))
        mailer.send_verification_code(
            to_email=email,
            code=code,
            minutes=settings.sms_code_expire_minutes,
        )

    async def _get_latest_usable_code(
        self,
        *,
        target: str,
        target_type: str,
        purpose: str,
    ) -> VerificationCode | None:
        now = utc_now()
        stmt = (
            select(VerificationCode)
            .where(
                VerificationCode.target == target,
                VerificationCode.target_type == target_type,
                VerificationCode.purpose == purpose,
                VerificationCode.consumed_at.is_(None),
                VerificationCode.expires_at > now,
            )
            .order_by(desc(VerificationCode.created_at))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def log_login(
        self,
        *,
        login_type: str,
        success: bool,
        user_id: uuid.UUID | None = None,
        identifier: str | None = None,
        failure_reason: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> LoginLog:
        log = LoginLog(
            user_id=user_id,
            login_type=login_type,
            identifier=identifier,
            success=success,
            failure_reason=failure_reason,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.session.add(log)
        await self.session.flush()
        return log
