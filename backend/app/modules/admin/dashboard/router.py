from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dashboard.service import AdminDashboardService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/dashboard", tags=["admin-dashboard"])


@router.get("/overview")
async def get_dashboard_overview(
    _current_admin: AdminUser = Depends(require_admin_permission("dashboard:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    overview = await AdminDashboardService(session).get_overview()
    return success(overview.model_dump())