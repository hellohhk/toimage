"""Base repository with async SQLAlchemy session support."""

import uuid
from typing import Any, Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Async repository with CRUD operations scoped to a single model."""

    __model__: type[Base]  # subclass must declare: __model__ = SomeModel

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        return self._session

    async def get_by_id(self, id: uuid.UUID) -> ModelT | None:
        """Fetch a row by primary key. Returns None if not found."""
        stmt = select(self.__model__).where(self.__model__.id == id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, **kwargs: Any) -> ModelT:
        """Create and persist a new instance."""
        instance = self.__model__(**kwargs)
        self._session.add(instance)
        await self._session.flush()
        await self._session.refresh(instance)
        return instance

    async def update(
        self, id: uuid.UUID, **updates: Any
    ) -> ModelT | None:
        """Apply field updates to an existing instance. Returns None if not found."""
        instance = await self.get_by_id(id)
        if instance is None:
            return None
        for key, value in updates.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        await self._session.flush()
        await self._session.refresh(instance)
        return instance

    async def delete(self, id: uuid.UUID) -> bool:
        """Hard-delete an instance. Returns True if deleted, False if not found."""
        instance = await self.get_by_id(id)
        if instance is None:
            return False
        await self._session.delete(instance)
        await self._session.flush()
        return True

    async def list_all(
        self, *, offset: int = 0, limit: int = 50
    ) -> list[ModelT]:
        """Paginated list of all rows, ordered by created_at desc."""
        stmt = (
            select(self.__model__)
            .order_by(self.__model__.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_ids(self, ids: list[uuid.UUID]) -> list[ModelT]:
        """Fetch multiple rows by a list of primary keys."""
        if not ids:
            return []
        stmt = select(self.__model__).where(self.__model__.id.in_(ids))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
