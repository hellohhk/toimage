"""Asset repository."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.modules.assets.models import Asset


class AssetRepository(BaseRepository[Asset]):
    __model__ = Asset

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_by_id(self, id: uuid.UUID) -> Asset | None:
        return await super().get_by_id(id)

    async def get_user_asset(
        self, user_id: uuid.UUID, asset_id: uuid.UUID
    ) -> Asset | None:
        """Fetch a visible asset only if it belongs to the given user."""
        stmt = select(Asset).where(
            Asset.id == asset_id,
            Asset.user_id == user_id,
            Asset.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_asset_including_deleted(
        self, user_id: uuid.UUID, asset_id: uuid.UUID
    ) -> Asset | None:
        stmt = select(Asset).where(
            Asset.id == asset_id,
            Asset.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_asset(
        self,
        user_id: uuid.UUID,
        type: str,
        storage_bucket: str,
        storage_key: str,
        mime_type: str,
        public_url: str | None = None,
        width: int | None = None,
        height: int | None = None,
        file_size: int | None = None,
        checksum: str | None = None,
    ) -> Asset:
        """Create a new asset record (pre-upload placeholder)."""
        return await self.create(
            user_id=user_id,
            type=type,
            storage_bucket=storage_bucket,
            storage_key=storage_key,
            mime_type=mime_type,
            public_url=public_url,
            width=width,
            height=height,
            file_size=file_size,
            checksum=checksum,
        )

    async def confirm_asset_uploaded(
        self,
        asset_id: uuid.UUID,
        user_id: uuid.UUID,
        public_url: str,
    ) -> Asset | None:
        """Mark an asset as successfully uploaded and set its public URL."""
        asset = await self.get_user_asset(user_id, asset_id)
        if asset is None:
            return None
        asset.public_url = public_url
        await self._session.flush()
        await self._session.refresh(asset)
        return asset

    async def list_by_user_id(
        self,
        user_id: uuid.UUID,
        *,
        type_filter: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Asset]:
        """List visible assets belonging to a user, optionally filtered by type."""
        stmt = select(Asset).where(
            Asset.user_id == user_id,
            Asset.deleted_at.is_(None),
        )
        if type_filter is not None:
            stmt = stmt.where(Asset.type == type_filter)
        stmt = (
            stmt.order_by(Asset.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_visible_by_ids(self, ids: list[uuid.UUID]) -> list[Asset]:
        if not ids:
            return []
        stmt = select(Asset).where(
            Asset.id.in_(ids),
            Asset.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def update(self, id: uuid.UUID, **updates: Any) -> Asset | None:
        return await super().update(id, **updates)
