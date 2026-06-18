import uuid
from datetime import datetime, timezone
from math import ceil

from fastapi import Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException, ASSET_NOT_FOUND
from app.modules.admin.assets.schemas import (
    AdminAssetDetailResponse,
    AdminAssetJobPayload,
    AdminAssetListFilter,
    AdminAssetListItem,
    AdminAssetListResponse,
    AdminAssetPayload,
    AdminAssetUserPayload,
    AdminAssetDeleteResponse,
    Pagination,
)
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser
from app.modules.assets.models import Asset
from app.modules.jobs.models import Job, JobAsset
from app.modules.users.models import User


class AdminAssetService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_assets(self, filters: AdminAssetListFilter) -> AdminAssetListResponse:
        base_stmt = (
            select(Asset, User.email.label("user_email"))
            .outerjoin(User, User.id == Asset.user_id)
            .where(Asset.deleted_at.is_(None))
        )
        if filters.job_id is not None:
            base_stmt = base_stmt.join(JobAsset, JobAsset.asset_id == Asset.id)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(Asset).outerjoin(User, User.id == Asset.user_id).where(Asset.deleted_at.is_(None))
        if filters.job_id is not None:
            total_stmt = total_stmt.join(JobAsset, JobAsset.asset_id == Asset.id)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(Asset.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        return AdminAssetListResponse(
            items=[self._list_item(asset, user_email) for asset, user_email in rows],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_asset_detail(self, asset_id: uuid.UUID) -> AdminAssetDetailResponse:
        asset = await self._get_asset_or_404(asset_id)
        jobs = await self._get_asset_jobs(asset_id)
        return AdminAssetDetailResponse(
            asset=self._asset_payload(asset),
            user=self._user_payload(asset.user),
            jobs=[self._job_payload(job, role) for job, role in jobs],
            preview_url=None if asset.deleted_at else asset.public_url,
        )

    async def delete_asset(
        self,
        *,
        asset_id: uuid.UUID,
        admin: AdminUser,
        reason: str | None,
        request: Request | None = None,
    ) -> AdminAssetDeleteResponse:
        asset = await self._get_asset_or_404(asset_id)
        before = self._asset_payload(asset).model_dump()

        if asset.deleted_at is None:
            asset.deleted_at = datetime.now(timezone.utc)
            asset.deleted_by = admin.id
            asset.delete_reason = reason
            await self.session.flush()
            await self.session.refresh(asset)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="asset.delete",
            target_type="asset",
            target_id=asset.id,
            before_data={"asset": before},
            after_data={"asset": self._asset_payload(asset).model_dump()},
            metadata={"reason": reason},
            request=request,
        )
        return AdminAssetDeleteResponse(asset=self._asset_payload(asset))

    async def _get_asset_or_404(self, asset_id: uuid.UUID) -> Asset:
        stmt = (
            select(Asset)
            .where(Asset.id == asset_id)
            .options(selectinload(Asset.user))
        )
        result = await self.session.execute(stmt)
        asset = result.scalar_one_or_none()
        if asset is None:
            raise AppException(ASSET_NOT_FOUND, "Asset not found", status.HTTP_404_NOT_FOUND)
        return asset

    async def _get_asset_jobs(self, asset_id: uuid.UUID) -> list[tuple[Job, str]]:
        stmt = (
            select(Job, JobAsset.role)
            .join(JobAsset, JobAsset.job_id == Job.id)
            .where(JobAsset.asset_id == asset_id)
            .order_by(Job.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.all())

    def _apply_filters(self, stmt, filters: AdminAssetListFilter):
        if filters.type:
            stmt = stmt.where(Asset.type == filters.type)
        if filters.user_id is not None:
            stmt = stmt.where(Asset.user_id == filters.user_id)
        if filters.job_id is not None:
            stmt = stmt.where(JobAsset.job_id == filters.job_id)
        if filters.mime_type:
            stmt = stmt.where(Asset.mime_type == filters.mime_type)
        if filters.created_at_start is not None:
            stmt = stmt.where(Asset.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            stmt = stmt.where(Asset.created_at <= filters.created_at_end)
        return stmt

    @staticmethod
    def _list_item(asset: Asset, user_email: str | None) -> AdminAssetListItem:
        return AdminAssetListItem(
            id=str(asset.id),
            user_id=str(asset.user_id),
            user_email=user_email,
            type=asset.type,
            public_url=asset.public_url,
            width=asset.width,
            height=asset.height,
            mime_type=asset.mime_type,
            file_size=asset.file_size,
            created_at=asset.created_at.isoformat(),
        )

    @staticmethod
    def _asset_payload(asset: Asset) -> AdminAssetPayload:
        return AdminAssetPayload(
            id=str(asset.id),
            user_id=str(asset.user_id),
            type=asset.type,
            storage_bucket=asset.storage_bucket,
            storage_key=asset.storage_key,
            public_url=asset.public_url,
            preview_url=None if asset.deleted_at else asset.public_url,
            width=asset.width,
            height=asset.height,
            mime_type=asset.mime_type,
            file_size=asset.file_size,
            checksum=asset.checksum,
            deleted_at=asset.deleted_at.isoformat() if asset.deleted_at else None,
            deleted_by=str(asset.deleted_by) if asset.deleted_by else None,
            delete_reason=asset.delete_reason,
            created_at=asset.created_at.isoformat(),
        )

    @staticmethod
    def _user_payload(user: User | None) -> AdminAssetUserPayload | None:
        if user is None:
            return None
        return AdminAssetUserPayload(
            id=str(user.id),
            email=user.email,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
        )

    @staticmethod
    def _job_payload(job: Job, role: str) -> AdminAssetJobPayload:
        return AdminAssetJobPayload(
            id=str(job.id),
            type=job.type,
            status=job.status,
            prompt=job.prompt,
            role=role,
            created_at=job.created_at.isoformat(),
        )

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=ceil(total / page_size) if total else 0,
        )