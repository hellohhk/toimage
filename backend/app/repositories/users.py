"""User repository."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.repositories.base import BaseRepository
from app.modules.users.models import User


class UserRepository(BaseRepository[User]):
    __model__ = User

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_by_id(self, id: uuid.UUID) -> User | None:
        return await super().get_by_id(id)

    async def get_by_email(self, email: str) -> User | None:
        """Find a user by email address."""
        stmt = select(User).where(User.email == email)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create(self, user_id: uuid.UUID, **defaults: Any) -> User:
        """Return existing user, or create one with the given defaults."""
        existing = await self.get_by_id(user_id)
        if existing is not None:
            return existing
        return await self.create(id=user_id, **defaults)

    async def update(self, id: uuid.UUID, **updates: Any) -> User | None:
        return await super().update(id, **updates)
