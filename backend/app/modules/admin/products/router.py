import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.products.schemas import (
    AdminProductCreateRequest,
    AdminProductListFilter,
    AdminProductUpdateRequest,
    ProductPlatform,
    ProductType,
)
from app.modules.admin.products.service import AdminProductService

router = APIRouter(prefix="/products", tags=["admin-products"])


@router.get("")
async def list_products(
    platform: ProductPlatform | None = Query(default=None),
    product_type: ProductType | None = Query(default=None),
    active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("products:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminProductListFilter(
        platform=platform,
        product_type=product_type,
        active=active,
        page=page,
        page_size=page_size,
    )
    result = await AdminProductService(session).list_products(filters)
    return success(result.model_dump())


@router.post("")
async def create_product(
    data: AdminProductCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("products:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminProductService(session).create_product(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_product(
    id: uuid.UUID,
    data: AdminProductUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("products:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminProductService(session).update_product(
        product_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.delete("/{id}")
async def delete_product(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("products:delete")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminProductService(session).delete_product(
        product_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/enable")
async def enable_product(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("products:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminProductService(session).enable_product(
        product_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/disable")
async def disable_product(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("products:disable")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminProductService(session).disable_product(
        product_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())
