from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.middleware import RequestLoggingMiddleware
from app.core.redis import close_redis, get_redis
from app.core.handlers import register_exception_handlers
from app.core.exceptions import AppException
from app.core.responses import success
from app.modules.auth.router import router as auth_router
from app.modules.users.router import router as users_router
from app.modules.assets.router import router as assets_router
from app.modules.announcements.router import router as announcements_router
from app.modules.jobs.router import router as jobs_router
from app.modules.billing.router import router as billing_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.feature_credit_router import router as feature_credit_router
from app.modules.redeem_codes.router import router as redeem_codes_router
from app.modules.admin.router import router as admin_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_redis()


def create_app() -> FastAPI:
    settings = get_settings()

    # TODO(security): add rate limiting to /v1/admin/* endpoints; first enforce login failed-attempt lockout.
    # Configure structured logging before anything else
    setup_logging()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI Image Generation App Backend",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request ID + structured request logging middleware
    app.add_middleware(RequestLoggingMiddleware)

    register_exception_handlers(app)

    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(assets_router)
    app.include_router(announcements_router)
    app.include_router(jobs_router)
    app.include_router(billing_router)
    app.include_router(dashboard_router)
    app.include_router(feature_credit_router)
    app.include_router(redeem_codes_router)
    app.include_router(admin_router)

    # ── Demo endpoints used by smoke tests ─────────────────────────────────────

    @app.get("/api/demo/success", tags=["demo"])
    async def demo_success() -> dict:
        return success({"message": "ok"})

    @app.get("/api/demo/error", tags=["demo"])
    async def demo_error(code: str = "UNKNOWN") -> dict:
        raise AppException(code, f"Demo error: {code}", status.HTTP_400_BAD_REQUEST)

    @app.get("/api/demo/validation", tags=["demo"])
    async def demo_validation(required_field: str = Query(..., min_length=3)) -> dict:
        return success({"required_field": required_field})

    # ── Health endpoints ─────────────────────────────────────────────────────────

    class HealthResponse(BaseModel):
        status: str
        timestamp: str
        version: str
        environment: str

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health_check() -> dict:
        """Basic liveness probe — always returns 200 if the process is up."""
        return {
            "status": "healthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": settings.app_version,
            "environment": settings.app_env,
        }

    class ReadinessResponse(BaseModel):
        status: str
        database: str
        redis: str
        timestamp: str
        version: str

    @app.get("/ready", response_model=ReadinessResponse, tags=["health"])
    async def readiness_check() -> dict:
        """Readiness probe — checks DB and Redis connectivity."""
        db_ok = False
        redis_ok = False

        # Check PostgreSQL
        try:
            from sqlalchemy import text
            from app.core.database import async_engine
            async with async_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("DB readiness check failed: %s", exc)

        # Check Redis
        try:
            r = await get_redis()
            await r.ping()
            redis_ok = True
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("Redis readiness check failed: %s", exc)

        overall = "ready" if db_ok and redis_ok else "degraded"

        return {
            "status": overall,
            "database": "connected" if db_ok else "unavailable",
            "redis": "connected" if redis_ok else "unavailable",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": settings.app_version,
        }

    return app


app = create_app()
