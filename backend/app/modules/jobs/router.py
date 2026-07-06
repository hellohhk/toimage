"""FastAPI router for AI image generation job endpoints."""

import uuid

from fastapi import APIRouter, Depends, status

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.modules.auth.dependencies import get_current_user_id
from app.core.exceptions import AppException, FEATURE_DISABLED, JOB_NOT_FOUND, INSUFFICIENT_CREDITS
from app.core.responses import success
from app.modules.billing.service import BillingService
from app.modules.jobs.service import JobService
from app.modules.jobs.schemas import (
    TextToImageRequest,
    ImageToImageRequest,
    OldPhotoRestoreRequest,
    EditImageRequest,
    JobResponse,
    JobAssetResponse,
    JobCostEstimate,
)


router = APIRouter(prefix="/v1/jobs", tags=["jobs"])

OUTPUT_ASSET_ROLES = {"output", "output_image"}
USER_VISIBLE_JOB_FAILURE_CODE = "MODEL_CONNECTION_FAILED"
USER_VISIBLE_JOB_FAILURE_MESSAGE = "由于网络波动，连接至模型失败，请稍后再试"
USER_VISIBLE_FAILED_METADATA_KEYS = {
    "edit_mode",
    "feature_key",
    "feature_name",
    "image_asset_id",
    "mask_asset_id",
    "original_asset_id",
    "prompt_blocks",
    "quality",
    "reference_asset_ids",
    "reference_strength",
    "restore_mode",
    "size",
    "style_preset",
}


def _user_visible_error_fields(job) -> tuple[str | None, str | None]:
    if job.status == "failed":
        return USER_VISIBLE_JOB_FAILURE_CODE, USER_VISIBLE_JOB_FAILURE_MESSAGE
    return job.error_code, job.error_message


def _user_visible_metadata(job) -> dict | None:
    metadata = job.extra_metadata if isinstance(job.extra_metadata, dict) else None
    if metadata is None:
        return None
    if job.status != "failed":
        return metadata
    return {
        key: value
        for key, value in metadata.items()
        if key in USER_VISIBLE_FAILED_METADATA_KEYS
    } or None


def _job_asset_to_response(job_asset) -> JobAssetResponse | None:
    asset = getattr(job_asset, "asset", None)
    if asset is None:
        return None
    is_deleted = getattr(asset, "deleted_at", None) is not None
    return JobAssetResponse(
        asset_id=asset.id,
        role=job_asset.role,
        public_url=None if is_deleted else asset.public_url,
        width=asset.width,
        height=asset.height,
        mime_type=asset.mime_type,
        file_size=asset.file_size,
        sort_order=job_asset.sort_order,
        deleted=is_deleted,
        display_message="资源已删除" if is_deleted else None,
    )


def _job_to_response(job) -> JobResponse:
    job_assets = []
    if "job_assets" in getattr(job, "__dict__", {}):
        job_assets = getattr(job, "job_assets", []) or []
    attached_assets = [
        item
        for job_asset in sorted(job_assets, key=lambda ja: ja.sort_order)
        if (item := _job_asset_to_response(job_asset)) is not None
    ]
    input_assets = [item for item in attached_assets if item.role not in OUTPUT_ASSET_ROLES]
    output_assets = [item for item in attached_assets if item.role in OUTPUT_ASSET_ROLES]
    error_code, error_message = _user_visible_error_fields(job)
    return JobResponse(
        id=job.id,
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
        error_code=error_code,
        error_message=error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
        queued_at=job.queued_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        metadata=_user_visible_metadata(job),
        result_asset_ids=[item.asset_id for item in output_assets],
        input_assets=input_assets,
        output_assets=output_assets,
    )


def _job_response(job, celery_task_id: str | None = None) -> dict:
    resp = _job_to_response(job)
    result = {"success": True, "data": resp}
    if celery_task_id:
        result["celery_task_id"] = celery_task_id
    return result


# ── Type-specific creation endpoints ─────────────────────────────────────────────

