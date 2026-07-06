import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.announcements.service import AnnouncementService
from app.modules.auth.dependencies import get_current_user_id

router = APIRouter(prefix="/v1/announcements", tags=["announcements"])


@router.get("/active")
async def list_active_announcements(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AnnouncementService(session).list_active(user_id, unread_only=False)
    return success(result.model_dump())


@router.get("/unread")
async def list_unread_announcements(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AnnouncementService(session).list_active(user_id, unread_only=True)
    return success(result.model_dump())


@router.post("/{announcement_id}/read")
async def mark_announcement_read(
    announcement_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AnnouncementService(session).mark_read(user_id, announcement_id)
    return success(result.model_dump())
