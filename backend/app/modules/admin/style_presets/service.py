import uuid
from math import ceil

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser, StylePreset
from app.modules.admin.style_presets.schemas import (
    AdminStylePresetCreateRequest,
    AdminStylePresetListFilter,
    AdminStylePresetListResponse,
    AdminStylePresetPayload,
    AdminStylePresetResponse,
    AdminStylePresetUpdateRequest,
    Pagination,
)

STYLE_PRESET_NOT_FOUND = "STYLE_PRESET_NOT_FOUND"
STYLE_PRESET_DUPLICATE = "STYLE_PRESET_DUPLICATE"


class AdminStylePresetService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_style_presets(self, filters: AdminStylePresetListFilter) -> AdminStylePresetListResponse:
        base_stmt = select(StylePreset)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(StylePreset)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(StylePreset.sort_order.asc(), StylePreset.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        presets = list(result.scalars().all())

        return AdminStylePresetListResponse(
            items=[self._preset_payload(preset) for preset in presets],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def create_style_preset(
        self,
        *,
        data: AdminStylePresetCreateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminStylePresetResponse:
        await self._ensure_unique_key(data.key)
        preset = StylePreset(
            key=data.key,
            name=data.name,
            description=data.description,
            prompt_suffix=data.prompt_suffix,
            negative_prompt=data.negative_prompt,
            cover_url=data.cover_url,
            sort_order=data.sort_order,
            enabled=data.enabled,
        )
        self.session.add(preset)
        await self.session.flush()
        await self.session.refresh(preset)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="style_preset.create",
            target_type="style_preset",
            target_id=preset.id,
            before_data=None,
            after_data={"style_preset": self._preset_payload(preset).model_dump()},
            request=request,
        )
        return AdminStylePresetResponse(style_preset=self._preset_payload(preset))

    async def update_style_preset(
        self,
        *,
        preset_id: uuid.UUID,
        data: AdminStylePresetUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminStylePresetResponse:
        preset = await self._get_preset_or_404(preset_id)
        before = self._preset_payload(preset).model_dump()

        if data.key is not None and data.key != preset.key:
            await self._ensure_unique_key(data.key, exclude_id=preset.id)

        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(preset, key, value)

        await self.session.flush()
        await self.session.refresh(preset)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="style_preset.update",
            target_type="style_preset",
            target_id=preset.id,
            before_data={"style_preset": before},
            after_data={"style_preset": self._preset_payload(preset).model_dump()},
            request=request,
        )
        return AdminStylePresetResponse(style_preset=self._preset_payload(preset))

    async def delete_style_preset(
        self,
        *,
        preset_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminStylePresetResponse:
        return await self._set_enabled(
            preset_id=preset_id,
            enabled=False,
            admin=admin,
            action="style_preset.delete",
            request=request,
        )

    async def enable_style_preset(
        self,
        *,
        preset_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminStylePresetResponse:
        return await self._set_enabled(
            preset_id=preset_id,
            enabled=True,
            admin=admin,
            action="style_preset.enable",
            request=request,
        )

    async def disable_style_preset(
        self,
        *,
        preset_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminStylePresetResponse:
        return await self._set_enabled(
            preset_id=preset_id,
            enabled=False,
            admin=admin,
            action="style_preset.disable",
            request=request,
        )

    async def _set_enabled(
        self,
        *,
        preset_id: uuid.UUID,
        enabled: bool,
        admin: AdminUser,
        action: str,
        request: Request | None,
    ) -> AdminStylePresetResponse:
        preset = await self._get_preset_or_404(preset_id)
        before = self._preset_payload(preset).model_dump()
        preset.enabled = enabled
        await self.session.flush()
        await self.session.refresh(preset)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="style_preset",
            target_id=preset.id,
            before_data={"style_preset": before},
            after_data={"style_preset": self._preset_payload(preset).model_dump()},
            metadata={"delete_strategy": "disable"} if action == "style_preset.delete" else None,
            request=request,
        )
        return AdminStylePresetResponse(style_preset=self._preset_payload(preset))

    async def _get_preset_or_404(self, preset_id: uuid.UUID) -> StylePreset:
        stmt = select(StylePreset).where(StylePreset.id == preset_id)
        result = await self.session.execute(stmt)
        preset = result.scalar_one_or_none()
        if preset is None:
            raise AppException(STYLE_PRESET_NOT_FOUND, "Style preset not found", status.HTTP_404_NOT_FOUND)
        return preset

    async def _ensure_unique_key(self, key: str, exclude_id: uuid.UUID | None = None) -> None:
        stmt = select(StylePreset).where(StylePreset.key == key)
        if exclude_id is not None:
            stmt = stmt.where(StylePreset.id != exclude_id)
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            raise AppException(
                STYLE_PRESET_DUPLICATE,
                "Style preset key already exists",
                status.HTTP_409_CONFLICT,
            )

    def _apply_filters(self, stmt, filters: AdminStylePresetListFilter):
        if filters.enabled is not None:
            stmt = stmt.where(StylePreset.enabled.is_(filters.enabled))
        if filters.keyword:
            keyword = f"%{filters.keyword}%"
            stmt = stmt.where(or_(StylePreset.key.ilike(keyword), StylePreset.name.ilike(keyword)))
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _preset_payload(preset: StylePreset) -> AdminStylePresetPayload:
        return AdminStylePresetPayload(
            id=str(preset.id),
            key=preset.key,
            name=preset.name,
            description=preset.description,
            prompt_suffix=preset.prompt_suffix,
            negative_prompt=preset.negative_prompt,
            cover_url=preset.cover_url,
            sort_order=preset.sort_order,
            enabled=preset.enabled,
            created_at=preset.created_at.isoformat(),
            updated_at=preset.updated_at.isoformat() if preset.updated_at else None,
        )