@router.post("/text-to-image", status_code=status.HTTP_201_CREATED)
async def create_text_to_image(
    request: TextToImageRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Create a text-to-image generation job.

    Billing is deducted immediately. Returns the job and Celery task ID.
    """
    svc = JobService(session)
    try:
        job, task_id = await svc.create_text_to_image(user_id, request)
    except ValueError as e:
        raise AppException("VALIDATION_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
    except AppException as e:
        if e.code == INSUFFICIENT_CREDITS:
            raise
        raise
    return _job_response(job, task_id)


@router.post("/image-to-image", status_code=status.HTTP_201_CREATED)
async def create_image_to_image(
    request: ImageToImageRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Create an image-to-image generation job.

    The reference_asset_id must belong to the authenticated user and already
    be confirmed (upload complete).
    """
    svc = JobService(session)
    try:
        job, task_id = await svc.create_image_to_image(user_id, request)
    except ValueError as e:
        raise AppException("VALIDATION_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
    except AppException as e:
        if e.code == INSUFFICIENT_CREDITS:
            raise
        raise
    return _job_response(job, task_id)


@router.post("/old-photo-restore", status_code=status.HTTP_201_CREATED)
async def create_old_photo_restore(
    request: OldPhotoRestoreRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Create an old-photo restoration job with the backend-managed prompt."""
    svc = JobService(session)
    try:
        job, task_id = await svc.create_old_photo_restore(user_id, request)
    except ValueError as e:
        raise AppException("VALIDATION_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
    except AppException as e:
        if e.code in {INSUFFICIENT_CREDITS, FEATURE_DISABLED}:
            raise
        raise
    return _job_response(job, task_id)


@router.post("/multi-image-fusion", status_code=status.HTTP_201_CREATED)
async def create_multi_image_fusion(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Multi-image fusion is retired; keep the route for old clients."""
    _ = user_id
    try:
        cost = await BillingService(session).get_job_cost("multi_image_fusion")
    except ValueError as e:
        raise AppException("INVALID_JOB_TYPE", str(e), status.HTTP_400_BAD_REQUEST)
    if not cost.enabled:
        raise AppException(
            FEATURE_DISABLED,
            "该功能暂未开放",
            status.HTTP_403_FORBIDDEN,
        )
    raise AppException(
        FEATURE_DISABLED,
        "Multi-image fusion is no longer available.",
        status.HTTP_410_GONE,
    )

@router.post("/edit-image", status_code=status.HTTP_201_CREATED)
async def create_edit_image(
    request: EditImageRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Create an edit-image job with a mask.

    Both image_asset_id and mask_asset_id must belong to the user.
    The mask is validated as an RGBA PNG matching the original dimensions.
    """
    svc = JobService(session)
    try:
        job, task_id = await svc.create_edit_image(user_id, request)
    except ValueError as e:
        raise AppException("VALIDATION_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
    except AppException as e:
        if e.code == INSUFFICIENT_CREDITS:
            raise
        raise
    return _job_response(job, task_id)


# ── Cost estimate ─────────────────────────────────────────────────────────────

@router.get("/estimate-cost")
async def estimate_job_cost(
    type: str,
    result_count: int = 1,
    quality: str = "high",
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return the estimated cost for a job without consuming anything."""
    try:
        cost = await BillingService(session).get_job_cost(type, result_count, quality)
    except ValueError as e:
        raise AppException("INVALID_JOB_TYPE", str(e), status.HTTP_400_BAD_REQUEST)
    return success(JobCostEstimate(
        job_type=type,
        feature_key=cost.feature_key,
        feature_name=cost.feature_name,
        result_count=result_count,
        quality=quality,
        estimated_cost=cost.total_cost,
        enabled=cost.enabled,
    ))


# ── Read endpoints ────────────────────────────────────────────────────────────

@router.get("/{job_id}")
async def get_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return details of a single job. Users can only see their own jobs."""
    svc = JobService(session)
    job = await svc.get_job(user_id, job_id)
    if job is None:
        raise AppException(JOB_NOT_FOUND, f"Job {job_id} not found", status.HTTP_404_NOT_FOUND)
    return success(_job_to_response(job))


@router.get("")
async def list_jobs(
    status_filter: str | None = None,
    type_filter: str | None = None,
    offset: int = 0,
    limit: int = 20,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return the authenticated user's job history, newest first."""
    svc = JobService(session)
    jobs, total = await svc.list_jobs(
        user_id,
        status_filter=status_filter,
        job_type_filter=type_filter,
        offset=offset,
        limit=limit,
    )
    return success({
        "jobs": [_job_to_response(j) for j in jobs],
        "total": total,
        "offset": offset,
        "limit": limit,
    })


# ── Cancel ─────────────────────────────────────────────────────────────────

@router.post("/{job_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Cancel a job and refund entitlements.

    Only pending/queued jobs are reliably canceled.
    Processing jobs may continue executing on the worker but
    the result will be discarded.
    """
    svc = JobService(session)
    job = await svc.cancel_job(user_id, job_id)
    if job is None:
        raise AppException(JOB_NOT_FOUND, f"Job {job_id} not found", status.HTTP_404_NOT_FOUND)
    return success(_job_to_response(job))
