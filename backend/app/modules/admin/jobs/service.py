import uuid
from datetime import datetime, timezone
from math import ceil
from typing import Any

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException, JOB_NOT_FOUND
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.jobs.schemas import (
    AdminJobActionResponse,
    AdminJobAssetPayload,
    AdminJobBillingPayload,
    AdminJobDetailResponse,
    AdminJobEventPayload,
    AdminJobListFilter,
    AdminJobListItem,
    AdminJobListResponse,
    AdminJobPayload,
    AdminJobUserPayload,
    Pagination,
)
from app.modules.admin.models import AdminUser
from app.modules.assets.models import Asset
from app.modules.billing.service import BillingService
from app.modules.jobs.models import Job, JobAsset, JobEvent
from app.modules.users.models import User

ADMIN_JOB_INVALID_STATUS = "ADMIN_JOB_INVALID_STATUS"
ADMIN_JOB_RETRY_FAILED = "ADMIN_JOB_RETRY_FAILED"
JOB_DISPATCH_FAILED = "JOB_DISPATCH_FAILED"

INPUT_IMAGE_ROLES = {"input", "input_image"}
INPUT_MASK_ROLES = {"mask", "input_mask"}
OUTPUT_ASSET_ROLES = {"output", "output_image", "thumbnail"}
THUMBNAIL_ROLES = {"thumbnail", "output_image", "output"}


