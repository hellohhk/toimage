import uuid
from datetime import datetime, timezone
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
        status_value = self._status_for_create(data.status, data.enabled)
        published_at = data.published_at or (self._now() if status_value == "published" else None)
        archived_at = self._now() if status_value == "archived" else None
        announcement = AppAnnouncement(
            title=data.title,
            content=data.content,
            platform=data.platform,
            enabled=status_value == "published",
            display_type=data.display_type,
            status=status_value,
            priority=data.priority,
            cover_url=data.cover_url,
            start_at=data.start_at,
            end_at=data.end_at,
            published_at=published_at,
            archived_at=archived_at,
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
        values = data.model_dump(exclude_unset=True)
        if "enabled" in values and "status" not in values:
            values["status"] = "published" if values["enabled"] else "archived"
        if "status" in values:
            values = self._sync_status_values(values, announcement)
        for key, value in values.items():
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
        return await self._set_status(
            announcement_id=announcement_id,
            next_status="archived",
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
        return await self.publish_announcement(
            announcement_id=announcement_id,
            admin=admin,
            request=request,
        )

    async def disable_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self.archive_announcement(
            announcement_id=announcement_id,
            admin=admin,
            request=request,
        )

    async def publish_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self._set_status(
            announcement_id=announcement_id,
            next_status="published",
            admin=admin,
            action="announcement.publish",
            request=request,
        )

    async def archive_announcement(
        self,
        *,
        announcement_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminAnnouncementResponse:
        return await self._set_status(
            announcement_id=announcement_id,
            next_status="archived",
            admin=admin,
            action="announcement.archive",
            request=request,
        )

    async def _set_status(
        self,
        *,
        announcement_id: uuid.UUID,
        next_status: str,
        admin: AdminUser,
        action: str,
        request: Request | None,
    ) -> AdminAnnouncementResponse:
        announcement = await self._get_announcement_or_404(announcement_id)
        before = self._announcement_payload(announcement).model_dump()
        values = self._sync_status_values({"status": next_status}, announcement)
        for key, value in values.items():
            setattr(announcement, key, value)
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
        if filters.display_type:
            stmt = stmt.where(AppAnnouncement.display_type == filters.display_type)
        if filters.status:
            stmt = stmt.where(AppAnnouncement.status == filters.status)
        if filters.keyword:
            keyword = f"%{filters.keyword}%"
            stmt = stmt.where(or_(AppAnnouncement.title.ilike(keyword), AppAnnouncement.content.ilike(keyword)))
        return stmt

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _status_for_create(status_value: str | None, enabled: bool) -> str:
        if status_value:
            return status_value
        return "published" if enabled else "draft"

    def _sync_status_values(self, values: dict, announcement: AppAnnouncement) -> dict:
        status_value = values.get("status")
        if not status_value:
            return values
        values["enabled"] = status_value == "published"
        if status_value == "published":
            values["archived_at"] = None
            if values.get("published_at") is None and announcement.published_at is None:
                values["published_at"] = self._now()
        elif status_value == "archived":
            if values.get("archived_at") is None:
                values["archived_at"] = self._now()
        return values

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
            display_type=announcement.display_type,
            status=announcement.status,
            priority=announcement.priority,
            cover_url=announcement.cover_url,
            start_at=announcement.start_at.isoformat() if announcement.start_at else None,
            end_at=announcement.end_at.isoformat() if announcement.end_at else None,
            published_at=announcement.published_at.isoformat() if announcement.published_at else None,
            archived_at=announcement.archived_at.isoformat() if announcement.archived_at else None,
            created_by=str(announcement.created_by) if announcement.created_by else None,
            created_at=announcement.created_at.isoformat(),
            updated_at=announcement.updated_at.isoformat() if announcement.updated_at else None,
        )
