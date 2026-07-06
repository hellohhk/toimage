from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.modules.admin.configs.encryption import decrypt_config_value
from app.modules.admin.configs.secure_schemas import ImageModelInternalConfig, SmtpInternalConfig, ZpayInternalConfig
from app.modules.admin.configs.url_utils import normalize_grsai_base_url, normalize_openai_compatible_base_url
from app.modules.admin.models import AppConfig

SMTP_CONFIG_KEY = "smtp"
IMAGE_MODEL_CONFIG_KEY = "image_model"
ZPAY_CONFIG_KEY = "zpay"


def _load_config(session: Session, key: str) -> AppConfig | None:
    stmt = select(AppConfig).where(AppConfig.config_key == key)
    result = session.execute(stmt)
    return result.scalar_one_or_none()


def load_smtp_runtime_config() -> SmtpInternalConfig | None:
    with SessionLocal() as session:
        config = _load_config(session, SMTP_CONFIG_KEY)
        if config is None:
            return None
        value = config.config_value or {}
        password_ciphertext = str(value.get("password_ciphertext", ""))
        return SmtpInternalConfig(
            enabled=bool(value.get("enabled", False)),
            host=str(value.get("host", "")),
            port=int(value.get("port", 465)),
            username=str(value.get("username", "")),
            password=decrypt_config_value(password_ciphertext) if password_ciphertext else "",
            from_email=str(value.get("from_email", "")),
            from_name=str(value.get("from_name", "AI Image App")),
            use_tls=bool(value.get("use_tls", False)),
            use_ssl=bool(value.get("use_ssl", True)),
            timeout_seconds=int(value.get("timeout_seconds", 10)),
            code_subject=str(value.get("code_subject", "你的验证码")),
            code_template=str(value.get("code_template", "你的验证码是：{{code}}，{{minutes}} 分钟内有效。")),
        )


def load_image_model_runtime_config() -> ImageModelInternalConfig | None:
    with SessionLocal() as session:
        config = _load_config(session, IMAGE_MODEL_CONFIG_KEY)
        if config is None:
            return None
        value = config.config_value or {}
        api_key_ciphertext = str(value.get("api_key_ciphertext", ""))
        backup_api_key_ciphertext = str(value.get("backup_image_model_api_key_ciphertext", ""))
        return ImageModelInternalConfig(
            enabled=bool(value.get("enabled", False)),
            provider=str(value.get("provider", "openai_compatible")),
            base_url=normalize_openai_compatible_base_url(str(value.get("base_url", ""))),
            api_key=decrypt_config_value(api_key_ciphertext) if api_key_ciphertext else "",
            model=str(value.get("model", "gpt-image-2")),
            timeout_seconds=int(value.get("timeout_seconds", 240)),
            backup_image_model_enabled=bool(value.get("backup_image_model_enabled", False)),
            backup_image_model_base_url=normalize_grsai_base_url(
                str(value.get("backup_image_model_base_url", "https://grsaiapi.com"))
            ),
            backup_image_model_api_key=(
                decrypt_config_value(backup_api_key_ciphertext)
                if backup_api_key_ciphertext
                else ""
            ),
            backup_image_model_name=str(value.get("backup_image_model_name", "gpt-image-2")),
            backup_image_model_reply_type=str(value.get("backup_image_model_reply_type", "json")),
        )


def load_zpay_runtime_config() -> ZpayInternalConfig | None:
    with SessionLocal() as session:
        config = _load_config(session, ZPAY_CONFIG_KEY)
        if config is None:
            return None
        value = config.config_value or {}
        key_ciphertext = str(value.get("key_ciphertext", ""))
        supported_pay_types = value.get("supported_pay_types")
        if not isinstance(supported_pay_types, list):
            supported_pay_types = ["alipay", "wxpay"]
        return ZpayInternalConfig(
            enabled=bool(value.get("enabled", False)),
            gateway_url=str(value.get("gateway_url", "https://zpayz.cn")),
            site_name=str(value.get("site_name", "SuiXin Image")),
            pid=str(value.get("pid", "")),
            cid=str(value.get("cid", "")),
            alipay_cid=str(value.get("alipay_cid", "")),
            wxpay_cid=str(value.get("wxpay_cid", "")),
            key=decrypt_config_value(key_ciphertext) if key_ciphertext else "",
            sign_type=str(value.get("sign_type", "MD5")),
            submit_path=str(value.get("submit_path", "/submit.php")),
            mapi_path=str(value.get("mapi_path", "/mapi.php")),
            api_path=str(value.get("api_path", "/api.php")),
            supported_pay_types=[str(item) for item in supported_pay_types if str(item).strip()],
            notify_url=str(value.get("notify_url", "")),
            return_url=str(value.get("return_url", "")),
        )
