from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.dependencies import get_current_admin
from app.modules.admin.auth.schemas import AdminLoginRequest
from app.modules.admin.auth.service import AdminAuthService, build_admin_profile
from app.modules.admin.models import AdminUser

public_router = APIRouter(prefix="/auth", tags=["admin-auth"])
router = APIRouter(
    prefix="/auth",
    tags=["admin-auth"],
    dependencies=[Depends(get_current_admin)],
)


@public_router.post("/login")
async def login_admin(
    payload: AdminLoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    # TODO(security): add admin login rate limiting / failed-attempt lockout by IP and email.
    result = await AdminAuthService(session).login(
        email=str(payload.email),
        password=payload.password,
    )
    await AdminAuditService(session).log_action(
        admin_user_id=result.admin.id,
        action="admin.login",
        target_type="admin_user",
        target_id=result.admin.id,
        after_data={"email": result.admin.email},
        request=request,
    )
    return success(result.model_dump())


@router.get("/me")
async def get_admin_me(
    current_admin: AdminUser = Depends(get_current_admin),
) -> dict:
    return success(build_admin_profile(current_admin).model_dump())


@router.post("/logout")
async def logout_admin(
    current_admin: AdminUser = Depends(get_current_admin),
) -> dict:
    return success({})