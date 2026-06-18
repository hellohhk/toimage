"""FastAPI router for asset upload endpoints."""

import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.modules.auth.dependencies import get_current_user_id
from app.core.exceptions import AppException, ASSET_NOT_FOUND
from app.core.responses import success
from app.modules.assets.schemas import (
    CreateUploadURLRequest,
    CreateUploadURLResponse,
    ConfirmUploadRequest,
    ConfirmUploadResponse,
    AssetResponse,
)
from app.modules.assets.service import AssetService

router = APIRouter(prefix="/v1/assets", tags=["assets"])


def _download_filename(asset_id: uuid.UUID, mime_type: str) -> str:
    extension = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }.get(mime_type.lower(), "png")
    return f"sx-image-{asset_id}.{extension}"


@router.post("/upload-url")
async def create_upload_url(
    data: CreateUploadURLRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Request a presigned R2 upload URL for a new asset.

    After receiving the upload_url, the client should PUT the file directly
    to R2 (no backend involvement), then call POST /v1/assets/confirm.
    """
    svc = AssetService(session)
    result = await svc.create_upload_url(user_id, data)
    return success(result)


@router.post("/confirm")
async def confirm_upload(
    data: ConfirmUploadRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Confirm that a file has been successfully uploaded to R2.

    The backend verifies the object exists in R2 before marking it as confirmed.
    """
    svc = AssetService(session)
    result = await svc.confirm_upload(user_id, data)
    if result is None:
        raise AppException(
            ASSET_NOT_FOUND,
            f"Asset {data.asset_id} not found or upload not yet visible in R2",
            status.HTTP_404_NOT_FOUND,
        )
    return success(result)


@router.get("/{asset_id}/download")
async def download_asset(
    asset_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Download an owned asset through the backend.

    This avoids frontend dependence on R2 CORS settings and keeps asset access
    scoped to the authenticated user.
    """
    svc = AssetService(session)
    result = await svc.download_asset(user_id, asset_id)
    if result is None:
        raise AppException(ASSET_NOT_FOUND, f"Asset {asset_id} not found", status.HTTP_404_NOT_FOUND)
    asset, data = result
    filename = _download_filename(asset.id, asset.mime_type)
    return Response(
        content=data,
        media_type=asset.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/{asset_id}")
async def get_asset(
    asset_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return metadata for a single asset."""
    svc = AssetService(session)
    asset = await svc.get_asset(user_id, asset_id)
    if asset is None:
        raise AppException(ASSET_NOT_FOUND, f"Asset {asset_id} not found", status.HTTP_404_NOT_FOUND)
    return success(svc.to_response(asset))
