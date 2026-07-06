"""Business logic for job lifecycle — creation, billing, and Celery dispatch."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Sequence

from fastapi import status
from fastapi.concurrency import run_in_threadpool
from celery import uuid as celery_uuid
from sqlalchemy import or_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppException, USER_BANNED
from app.modules.admin.configs.service import AdminConfigService
from app.modules.admin.models import UserBan
from app.modules.assets.models import Asset
from app.modules.jobs.models import Job
from app.modules.users.models import User
from app.modules.jobs.image_validation import (
    EditImageValidationError,
    ensure_model_file_size,
    validate_brush_mask_pair,
)
from app.modules.jobs.schemas import (
    TextToImageRequest,
    ImageToImageRequest,
    OldPhotoRestoreRequest,
    EditImageRequest,
)
from app.modules.billing.models import CreditTransaction
from app.modules.billing.service import BillingService, resolve_billing_feature_key
from app.modules.jobs.old_photo_restore_config import DEFAULT_OLD_PHOTO_RESTORE_PROMPT
from app.repositories.jobs import JobRepository
from app.repositories.assets import AssetRepository
from app.utils.r2_storage import r2_storage

JOB_DISPATCH_FAILED = "JOB_DISPATCH_FAILED"


class JobService:
    """Orchestrates job creation, billing, asset validation, and Celery dispatch."""

    OLD_PHOTO_RESTORE_PROMPT = DEFAULT_OLD_PHOTO_RESTORE_PROMPT

    VALID_JOB_TYPES = frozenset({
        "text_to_image",
        "image_to_image",
        "edit_image",
        "old_photo_restore",
    })

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._job_repo = JobRepository(session)
        self._asset_repo = AssetRepository(session)
        self._billing = BillingService(session)

    # ── Asset ownership validation ─────────────────────────────────────────

    async def _validate_assets_owned(
        self,
        user_id: uuid.UUID,
        asset_ids: list[uuid.UUID],
        description: str = "asset",
    ) -> list[uuid.UUID]:
        """Verify each asset ID belongs to the user. Returns valid IDs or raises."""
        if not asset_ids:
            return []
        found = await self._asset_repo.list_visible_by_ids(asset_ids)
        found_by_id = {a.id: a for a in found}
        missing = [aid for aid in asset_ids if aid not in found_by_id]
        if missing:
            raise ValueError(f"{description} not found or not owned: {missing}")
        not_mine = [aid for aid in asset_ids if found_by_id[aid].user_id != user_id]
        if not_mine:
            raise ValueError(f"{description} not owned by user: {not_mine}")
        return asset_ids

    async def _get_owned_assets_by_id(
        self,
        user_id: uuid.UUID,
        asset_ids: list[uuid.UUID],
        description: str = "asset",
    ) -> dict[uuid.UUID, Asset]:
        """Return visible owned assets keyed by ID or raise a validation error."""
        if not asset_ids:
            return {}
        found = await self._asset_repo.list_visible_by_ids(asset_ids)
        found_by_id = {asset.id: asset for asset in found}
        missing = [asset_id for asset_id in asset_ids if asset_id not in found_by_id]
        if missing:
            raise ValueError(f"{description} not found or not owned: {missing}")
        not_mine = [asset_id for asset_id in asset_ids if found_by_id[asset_id].user_id != user_id]
        if not_mine:
            raise ValueError(f"{description} not owned by user: {not_mine}")
        return found_by_id

    # ── Celery dispatch helper ──────────────────────────────────────────────

    def _dispatch_task(
        self,
        job: Job,
        task_name: str,
        payload: dict,
    ) -> str:
        """Send payload to Celery queue. Returns Celery task_id."""
        payload = dict(payload)
        # Import here to avoid loading Celery when the module is imported for type hints
        from app.workers.image_tasks import (
            text_to_image_task,
            image_to_image_task,
            edit_image_task,
        )

        task_map = {
            "text_to_image": text_to_image_task,
            "image_to_image": image_to_image_task,
            "edit_image": edit_image_task,
            "old_photo_restore": image_to_image_task,
        }
        task = task_map[task_name]
        job_id = payload.pop("job_id")
        if task_name in {"image_to_image", "old_photo_restore"}:
            reference_asset_ids = payload.pop("reference_asset_ids", None)
            if reference_asset_ids is None:
                reference_asset_ids = [payload.pop("reference_asset_id")]
            celery_result = task.delay(job_id, reference_asset_ids, **payload)
        elif task_name == "edit_image":
            original_asset_id = payload.pop("original_asset_id")
            mask_asset_id = payload.pop("mask_asset_id")
            celery_result = task.delay(job_id, original_asset_id, mask_asset_id, **payload)
        else:
            celery_result = task.delay(job_id, **payload)
        return celery_result.id

    async def _dispatch_and_mark_queued(
        self,
        *,
        job: Job,
        user_id: uuid.UUID,
        task_name: str,
        payload: dict,
        event_payload: dict | None = None,
    ) -> str:
        await self._job_repo.update_status(
            job_id=job.id,
            user_id=user_id,
            status="queued",
        )
        await self._job_repo.log_event(
            job.id,
            "job_queued_for_dispatch",
            message="Job committed before Celery dispatch",
            payload={"task_name": task_name, **(event_payload or {})},
        )
        await self._session.commit()

        try:
            task_id = self._dispatch_task(job, task_name, payload)
        except Exception as exc:
            await self._mark_dispatch_failed(job, user_id, exc)
            raise AppException(
                JOB_DISPATCH_FAILED,
                "任务派发失败，已自动退回本次消耗，请稍后重试",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        await self._job_repo.log_event(
            job.id,
            "job_dispatched",
            message=f"Celery task {task_id} enqueued",
            payload={"celery_task_id": task_id, **(event_payload or {})},
        )
        await self._session.commit()
        return task_id

    async def _mark_dispatch_failed(
        self,
        job: Job,
        user_id: uuid.UUID,
        exc: Exception,
    ) -> None:
        persisted = await self._job_repo.get_user_job(user_id, job.id, for_update=True)
        if persisted is None or persisted.status in {"succeeded", "failed", "canceled", "refunded"}:
            await self._session.rollback()
            return

        await self._refund_job_if_needed(persisted, reason="Task dispatch failed")
        await self._job_repo.update_status(
            job_id=persisted.id,
            user_id=user_id,
            status="failed",
            error_code=JOB_DISPATCH_FAILED,
            error_message="任务派发失败，已自动退回本次消耗，请稍后重试",
        )
        await self._job_repo.log_event(
            persisted.id,
            "job_dispatch_failed",
            message=str(exc),
            payload={"error_type": type(exc).__name__},
        )
        await self._session.commit()

    async def _refund_job_if_needed(self, job: Job, *, reason: str) -> None:
        metadata = dict(job.extra_metadata or {})
        if metadata.get("refunded") is True:
            return

        result = await self._billing.refund_for_failed_job(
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
        await self._job_repo.log_event(
            job.id,
            "job_refunded",
            reason,
            {
                "subscription_quota_restored": result.subscription_quota_used,
                "credits_refunded": result.credits_used,
            },
        )

    async def _ensure_user_not_banned(self, user_id: uuid.UUID) -> None:
        from datetime import datetime, timezone

        try:
            user_status_result = await self._session.execute(
                select(User.status).where(User.id == user_id).limit(1),
            )
            user_status = user_status_result.scalar_one_or_none()
        except (ConnectionRefusedError, OSError, OperationalError):
            if get_settings().app_env == "testing":
                return
            raise

        if user_status in {"disabled", "banned", "deleted"}:
            raise AppException(
                USER_BANNED,
                "User is not allowed to create jobs",
                status.HTTP_403_FORBIDDEN,
            )

        now = datetime.now(timezone.utc)
        stmt = (
            select(UserBan.id)
            .where(
                UserBan.user_id == user_id,
                UserBan.active.is_(True),
                or_(UserBan.banned_until.is_(None), UserBan.banned_until > now),
            )
            .limit(1)
        )
        try:
            result = await self._session.execute(stmt)
        except (ConnectionRefusedError, OSError, OperationalError):
            if get_settings().app_env == "testing":
                return
            raise

        if result.scalar_one_or_none() is not None:
            raise AppException(
                USER_BANNED,
                "User is banned",
                status.HTTP_403_FORBIDDEN,
            )

    # ── Core billing + job creation ────────────────────────────────────────

    async def _create_job_with_billing(
        self,
        user_id: uuid.UUID,
        job_type: str,
        prompt: str,
        result_count: int,
        quality: str,
        extra_job_kwargs: dict,
        feature_key_override: str | None = None,
    ) -> tuple[Job, bool]:
        """Deduct billing and create the job record. Returns (job, was_billed)."""
        await self._ensure_user_not_banned(user_id)
        feature_key = resolve_billing_feature_key(job_type, feature_key_override)

        result = await self._billing.check_and_consume_for_job(
            user_id, job_type, result_count, quality, feature_key,
        )
        cost = result.total_cost
        subscription_quota_used = result.subscription_quota_used
        credits_used = result.credits_used
        billed = cost > 0

        job = await self._job_repo.create_job(
            user_id=user_id,
            job_type=job_type,
            prompt=prompt,
            result_count=result_count,
            credits_cost=cost,
            subscription_quota_used=subscription_quota_used,
            credits_used=credits_used,
            **extra_job_kwargs,
        )
        if result.credit_transaction_id is not None:
            transaction = await self._session.get(CreditTransaction, result.credit_transaction_id)
            if transaction is not None:
                transaction.related_job_id = job.id
                await self._session.flush()
        return job, billed

    def _merge_prompt_blocks_metadata(
        self,
        metadata: dict | None,
        prompt_blocks: dict | None,
    ) -> dict | None:
        if not prompt_blocks:
            return metadata
        merged = dict(metadata or {})
        merged["prompt_blocks"] = prompt_blocks
        return merged

    async def _get_old_photo_restore_prompt(self) -> str:
        if get_settings().app_env == "testing":
            return DEFAULT_OLD_PHOTO_RESTORE_PROMPT
        try:
            return await AdminConfigService(self._session).get_old_photo_restore_prompt()
        except (ConnectionRefusedError, OSError, OperationalError):
            if get_settings().app_env == "testing":
                return DEFAULT_OLD_PHOTO_RESTORE_PROMPT
            raise
        except Exception:
            if get_settings().app_env == "testing":
                return DEFAULT_OLD_PHOTO_RESTORE_PROMPT
            raise

    # ── Text-to-image ──────────────────────────────────────────────────────

    async def create_text_to_image(
        self,
        user_id: uuid.UUID,
        request: TextToImageRequest,
    ) -> tuple[Job, str]:
        """Create a text-to-image job, bill, and dispatch Celery task.

        Returns (job, celery_task_id).
        Raises ValueError on validation error, AppException on insufficient credits.
        """
        metadata = {"feature_key": resolve_billing_feature_key("text_to_image", request.feature_key)}
        if request.style_preset:
            metadata["style_preset"] = request.style_preset

        job, was_billed = await self._create_job_with_billing(
            user_id=user_id,
            job_type="text_to_image",
            prompt=request.prompt,
            result_count=request.result_count,
            quality=request.quality,
            extra_job_kwargs={
                "negative_prompt": request.negative_prompt,
                "aspect_ratio": request.aspect_ratio,
                "image_size": request.image_size,
                "output_format": request.output_format,
                "metadata": self._merge_prompt_blocks_metadata(metadata, request.prompt_blocks),
            },
            feature_key_override=request.feature_key,
        )

        payload = {
            "job_id": str(job.id),
            "user_id": str(user_id),
            "prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "aspect_ratio": request.aspect_ratio,
            "image_size": request.image_size,
            "quality": request.quality,
            "output_format": request.output_format,
            "result_count": request.result_count,
            "style_preset": request.style_preset,
        }
        task_id = await self._dispatch_and_mark_queued(
            job=job,
            user_id=user_id,
            task_name="text_to_image",
            payload=payload,
        )
        return job, task_id

    # ── Image-to-image ──────────────────────────────────────────────────

    async def create_image_to_image(
        self,
        user_id: uuid.UUID,
        request: ImageToImageRequest,
    ) -> tuple[Job, str]:
        """Create an image-to-image job after validating reference asset ownership."""
        reference_asset_ids = list(request.reference_asset_ids or [request.reference_asset_id])
        await self._validate_assets_owned(
            user_id, reference_asset_ids, "reference_asset",
        )

        job, was_billed = await self._create_job_with_billing(
            user_id=user_id,
            job_type="image_to_image",
            prompt=request.prompt,
            result_count=request.result_count,
            quality=request.quality,
            extra_job_kwargs={
                "negative_prompt": request.negative_prompt,
                "aspect_ratio": request.aspect_ratio,
                "image_size": request.image_size,
                "output_format": request.output_format,
                "metadata": self._merge_prompt_blocks_metadata(
                    {
                        "feature_key": resolve_billing_feature_key(
                            "image_to_image",
                            request.feature_key,
                        ),
                        "reference_strength": request.reference_strength,
                        "reference_asset_ids": [str(asset_id) for asset_id in reference_asset_ids],
                    },
                    request.prompt_blocks,
                ),
            },
            feature_key_override=request.feature_key,
        )

        for index, asset_id in enumerate(reference_asset_ids):
            await self._job_repo.attach_asset_to_job(
                job_id=job.id,
                asset_id=asset_id,
                role="reference",
                sort_order=index,
            )

        payload = {
            "job_id": str(job.id),
            "user_id": str(user_id),
            "reference_asset_ids": [str(asset_id) for asset_id in reference_asset_ids],
            "prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "aspect_ratio": request.aspect_ratio,
            "image_size": request.image_size,
            "quality": request.quality,
            "output_format": request.output_format,
            "result_count": request.result_count,
            "reference_strength": request.reference_strength,
        }
        task_id = await self._dispatch_and_mark_queued(
            job=job,
            user_id=user_id,
            task_name="image_to_image",
            payload=payload,
            event_payload={
                "reference_asset_ids": [str(asset_id) for asset_id in reference_asset_ids],
            },
        )
        return job, task_id

    # ── Old-photo restore ─────────────────────────────────────────────────

    async def create_old_photo_restore(
        self,
        user_id: uuid.UUID,
        request: OldPhotoRestoreRequest,
    ) -> tuple[Job, str]:
        """Create an old-photo restoration job using the backend-managed prompt."""
        assets_by_id = await self._get_owned_assets_by_id(
            user_id,
            [request.image_asset_id],
            "old_photo",
        )
        source_asset = assets_by_id[request.image_asset_id]
        if not source_asset.public_url:
            raise ValueError(f"Old photo asset {request.image_asset_id} is not uploaded")

        prompt = await self._get_old_photo_restore_prompt()
        metadata = {
            "feature_key": "old_photo_restore",
            "feature_name": "老照片修复",
            "image_asset_id": str(request.image_asset_id),
            "reference_asset_ids": [str(request.image_asset_id)],
            "default_prompt_injected": True,
            "prompt_source": "default" if prompt == DEFAULT_OLD_PHOTO_RESTORE_PROMPT else "admin_config",
            "restore_mode": "old_photo_restore",
            "quality": request.quality,
            "size": request.image_size,
        }

        job, was_billed = await self._create_job_with_billing(
            user_id=user_id,
            job_type="old_photo_restore",
            prompt=prompt,
            result_count=request.result_count,
            quality=request.quality,
            extra_job_kwargs={
                "negative_prompt": None,
                "aspect_ratio": "1:1",
                "image_size": request.image_size,
                "quality": request.quality,
                "output_format": request.output_format,
                "metadata": metadata,
            },
            feature_key_override="old_photo_restore",
        )

        await self._job_repo.attach_asset_to_job(
            job_id=job.id,
            asset_id=request.image_asset_id,
            role="reference",
            sort_order=0,
        )

        payload = {
            "job_id": str(job.id),
            "user_id": str(user_id),
            "reference_asset_ids": [str(request.image_asset_id)],
            "prompt": prompt,
            "negative_prompt": None,
            "aspect_ratio": "1:1",
            "image_size": request.image_size,
            "quality": request.quality,
            "output_format": request.output_format,
            "result_count": request.result_count,
            "reference_strength": 1.0,
        }
        task_id = await self._dispatch_and_mark_queued(
            job=job,
            user_id=user_id,
            task_name="old_photo_restore",
            payload=payload,
            event_payload={
                "feature_key": "old_photo_restore",
                "image_asset_id": str(request.image_asset_id),
            },
        )
        return job, task_id

    # ── Edit-image ──────────────────────────────────────────────────────

    async def create_edit_image(
        self,
        user_id: uuid.UUID,
        request: EditImageRequest,
    ) -> tuple[Job, str]:
        """Create an edit-image job after validating original and mask assets."""
        assets_by_id = await self._get_owned_assets_by_id(
            user_id,
            [request.original_asset_id, request.mask_asset_id],
            "asset",
        )
        original_asset = assets_by_id[request.original_asset_id]
        mask_asset = assets_by_id[request.mask_asset_id]

        if not original_asset.public_url:
            raise ValueError(f"Original image asset {request.original_asset_id} is not uploaded")
        if not mask_asset.public_url:
            raise ValueError(f"Mask asset {request.mask_asset_id} is not uploaded")
        if mask_asset.mime_type != "image/png":
            raise EditImageValidationError("Mask must be a PNG image")

        ensure_model_file_size("Original image", original_asset.file_size)
        ensure_model_file_size("Mask image", mask_asset.file_size)

        original_bytes = await run_in_threadpool(
            r2_storage.download_bytes,
            original_asset.storage_key,
        )
        mask_bytes = await run_in_threadpool(
            r2_storage.download_bytes,
            mask_asset.storage_key,
        )
        validation = validate_brush_mask_pair(original_bytes, mask_bytes)

        metadata = {
            "image_asset_id": str(request.original_asset_id),
            "original_asset_id": str(request.original_asset_id),
            "mask_asset_id": str(request.mask_asset_id),
            "prompt": request.prompt,
            "quality": request.quality,
            "size": request.image_size,
            "edit_mode": "brush_mask",
            "mask_alpha_rule": {
                "painted": 0,
                "unpainted": 255,
            },
            "validation": asdict(validation),
        }

        job, was_billed = await self._create_job_with_billing(
            user_id=user_id,
            job_type="edit_image",
            prompt=request.prompt,
            result_count=request.result_count,
            quality=request.quality,
            extra_job_kwargs={
                "negative_prompt": request.negative_prompt,
                "image_size": request.image_size,
                "output_format": request.output_format,
                "metadata": self._merge_prompt_blocks_metadata(metadata, request.prompt_blocks),
            },
            feature_key_override=request.feature_key,
        )

        await self._job_repo.attach_asset_to_job(
            job_id=job.id,
            asset_id=request.original_asset_id,
            role="input_image",
            sort_order=0,
        )
        await self._job_repo.attach_asset_to_job(
            job_id=job.id,
            asset_id=request.mask_asset_id,
            role="input_mask",
            sort_order=1,
        )

        payload = {
            "job_id": str(job.id),
            "user_id": str(user_id),
            "original_asset_id": str(request.original_asset_id),
            "mask_asset_id": str(request.mask_asset_id),
            "prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "image_size": request.image_size,
            "quality": request.quality,
            "output_format": request.output_format,
            "result_count": request.result_count,
        }
        task_id = await self._dispatch_and_mark_queued(
            job=job,
            user_id=user_id,
            task_name="edit_image",
            payload=payload,
            event_payload={
                "original_asset_id": str(request.original_asset_id),
                "mask_asset_id": str(request.mask_asset_id),
            },
        )
        return job, task_id

    # ── Cancel ──────────────────────────────────────────────────────────

    async def cancel_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> Job | None:
        """Cancel a job and refund entitlements.

        Only pending/queued jobs are eligible for cancellation and refund.
        Processing jobs cannot be safely canceled — they continue executing
        on the worker. Refunding a processing job is skipped because:
          (a) the image may still be generated and uploaded, creating a paid
              asset with no record of payment, and
          (b) the worker would still write the result if the job is not
              terminal when it completes.
        """
        job = await self._job_repo.get_user_job(user_id, job_id, for_update=True)
        if job is None:
            return None

        if job.status in ("succeeded", "failed", "canceled", "refunded"):
            return job  # nothing to do

        if job.status == "processing":
            # Do NOT refund — the worker may still generate and upload.
            # Only mark as canceled; the worker will notice the status
            # change and skip result-writing via _is_terminal().
            await self._job_repo.update_status(
                job_id=job_id, user_id=user_id, status="canceled",
            )
            await self._job_repo.log_event(
                job_id,
                "job_canceled_during_processing",
                message="Canceled while processing — refund withheld",
            )
            return await self._job_repo.get_user_job(user_id, job_id)

        # pending / queued — safe to cancel and refund
        if job.status in ("pending", "queued"):
            await self._billing.refund_for_failed_job(
                user_id=user_id,
                job_id=job_id,
                job_subscription_quota_used=job.subscription_quota_used,
                job_credits_used=job.credits_used,
                job_type=job.type,
                feature_key=self._job_feature_key(job),
            )
            new_status = "canceled"
            await self._job_repo.update_status(
                job_id=job_id, user_id=user_id, status=new_status,
            )
            await self._job_repo.log_event(
                job_id,
                "job_canceled",
                message=f"Canceled: sub_quota={job.subscription_quota_used}, credits={job.credits_used}",
            )
            return await self._job_repo.get_user_job(user_id, job_id)

        return job

    @staticmethod
    def _job_feature_key(job: Job) -> str | None:
        metadata = job.extra_metadata if isinstance(job.extra_metadata, dict) else {}
        feature_key = metadata.get("feature_key")
        return feature_key if isinstance(feature_key, str) and feature_key else None

    # ── Read ───────────────────────────────────────────────────────────

    async def get_job(
        self, user_id: uuid.UUID, job_id: uuid.UUID,
    ) -> Job | None:
        return await self._job_repo.get_user_job(user_id, job_id)

    async def list_jobs(
        self,
        user_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        job_type_filter: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[Job], int]:
        jobs = await self._job_repo.list_user_jobs(
            user_id,
            status_filter=status_filter,
            job_type_filter=job_type_filter,
            offset=offset,
            limit=limit,
        )
        return jobs, len(jobs)
