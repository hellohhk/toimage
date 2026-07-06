import uuid
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.models import AnnouncementRead, AppAnnouncement
from app.modules.announcements.schemas import (
    AnnouncementGroupsResponse,
    AnnouncementPayload,
    AnnouncementReadResponse,
)

ANNOUNCEMENT_NOT_FOUND = "ANNOUNCEMENT_NOT_FOUND"


class AnnouncementService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_active(self, user_id: uuid.UUID, *, unread_only: bool = False) -> AnnouncementGroupsResponse:
        announcements = await self._active_announcements()
        read_ids = await self._read_ids(user_id, [item.id for item in announcements])
        payloads = [self._payload(item, item.id in read_ids) for item in announcements]
        if unread_only:
            payloads = [item for item in payloads if not item.read]
        return AnnouncementGroupsResponse(
            modal=[item for item in payloads if item.display_type == "modal"],
            silent=[item for item in payloads if item.display_type == "silent"],
        )

    async def mark_read(self, user_id: uuid.UUID, announcement_id: uuid.UUID) -> AnnouncementReadResponse:
        announcement = await self._get_active_announcement(announcement_id)
        existing = await self.session.execute(
            select(AnnouncementRead).where(
                AnnouncementRead.announcement_id == announcement.id,
                AnnouncementRead.user_id == user_id,
            )
        )
        read = existing.scalar_one_or_none()
        if read is None:
            self.session.add(AnnouncementRead(announcement_id=announcement.id, user_id=user_id))
        else:
            read.read_at = datetime.now(timezone.utc)
        await self.session.flush()
        return AnnouncementReadResponse(id=str(announcement.id), read=True)

    async def _active_announcements(self) -> list[AppAnnouncement]:
        now = datetime.now(timezone.utc)
        stmt = (
            select(AppAnnouncement)
            .where(self._active_filter(now))
            .order_by(desc(AppAnnouncement.priority), desc(AppAnnouncement.published_at), desc(AppAnnouncement.created_at))
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def _get_active_announcement(self, announcement_id: uuid.UUID) -> AppAnnouncement:
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(AppAnnouncement).where(AppAnnouncement.id == announcement_id, self._active_filter(now))
        )
        announcement = result.scalar_one_or_none()
        if announcement is None:
            raise AppException(ANNOUNCEMENT_NOT_FOUND, "Announcement not found", status.HTTP_404_NOT_FOUND)
        return announcement

    async def _read_ids(self, user_id: uuid.UUID, announcement_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        if not announcement_ids:
            return set()
        result = await self.session.execute(
            select(AnnouncementRead.announcement_id).where(
                AnnouncementRead.user_id == user_id,
                AnnouncementRead.announcement_id.in_(announcement_ids),
            )
        )
        return set(result.scalars().all())

    @staticmethod
    def _active_filter(now: datetime):
        return and_(
            AppAnnouncement.enabled.is_(True),
            AppAnnouncement.status == "published",
            AppAnnouncement.platform.in_(("all", "web")),
            or_(AppAnnouncement.published_at.is_(None), AppAnnouncement.published_at <= now),
            or_(AppAnnouncement.start_at.is_(None), AppAnnouncement.start_at <= now),
            or_(AppAnnouncement.end_at.is_(None), AppAnnouncement.end_at > now),
            AppAnnouncement.archived_at.is_(None),
            AppAnnouncement.display_type.in_(("modal", "silent")),
        )

    @staticmethod
    def _payload(announcement: AppAnnouncement, read: bool) -> AnnouncementPayload:
        return AnnouncementPayload(
            id=str(announcement.id),
            title=announcement.title,
            content=announcement.content,
            platform=announcement.platform,
            display_type=announcement.display_type,
            priority=announcement.priority,
            cover_url=announcement.cover_url,
            published_at=announcement.published_at.isoformat() if announcement.published_at else None,
            read=read,
        )
