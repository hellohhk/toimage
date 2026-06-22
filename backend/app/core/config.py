from functools import lru_cache
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_MARKERS = (
    "change-me-in-production",
    "change-me-to",
    "changeme",
    "yourdomain.com",
    "your-domain",
    "your-frontend-domain",
    "your-cloudflare-account-id",
    "your-r2-access-key-id",
    "your-r2-secret-access-key",
    "test-r2-account-id",
    "test-r2-access-key-id",
    "test-r2-secret-access-key",
    "cdn.example.com",
    "api.yourdomain.com",
)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return any(marker in normalized for marker in PLACEHOLDER_MARKERS)


def _hostname(value: str) -> str:
    return (urlparse(value).hostname or "").lower()


def _is_local_url(value: str) -> bool:
    return _hostname(value) in LOCAL_HOSTS


def _is_http_url(value: str) -> bool:
    return urlparse(value).scheme.lower() == "http"


def _has_wildcard(value: str) -> bool:
    return "*" in value.strip()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-in-production"
    app_name: str = "Image AI App"
    app_version: str = "1.0.0"
    api_public_base_url: str = ""

    # Logging
    log_level: str = "INFO"          # DEBUG | INFO | WARNING | ERROR
    log_format: str = "json"          # json | console

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/image_app"
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "image_app"
    db_user: str = "postgres"
    db_password: str = "postgres"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"

    # Supabase
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Admin auth
    admin_jwt_secret: str = ""
    admin_jwt_expire_minutes: int = 720
    admin_login_rate_limit_window_seconds: int = 900
    admin_login_rate_limit_max_per_ip: int = 20
    admin_login_rate_limit_max_per_email_ip: int = 5
    admin_login_lock_seconds: int = 900

    # User auth
    user_jwt_secret: str = ""
    user_access_token_expire_minutes: int = 120
    user_refresh_token_expire_days: int = 30

    # SMS
    sms_provider: str = "mock"
    sms_code_expire_minutes: int = 5
    sms_code_resend_interval_seconds: int = 60
    new_user_bonus_credits: int = 0
    aliyun_sms_access_key_id: str = ""
    aliyun_sms_access_key_secret: str = ""
    aliyun_sms_sign_name: str = ""
    aliyun_sms_template_code: str = ""
    aliyun_sms_region_id: str = "cn-hangzhou"
    aliyun_sms_endpoint: str = "dysmsapi.aliyuncs.com"

    # SMTP (deprecated; read from admin config "smtp")
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password: str = ""

    # Admin config encryption
    config_encryption_key: str = ""

    # OpenAI
    openai_api_key: str = ""  # deprecated; read from admin config "image_model"
    openai_base_url: str = ""  # deprecated; read from admin config "image_model"
    openai_image_model: str = "gpt-image-2"  # deprecated; read from admin config "image_model"

    # Cloudflare R2
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "image-app"
    r2_public_base_url: str = "https://cdn.yourdomain.com"

    # App Store & Google Play
    enabled_payment_platforms: str = "android,zpay"
    ios_bundle_id: str = "com.yourcompany.imageapp"
    ios_app_store_shared_secret: str = ""
    google_play_package_name: str = "com.yourcompany.imageapp"
    google_play_service_account_json: str = ""

    # CORS
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174"

    @model_validator(mode="after")
    def validate_security_boundaries(self) -> "Settings":
        env = self.app_env.strip().lower()

        auth_secrets = {
            "ADMIN_JWT_SECRET": self.admin_jwt_secret,
            "SUPABASE_JWT_SECRET": self.supabase_jwt_secret,
            "USER_JWT_SECRET": self.user_jwt_secret,
        }
        configured_auth_secrets = {
            name: value
            for name, value in auth_secrets.items()
            if value and value != "change-me-in-production"
        }
        if len(set(configured_auth_secrets.values())) != len(configured_auth_secrets):
            raise ValueError("Auth JWT secrets must be different from each other")

        if "*" in self.cors_origins_list:
            raise ValueError("CORS_ORIGINS must not include '*' for credentialed requests")

        if env in {"production", "prod"}:
            required_values = {
                "SECRET_KEY": self.secret_key,
                "ADMIN_JWT_SECRET": self.admin_jwt_secret,
                "USER_JWT_SECRET": self.user_jwt_secret,
                "CONFIG_ENCRYPTION_KEY": self.config_encryption_key,
                "DATABASE_URL": self.database_url,
                "REDIS_URL": self.redis_url,
                "CELERY_BROKER_URL": self.celery_broker_url,
                "CELERY_RESULT_BACKEND": self.celery_result_backend,
                "R2_ACCOUNT_ID": self.r2_account_id,
                "R2_ACCESS_KEY_ID": self.r2_access_key_id,
                "R2_SECRET_ACCESS_KEY": self.r2_secret_access_key,
                "R2_BUCKET": self.r2_bucket,
                "R2_PUBLIC_BASE_URL": self.r2_public_base_url,
                "CORS_ORIGINS": self.cors_origins,
                "API_PUBLIC_BASE_URL": self.api_public_base_url,
            }
            missing = [
                name
                for name, value in required_values.items()
                if not value or _is_placeholder(str(value))
            ]
            if missing:
                raise ValueError(f"Missing or placeholder production config: {', '.join(missing)}")

            for name, value in {
                "DATABASE_URL": self.database_url,
                "REDIS_URL": self.redis_url,
                "CELERY_BROKER_URL": self.celery_broker_url,
                "CELERY_RESULT_BACKEND": self.celery_result_backend,
            }.items():
                if _is_local_url(value):
                    raise ValueError(f"{name} must not point to localhost in production")

            for name, value in {
                "API_PUBLIC_BASE_URL": self.api_public_base_url,
                "R2_PUBLIC_BASE_URL": self.r2_public_base_url,
            }.items():
                parsed = urlparse(value)
                if (
                    parsed.scheme.lower() != "https"
                    or _is_local_url(value)
                    or _is_placeholder(value)
                    or _has_wildcard(value)
                ):
                    raise ValueError(f"{name} must be an HTTPS production URL")

            cors_origins = self.cors_origins_list
            if not cors_origins:
                raise ValueError("CORS_ORIGINS must not be empty in production")
            for origin in cors_origins:
                parsed = urlparse(origin)
                if (
                    parsed.scheme.lower() != "https"
                    or _is_local_url(origin)
                    or _is_placeholder(origin)
                    or _has_wildcard(origin)
                ):
                    raise ValueError("CORS_ORIGINS must contain only HTTPS production origins")

            if any(_is_http_url(value) for value in (self.api_public_base_url, self.r2_public_base_url)):
                raise ValueError("Production public URLs must use HTTPS")

            for value_name in (
                "admin_login_rate_limit_window_seconds",
                "admin_login_rate_limit_max_per_ip",
                "admin_login_rate_limit_max_per_email_ip",
                "admin_login_lock_seconds",
            ):
                if getattr(self, value_name) <= 0:
                    raise ValueError(f"{value_name.upper()} must be positive")

        return self

    @property
    def enabled_payment_platforms_list(self) -> list[str]:
        return [
            platform.strip()
            for platform in self.enabled_payment_platforms.split(",")
            if platform.strip()
        ]

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
