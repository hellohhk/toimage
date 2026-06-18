import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.jobs.schemas import AdminJobListFilter
from app.modules.admin.jobs.service import AdminJobService
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/jobs", tags=["admin-jobs"])


@router.get("")
async def list_jobs(
    type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    keyword: str | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("jobs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminJobListFilter(
        type=type,
        status=status,
        user_id=user_id,
        keyword=keyword,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminJobService(session).list_jobs(filters)
    return success(result.model_dump())


@router.get("/{job_id}")
async def get_job_detail(
    job_id: uuid.UUID,
    _current_admin: AdminUser = Depends(require_admin_permission("jobs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminJobService(session).get_job_detail(job_id)
    return success(result.model_dump())


@router.post("/{job_id}/retry")
async def retry_job(
    job_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("jobs:retry")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminJobService(session).retry_job(
        job_id=job_id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{job_id}/cancel")
async def cancel_job(
    job_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("jobs:cancel")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminJobService(session).cancel_job(
        job_id=job_id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{job_id}/refund")
async def refund_job(
    job_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("jobs:refund")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminJobService(session).refund_job(
        job_id=job_id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())