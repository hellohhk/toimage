from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.modules.users.schemas import AuthTokenResponse, UserAuthProfile

PhoneCodePurpose = Literal["login", "register"]
EmailCodePurpose = Literal["register", "login", "reset_password"]


class RegisterEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    nickname: str | None = Field(default=None, max_length=80)


class LoginEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class SendEmailCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    purpose: EmailCodePurpose


class RegisterEmailCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
    password: str = Field(min_length=8, max_length=256)
    nickname: str | None = Field(default=None, max_length=80)


class LoginEmailCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class SendPhoneCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=3, max_length=32)
    purpose: PhoneCodePurpose

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        normalized = value.strip()
        if normalized.startswith("+86") and len(normalized) == 14 and normalized[3:].isdigit():
            return normalized
        if len(normalized) == 11 and normalized.startswith("1") and normalized.isdigit():
            return f"+86{normalized}"
        if normalized.startswith("+") and len(normalized) <= 16 and normalized[1:].isdigit():
            return normalized
        raise ValueError("Invalid phone number")


class LoginPhoneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=3, max_length=32)
    code: str = Field(min_length=4, max_length=12)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return SendPhoneCodeRequest(phone=value, purpose="login").phone


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=16, max_length=2048)


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=16, max_length=2048)


class SendPhoneCodeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sent: bool = True


class LogoutResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool = True


__all__ = [
    "AuthTokenResponse",
    "EmailCodePurpose",
    "LoginEmailCodeRequest",
    "LoginEmailRequest",
    "LoginPhoneRequest",
    "LogoutRequest",
    "LogoutResponse",
    "RefreshTokenRequest",
    "RegisterEmailCodeRequest",
    "RegisterEmailRequest",
    "SendEmailCodeRequest",
    "SendPhoneCodeRequest",
    "SendPhoneCodeResponse",
    "UserAuthProfile",
]
