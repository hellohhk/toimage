import uuid
from math import ceil

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.announcements.schemas import (
    AdminAnnouncementCreateRequest,
    AdminAnnouncementListFilter,
    AdminAnnouncementListResponse,
    AdminAnnouncementPayload,
    AdminAnnouncementResponse,
    AdminAnnouncementUpdateRequest,
    Pagination,
)
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser, AppAnnouncement

ANNOUNCEMENT_NOT_FOUND = "ANNOUNCEMENT_NOT_FOUND"


class AdminAnnouncementService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_announcements(self, filters: AdminAnnouncementListFilter) -> AdminAnnouncementListResponse:
        base_stmt = select(AppAnnouncement)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(AppAnnouncement)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(AppAnnouncement.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        announcements = list(result.scalars().all())
        return AdminAnnouncementListResponse(
            items=[self._announcement_payload(item) for item in announcements],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def create_announcement(
        self,
        *,
        data: AdminAnnouncementCreateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        announcement = AppAnnouncement(
            title=data.title,
            content=data.content,
            platform=data.platform,
            enabled=data.enabled,
            start_at=data.start_at,
            end_at=data.end_at,
            created_by=admin.id,
        )
        self.session.add(announcement)
        await self.session.flush()
        await self.session.refresh(announcement)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="announcement.create",
            target_type="announcement",
            target_id=announcement.id,
            before_data=None,
            after_data={"announcement": self._announcement_payload(announcement).model_dump()},
            request=request,
        )
        return AdminAnnouncementResponse(announcement=self._announcement_payload(announcement))

    async def update_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        data: AdminAnnouncementUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        announcement = await self._get_announcement_or_404(announcement_id)
        before = self._announcement_payload(announcement).model_dump()
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(announcement, key, value)
        await self.session.flush()
        await self.session.refresh(announcement)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="announcement.update",
            target_type="announcement",
            target_id=announcement.id,
            before_data={"announcement": before},
            after_data={"announcement": self._announcement_payload(announcement).model_dump()},
            request=request,
        )
        return AdminAnnouncementResponse(announcement=self._announcement_payload(announcement))

    async def delete_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self._set_enabled(
            announcement_id=announcement_id,
            enabled=False,
            admin=admin,
            action="announcement.delete",
            request=request,
        )

    async def enable_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self._set_enabled(
            announcement_id=announcement_id,
            enabled=True,
            admin=admin,
            action="announcement.enable",
            request=request,
        )

    async def disable_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self._set_enabled(
            announcement_id=announcement_id,
            enabled=False,
            admin=admin,
            action="announcement.disable",
            request=request,
        )

    async def _set_enabled(
        self,
        *,
        announcement_id: uuid.UUID,
        enabled: bool,
        admin: AdminUser,
        action: str,
        request: Request | None,
    ) -> AdminAnnouncementResponse:
        announcement = await self._get_announcement_or_404(announcement_id)
        before = self._announcement_payload(announcement).model_dump()
        announcement.enabled = enabled
        await self.session.flush()
        await self.session.refresh(announcement)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action=action,
            target_type="announcement",
            target_id=announcement.id,
            before_data={"announcement": before},
            after_data={"announcement": self._announcement_payload(announcement).model_dump()},
            metadata={"delete_strategy": "disable"} if action == "announcement.delete" else None,
            request=request,
        )
        return AdminAnnouncementResponse(announcement=self._announcement_payload(announcement))

    async def _get_announcement_or_404(self, announcement_id: uuid.UUID) -> AppAnnouncement:
        stmt = select(AppAnnouncement).where(AppAnnouncement.id == announcement_id)
        result = await self.session.execute(stmt)
        announcement = result.scalar_one_or_none()
        if announcement is None:
            raise AppException(ANNOUNCEMENT_NOT_FOUND, "Announcement not found", status.HTTP_404_NOT_FOUND)
        return announcement

    def _apply_filters(self, stmt, filters: AdminAnnouncementListFilter):
        if filters.platform:
            stmt = stmt.where(AppAnnouncement.platform == filters.platform)
        if filters.enabled is not None:
            stmt = stmt.where(AppAnnouncement.enabled.is_(filters.enabled))
        if filters.keyword:
            keyword = f"%{filters.keyword}%"
            stmt = stmt.where(or_(AppAnnouncement.title.ilike(keyword), AppAnnouncement.content.ilike(keyword)))
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _announcement_payload(announcement: AppAnnouncement) -> AdminAnnouncementPayload:
        return AdminAnnouncementPayload(
            id=str(announcement.id),
            title=announcement.title,
            content=announcement.content,
            platform=announcement.platform,
            enabled=announcement.enabled,
            start_at=announcement.start_at.isoformat() if announcement.start_at else None,
            end_at=announcement.end_at.isoformat() if announcement.end_at else None,
            created_by=str(announcement.created_by) if announcement.created_by else None,
            created_at=announcement.created_at.isoformat(),
            updated_at=announcement.updated_at.isoformat() if announcement.updated_at else None,
        )