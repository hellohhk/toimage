import uuid

from pydantic import BaseModel, ConfigDict, Field

_role_config = ConfigDict(extra="forbid")


class RoleCreateRequest(BaseModel):
    model_config = _role_config

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class RoleUpdateRequest(BaseModel):
    model_config = _role_config

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class RolePermissionsUpdateRequest(BaseModel):
    model_config = _role_config

    permission_codes: list[str] = Field(default_factory=list)


class PermissionPayload(BaseModel):
    model_config = _role_config

    id: str
    code: str
    name: str
    module: str
    description: str | None = None


class PermissionModulePayload(BaseModel):
    model_config = _role_config

    module: str
    permissions: list[PermissionPayload]


class PermissionListResponse(BaseModel):
    model_config = _role_config

    modules: list[PermissionModulePayload]


class RolePayload(BaseModel):
    model_config = _role_config

    id: str
    name: str
    description: str | None = None
    permission_codes: list[str]
    user_count: int
    created_at: str


class RoleListResponse(BaseModel):
    model_config = _role_config

    items: list[RolePayload]


class RoleResponse(BaseModel):
    model_config = _role_config

    role: RolePayload