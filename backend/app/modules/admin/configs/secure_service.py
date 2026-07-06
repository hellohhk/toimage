from __future__ import annotations

from fastapi import Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.configs.encryption import (
    CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED,
    decrypt_config_value,
    encrypt_config_value,
    has_config_encryption_key,
)
from app.modules.admin.configs.secure_schemas import (
    ImageModelInternalConfig,
    ImageModelSecureConfigResponse,
    ImageModelSecureConfigUpdateRequest,
    SecureConfigTestResponse,
    SmtpInternalConfig,
    SmtpSecureConfigResponse,
    SmtpSecureConfigUpdateRequest,
    ZpayInternalConfig,
    ZpaySecureConfigResponse,
    ZpaySecureConfigUpdateRequest,
)
from app.modules.admin.configs.url_utils import normalize_grsai_base_url, normalize_openai_compatible_base_url
from app.modules.admin.models import AdminUser, AppConfig
from app.modules.auth.security import generate_code

SMTP_CONFIG_KEY = "smtp"
IMAGE_MODEL_CONFIG_KEY = "image_model"
ZPAY_CONFIG_KEY = "zpay"

SMTP_DEFAULTS = {
    "enabled": False,
    "host": "",
    "port": 465,
    "username": "",
    "password_configured": False,
    "password_masked": "",
    "from_email": "",
    "from_name": "AI Image App",
    "use_tls": False,
    "use_ssl": True,
    "timeout_seconds": 10,
    "code_subject": "Your verification code",
    "code_template": "Your verification code is {code}. It is valid for {minutes} minutes.",
}

IMAGE_MODEL_DEFAULTS = {
    "enabled": False,
    "provider": "openai_compatible",
    "base_url": "",
    "api_key_configured": False,
    "api_key_masked": "",
    "model": "gpt-image-2",
    "timeout_seconds": 240,
    "backup_image_model_enabled": False,
    "backup_image_model_base_url": "https://grsaiapi.com",
    "backup_image_model_api_key_configured": False,
    "backup_image_model_api_key_masked": "",
    "backup_image_model_name": "gpt-image-2",
    "backup_image_model_reply_type": "json",
}

ZPAY_DEFAULTS = {
    "enabled": False,
    "gateway_url": "https://zpayz.cn",
    "site_name": "SuiXin Image",
    "pid": "",
    "cid": "",
    "alipay_cid": "",
    "wxpay_cid": "",
    "key_configured": False,
    "key_masked": "",
    "sign_type": "MD5",
    "submit_path": "/submit.php",
    "mapi_path": "/mapi.php",
    "api_path": "/api.php",
    "supported_pay_types": ["alipay", "wxpay"],
    "notify_url": "",
    "return_url": "",
}


def _default_smtp_internal() -> SmtpInternalConfig:
    return SmtpInternalConfig(
        enabled=False,
        host="",
        port=465,
        username="",
        password="",
        from_email="",
        from_name="AI Image App",
        use_tls=False,
        use_ssl=True,
        timeout_seconds=10,
        code_subject="Your verification code",
        code_template="Your verification code is {code}. It is valid for {minutes} minutes.",
    )


def _default_image_model_internal() -> ImageModelInternalConfig:
    return ImageModelInternalConfig(
        enabled=False,
        provider="openai_compatible",
        base_url="",
        api_key="",
        model="gpt-image-2",
        timeout_seconds=240,
        backup_image_model_enabled=False,
        backup_image_model_base_url="https://grsaiapi.com",
        backup_image_model_api_key="",
        backup_image_model_name="gpt-image-2",
        backup_image_model_reply_type="json",
    )


def _default_zpay_internal() -> ZpayInternalConfig:
    return ZpayInternalConfig(
        enabled=False,
        gateway_url="https://zpayz.cn",
        site_name="SuiXin Image",
        pid="",
        cid="",
        alipay_cid="",
        wxpay_cid="",
        key="",
        sign_type="MD5",
        submit_path="/submit.php",
        mapi_path="/mapi.php",
        api_path="/api.php",
        supported_pay_types=["alipay", "wxpay"],
        notify_url="",
        return_url="",
    )


