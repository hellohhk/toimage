from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal


async def get_session() -> AsyncSession:
    """Async database session dependency for FastAPI routes."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# User identity dependencies are re-exported from app.modules.auth.dependencies.
# Legacy Supabase JWT validation is deprecated and no longer used by user routes.
from app.modules.auth.dependencies import (  # noqa: E402
    get_current_user,
    get_current_user_id,
    get_optional_user_id,
    require_active_user,
)

__all__ = [
    "get_current_user",
    "get_current_user_id",
    "get_optional_user_id",
    "get_session",
    "require_active_user",
]
