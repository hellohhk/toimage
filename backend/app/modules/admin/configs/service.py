from math import ceil
from typing import Any

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.configs.schemas import (
    AccountCreationConfigResponse,
    AccountCreationConfigUpdateRequest,
    AdminConfigListFilter,
    AdminConfigListResponse,
    AdminConfigPayload,
    AdminConfigResponse,
    AdminConfigUpdateRequest,
    OldPhotoRestoreConfigResponse,
    OldPhotoRestoreConfigUpdateRequest,
    Pagination,
)
from app.modules.admin.models import AdminUser, AppConfig
from app.modules.admin.security import is_sensitive_key, redact_sensitive_data
from app.modules.jobs.old_photo_restore_config import (
    DEFAULT_OLD_PHOTO_RESTORE_PROMPT,
    OLD_PHOTO_RESTORE_CONFIG_DESCRIPTION,
    OLD_PHOTO_RESTORE_CONFIG_KEY,
)

CONFIG_NOT_FOUND = "CONFIG_NOT_FOUND"
CONFIG_DEDICATED_ENDPOINT_REQUIRED = "CONFIG_DEDICATED_ENDPOINT_REQUIRED"
CONFIG_SENSITIVE_VALUE_NOT_ALLOWED = "CONFIG_SENSITIVE_VALUE_NOT_ALLOWED"
ACCOUNT_CREATION_CONFIG_KEY = "account_creation"
ACCOUNT_CREATION_CONFIG_DESCRIPTION = "Initial credits granted when a user account is created"
DEDICATED_SECURE_CONFIG_KEYS = {"smtp", "image_model", "zpay"}
DEDICATED_CONFIG_KEYS = DEDICATED_SECURE_CONFIG_KEYS | {
    ACCOUNT_CREATION_CONFIG_KEY,
    OLD_PHOTO_RESTORE_CONFIG_KEY,
}


