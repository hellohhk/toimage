import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.redeem_codes.schemas import RedeemCodeGenerateRequest, RedeemCodeListFilter, RedeemCodeStatus
from app.modules.redeem_codes.service import RedeemCodeService

router = APIRouter(prefix="/redeem-codes", tags=["admin-redeem-codes"])


@router.get("")
async def list_redeem_codes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    status: RedeemCodeStatus | None = Query(default=None),
    keyword: str | None = Query(default=None),
    expires_at_start: datetime | None = Query(default=None, alias="expiresAtStart"),
    expires_at_end: datetime | None = Query(default=None, alias="expiresAtEnd"),
    created_at_start: datetime | None = Query(default=None, alias="createdAtStart"),
    created_at_end: datetime | None = Query(default=None, alias="createdAtEnd"),
    _current_admin: AdminUser = Depends(require_admin_permission("redeem_codes:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = RedeemCodeListFilter(
        page=page,
        pageSize=page_size,
        status=status,
        keyword=keyword,
        expiresAtStart=expires_at_start,
        expiresAtEnd=expires_at_end,
        createdAtStart=created_at_start,
        createdAtEnd=created_at_end,
    )
    result = await RedeemCodeService(session).list_codes(filters)
    return success(result.model_dump(by_alias=True))


@router.post("/generate")
async def generate_redeem_codes(
    payload: RedeemCodeGenerateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("redeem_codes:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await RedeemCodeService(session).generate_codes(data=payload, admin=current_admin, request=request)
    return success(result.model_dump(by_alias=True))


@router.patch("/{code_id}/disable")
async def disable_redeem_code(
    code_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("redeem_codes:disable")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await RedeemCodeService(session).disable_code(code_id=code_id, admin=current_admin, request=request)
    return success(result.model_dump(by_alias=True))
