import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import AppException, FEATURE_DISABLED, INSUFFICIENT_CREDITS
from app.modules.billing.service import BillingService
from app.modules.billing.service import resolve_billing_feature_key
from app.modules.feature_credit_config import (
    FeatureCreditConfigUpdateRequest,
    DEFAULT_FEATURE_CREDIT_CONFIGS,
    calculate_configured_job_cost,
)


class TestFeatureCreditCost:
    def test_configured_cost_is_per_request(self):
        assert calculate_configured_job_cost(3, result_count=4, quality="high") == 3
        assert calculate_configured_job_cost(0, result_count=4, quality="high") == 0

    def test_default_config_covers_required_features(self):
        keys = {item.feature_key for item in DEFAULT_FEATURE_CREDIT_CONFIGS}
        assert {
            "text_to_image",
            "image_to_image",
            "inpaint",
            "reference_image",
            "image_fusion",
            "poster_design",
            "old_photo_restore",
        }.issubset(keys)

    def test_resolve_billing_feature_key_allows_stable_override_only(self):
        assert resolve_billing_feature_key("image_to_image", "reference_image") == "reference_image"
        assert resolve_billing_feature_key("old_photo_restore") == "old_photo_restore"
        assert resolve_billing_feature_key("text_to_image") == "text_to_image"

        with pytest.raises(ValueError, match="Unknown feature key"):
            resolve_billing_feature_key("image_to_image", "not_a_feature")


class TestBillingServiceFeatureConfig:
    @pytest.mark.asyncio
    async def test_disabled_feature_blocks_generation(self):
        service = BillingService(AsyncMock())
        with patch.object(
            service,
            "get_job_cost",
            AsyncMock(
                return_value=MagicMock(
                    feature_key="text_to_image",
                    feature_name="文生图",
                    credit_cost=1,
                    total_cost=1,
                    enabled=False,
                )
            ),
        ):
            with pytest.raises(AppException) as exc_info:
                await service.check_and_consume_for_job(uuid.uuid4(), "text_to_image")

        assert exc_info.value.code == FEATURE_DISABLED
        assert exc_info.value.message == "该功能暂未开放"

    @pytest.mark.asyncio
    async def test_zero_cost_skips_wallet_deduction(self):
        service = BillingService(AsyncMock())
        service._billing_repo = AsyncMock()
        with patch.object(
            service,
            "get_job_cost",
            AsyncMock(
                return_value=MagicMock(
                    feature_key="text_to_image",
                    feature_name="文生图",
                    credit_cost=0,
                    total_cost=0,
                    enabled=True,
                )
            ),
        ):
            result = await service.check_and_consume_for_job(uuid.uuid4(), "text_to_image")

        assert result.total_cost == 0
        assert result.credits_used == 0
        service._billing_repo.get_wallet.assert_not_called()

    @pytest.mark.asyncio
    async def test_credit_transaction_records_feature_and_cost(self):
        user_id = uuid.uuid4()
        wallet = MagicMock()
        wallet.id = uuid.uuid4()
        wallet.balance = 5

        service = BillingService(AsyncMock())
        service._session.execute = AsyncMock(
            return_value=MagicMock(scalar_one=MagicMock(return_value=wallet))
        )
        service._session.flush = AsyncMock()
        service._billing_repo = AsyncMock()
        service._billing_repo.get_wallet = AsyncMock(return_value=wallet)
        service._billing_repo.get_active_subscription = AsyncMock(return_value=None)
        transaction = MagicMock()
        transaction.id = uuid.uuid4()
        service._billing_repo._record_transaction = AsyncMock(return_value=transaction)

        with patch.object(
            service,
            "get_job_cost",
            AsyncMock(
                return_value=MagicMock(
                    feature_key="text_to_image",
                    feature_name="文生图",
                    credit_cost=3,
                    total_cost=3,
                    enabled=True,
                )
            ),
        ):
            result = await service.check_and_consume_for_job(user_id, "text_to_image")

        assert wallet.balance == 2
        assert result.total_cost == 3
        assert result.credits_used == 3
        assert result.credit_transaction_id == transaction.id
        service._billing_repo._record_transaction.assert_awaited_once()
        kwargs = service._billing_repo._record_transaction.call_args.kwargs
        assert kwargs["feature_key"] == "text_to_image"
        assert kwargs["credit_cost"] == 3
        assert kwargs["amount"] == -3

    @pytest.mark.asyncio
    async def test_insufficient_credits_uses_configured_cost(self):
        user_id = uuid.uuid4()
        wallet = MagicMock()
        wallet.id = uuid.uuid4()
        wallet.balance = 1

        service = BillingService(AsyncMock())
        service._session.execute = AsyncMock(
            return_value=MagicMock(scalar_one=MagicMock(return_value=wallet))
        )
        service._billing_repo = AsyncMock()
        service._billing_repo.get_wallet = AsyncMock(return_value=wallet)
        service._billing_repo.get_active_subscription = AsyncMock(return_value=None)

        with patch.object(
            service,
            "get_job_cost",
            AsyncMock(
                return_value=MagicMock(
                    feature_key="image_to_image",
                    feature_name="图生图",
                    credit_cost=2,
                    total_cost=2,
                    enabled=True,
                )
            ),
        ):
            with pytest.raises(AppException) as exc_info:
                await service.check_and_consume_for_job(user_id, "image_to_image")

        assert exc_info.value.code == INSUFFICIENT_CREDITS

    @pytest.mark.asyncio
    async def test_refund_records_actual_feature_key_override(self):
        user_id = uuid.uuid4()
        job_id = uuid.uuid4()
        wallet = MagicMock()
        wallet.id = uuid.uuid4()
        wallet.balance = 2

        service = BillingService(AsyncMock())
        service._session.execute = AsyncMock(
            return_value=MagicMock(scalar_one=MagicMock(return_value=wallet))
        )
        service._billing_repo = AsyncMock()
        service._billing_repo.get_wallet = AsyncMock(return_value=wallet)
        service._billing_repo.get_active_subscription = AsyncMock(return_value=None)
        service._billing_repo._record_transaction = AsyncMock(return_value=MagicMock())

        result = await service.refund_for_failed_job(
            user_id=user_id,
            job_id=job_id,
            job_subscription_quota_used=0,
            job_credits_used=2,
            job_type="image_to_image",
            feature_key="reference_image",
        )

        assert result.credits_used == 2
        kwargs = service._billing_repo._record_transaction.call_args.kwargs
        assert kwargs["feature_key"] == "reference_image"
        assert kwargs["credit_cost"] == 2


class TestFeatureCreditConfigRequest:
    def test_credit_cost_requires_non_negative_integer(self):
        request = FeatureCreditConfigUpdateRequest.model_validate(
            {"creditCost": 0, "enabled": True}
        )
        assert request.credit_cost == 0

        with pytest.raises(ValueError):
            FeatureCreditConfigUpdateRequest.model_validate(
                {"creditCost": -1, "enabled": True}
            )
