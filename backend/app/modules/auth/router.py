from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.exceptions import AppException
from app.core.responses import success
from app.modules.auth.schemas import (
    LoginEmailCodeRequest,
    LoginEmailRequest,
    LoginPhoneRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterEmailCodeRequest,
    SendEmailCodeRequest,
    SendPhoneCodeRequest,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.post("/register-email")
async def register_email(
) -> dict:
    raise AppException(
        "DEPRECATED_AUTH_METHOD",
        "Use /v1/auth/register-email-code",
        status.HTTP_410_GONE,
    )


@router.post("/send-email-code")
async def send_email_code(
    payload: SendEmailCodeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    await AuthService(session).send_email_code(
        email=str(payload.email),
        purpose=payload.purpose,
        created_ip=_client_ip(request),
    )
    return success({"sent": True})


@router.post("/register-email-code")
async def register_email_code(
    payload: RegisterEmailCodeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).register_email_code(
        email=str(payload.email),
        code=payload.code,
        password=payload.password,
        nickname=payload.nickname,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/login-email")
async def login_email(
    payload: LoginEmailRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).login_email(
        email=str(payload.email),
        password=payload.password,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/login-email-password")
async def login_email_password(
    payload: LoginEmailRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).login_email(
        email=str(payload.email),
        password=payload.password,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/login-email-code")
async def login_email_code(
    payload: LoginEmailCodeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).login_email_code(
        email=str(payload.email),
        code=payload.code,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/send-phone-code")
async def send_phone_code(
    payload: SendPhoneCodeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    await AuthService(session).send_phone_code(
        phone=payload.phone,
        purpose=payload.purpose,
        created_ip=_client_ip(request),
    )
    return success({"sent": True})


@router.post("/login-phone")
async def login_phone(
    payload: LoginPhoneRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).login_phone(
        phone=payload.phone,
        code=payload.code,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/refresh")
async def refresh_token(
    payload: RefreshTokenRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AuthService(session).refresh_login(
        refresh_token=payload.refresh_token,
        created_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    return success(result.model_dump(mode="json"))


@router.post("/logout")
async def logout(
    payload: LogoutRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    await AuthService(session).revoke_refresh_token(payload.refresh_token)
    return success({})
