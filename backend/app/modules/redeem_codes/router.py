from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.auth.dependencies import get_current_user_id
from app.modules.redeem_codes.schemas import RedeemCodeRedeemRequest
from app.modules.redeem_codes.service import RedeemCodeService

router = APIRouter(prefix="/v1/redeem-codes", tags=["redeem-codes"])


@router.post("/redeem")
async def redeem_code(
    payload: RedeemCodeRedeemRequest,
    user_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await RedeemCodeService(session).redeem_code(user_id=user_id, raw_code=payload.code)
    return success(result.model_dump(by_alias=True))
