from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
            missing = [
                name
                for name, value in {
                    "SECRET_KEY": self.secret_key,
                    "ADMIN_JWT_SECRET": self.admin_jwt_secret,
                    "USER_JWT_SECRET": self.user_jwt_secret,
                    "R2_ACCESS_KEY_ID": self.r2_access_key_id,
                    "R2_SECRET_ACCESS_KEY": self.r2_secret_access_key,
                }.items()
                if not value or value == "change-me-in-production"
            ]
            if missing:
                raise ValueError(f"Missing required production secrets: {', '.join(missing)}")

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
