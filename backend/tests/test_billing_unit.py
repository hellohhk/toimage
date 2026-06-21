"""Unit + integration tests for the billing module.

Unit tests: calculate_job_cost (pure function — always reliable)
Integration tests: full billing flow against live DB

Run with: pytest tests/test_billing_unit.py -v
"""

import sys
import os
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "testing")

from app.modules.billing.service import calculate_job_cost
from app.repositories.billing import BillingRepository


# ─── Pure function: calculate_job_cost ─────────────────────────────────────────

class TestCalculateJobCost:
    def test_text_to_image_standard_x1(self):
        assert calculate_job_cost("text_to_image", result_count=1, quality="standard") == 1

    def test_text_to_image_standard_x4(self):
        assert calculate_job_cost("text_to_image", result_count=4, quality="standard") == 1

    def test_text_to_image_high_x1(self):
        assert calculate_job_cost("text_to_image", result_count=1, quality="high") == 1

    def test_text_to_image_high_x3(self):
        assert calculate_job_cost("text_to_image", result_count=3, quality="high") == 1

    def test_image_to_image_standard(self):
        assert calculate_job_cost("image_to_image", result_count=1, quality="standard") == 1
        assert calculate_job_cost("image_to_image", result_count=2, quality="high") == 1

    def test_edit_image(self):
        assert calculate_job_cost("edit_image", result_count=1, quality="standard") == 1
        assert calculate_job_cost("edit_image", result_count=1, quality="high") == 1

    def test_multi_image_fusion_uses_default_config(self):
        assert calculate_job_cost("multi_image_fusion", result_count=1, quality="standard") == 2

    def test_old_photo_restore_uses_default_config(self):
        assert calculate_job_cost("old_photo_restore", result_count=1, quality="high") == 2

    def test_zero_result_count_does_not_change_per_request_cost(self):
        assert calculate_job_cost("text_to_image", result_count=0, quality="high") == 1

    def test_unknown_job_type_raises_ValueError(self):
        with __import__("pytest").raises(ValueError, match="Unknown job type"):
            calculate_job_cost("invalid_type", result_count=1, quality="standard")


class TestSubscriptionExpiry:
    async def test_expire_due_subscriptions_marks_rows_expired(self):
        session = AsyncMock()
        result = MagicMock(rowcount=2)
        session.execute.return_value = result
        repo = BillingRepository(session)

        expired = await repo.expire_due_subscriptions()

        assert expired == 2
        session.execute.assert_awaited_once()
        session.flush.assert_awaited_once()

    async def test_get_active_subscription_expires_due_rows_before_querying(self):
        session = AsyncMock()
        session.execute.side_effect = [
            MagicMock(rowcount=1),
            MagicMock(scalar_one_or_none=lambda: None),
        ]
        repo = BillingRepository(session)

        subscription = await repo.get_active_subscription(__import__("uuid").uuid4())

        assert subscription is None
        assert session.execute.await_count == 2
        session.flush.assert_awaited_once()
