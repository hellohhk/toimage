from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from app.core.config import get_settings

settings = get_settings()

# ─── Sync engine (used by Alembic / init_db) ────────────────────────────────────

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=settings.debug,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# ─── Async engine (used by FastAPI request handlers) ───────────────────────────

_database_url = settings.database_url
_async_db_url = _database_url.replace(
    "postgresql://", "postgresql+asyncpg://"
).replace("postgres://", "postgres+asyncpg://")

async_engine = create_async_engine(
    _async_db_url,
    pool_pre_ping=True,
    pool_size=20,
    max_overflow=40,
    echo=settings.debug,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ─── Declarative base ──────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ─── Sync session (Alembic / scripts) ─────────────────────────────────────────

def get_sync_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─── Async session (FastAPI routes) ────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Async FastAPI dependency — use this in route handlers."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ─── Sync session (Celery workers) ───────────────────────────────────────────────

def get_worker_session():
    """Blocking sync session for Celery workers — NOT for FastAPI routes."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    """Create all tables. Use Alembic for production migrations."""
    Base.metadata.create_all(bind=engine)
