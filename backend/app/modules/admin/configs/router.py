from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.configs.schemas import (
    AccountCreationConfigUpdateRequest,
    AdminConfigListFilter,
    AdminConfigUpdateRequest,
    OldPhotoRestoreConfigUpdateRequest,
)
from app.modules.admin.configs.secure_schemas import (
    ImageModelSecureConfigUpdateRequest,
    SecureConfigTestResponse,
    SmtpTestRequest,
    SmtpSecureConfigUpdateRequest,
    ZpaySecureConfigUpdateRequest,
)
from app.modules.admin.configs.secure_service import AdminSecureConfigService
from app.modules.admin.configs.service import AdminConfigService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/configs", tags=["admin-configs"])


@router.get("")
async def list_configs(
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminConfigListFilter(keyword=keyword, page=page, page_size=page_size)
    result = await AdminConfigService(session).list_configs(filters)
    return success(result.model_dump())


@router.get("/smtp")
async def get_secure_smtp_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).get_smtp()
    return success(result.model_dump())


@router.put("/smtp")
async def update_secure_smtp_config(
    data: SmtpSecureConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).update_smtp(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/smtp/test")
async def test_secure_smtp_config(
    data: SmtpTestRequest,
    _current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).test_smtp(to_email=str(data.to_email))
    return success(result.model_dump())


@router.get("/image-model")
async def get_secure_image_model_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).get_image_model()
    return success(result.model_dump())


@router.put("/image-model")
async def update_secure_image_model_config(
    data: ImageModelSecureConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).update_image_model(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/image-model/test")
async def test_secure_image_model_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).test_image_model()
    return success(result.model_dump())


@router.get("/zpay")
async def get_secure_zpay_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).get_zpay()
    return success(result.model_dump())


@router.put("/zpay")
async def update_secure_zpay_config(
    data: ZpaySecureConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).update_zpay(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/zpay/test")
async def test_secure_zpay_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSecureConfigService(session).test_zpay()
    return success(result.model_dump())


@router.get("/account-creation")
async def get_account_creation_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).get_account_creation_config()
    return success(result.model_dump())


@router.put("/account-creation")
async def update_account_creation_config(
    data: AccountCreationConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).update_account_creation_config(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.get("/old-photo-restore")
async def get_old_photo_restore_config(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).get_old_photo_restore_config()
    return success(result.model_dump())


@router.put("/old-photo-restore")
async def update_old_photo_restore_config(
    data: OldPhotoRestoreConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).update_old_photo_restore_config(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.get("/{key}")
async def get_config(
    key: str,
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).get_config(key)
    return success(result.model_dump())


@router.put("/{key}")
async def update_config(
    key: str,
    data: AdminConfigUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminConfigService(session).upsert_config(
        key=key,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())
