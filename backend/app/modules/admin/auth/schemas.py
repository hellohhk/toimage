from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AdminLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class AdminProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str
    nickname: str | None = None
    role: str | None = None
    permissions: list[str] = Field(default_factory=list)


class AdminLoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: str = "bearer"
    admin: AdminProfile