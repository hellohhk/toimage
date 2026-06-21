from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.feature_credit_config import (
    FeatureCreditConfigService,
    FeatureCreditConfigUpdateRequest,
)

router = APIRouter(prefix="/feature-credit-configs", tags=["admin-feature-credit-configs"])


@router.get("")
async def list_feature_credit_configs(
    _current_admin: AdminUser = Depends(require_admin_permission("configs:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    items = await FeatureCreditConfigService(session).list_configs()
    return success([item.model_dump(by_alias=True) for item in items])


@router.put("/{feature_key}")
async def update_feature_credit_config(
    feature_key: str,
    data: FeatureCreditConfigUpdateRequest,
    _current_admin: AdminUser = Depends(require_admin_permission("configs:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    item = await FeatureCreditConfigService(session).update_config(feature_key, data)
    return success(item.model_dump(by_alias=True))