class AdminSecureConfigService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_smtp(self) -> SmtpSecureConfigResponse:
        config = await self._get_config(SMTP_CONFIG_KEY)
        return self._smtp_response(config)

    async def update_smtp(
        self,
        *,
        data: SmtpSecureConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> SmtpSecureConfigResponse:
        config = await self._get_config(SMTP_CONFIG_KEY)
        before = self._smtp_response(config).model_dump()
        payload = self._build_smtp_payload(config, data)
        stored = await self._upsert_config(
            existing=config,
            key=SMTP_CONFIG_KEY,
            payload=payload,
            admin=admin,
        )
        after = self._smtp_response(stored).model_dump()
        await self._log_secure_action(
            admin=admin,
            action="secure_config.smtp.update",
            request=request,
            before=before,
            after=after,
        )
        return self._smtp_response(stored)

    async def get_image_model(self) -> ImageModelSecureConfigResponse:
        config = await self._get_config(IMAGE_MODEL_CONFIG_KEY)
        return self._image_model_response(config)

    async def update_image_model(
        self,
        *,
        data: ImageModelSecureConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> ImageModelSecureConfigResponse:
        config = await self._get_config(IMAGE_MODEL_CONFIG_KEY)
        before = self._image_model_response(config).model_dump()
        payload = self._build_image_model_payload(config, data)
        stored = await self._upsert_config(
            existing=config,
            key=IMAGE_MODEL_CONFIG_KEY,
            payload=payload,
            admin=admin,
        )
        after = self._image_model_response(stored).model_dump()
        await self._log_secure_action(
            admin=admin,
            action="secure_config.image_model.update",
            request=request,
            before=before,
            after=after,
        )
        return self._image_model_response(stored)

    async def get_zpay(self) -> ZpaySecureConfigResponse:
        config = await self._get_config(ZPAY_CONFIG_KEY)
        return self._zpay_response(config)

    async def update_zpay(
        self,
        *,
        data: ZpaySecureConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> ZpaySecureConfigResponse:
        config = await self._get_config(ZPAY_CONFIG_KEY)
        before = self._zpay_response(config).model_dump()
        payload = self._build_zpay_payload(config, data)
        stored = await self._upsert_config(
            existing=config,
            key=ZPAY_CONFIG_KEY,
            payload=payload,
            admin=admin,
        )
        after = self._zpay_response(stored).model_dump()
        await self._log_secure_action(
            admin=admin,
            action="secure_config.zpay.update",
            request=request,
            before=before,
            after=after,
        )
        return self._zpay_response(stored)

    async def get_smtp_internal(self) -> SmtpInternalConfig:
        config = await self._get_config(SMTP_CONFIG_KEY)
        if config is None:
            return _default_smtp_internal()

        value = config.config_value or {}
        return SmtpInternalConfig(
            enabled=bool(value.get("enabled", False)),
            host=str(value.get("host", "")),
            port=int(value.get("port", 465)),
            username=str(value.get("username", "")),
            password=self._decrypt_or_empty(str(value.get("password_ciphertext", ""))),
            from_email=str(value.get("from_email", "")),
            from_name=str(value.get("from_name", "AI Image App")),
            use_tls=bool(value.get("use_tls", False)),
            use_ssl=bool(value.get("use_ssl", True)),
            timeout_seconds=int(value.get("timeout_seconds", 10)),
            code_subject=str(value.get("code_subject", "你的验证码")),
            code_template=str(value.get("code_template", "你的验证码是：{{code}}，{{minutes}} 分钟内有效。")),
        )

    async def get_image_model_internal(self) -> ImageModelInternalConfig:
        config = await self._get_config(IMAGE_MODEL_CONFIG_KEY)
        if config is None:
            return _default_image_model_internal()

        value = config.config_value or {}
        return ImageModelInternalConfig(
            enabled=bool(value.get("enabled", False)),
            provider=str(value.get("provider", "openai_compatible")),
            base_url=normalize_openai_compatible_base_url(str(value.get("base_url", ""))),
            api_key=self._decrypt_or_empty(str(value.get("api_key_ciphertext", ""))),
            model=str(value.get("model", "gpt-image-2")),
            timeout_seconds=int(value.get("timeout_seconds", 240)),
            backup_image_model_enabled=bool(value.get("backup_image_model_enabled", False)),
            backup_image_model_base_url=normalize_grsai_base_url(
                str(value.get("backup_image_model_base_url", "https://grsaiapi.com"))
            ),
            backup_image_model_api_key=self._decrypt_or_empty(
                str(value.get("backup_image_model_api_key_ciphertext", ""))
            ),
            backup_image_model_name=str(value.get("backup_image_model_name", "gpt-image-2")),
            backup_image_model_reply_type=str(value.get("backup_image_model_reply_type", "json")),
        )

    async def get_zpay_internal(self) -> ZpayInternalConfig:
        config = await self._get_config(ZPAY_CONFIG_KEY)
        if config is None:
            return _default_zpay_internal()

        value = config.config_value or {}
        return ZpayInternalConfig(
            enabled=bool(value.get("enabled", False)),
            gateway_url=str(value.get("gateway_url", "https://zpayz.cn")),
            site_name=str(value.get("site_name", "SuiXin Image")),
            pid=str(value.get("pid", "")),
            cid=str(value.get("cid", "")),
            alipay_cid=str(value.get("alipay_cid", "")),
            wxpay_cid=str(value.get("wxpay_cid", "")),
            key=self._decrypt_or_empty(str(value.get("key_ciphertext", ""))),
            sign_type=str(value.get("sign_type", "MD5")),
            submit_path=str(value.get("submit_path", "/submit.php")),
            mapi_path=str(value.get("mapi_path", "/mapi.php")),
            api_path=str(value.get("api_path", "/api.php")),
            supported_pay_types=self._supported_pay_types(value.get("supported_pay_types")),
            notify_url=str(value.get("notify_url", "")),
            return_url=str(value.get("return_url", "")),
        )

    async def _get_config(self, key: str) -> AppConfig | None:
        stmt = select(AppConfig).where(AppConfig.config_key == key)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _upsert_config(
        self,
        *,
        existing: AppConfig | None,
        key: str,
        payload: dict[str, object],
        admin: AdminUser,
    ) -> AppConfig:
        if existing is None:
            config = AppConfig(
                config_key=key,
                config_value=payload,
                description=None,
                updated_by=admin.id,
            )
            self.session.add(config)
        else:
            existing.config_value = payload
            existing.updated_by = admin.id
            config = existing

        await self.session.flush()
        await self.session.refresh(config)
        return config

    def _build_smtp_payload(
        self,
        existing: AppConfig | None,
        data: SmtpSecureConfigUpdateRequest,
    ) -> dict[str, object]:
        current = dict(existing.config_value or {}) if existing is not None else {}
        password_ciphertext = str(current.get("password_ciphertext", ""))
        password = (data.password or "").strip()
        if password:
            self._ensure_encryption_key()
            password_ciphertext = encrypt_config_value(password)
        elif existing is None:
            password_ciphertext = ""

        return {
            "enabled": data.enabled,
            "host": data.host,
            "port": data.port,
            "username": data.username,
            "password_ciphertext": password_ciphertext,
            "from_email": data.from_email,
            "from_name": data.from_name,
            "use_tls": data.use_tls,
            "use_ssl": data.use_ssl,
            "timeout_seconds": data.timeout_seconds,
            "code_subject": data.code_subject,
            "code_template": data.code_template,
        }

    def _build_image_model_payload(
        self,
        existing: AppConfig | None,
        data: ImageModelSecureConfigUpdateRequest,
    ) -> dict[str, object]:
        current = dict(existing.config_value or {}) if existing is not None else {}
        fields_set = data.model_fields_set
        api_key_ciphertext = str(current.get("api_key_ciphertext", ""))
        api_key = (data.api_key or "").strip()
        if api_key:
            self._ensure_encryption_key()
            api_key_ciphertext = encrypt_config_value(api_key)
        elif existing is None:
            api_key_ciphertext = ""

        backup_api_key_ciphertext = str(current.get("backup_image_model_api_key_ciphertext", ""))
        backup_api_key = (data.backup_image_model_api_key or "").strip()
        if data.backup_image_model_clear_api_key:
            backup_api_key_ciphertext = ""
        elif backup_api_key:
            self._ensure_encryption_key()
            backup_api_key_ciphertext = encrypt_config_value(backup_api_key)
        elif existing is None:
            backup_api_key_ciphertext = ""

        def value_or_current(field_name: str, default: object) -> object:
            if existing is None or field_name in fields_set:
                return getattr(data, field_name)
            return current.get(field_name, default)

        return {
            "enabled": data.enabled,
            "provider": data.provider,
            "base_url": normalize_openai_compatible_base_url(data.base_url),
            "api_key_ciphertext": api_key_ciphertext,
            "model": data.model,
            "timeout_seconds": data.timeout_seconds,
            "backup_image_model_enabled": bool(
                value_or_current("backup_image_model_enabled", False)
            ),
            "backup_image_model_base_url": normalize_grsai_base_url(
                str(value_or_current("backup_image_model_base_url", "https://grsaiapi.com"))
            ),
            "backup_image_model_api_key_ciphertext": backup_api_key_ciphertext,
            "backup_image_model_name": str(
                value_or_current("backup_image_model_name", "gpt-image-2")
            ),
            "backup_image_model_reply_type": str(
                value_or_current("backup_image_model_reply_type", "json")
            ),
        }

    def _build_zpay_payload(
        self,
        existing: AppConfig | None,
        data: ZpaySecureConfigUpdateRequest,
    ) -> dict[str, object]:
        current = dict(existing.config_value or {}) if existing is not None else {}
        key_ciphertext = str(current.get("key_ciphertext", ""))
        key = (data.key or "").strip()
        if key:
            self._ensure_encryption_key()
            key_ciphertext = encrypt_config_value(key)
        elif existing is None:
            key_ciphertext = ""

        return {
            "enabled": data.enabled,
            "gateway_url": data.gateway_url.rstrip("/"),
            "site_name": data.site_name.strip() or "SuiXin Image",
            "pid": data.pid,
            "cid": data.cid.strip(),
            "alipay_cid": data.alipay_cid.strip(),
            "wxpay_cid": data.wxpay_cid.strip(),
            "key_ciphertext": key_ciphertext,
            "sign_type": data.sign_type.upper(),
            "submit_path": self._normalise_path(data.submit_path),
            "mapi_path": self._normalise_path(data.mapi_path),
            "api_path": self._normalise_path(data.api_path),
            "supported_pay_types": self._supported_pay_types(data.supported_pay_types),
            "notify_url": data.notify_url,
            "return_url": data.return_url,
        }

    def _smtp_response(self, config: AppConfig | None) -> SmtpSecureConfigResponse:
        if config is None:
            return SmtpSecureConfigResponse(**SMTP_DEFAULTS)

        value = config.config_value or {}
        password_ciphertext = str(value.get("password_ciphertext", ""))
        return SmtpSecureConfigResponse(
            enabled=bool(value.get("enabled", False)),
            host=str(value.get("host", "")),
            port=int(value.get("port", 465)),
            username=str(value.get("username", "")),
            password_configured=bool(password_ciphertext),
            password_masked="已配置" if password_ciphertext else "",
            from_email=str(value.get("from_email", "")),
            from_name=str(value.get("from_name", "AI Image App")),
            use_tls=bool(value.get("use_tls", False)),
            use_ssl=bool(value.get("use_ssl", True)),
            timeout_seconds=int(value.get("timeout_seconds", 10)),
            code_subject=str(value.get("code_subject", "你的验证码")),
            code_template=str(value.get("code_template", "你的验证码是：{{code}}，{{minutes}} 分钟内有效。")),
        )

    def _image_model_response(self, config: AppConfig | None) -> ImageModelSecureConfigResponse:
        if config is None:
            return ImageModelSecureConfigResponse(**IMAGE_MODEL_DEFAULTS)

        value = config.config_value or {}
        api_key_ciphertext = str(value.get("api_key_ciphertext", ""))
        backup_api_key_ciphertext = str(value.get("backup_image_model_api_key_ciphertext", ""))
        return ImageModelSecureConfigResponse(
            enabled=bool(value.get("enabled", False)),
            provider=str(value.get("provider", "openai_compatible")),
            base_url=normalize_openai_compatible_base_url(str(value.get("base_url", ""))),
            api_key_configured=bool(api_key_ciphertext),
            api_key_masked=self._masked_api_key(api_key_ciphertext),
            model=str(value.get("model", "gpt-image-2")),
            timeout_seconds=int(value.get("timeout_seconds", 240)),
            backup_image_model_enabled=bool(value.get("backup_image_model_enabled", False)),
            backup_image_model_base_url=normalize_grsai_base_url(
                str(value.get("backup_image_model_base_url", "https://grsaiapi.com"))
            ),
            backup_image_model_api_key_configured=bool(backup_api_key_ciphertext),
            backup_image_model_api_key_masked=self._masked_api_key(backup_api_key_ciphertext),
            backup_image_model_name=str(value.get("backup_image_model_name", "gpt-image-2")),
            backup_image_model_reply_type=str(value.get("backup_image_model_reply_type", "json")),
        )

    def _zpay_response(self, config: AppConfig | None) -> ZpaySecureConfigResponse:
        if config is None:
            return ZpaySecureConfigResponse(**ZPAY_DEFAULTS)

        value = config.config_value or {}
        key_ciphertext = str(value.get("key_ciphertext", ""))
        return ZpaySecureConfigResponse(
            enabled=bool(value.get("enabled", False)),
            gateway_url=str(value.get("gateway_url", "https://zpayz.cn")),
            site_name=str(value.get("site_name", "SuiXin Image")),
            pid=str(value.get("pid", "")),
            cid=str(value.get("cid", "")),
            alipay_cid=str(value.get("alipay_cid", "")),
            wxpay_cid=str(value.get("wxpay_cid", "")),
            key_configured=bool(key_ciphertext),
            key_masked=self._masked_api_key(key_ciphertext),
            sign_type=str(value.get("sign_type", "MD5")),
            submit_path=str(value.get("submit_path", "/submit.php")),
            mapi_path=str(value.get("mapi_path", "/mapi.php")),
            api_path=str(value.get("api_path", "/api.php")),
            supported_pay_types=self._supported_pay_types(value.get("supported_pay_types")),
            notify_url=str(value.get("notify_url", "")),
            return_url=str(value.get("return_url", "")),
        )

    def _masked_api_key(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        try:
            secret = self._decrypt_or_empty(ciphertext)
        except AppException:
            return "configured"
        if not secret:
            return "configured"
        if secret.startswith("sk-"):
            suffix = secret[-4:] if len(secret) >= 4 else secret
            return f"sk-****{suffix}"
        if len(secret) <= 4:
            return "****"
        return f"****{secret[-4:]}"

    def _decrypt_or_empty(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        return decrypt_config_value(ciphertext)

    @staticmethod
    def _normalise_path(path: str) -> str:
        cleaned = path.strip() or "/"
        return cleaned if cleaned.startswith("/") else f"/{cleaned}"

    @staticmethod
    def _supported_pay_types(value: object) -> list[str]:
        if not isinstance(value, list):
            return ["alipay", "wxpay"]
        result = []
        for item in value:
            text = str(item).strip()
            if text and text not in result:
                result.append(text)
        return result or ["alipay", "wxpay"]

    async def test_smtp(self, *, to_email: str) -> SecureConfigTestResponse:
        from app.modules.admin.configs.secure_mail import SmtpMailer, SmtpRuntimeConfig

        runtime = await self.get_smtp_internal()
        mailer = SmtpMailer(SmtpRuntimeConfig.from_internal(runtime))
        mailer.send_verification_code(
            to_email=to_email,
            code=generate_code(),
            minutes=10,
        )
        return SecureConfigTestResponse(ok=True)

    async def test_image_model(self) -> SecureConfigTestResponse:
        config = await self.get_image_model_internal()
        if not config.enabled:
            raise AppException("IMAGE_MODEL_DISABLED", "Image model config is disabled", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.base_url:
            raise AppException("IMAGE_MODEL_BASE_URL_MISSING", "Image model base URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.api_key:
            raise AppException("IMAGE_MODEL_API_KEY_MISSING", "Image model API key missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.model:
            raise AppException("IMAGE_MODEL_MISSING", "Image model name missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        return SecureConfigTestResponse(ok=True)

    async def test_zpay(self) -> SecureConfigTestResponse:
        config = await self.get_zpay_internal()
        if not config.enabled:
            raise AppException("ZPAY_DISABLED", "Zpay config is disabled", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.gateway_url:
            raise AppException("ZPAY_GATEWAY_URL_MISSING", "Zpay gateway URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.pid:
            raise AppException("ZPAY_PID_MISSING", "Zpay merchant pid missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.key:
            raise AppException("ZPAY_KEY_MISSING", "Zpay merchant key missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if config.sign_type.upper() != "MD5":
            raise AppException("ZPAY_SIGN_TYPE_UNSUPPORTED", "Only MD5 sign_type is supported", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.notify_url:
            raise AppException("ZPAY_NOTIFY_URL_MISSING", "Zpay notify URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not config.return_url:
            raise AppException("ZPAY_RETURN_URL_MISSING", "Zpay return URL missing", status.HTTP_500_INTERNAL_SERVER_ERROR)
        return SecureConfigTestResponse(ok=True)

    def _ensure_encryption_key(self) -> None:
        if not has_config_encryption_key():
            raise AppException(
                CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED,
                "CONFIG_ENCRYPTION_KEY is required to save secure config",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    async def _log_secure_action(
        self,
        *,
        admin: AdminUser,
        action: str,
        request: Request | None,
        before: dict[str, object],
        after: dict[str, object],
    ) -> None:
        changed_fields = self._changed_fields(before, after)
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="config",
            target_id=None,
            before_data={"fields_changed": changed_fields},
            after_data={"fields_changed": changed_fields},
            metadata={"secure_config": True, "fields_changed": changed_fields},
            request=request,
        )

    @staticmethod
    def _changed_fields(before: dict[str, object], after: dict[str, object]) -> list[str]:
        fields: list[str] = []
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                fields.append(key)
        return fields
