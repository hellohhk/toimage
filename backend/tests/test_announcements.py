import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.modules.admin.models import AnnouncementRead
from app.modules.announcements.service import AnnouncementService


def mock_announcement(**kwargs):
    announcement = MagicMock()
    announcement.id = kwargs.get("id", uuid.uuid4())
    announcement.title = kwargs.get("title", "Announcement")
    announcement.content = kwargs.get("content", "# Hello")
    announcement.platform = kwargs.get("platform", "web")
    announcement.enabled = kwargs.get("enabled", True)
    announcement.display_type = kwargs.get("display_type", "silent")
    announcement.status = kwargs.get("status", "published")
    announcement.priority = kwargs.get("priority", 0)
    announcement.cover_url = kwargs.get("cover_url")
    announcement.start_at = kwargs.get("start_at")
    announcement.end_at = kwargs.get("end_at")
    announcement.published_at = kwargs.get("published_at", datetime.now(timezone.utc))
    announcement.archived_at = kwargs.get("archived_at")
    announcement.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    announcement.updated_at = kwargs.get("updated_at", datetime.now(timezone.utc))
    return announcement


class _ScalarResult:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class _ExecuteResult:
    def __init__(self, values, one=None):
        self.values = values
        self.one = one

    def scalars(self):
        return _ScalarResult(self.values)

    def scalar_one_or_none(self):
        return self.one


class TestAnnouncementService:
    async def test_list_active_groups_modal_and_silent_with_read_state(self):
        user_id = uuid.uuid4()
        modal = mock_announcement(display_type="modal", priority=10)
        silent = mock_announcement(display_type="silent", priority=1)
        session = AsyncMock()
        session.execute.side_effect = [
            _ExecuteResult([modal, silent]),
            _ExecuteResult([silent.id]),
        ]
        service = AnnouncementService(session)

        response = await service.list_active(user_id)

        assert [item.id for item in response.modal] == [str(modal.id)]
        assert response.modal[0].read is False
        assert [item.id for item in response.silent] == [str(silent.id)]
        assert response.silent[0].read is True

    async def test_unread_filters_read_announcements(self):
        user_id = uuid.uuid4()
        modal = mock_announcement(display_type="modal")
        silent = mock_announcement(display_type="silent")
        session = AsyncMock()
        session.execute.side_effect = [
            _ExecuteResult([modal, silent]),
            _ExecuteResult([modal.id]),
        ]
        service = AnnouncementService(session)

        response = await service.list_active(user_id, unread_only=True)

        assert response.modal == []
        assert [item.id for item in response.silent] == [str(silent.id)]

    async def test_mark_read_is_idempotent_for_current_user(self):
        user_id = uuid.uuid4()
        announcement = mock_announcement()
        existing = AnnouncementRead(announcement_id=announcement.id, user_id=user_id)
        session = AsyncMock()
        session.execute.side_effect = [
            _ExecuteResult([], one=announcement),
            _ExecuteResult([], one=existing),
        ]
        service = AnnouncementService(session)

        response = await service.mark_read(user_id, announcement.id)

        assert response.id == str(announcement.id)
        assert response.read is True
        session.add.assert_not_called()
        session.flush.assert_awaited_once()

    async def test_mark_read_inserts_missing_receipt(self):
        user_id = uuid.uuid4()
        announcement = mock_announcement()
        session = AsyncMock()
        session.add = MagicMock()
        session.execute.side_effect = [
            _ExecuteResult([], one=announcement),
            _ExecuteResult([], one=None),
        ]
        service = AnnouncementService(session)

        await service.mark_read(user_id, announcement.id)

        read = session.add.call_args.args[0]
        assert read.announcement_id == announcement.id
        assert read.user_id == user_id
        session.flush.assert_awaited_once()