class AdminJobService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_jobs(self, filters: AdminJobListFilter) -> AdminJobListResponse:
        base_stmt = (
            select(Job, User.email.label("user_email"))
            .outerjoin(User, User.id == Job.user_id)
            .options(selectinload(Job.job_assets).selectinload(JobAsset.asset))
        )
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(Job).outerjoin(User, User.id == Job.user_id)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(Job.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        return AdminJobListResponse(
            items=[self._list_item(job, user_email) for job, user_email in rows],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_job_detail(self, job_id: uuid.UUID) -> AdminJobDetailResponse:
        job = await self._get_job_or_404(job_id)
        return self._detail_payload(job)

    async def retry_job(
        self,
        *,
        job_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminJobActionResponse:
        original = await self._get_job_or_404(job_id)
        if original.status != "failed":
            raise AppException(
                ADMIN_JOB_INVALID_STATUS,
                "Only failed jobs can be retried",
                status.HTTP_400_BAD_REQUEST,
            )
        original_payload = self._job_payload(original).model_dump()

        retry_metadata = dict(original.extra_metadata or {})
        retry_metadata.update({
            "original_job_id": str(original.id),
            "retried_by_admin_user_id": str(admin.id),
        })

        new_job = Job(
            user_id=original.user_id,
            type=original.type,
            status="pending",
            prompt=original.prompt,
            negative_prompt=original.negative_prompt,
            model_name=original.model_name,
            aspect_ratio=original.aspect_ratio,
            image_size=original.image_size,
            quality=original.quality,
            output_format=original.output_format,
            result_count=original.result_count,
            credits_cost=original.credits_cost,
            subscription_quota_used=0,
            credits_used=0,
            extra_metadata=retry_metadata,
        )
        self.session.add(new_job)
        await self.session.flush()
        await self.session.refresh(new_job)

        for job_asset in sorted(original.job_assets, key=lambda item: item.sort_order):
            if job_asset.role in OUTPUT_ASSET_ROLES:
                continue
            self.session.add(JobAsset(
                job_id=new_job.id,
                asset_id=job_asset.asset_id,
                role=job_asset.role,
                sort_order=job_asset.sort_order,
            ))
        await self.session.flush()

        await self._log_event(
            original.id,
            "admin_job_retry_requested",
            "Admin requested job retry",
            {"new_job_id": str(new_job.id), "admin_user_id": str(admin.id)},
        )
        await self._log_event(
            new_job.id,
            "admin_job_retry_created",
            "Retry job created from failed job",
            {"original_job_id": str(original.id), "admin_user_id": str(admin.id)},
        )
        new_job.status = "queued"
        new_job.queued_at = datetime.now(timezone.utc)
        await self._log_event(
            new_job.id,
            "job_queued_for_dispatch",
            "Retry job committed before Celery dispatch",
            {"original_job_id": str(original.id), "admin_user_id": str(admin.id)},
        )
        await self.session.commit()

        try:
            task_id = self._dispatch_retry_task(new_job, original.job_assets)
        except Exception as exc:
            await self._mark_retry_dispatch_failed(new_job.id, exc)
            raise AppException(
                JOB_DISPATCH_FAILED,
                "任务派发失败，请稍后重试",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        await self._log_event(
            new_job.id,
            "job_dispatched",
            f"Celery task {task_id} enqueued by admin retry",
            {"celery_task_id": task_id, "original_job_id": str(original.id)},
        )

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="job.retry",
            target_type="job",
            target_id=original.id,
            before_data={"job": original_payload},
            after_data={"new_job_id": str(new_job.id)},
            metadata={"celery_task_id": task_id},
            request=request,
        )

        await self.session.commit()
        await self.session.refresh(new_job)
        return AdminJobActionResponse(job=self._job_payload(original), new_job=self._job_payload(new_job))

    async def cancel_job(
        self,
        *,
        job_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminJobActionResponse:
        job = await self._get_job_or_404(job_id, for_update=True)
        before = self._job_payload(job).model_dump()
        refunded = False
        refund_payload = None

        if job.status not in {"pending", "queued", "processing", "canceled"}:
            raise AppException(
                ADMIN_JOB_INVALID_STATUS,
                "Only pending, queued, or processing jobs can be canceled",
                status.HTTP_400_BAD_REQUEST,
            )

        if job.status != "canceled":
            refund_payload = await self._refund_job_if_needed(job, reason="Admin canceled job")
            refunded = bool(refund_payload and refund_payload.get("refunded"))
            job.status = "canceled"
            job.finished_at = datetime.now(timezone.utc)
            await self._log_event(
                job.id,
                "admin_job_canceled",
                "Admin canceled job",
                {"admin_user_id": str(admin.id), "refund": refund_payload},
            )

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="job.cancel",
            target_type="job",
            target_id=job.id,
            before_data={"job": before},
            after_data={"job": self._job_payload(job).model_dump(), "refund": refund_payload},
            request=request,
        )
        await self.session.flush()
        await self.session.refresh(job)
        return AdminJobActionResponse(job=self._job_payload(job), refunded=refunded, refund=refund_payload)

    async def refund_job(
        self,
        *,
        job_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminJobActionResponse:
        job = await self._get_job_or_404(job_id, for_update=True)
        before = self._job_payload(job).model_dump()
        refund_payload = await self._refund_job_if_needed(job, reason="Admin refunded job")
        refunded = bool(refund_payload and refund_payload.get("refunded"))

        if job.status != "refunded":
            job.status = "refunded"
            job.finished_at = job.finished_at or datetime.now(timezone.utc)
        await self._log_event(
            job.id,
            "admin_job_refunded",
            "Admin refunded job" if refunded else "Admin refund requested; already refunded",
            {"admin_user_id": str(admin.id), "refund": refund_payload},
        )

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="job.refund",
            target_type="job",
            target_id=job.id,
            before_data={"job": before},
            after_data={"job": self._job_payload(job).model_dump(), "refund": refund_payload},
            request=request,
        )
        await self.session.flush()
        await self.session.refresh(job)
        return AdminJobActionResponse(job=self._job_payload(job), refunded=refunded, refund=refund_payload)

    async def _refund_job_if_needed(self, job: Job, *, reason: str) -> dict[str, Any]:
        metadata = dict(job.extra_metadata or {})
        if metadata.get("refunded") is True or job.status == "refunded":
            return {"refunded": False, "already_refunded": True}

        result = await BillingService(self.session).refund_for_failed_job(
            user_id=job.user_id,
            job_id=job.id,
            job_subscription_quota_used=job.subscription_quota_used,
            job_credits_used=job.credits_used,
            job_type=job.type,
            feature_key=self._job_feature_key(job),
        )
        metadata.update({
            "refunded": True,
            "refunded_at": datetime.now(timezone.utc).isoformat(),
            "refund_reason": reason,
        })
        job.extra_metadata = metadata
        await self._log_event(
            job.id,
            "job_refunded",
            reason,
            {
                "subscription_quota_restored": result.subscription_quota_used,
                "credits_refunded": result.credits_used,
            },
        )
        return {
            "refunded": True,
            "subscription_quota_restored": result.subscription_quota_used,
            "credits_refunded": result.credits_used,
        }

    async def _mark_retry_dispatch_failed(self, job_id: uuid.UUID, exc: Exception) -> None:
        job = await self._get_job_or_404(job_id, for_update=True)
        if job.status in {"succeeded", "failed", "canceled", "refunded"}:
            await self.session.rollback()
            return

        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        job.error_code = JOB_DISPATCH_FAILED
        job.error_message = "任务派发失败，请稍后重试"
        await self._log_event(
            job.id,
            "job_dispatch_failed",
            str(exc),
            {"error_type": type(exc).__name__},
        )
        await self.session.commit()

    async def _get_job_or_404(self, job_id: uuid.UUID, *, for_update: bool = False) -> Job:
        stmt = (
            select(Job)
            .where(Job.id == job_id)
            .options(
                selectinload(Job.user),
                selectinload(Job.job_assets).selectinload(JobAsset.asset),
                selectinload(Job.events),
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        job = result.scalar_one_or_none()
        if job is None:
            raise AppException(JOB_NOT_FOUND, "Job not found", status.HTTP_404_NOT_FOUND)
        return job

    def _apply_filters(self, stmt, filters: AdminJobListFilter):
        if filters.type:
            stmt = stmt.where(Job.type == filters.type)
        if filters.status:
            stmt = stmt.where(Job.status == filters.status)
        if filters.user_id is not None:
            stmt = stmt.where(Job.user_id == filters.user_id)
        if filters.keyword:
            keyword = filters.keyword.strip()
            if keyword:
                like = f"%{keyword}%"
                conditions = [Job.prompt.ilike(like), Job.error_message.ilike(like)]
                try:
                    conditions.append(Job.id == uuid.UUID(keyword))
                except ValueError:
                    pass
                stmt = stmt.where(or_(*conditions))
        if filters.created_at_start is not None:
            stmt = stmt.where(Job.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            stmt = stmt.where(Job.created_at <= filters.created_at_end)
        return stmt

    def _detail_payload(self, job: Job) -> AdminJobDetailResponse:
        assets = [self._asset_payload(job_asset) for job_asset in sorted(job.job_assets, key=lambda item: item.sort_order)]
        input_assets = [asset for asset in assets if asset.role in INPUT_IMAGE_ROLES]
        reference_assets = [asset for asset in assets if asset.role == "reference"]
        output_assets = [asset for asset in assets if asset.role in OUTPUT_ASSET_ROLES]
        mask_asset = next((asset for asset in assets if asset.role in INPUT_MASK_ROLES), None)

        return AdminJobDetailResponse(
            job=self._job_payload(job),
            input_assets=input_assets,
            mask_asset=mask_asset,
            reference_assets=reference_assets,
            output_assets=output_assets,
            job_events=[self._event_payload(event) for event in sorted(job.events, key=lambda item: item.created_at)],
            user=self._user_payload(job.user),
            billing=AdminJobBillingPayload(
                credits_cost=job.credits_cost,
                credits_used=job.credits_used,
                subscription_quota_used=job.subscription_quota_used,
                refunded=self._is_refunded(job),
            ),
            openai_usage=job.openai_usage,
        )

    def _list_item(self, job: Job, user_email: str | None) -> AdminJobListItem:
        return AdminJobListItem(
            id=str(job.id),
            user_id=str(job.user_id),
            user_email=user_email,
            type=job.type,
            status=job.status,
            prompt=job.prompt,
            thumbnail_url=self._thumbnail_url(job),
            credits_cost=job.credits_cost,
            credits_used=job.credits_used,
            subscription_quota_used=job.subscription_quota_used,
            created_at=job.created_at.isoformat(),
            finished_at=job.finished_at.isoformat() if job.finished_at else None,
            error_message=job.error_message,
        )

    @staticmethod
    def _job_payload(job: Job) -> AdminJobPayload:
        return AdminJobPayload(
            id=str(job.id),
            user_id=str(job.user_id),
            type=job.type,
            status=job.status,
            prompt=job.prompt,
            negative_prompt=job.negative_prompt,
            model_name=job.model_name,
            aspect_ratio=job.aspect_ratio,
            image_size=job.image_size,
            quality=job.quality,
            output_format=job.output_format,
            result_count=job.result_count,
            credits_cost=job.credits_cost,
            subscription_quota_used=job.subscription_quota_used,
            credits_used=job.credits_used,
            error_code=job.error_code,
            error_message=job.error_message,
            openai_request_id=job.openai_request_id,
            openai_usage=job.openai_usage,
            metadata=job.extra_metadata,
            queued_at=job.queued_at.isoformat() if job.queued_at else None,
            started_at=job.started_at.isoformat() if job.started_at else None,
            finished_at=job.finished_at.isoformat() if job.finished_at else None,
            created_at=job.created_at.isoformat(),
            updated_at=job.updated_at.isoformat() if job.updated_at else None,
        )

    @staticmethod
    def _asset_payload(job_asset: JobAsset) -> AdminJobAssetPayload:
        asset = job_asset.asset
        return AdminJobAssetPayload(
            id=str(asset.id),
            role=job_asset.role,
            type=asset.type,
            public_url=asset.public_url,
            width=asset.width,
            height=asset.height,
            mime_type=asset.mime_type,
            file_size=asset.file_size,
            sort_order=job_asset.sort_order,
            created_at=asset.created_at.isoformat() if asset.created_at else None,
        )

    @staticmethod
    def _event_payload(event: JobEvent) -> AdminJobEventPayload:
        return AdminJobEventPayload(
            id=str(event.id),
            event_type=event.event_type,
            message=event.message,
            payload=event.payload,
            created_at=event.created_at.isoformat(),
        )

    @staticmethod
    def _user_payload(user: User | None) -> AdminJobUserPayload | None:
        if user is None:
            return None
        return AdminJobUserPayload(
            id=str(user.id),
            email=user.email,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
        )

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _is_refunded(job: Job) -> bool:
        return job.status == "refunded" or bool((job.extra_metadata or {}).get("refunded"))

    @staticmethod
    def _job_feature_key(job: Job) -> str | None:
        metadata = job.extra_metadata if isinstance(job.extra_metadata, dict) else {}
        feature_key = metadata.get("feature_key")
        return feature_key if isinstance(feature_key, str) and feature_key else None

    @staticmethod
    def _thumbnail_url(job: Job) -> str | None:
        sorted_assets = sorted(job.job_assets, key=lambda item: (0 if item.role == "thumbnail" else 1, item.sort_order))
        for job_asset in sorted_assets:
            if job_asset.role in THUMBNAIL_ROLES and job_asset.asset and job_asset.asset.public_url:
                return job_asset.asset.public_url
        return None

    async def _log_event(
        self,
        job_id: uuid.UUID,
        event_type: str,
        message: str | None = None,
        payload: dict | None = None,
    ) -> JobEvent:
        event = JobEvent(job_id=job_id, event_type=event_type, message=message, payload=payload)
        self.session.add(event)
        await self.session.flush()
        return event

    def _dispatch_retry_task(self, job: Job, original_assets: list[JobAsset]) -> str:
        from app.workers.image_tasks import (
            edit_image_task,
            image_to_image_task,
            text_to_image_task,
        )

        payload = {
            "prompt": job.prompt,
            "negative_prompt": job.negative_prompt,
            "aspect_ratio": job.aspect_ratio,
            "image_size": job.image_size,
            "quality": job.quality,
            "output_format": job.output_format,
            "result_count": job.result_count,
        }
        metadata = job.extra_metadata or {}

        if job.type == "text_to_image":
            payload["style_preset"] = metadata.get("style_preset")
            return text_to_image_task.delay(str(job.id), **payload).id

        if job.type in {"image_to_image", "old_photo_restore"}:
            reference_assets = [
                item.asset_id
                for item in sorted(original_assets, key=lambda asset: asset.sort_order)
                if item.role == "reference"
            ]
            if not reference_assets:
                raise AppException(ADMIN_JOB_RETRY_FAILED, "Missing reference asset", status.HTTP_400_BAD_REQUEST)
            payload["reference_strength"] = metadata.get(
                "reference_strength",
                1.0 if job.type == "old_photo_restore" else 0.75,
            )
            return image_to_image_task.delay(
                str(job.id),
                [str(asset_id) for asset_id in reference_assets],
                **payload,
            ).id

        if job.type == "multi_image_fusion":
            raise AppException(
                ADMIN_JOB_RETRY_FAILED,
                "Multi-image fusion is no longer available.",
                status.HTTP_410_GONE,
            )

        if job.type == "edit_image":
            original_asset = self._first_asset_id(original_assets, INPUT_IMAGE_ROLES)
            mask_asset = self._first_asset_id(original_assets, INPUT_MASK_ROLES)
            if original_asset is None or mask_asset is None:
                raise AppException(ADMIN_JOB_RETRY_FAILED, "Missing edit assets", status.HTTP_400_BAD_REQUEST)
            return edit_image_task.delay(str(job.id), str(original_asset), str(mask_asset), **payload).id

        raise AppException(ADMIN_JOB_RETRY_FAILED, f"Unsupported job type: {job.type}", status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _first_asset_id(job_assets: list[JobAsset], roles: set[str]) -> uuid.UUID | None:
        for item in sorted(job_assets, key=lambda asset: asset.sort_order):
            if item.role in roles:
                return item.asset_id
        return None
