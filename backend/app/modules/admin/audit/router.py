import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.audit.schemas import AdminAuditLogFilter
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/audit-logs", tags=["admin-audit"])


@router.get("")
async def list_audit_logs(
    admin_user_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    target_type: str | None = Query(default=None),
    target_id: uuid.UUID | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("audit_logs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminAuditLogFilter(
        admin_user_id=admin_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminAuditService(session).list_logs(filters)
    return success(result.model_dump())