class AdminConfigService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_configs(self, filters: AdminConfigListFilter) -> AdminConfigListResponse:
        base_stmt = select(AppConfig).where(AppConfig.config_key.notin_(DEDICATED_CONFIG_KEYS))
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(AppConfig).where(AppConfig.config_key.notin_(DEDICATED_CONFIG_KEYS))
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(AppConfig.config_key.asc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        configs = list(result.scalars().all())
        return AdminConfigListResponse(
            items=[self._config_payload(config) for config in configs],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_config(self, key: str) -> AdminConfigResponse:
        if key in DEDICATED_CONFIG_KEYS:
            raise AppException(CONFIG_NOT_FOUND, "Config not found", status.HTTP_404_NOT_FOUND)
        config = await self._get_config_or_404(key)
        return AdminConfigResponse(config=self._config_payload(config))

    async def get_account_creation_config(self) -> AccountCreationConfigResponse:
        return AccountCreationConfigResponse(
            initial_credits=await self.get_account_creation_initial_credits(),
        )

    async def get_old_photo_restore_config(self) -> OldPhotoRestoreConfigResponse:
        config = await self._get_config(OLD_PHOTO_RESTORE_CONFIG_KEY)
        prompt = self._old_photo_restore_prompt(config)
        return OldPhotoRestoreConfigResponse(
            prompt=prompt,
            default_prompt=DEFAULT_OLD_PHOTO_RESTORE_PROMPT,
            is_default=prompt == DEFAULT_OLD_PHOTO_RESTORE_PROMPT,
        )

    async def update_old_photo_restore_config(
        self,
        *,
        data: OldPhotoRestoreConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> OldPhotoRestoreConfigResponse:
        config = await self._get_config(OLD_PHOTO_RESTORE_CONFIG_KEY)
        before = self._old_photo_restore_response(config).model_dump()
        payload = {"prompt": data.prompt.strip()}

        if config is None:
            config = AppConfig(
                config_key=OLD_PHOTO_RESTORE_CONFIG_KEY,
                config_value=payload,
                description=OLD_PHOTO_RESTORE_CONFIG_DESCRIPTION,
                updated_by=admin.id,
            )
            self.session.add(config)
            action = "config.old_photo_restore.create"
        else:
            config.config_value = payload
            config.description = config.description or OLD_PHOTO_RESTORE_CONFIG_DESCRIPTION
            config.updated_by = admin.id
            action = "config.old_photo_restore.update"

        await self.session.flush()
        await self.session.refresh(config)

        after = self._old_photo_restore_response(config).model_dump()
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="config",
            target_id=config.id,
            before_data={"config": before},
            after_data={"config": after},
            request=request,
        )
        return self._old_photo_restore_response(config)

    async def get_old_photo_restore_prompt(self) -> str:
        config = await self._get_config(OLD_PHOTO_RESTORE_CONFIG_KEY)
        return self._old_photo_restore_prompt(config)

    async def update_account_creation_config(
        self,
        *,
        data: AccountCreationConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AccountCreationConfigResponse:
        config = await self._get_config(ACCOUNT_CREATION_CONFIG_KEY)
        before = {
            "initial_credits": self._account_creation_initial_credits(config),
        }
        payload = {"initial_credits": data.initial_credits}

        if config is None:
            config = AppConfig(
                config_key=ACCOUNT_CREATION_CONFIG_KEY,
                config_value=payload,
                description=ACCOUNT_CREATION_CONFIG_DESCRIPTION,
                updated_by=admin.id,
            )
            self.session.add(config)
            action = "config.account_creation.create"
        else:
            config.config_value = payload
            config.description = config.description or ACCOUNT_CREATION_CONFIG_DESCRIPTION
            config.updated_by = admin.id
            action = "config.account_creation.update"

        await self.session.flush()
        await self.session.refresh(config)

        after = {"initial_credits": self._account_creation_initial_credits(config)}
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="config",
            target_id=config.id,
            before_data={"config": before},
            after_data={"config": after},
            request=request,
        )
        return AccountCreationConfigResponse(**after)

    async def get_account_creation_initial_credits(self) -> int:
        config = await self._get_config(ACCOUNT_CREATION_CONFIG_KEY)
        return self._account_creation_initial_credits(config)

    async def upsert_config(
        self,
        *,
        key: str,
        data: AdminConfigUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminConfigResponse:
        self._ensure_config_is_safe(key, data.value)
        config = await self._get_config(key)
        before = self._config_payload(config).model_dump() if config is not None else None

        if config is None:
            config = AppConfig(
                config_key=key,
                config_value=data.value,
                description=data.description,
                updated_by=admin.id,
            )
            self.session.add(config)
            action = "config.create"
        else:
            config.config_value = data.value
            config.description = data.description
            config.updated_by = admin.id
            action = "config.update"

        await self.session.flush()
        await self.session.refresh(config)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="config",
            target_id=config.id,
            before_data={"config": before} if before is not None else None,
            after_data={"config": self._config_payload(config).model_dump()},
            request=request,
        )
        return AdminConfigResponse(config=self._config_payload(config))

    async def _get_config(self, key: str) -> AppConfig | None:
        stmt = select(AppConfig).where(AppConfig.config_key == key)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_config_or_404(self, key: str) -> AppConfig:
        config = await self._get_config(key)
        if config is None:
            raise AppException(CONFIG_NOT_FOUND, "Config not found", status.HTTP_404_NOT_FOUND)
        return config

    @classmethod
    def _ensure_config_is_safe(cls, key: str, value: Any) -> None:
        if key in DEDICATED_CONFIG_KEYS:
            raise AppException(
                CONFIG_DEDICATED_ENDPOINT_REQUIRED,
                "Dedicated config must be managed by dedicated endpoints",
                status.HTTP_400_BAD_REQUEST,
            )
        if is_sensitive_key(key) or cls._contains_sensitive_key(value):
            raise AppException(
                CONFIG_SENSITIVE_VALUE_NOT_ALLOWED,
                "Sensitive secrets must be stored in backend environment variables, not app_configs",
                status.HTTP_400_BAD_REQUEST,
            )

    @classmethod
    def _contains_sensitive_key(cls, value: Any) -> bool:
        if isinstance(value, dict):
            for item_key, item_value in value.items():
                if is_sensitive_key(str(item_key)) or cls._contains_sensitive_key(item_value):
                    return True
            return False
        if isinstance(value, list):
            return any(cls._contains_sensitive_key(item) for item in value)
        return False

    def _apply_filters(self, stmt, filters: AdminConfigListFilter):
        if filters.keyword:
            keyword = f"%{filters.keyword}%"
            stmt = stmt.where(or_(AppConfig.config_key.ilike(keyword), AppConfig.description.ilike(keyword)))
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _default_account_creation_initial_credits() -> int:
        return max(0, int(get_settings().new_user_bonus_credits))

    @classmethod
    def _account_creation_initial_credits(cls, config: AppConfig | None) -> int:
        if config is None or not isinstance(config.config_value, dict):
            return cls._default_account_creation_initial_credits()
        raw_value = config.config_value.get("initial_credits", cls._default_account_creation_initial_credits())
        try:
            amount = int(raw_value)
        except (TypeError, ValueError):
            return cls._default_account_creation_initial_credits()
        return max(0, amount)

    @staticmethod
    def _old_photo_restore_prompt(config: AppConfig | None) -> str:
        if config is None or not isinstance(config.config_value, dict):
            return DEFAULT_OLD_PHOTO_RESTORE_PROMPT
        raw_prompt = config.config_value.get("prompt")
        if not isinstance(raw_prompt, str):
            return DEFAULT_OLD_PHOTO_RESTORE_PROMPT
        prompt = raw_prompt.strip()
        return prompt or DEFAULT_OLD_PHOTO_RESTORE_PROMPT

    @classmethod
    def _old_photo_restore_response(cls, config: AppConfig | None) -> OldPhotoRestoreConfigResponse:
        prompt = cls._old_photo_restore_prompt(config)
        return OldPhotoRestoreConfigResponse(
            prompt=prompt,
            default_prompt=DEFAULT_OLD_PHOTO_RESTORE_PROMPT,
            is_default=prompt == DEFAULT_OLD_PHOTO_RESTORE_PROMPT,
        )

    @staticmethod
    def _config_payload(config: AppConfig) -> AdminConfigPayload:
        return AdminConfigPayload(
            key=config.config_key,
            value=redact_sensitive_data(config.config_value, parent_key=config.config_key),
            description=config.description,
            updated_by=str(config.updated_by) if config.updated_by else None,
            created_at=config.created_at.isoformat(),
            updated_at=config.updated_at.isoformat() if config.updated_at else None,
        )
