import uuid
from math import ceil

from fastapi import Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser
from app.modules.admin.products.schemas import (
    AdminProductCreateRequest,
    AdminProductDeleteResponse,
    AdminProductListFilter,
    AdminProductListResponse,
    AdminProductPayload,
    AdminProductResponse,
    AdminProductUpdateRequest,
    Pagination,
)
from app.modules.billing.models import Product
from app.modules.billing.models import Subscription
from app.modules.payments.models import Payment

PRODUCT_NOT_FOUND = "PRODUCT_NOT_FOUND"
PRODUCT_DUPLICATE = "PRODUCT_DUPLICATE"
PRODUCT_INVALID_GRANT = "PRODUCT_INVALID_GRANT"
PRODUCT_IN_USE = "PRODUCT_IN_USE"


class AdminProductService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_products(self, filters: AdminProductListFilter) -> AdminProductListResponse:
        base_stmt = select(Product)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(Product)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(Product.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        products = list(result.scalars().all())

        return AdminProductListResponse(
            items=[self._product_payload(product) for product in products],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def create_product(
        self,
        *,
        data: AdminProductCreateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminProductResponse:
        await self._ensure_unique(platform=data.platform, product_id=data.product_id)
        self._validate_grant(data.product_type, data.credits, data.monthly_quota)

        product = Product(
            platform=data.platform,
            product_id=data.product_id,
            name=data.name,
            product_type=data.product_type,
            credits=data.credits,
            monthly_quota=data.monthly_quota,
            price_cents=data.price_cents,
            currency=data.currency,
            active=data.active,
        )
        self.session.add(product)
        await self.session.flush()
        await self.session.refresh(product)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="product.create",
            target_type="product",
            target_id=product.id,
            before_data=None,
            after_data={"product": self._product_payload(product).model_dump()},
            request=request,
        )
        return AdminProductResponse(product=self._product_payload(product))

    async def update_product(
        self,
        *,
        product_id: uuid.UUID,
        data: AdminProductUpdateRequest,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminProductResponse:
        product = await self._get_product_or_404(product_id)
        before = self._product_payload(product).model_dump()

        next_product_id = data.product_id if data.product_id is not None else product.product_id
        if next_product_id != product.product_id:
            await self._ensure_unique(platform=product.platform, product_id=next_product_id, exclude_id=product.id)

        next_product_type = data.product_type if data.product_type is not None else product.product_type
        next_credits = data.credits if data.credits is not None else product.credits
        next_monthly_quota = data.monthly_quota if data.monthly_quota is not None else product.monthly_quota
        self._validate_grant(next_product_type, next_credits, next_monthly_quota)

        updates = data.model_dump(exclude_unset=True)
        for key, value in updates.items():
            setattr(product, key, value)

        await self.session.flush()
        await self.session.refresh(product)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="product.update",
            target_type="product",
            target_id=product.id,
            before_data={"product": before},
            after_data={"product": self._product_payload(product).model_dump()},
            request=request,
        )
        return AdminProductResponse(product=self._product_payload(product))

    async def enable_product(
        self,
        *,
        product_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminProductResponse:
        return await self._set_active(product_id=product_id, active=True, admin=admin, request=request)

    async def disable_product(
        self,
        *,
        product_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminProductResponse:
        return await self._set_active(product_id=product_id, active=False, admin=admin, request=request)

    async def delete_product(
        self,
        *,
        product_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminProductDeleteResponse:
        product = await self._get_product_or_404(product_id)
        before = self._product_payload(product).model_dump()
        await self._ensure_not_in_use(product)

        await self.session.delete(product)
        await self.session.flush()

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="product.delete",
            target_type="product",
            target_id=product.id,
            before_data={"product": before},
            after_data=None,
            metadata={"delete_strategy": "physical", "guard": "no_payments_or_subscriptions"},
            request=request,
        )
        return AdminProductDeleteResponse(product=AdminProductPayload(**before))

    async def _set_active(
        self,
        *,
        product_id: uuid.UUID,
        active: bool,
        admin: AdminUser,
        request: Request | None,
    ) -> AdminProductResponse:
        product = await self._get_product_or_404(product_id)
        before = self._product_payload(product).model_dump()
        product.active = active
        await self.session.flush()
        await self.session.refresh(product)

        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="product.enable" if active else "product.disable",
            target_type="product",
            target_id=product.id,
            before_data={"product": before},
            after_data={"product": self._product_payload(product).model_dump()},
            request=request,
        )
        return AdminProductResponse(product=self._product_payload(product))

    async def _get_product_or_404(self, product_id: uuid.UUID) -> Product:
        stmt = select(Product).where(Product.id == product_id)
        result = await self.session.execute(stmt)
        product = result.scalar_one_or_none()
        if product is None:
            raise AppException(PRODUCT_NOT_FOUND, "Product not found", status.HTTP_404_NOT_FOUND)
        return product

    async def _ensure_unique(
        self,
        *,
        platform: str,
        product_id: str,
        exclude_id: uuid.UUID | None = None,
    ) -> None:
        stmt = select(Product).where(Product.platform == platform, Product.product_id == product_id)
        if exclude_id is not None:
            stmt = stmt.where(Product.id != exclude_id)
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            raise AppException(
                PRODUCT_DUPLICATE,
                "product_id already exists on this platform",
                status.HTTP_409_CONFLICT,
            )

    async def _ensure_not_in_use(self, product: Product) -> None:
        payment_stmt = (
            select(Payment.id)
            .where(
                Payment.platform == product.platform,
                Payment.product_id == product.product_id,
            )
            .limit(1)
        )
        payment_result = await self.session.execute(payment_stmt)
        if payment_result.scalar_one_or_none() is not None:
            raise AppException(
                PRODUCT_IN_USE,
                "Product has payment history and cannot be deleted. Disable it instead.",
                status.HTTP_409_CONFLICT,
            )

        subscription_stmt = (
            select(Subscription.id)
            .where(
                Subscription.platform == product.platform,
                Subscription.product_id == product.product_id,
            )
            .limit(1)
        )
        subscription_result = await self.session.execute(subscription_stmt)
        if subscription_result.scalar_one_or_none() is not None:
            raise AppException(
                PRODUCT_IN_USE,
                "Product has subscription history and cannot be deleted. Disable it instead.",
                status.HTTP_409_CONFLICT,
            )

    @staticmethod
    def _validate_grant(product_type: str, credits: int, monthly_quota: int) -> None:
        if product_type == "credit_pack" and credits <= 0:
            raise AppException(
                PRODUCT_INVALID_GRANT,
                "credit_pack requires credits > 0",
                status.HTTP_400_BAD_REQUEST,
            )
        if product_type == "subscription" and monthly_quota <= 0:
            raise AppException(
                PRODUCT_INVALID_GRANT,
                "subscription requires monthly_quota > 0",
                status.HTTP_400_BAD_REQUEST,
            )

    def _apply_filters(self, stmt, filters: AdminProductListFilter):
        if filters.platform:
            stmt = stmt.where(Product.platform == filters.platform)
        if filters.product_type:
            stmt = stmt.where(Product.product_type == filters.product_type)
        if filters.active is not None:
            stmt = stmt.where(Product.active.is_(filters.active))
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _product_payload(product: Product) -> AdminProductPayload:
        return AdminProductPayload(
            id=str(product.id),
            platform=product.platform,
            product_id=product.product_id,
            name=product.name,
            product_type=product.product_type,
            credits=product.credits,
            monthly_quota=product.monthly_quota,
            price_cents=product.price_cents,
            currency=product.currency,
            active=product.active,
            created_at=product.created_at.isoformat(),
        )
