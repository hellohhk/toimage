from fastapi import APIRouter

from app.modules.admin.admin_users.router import router as admin_users_router
from app.modules.admin.assets.router import router as assets_router
from app.modules.admin.audit.router import router as audit_router
from app.modules.admin.announcements.router import router as announcements_router
from app.modules.admin.auth.router import public_router as auth_public_router
from app.modules.admin.auth.router import router as auth_router
from app.modules.admin.configs.router import router as configs_router
from app.modules.admin.dashboard.router import router as dashboard_router
from app.modules.admin.feature_credit_configs import router as feature_credit_configs_router
from app.modules.admin.jobs.router import router as jobs_router
from app.modules.admin.payments.router import router as payments_router
from app.modules.admin.products.router import router as products_router
from app.modules.admin.redeem_codes.router import router as redeem_codes_router
from app.modules.admin.roles.router import permissions_router, router as roles_router
from app.modules.admin.style_presets.router import router as style_presets_router
from app.modules.admin.subscriptions.router import router as subscriptions_router
from app.modules.admin.users.router import router as users_router

router = APIRouter(prefix="/v1/admin", tags=["admin"])
router.include_router(auth_public_router)
router.include_router(auth_router)
router.include_router(audit_router)
router.include_router(dashboard_router)
router.include_router(configs_router)
router.include_router(feature_credit_configs_router)
router.include_router(announcements_router)
router.include_router(users_router)
router.include_router(admin_users_router)
router.include_router(roles_router)
router.include_router(permissions_router)
router.include_router(jobs_router)
router.include_router(assets_router)
router.include_router(payments_router)
router.include_router(subscriptions_router)
router.include_router(products_router)
router.include_router(redeem_codes_router)
router.include_router(style_presets_router)
