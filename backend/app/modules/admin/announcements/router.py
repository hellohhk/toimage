import uuid
from pathlib import PurePath

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.announcements.schemas import (
    AdminAnnouncementCreateRequest,
    AdminAnnouncementListFilter,
    AdminAnnouncementUploadImageResponse,
    AdminAnnouncementUpdateRequest,
    AnnouncementDisplayType,
    AnnouncementPlatform,
    AnnouncementStatus,
)
from app.modules.admin.announcements.service import AdminAnnouncementService
from app.modules.admin.dependencies import require_admin_any_permission, require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.assets.validation import validate_uploaded_image_bytes
from app.utils.r2_storage import r2_storage

router = APIRouter(prefix="/announcements", tags=["admin-announcements"])

ANNOUNCEMENT_IMAGE_MAX_BYTES = 5 * 1024 * 1024
ANNOUNCEMENT_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
ANNOUNCEMENT_IMAGE_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


@router.get("")
async def list_announcements(
    platform: AnnouncementPlatform | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    display_type: AnnouncementDisplayType | None = Query(default=None),
    status: AnnouncementStatus | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("announcements:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminAnnouncementListFilter(
        platform=platform,
        enabled=enabled,
        display_type=display_type,
        status=status,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    result = await AdminAnnouncementService(session).list_announcements(filters)
    return success(result.model_dump())


@router.post("/upload-image")
async def upload_announcement_image(
    file: UploadFile = File(...),
    _current_admin: AdminUser = Depends(
        require_admin_any_permission(["announcements:create", "announcements:update"]),
    ),
) -> dict:
    mime_type = file.content_type or "application/octet-stream"
    if mime_type not in ANNOUNCEMENT_IMAGE_MIME_TYPES:
        raise AppException(
            "INVALID_ANNOUNCEMENT_IMAGE_FORMAT",
            f"Unsupported announcement image mime type '{mime_type}'",
            status.HTTP_400_BAD_REQUEST,
        )

    data = await file.read()
    if not data or len(data) > ANNOUNCEMENT_IMAGE_MAX_BYTES:
        raise AppException(
            "INVALID_ANNOUNCEMENT_IMAGE_SIZE",
            "Announcement image is empty or larger than 5 MB",
            status.HTTP_400_BAD_REQUEST,
        )

    image_info = validate_uploaded_image_bytes(
        data,
        declared_mime_type=mime_type,
        asset_type="announcement",
    )
    filename = PurePath(file.filename or "").name
    raw_ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    ext = raw_ext if raw_ext in {"png", "jpg", "jpeg", "webp"} else ANNOUNCEMENT_IMAGE_EXTENSIONS[mime_type]
    storage_key = f"announcements/{uuid.uuid4()}.{ext}"
    url = await run_in_threadpool(r2_storage.upload_bytes, data, storage_key, image_info.mime_type)
    return success(AdminAnnouncementUploadImageResponse(url=url).model_dump())


@router.post("")
async def create_announcement(
    data: AdminAnnouncementCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).create_announcement(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_announcement(
    id: uuid.UUID,
    data: AdminAnnouncementUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).update_announcement(
        announcement_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.delete("/{id}")
async def delete_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:delete")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).delete_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/enable")
async def enable_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).enable_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/disable")
async def disable_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).disable_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/publish")
async def publish_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).publish_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/archive")
async def archive_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).archive_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())
