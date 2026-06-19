"""Business logic for asset-related operations."""

import hashlib
import uuid

from fastapi.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.modules.assets.models import Asset
from app.modules.assets.schemas import (
    CreateUploadURLRequest,
    CreateUploadURLResponse,
    ConfirmUploadRequest,
    ConfirmUploadResponse,
    DirectUploadResponse,
    AssetResponse,
)
from app.repositories.assets import AssetRepository
from app.utils.r2_storage import r2_storage

settings = get_settings()


class AssetService:
    """Handles asset lifecycle: upload URL creation, upload confirmation, and retrieval."""

    def __init__(self, session) -> None:
        self._session = session
        self._repo = AssetRepository(session)

    async def create_upload_url(
        self, user_id: uuid.UUID, data: CreateUploadURLRequest
    ) -> CreateUploadURLResponse:
        """Create a pending asset record and return a presigned R2 upload URL."""
        asset_id = uuid.uuid4()
        storage_key = r2_storage.generate_storage_key(
            str(user_id), str(asset_id), data.filename, data.type
        )

        asset = await self._repo.create_asset(
            user_id=user_id,
            type=data.type,
            storage_bucket=settings.r2_bucket,
            storage_key=storage_key,
            mime_type=data.mime_type,
            file_size=data.file_size,
        )

        upload_url = await run_in_threadpool(
            r2_storage.generate_upload_url,
            key=storage_key,
            content_type=data.mime_type,
            expires_in=3600,
        )

        return CreateUploadURLResponse(
            upload_url=upload_url,
            asset_id=asset.id,
            storage_key=storage_key,
        )

    async def confirm_upload(
        self, user_id: uuid.UUID, data: ConfirmUploadRequest
    ) -> ConfirmUploadResponse:
        """Mark an asset as uploaded and populate metadata."""
        asset = await self._repo.get_user_asset(user_id, data.asset_id)
        if asset is None:
            return None

        object_exists = await run_in_threadpool(r2_storage.object_exists, asset.storage_key)
        if not object_exists:
            return None

        public_url = r2_storage.get_public_url(asset.storage_key)

        await self._repo.update(
            data.asset_id,
            public_url=public_url,
            width=data.width,
            height=data.height,
            checksum=data.checksum,
        )

        return ConfirmUploadResponse(
            asset_id=data.asset_id,
            public_url=public_url,
            width=data.width,
            height=data.height,
            file_size=asset.file_size,
        )

    async def direct_upload(
        self,
        user_id: uuid.UUID,
        *,
        asset_type: str,
        filename: str,
        mime_type: str,
        data: bytes,
        width: int,
        height: int,
    ) -> DirectUploadResponse:
        """Upload an asset through the backend as a web fallback."""
        asset_id = uuid.uuid4()
        storage_key = r2_storage.generate_storage_key(
            str(user_id), str(asset_id), filename, asset_type
        )
        public_url = await run_in_threadpool(
            r2_storage.upload_bytes,
            data,
            storage_key,
            mime_type,
        )
        checksum = hashlib.md5(data).hexdigest()
        asset = await self._repo.create_asset(
            user_id=user_id,
            type=asset_type,
            storage_bucket=settings.r2_bucket,
            storage_key=storage_key,
            mime_type=mime_type,
            public_url=public_url,
            width=width,
            height=height,
            file_size=len(data),
            checksum=checksum,
        )
        return DirectUploadResponse(
            asset_id=asset.id,
            public_url=public_url,
            width=width,
            height=height,
            file_size=len(data),
        )

    async def get_asset(self, user_id: uuid.UUID, asset_id: uuid.UUID) -> Asset | None:
        """Return an asset only if it belongs to the authenticated user."""
        return await self._repo.get_user_asset(user_id, asset_id)

    async def download_asset(self, user_id: uuid.UUID, asset_id: uuid.UUID) -> tuple[Asset, bytes] | None:
        """Return asset metadata and bytes only for the owning user."""
        asset = await self._repo.get_user_asset(user_id, asset_id)
        if asset is None:
            return None
        data = await run_in_threadpool(r2_storage.download_bytes, asset.storage_key)
        return asset, data

    def to_response(self, asset: Asset) -> AssetResponse:
        """Serialize an Asset ORM object to an AssetResponse."""
        return AssetResponse(
            id=asset.id,
            type=asset.type,
            public_url=asset.public_url,
            width=asset.width,
            height=asset.height,
            mime_type=asset.mime_type,
            file_size=asset.file_size,
            checksum=asset.checksum,
            created_at=asset.created_at.isoformat(),
        )
