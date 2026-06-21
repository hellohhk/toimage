from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.feature_credit_config import FeatureCreditConfigService

router = APIRouter(prefix="/v1/feature-credit-configs", tags=["feature-credit-configs"])


@router.get("")
async def list_feature_credit_configs(
    session: AsyncSession = Depends(get_session),
) -> dict:
    items = await FeatureCreditConfigService(session).list_configs()
    return success([item.model_dump(by_alias=True) for item in items])
