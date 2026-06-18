import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.jobs import JobRepository


@pytest.mark.asyncio
async def test_create_job_persists_billing_usage_fields():
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    repo = JobRepository(session)
    user_id = uuid.uuid4()

    await repo.create_job(
        user_id=user_id,
        job_type="text_to_image",
        prompt="a bright mountain lake",
        credits_cost=3,
        subscription_quota_used=1,
        credits_used=2,
    )

    job = session.add.call_args.args[0]
    assert job.user_id == user_id
    assert job.credits_cost == 3
    assert job.subscription_quota_used == 1
    assert job.credits_used == 2
