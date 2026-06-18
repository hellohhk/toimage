"""Job repository."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.repositories.base import BaseRepository
from app.modules.jobs.models import Job, JobAsset, JobEvent

OUTPUT_ASSET_ROLES = ("output", "output_image")


class JobRepository(BaseRepository[Job]):
    __model__ = Job

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_by_id(self, id: uuid.UUID) -> Job | None:
        return await super().get_by_id(id)

    # ── Job lifecycle ─────────────────────────────────────────────────────────

    async def create_job(
        self,
        user_id: uuid.UUID,
        job_type: str,
        prompt: str,
        *,
        negative_prompt: str | None = None,
        model_name: str = "gpt-image-2",
        aspect_ratio: str = "1:1",
        image_size: str = "1024x1024",
        quality: str = "high",
        output_format: str = "png",
        result_count: int = 1,
        credits_cost: int = 1,
        subscription_quota_used: int = 0,
        credits_used: int = 0,
        metadata: dict | None = None,
    ) -> Job:
        """Create a new pending job."""
        return await self.create(
            user_id=user_id,
            type=job_type,
            status="pending",
            prompt=prompt,
            negative_prompt=negative_prompt,
            model_name=model_name,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            quality=quality,
            output_format=output_format,
            result_count=result_count,
            credits_cost=credits_cost,
            subscription_quota_used=subscription_quota_used,
            credits_used=credits_used,
            extra_metadata=metadata,
        )

    async def update_status(
        self,
        job_id: uuid.UUID,
        user_id: uuid.UUID,
        status: str,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
        openai_request_id: str | None = None,
        openai_usage: dict | None = None,
    ) -> Job | None:
        """Update job status with full audit trail and timestamps."""
        job = await self.get_user_job(user_id, job_id)
        if job is None:
            return None

        job.status = status

        now = datetime.now(timezone.utc)
        if status == "queued":
            job.queued_at = now
        elif status == "processing":
            job.started_at = now
        elif status in ("succeeded", "failed", "canceled", "refunded"):
            job.finished_at = now

        if error_code is not None:
            job.error_code = error_code
        if error_message is not None:
            job.error_message = error_message
        if openai_request_id is not None:
            job.openai_request_id = openai_request_id
        if openai_usage is not None:
            job.openai_usage = openai_usage

        await self._session.flush()
        await self._session.refresh(job)
        return job

    async def get_user_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Job | None:
        """Fetch a job only if it belongs to the given user."""
        stmt = (
            select(Job)
            .where(
                Job.id == job_id,
                Job.user_id == user_id,
            )
            .options(selectinload(Job.job_assets).selectinload(JobAsset.asset))
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_user_jobs(
        self,
        user_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        job_type_filter: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Job]:
        """Paginated job list for a user, newest first."""
        stmt = (
            select(Job)
            .where(Job.user_id == user_id)
            .options(selectinload(Job.job_assets).selectinload(JobAsset.asset))
        )
        if status_filter is not None:
            stmt = stmt.where(Job.status == status_filter)
        if job_type_filter is not None:
            stmt = stmt.where(Job.type == job_type_filter)
        stmt = (
            stmt.order_by(Job.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    # ── Job ↔ Asset relation ──────────────────────────────────────────────────

    async def attach_asset_to_job(
        self,
        job_id: uuid.UUID,
        asset_id: uuid.UUID,
        role: str,
        sort_order: int = 0,
    ) -> JobAsset:
        """Link an asset to a job with a given role."""
        job_asset = JobAsset(
            job_id=job_id,
            asset_id=asset_id,
            role=role,
            sort_order=sort_order,
        )
        self._session.add(job_asset)
        await self._session.flush()
        await self._session.refresh(job_asset)
        return job_asset

    async def get_job_assets(self, job_id: uuid.UUID) -> list[JobAsset]:
        """Fetch all assets attached to a job."""
        stmt = (
            select(JobAsset)
            .where(JobAsset.job_id == job_id)
            .order_by(JobAsset.sort_order)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_result_assets(self, job_id: uuid.UUID) -> list[JobAsset]:
        """Fetch output assets for a job."""
        stmt = (
            select(JobAsset)
            .where(JobAsset.job_id == job_id, JobAsset.role.in_(OUTPUT_ASSET_ROLES))
            .order_by(JobAsset.sort_order)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    # ── Job events ─────────────────────────────────────────────────────────────

    async def log_event(
        self,
        job_id: uuid.UUID,
        event_type: str,
        message: str | None = None,
        payload: dict | None = None,
    ) -> JobEvent:
        """Append an immutable event log entry to a job."""
        event = JobEvent(
            job_id=job_id,
            event_type=event_type,
            message=message,
            payload=payload,
        )
        self._session.add(event)
        await self._session.flush()
        await self._session.refresh(event)
        return event

    async def list_events(self, job_id: uuid.UUID) -> list[JobEvent]:
        """Fetch all events for a job in chronological order."""
        stmt = (
            select(JobEvent)
            .where(JobEvent.job_id == job_id)
            .order_by(JobEvent.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def update(self, id: uuid.UUID, **updates: Any) -> Job | None:
        return await super().update(id, **updates)
