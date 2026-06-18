"""Dashboard aggregation endpoints."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.auth.dependencies import get_current_user_id
from app.modules.jobs.models import Job, JobAsset
from app.repositories.billing import BillingRepository

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])

OUTPUT_ASSET_ROLES = {"output", "output_image"}


def _asset_payload(job_asset: JobAsset) -> dict | None:
    asset = getattr(job_asset, "asset", None)
    if asset is None:
        return None
    is_deleted = asset.deleted_at is not None
    return {
        "asset_id": str(asset.id),
        "role": job_asset.role,
        "public_url": None if is_deleted else asset.public_url,
        "width": asset.width,
        "height": asset.height,
        "mime_type": asset.mime_type,
        "file_size": asset.file_size,
        "sort_order": job_asset.sort_order,
        "deleted": is_deleted,
        "display_message": "资源已删除" if is_deleted else None,
    }


def _job_payload(job: Job) -> dict:
    assets = [
        item
        for job_asset in sorted(getattr(job, "job_assets", []), key=lambda ja: ja.sort_order)
        if (item := _asset_payload(job_asset)) is not None
    ]
    input_assets = [item for item in assets if item["role"] not in OUTPUT_ASSET_ROLES]
    output_assets = [item for item in assets if item["role"] in OUTPUT_ASSET_ROLES]
    return {
        "id": str(job.id),
        "type": job.type,
        "status": job.status,
        "prompt": job.prompt,
        "aspect_ratio": job.aspect_ratio,
        "image_size": job.image_size,
        "quality": job.quality,
        "result_count": job.result_count,
        "credits_cost": job.credits_cost,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "first_result_url": output_assets[0]["public_url"] if output_assets else None,
        "input_assets": input_assets,
        "output_assets": output_assets,
    }


async def _count_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    status_filter: str | None = None,
) -> int:
    stmt = select(func.count()).select_from(Job).where(Job.user_id == user_id)
    if status_filter is not None:
        stmt = stmt.where(Job.status == status_filter)
    result = await session.execute(stmt)
    return int(result.scalar() or 0)


async def _recent_jobs(session: AsyncSession, user_id: uuid.UUID, limit: int = 6) -> list[Job]:
    stmt = (
        select(Job)
        .where(Job.user_id == user_id)
        .options(selectinload(Job.job_assets).selectinload(JobAsset.asset))
        .order_by(Job.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.get("/summary")
async def get_dashboard_summary(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return the mobile home dashboard summary for the current user."""
    billing = BillingRepository(session)
    wallet = await billing.create_wallet_if_not_exists(user_id)
    subscription = await billing.get_active_subscription(user_id)
    jobs = await _recent_jobs(session, user_id)
    job_payloads = [_job_payload(job) for job in jobs]
    recent_results = [
        {
            "job_id": job["id"],
            "prompt": job["prompt"],
            "created_at": job["created_at"],
            **asset,
        }
        for job in job_payloads
        for asset in job["output_assets"]
        if asset.get("public_url")
    ][:8]

    stats = {
        "total_jobs": await _count_jobs(session, user_id),
        "succeeded_jobs": await _count_jobs(session, user_id, status_filter="succeeded"),
        "processing_jobs": await _count_jobs(session, user_id, status_filter="processing"),
        "failed_jobs": await _count_jobs(session, user_id, status_filter="failed"),
    }

    return success({
        "credit_balance": wallet.balance,
        "subscription": {
            "active": subscription is not None,
            "product_id": subscription.product_id if subscription else None,
            "monthly_quota": subscription.monthly_quota if subscription else 0,
            "used_quota": subscription.used_quota if subscription else 0,
            "remaining_quota": subscription.remaining_quota if subscription else 0,
            "current_period_end": subscription.current_period_end.isoformat() if subscription else None,
        },
        "stats": stats,
        "recent_jobs": job_payloads,
        "recent_results": recent_results,
        "quick_actions": [
            {"mode": "text_to_image", "label": "文字生图", "path": "/create?mode=text_to_image"},
            {"mode": "image_to_image", "label": "参考图生成", "path": "/create?mode=image_to_image"},
            {"mode": "multi_image_fusion", "label": "多图融合", "path": "/create?mode=multi_image_fusion"},
            {"mode": "edit_image", "label": "局部编辑", "path": "/image-edit"},
        ],
    })
