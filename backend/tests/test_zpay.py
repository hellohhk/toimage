import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest

from app.modules.admin.configs.encryption import decrypt_config_value, encrypt_config_value
from app.modules.admin.configs.secure_schemas import ZpayInternalConfig, ZpaySecureConfigUpdateRequest
from app.modules.admin.configs.secure_service import AdminSecureConfigService
from app.modules.admin.payments.schemas import AdminPaymentListFilter
from app.modules.admin.auth.service import create_admin_jwt
from app.modules.billing.zpay_service import ZpayService, sign_zpay_params
from app.repositories.billing import _compatible_product_platforms
from tests.conftest import auth_a, client, user_a_id, user_b_id
from tests.test_admin_configs_announcements import mock_admin, mock_config


def _zpay_config() -> ZpayInternalConfig:
    return ZpayInternalConfig(
        enabled=True,
        gateway_url="https://zpay.example.com",
        site_name="SuiXin Image",
        pid="1001",
        cid="",
        alipay_cid="1234",
        wxpay_cid="5678",
        key="merchant-secret",
        sign_type="MD5",
        submit_path="/submit.php",
        mapi_path="/mapi.php",
        api_path="/api.php",
        supported_pay_types=["alipay", "wxpay"],
        notify_url="https://api.example.com/v1/billing/zpay/notify",
        return_url="https://app.example.com/payment/result",
    )


def _product(**kwargs):
    product = MagicMock()
    product.product_id = kwargs.get("product_id", "credits_100")
    product.name = kwargs.get("name", "100 credits")
    product.product_type = kwargs.get("product_type", "credit_pack")
    product.credits = kwargs.get("credits", 100)
    product.monthly_quota = kwargs.get("monthly_quota", 0)
    product.price_cents = kwargs.get("price_cents", 990)
    product.currency = kwargs.get("currency", "CNY")
    return product


def _payment(**kwargs):
    payment = MagicMock()
    payment.id = kwargs.get("id", uuid.uuid4())
    payment.user_id = kwargs.get("user_id", uuid.uuid4())
    payment.platform = kwargs.get("platform", "zpay")
    payment.product_id = kwargs.get("product_id", "credits_100")
    payment.order_id = kwargs.get("order_id", "ZP202606180001")
    payment.transaction_id = kwargs.get("transaction_id")
    payment.amount_cents = kwargs.get("amount_cents", 990)
    payment.currency = kwargs.get("currency", "CNY")
    payment.raw_receipt = kwargs.get("raw_receipt", {"provider": "zpay", "status": "pending"})
    payment.verified = kwargs.get("verified", False)
    payment.verified_at = kwargs.get("verified_at")
    payment.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    return payment


def test_zpay_sign_excludes_sign_type_sign_and_empty_values():
    params = {
        "pid": "1001",
        "type": "alipay",
        "out_trade_no": "ZP1",
        "money": "9.90",
        "name": "100 credits",
        "empty": "",
        "sign_type": "MD5",
        "sign": "ignored",
    }
    raw = "money=9.90&name=100 credits&out_trade_no=ZP1&pid=1001&type=alipaymerchant-secret"
    assert sign_zpay_params(params, "merchant-secret") == __import__("hashlib").md5(raw.encode("utf-8")).hexdigest()


def test_zpay_sign_includes_non_empty_cid():
    params = {
        "pid": "1001",
        "type": "alipay",
        "cid": "1234,5678",
        "out_trade_no": "ZP1",
        "money": "9.90",
        "name": "100 credits",
        "sign_type": "MD5",
    }
    raw = "cid=1234,5678&money=9.90&name=100 credits&out_trade_no=ZP1&pid=1001&type=alipaymerchant-secret"
    assert sign_zpay_params(params, "merchant-secret") == __import__("hashlib").md5(raw.encode("utf-8")).hexdigest()


class TestAdminZpaySecureConfig:
    async def test_zpay_key_save_requires_encryption_key(self, monkeypatch):
        monkeypatch.delenv("CONFIG_ENCRYPTION_KEY", raising=False)
        from app.core.config import get_settings
        get_settings.cache_clear()

        service = AdminSecureConfigService(MagicMock())
        service._get_config = AsyncMock(return_value=None)

        with pytest.raises(Exception) as exc_info:
            with patch("app.modules.admin.configs.secure_service.has_config_encryption_key", return_value=False):
                await service.update_zpay(
                    data=ZpaySecureConfigUpdateRequest(
                        enabled=True,
                        gateway_url="https://zpay.example.com",
                        site_name="SuiXin Image",
                        pid="1001",
                        key="merchant-secret",
                        sign_type="MD5",
                        submit_path="/submit.php",
                        mapi_path="/mapi.php",
                        api_path="/api.php",
                        supported_pay_types=["alipay", "wxpay"],
                        notify_url="https://api.example.com/v1/billing/zpay/notify",
                        return_url="https://app.example.com/payment/result",
                    ),
                    admin=mock_admin(),
                )

        assert getattr(exc_info.value, "code", "") == "CONFIG_ENCRYPTION_KEY_NOT_CONFIGURED"

    async def test_zpay_key_is_encrypted_and_masked(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=None)

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            response = await service.update_zpay(
                data=ZpaySecureConfigUpdateRequest(
                    enabled=True,
                    gateway_url="https://zpay.example.com",
                    site_name="SuiXin Image",
                    pid="1001",
                    cid="1234,5678",
                    alipay_cid="1234",
                    wxpay_cid="5678",
                    key="merchant-secret",
                    sign_type="MD5",
                    submit_path="/submit.php",
                    mapi_path="/mapi.php",
                    api_path="/api.php",
                    supported_pay_types=["alipay", "wxpay"],
                    notify_url="https://api.example.com/v1/billing/zpay/notify",
                    return_url="https://app.example.com/payment/result",
                ),
                admin=mock_admin(),
            )

        stored = session.add.call_args.args[0]
        stored_value = stored.config_value
        assert stored.config_key == "zpay"
        assert stored_value["key_ciphertext"] != "merchant-secret"
        assert stored_value["cid"] == "1234,5678"
        assert stored_value["alipay_cid"] == "1234"
        assert stored_value["wxpay_cid"] == "5678"
        assert decrypt_config_value(stored_value["key_ciphertext"]) == "merchant-secret"
        assert response.key_configured is True
        assert response.cid == "1234,5678"
        assert response.alipay_cid == "1234"
        assert response.wxpay_cid == "5678"
        assert "key_ciphertext" not in response.model_dump()
        assert "merchant-secret" not in str(response.model_dump())

    async def test_legacy_zpay_config_defaults_cid_to_empty(self):
        config = mock_config(
            config_key="zpay",
            config_value={
                "enabled": True,
                "gateway_url": "https://zpay.example.com",
                "site_name": "SuiXin Image",
                "pid": "1001",
                "key_ciphertext": "",
                "sign_type": "MD5",
                "submit_path": "/submit.php",
                "mapi_path": "/mapi.php",
                "api_path": "/api.php",
                "supported_pay_types": ["alipay"],
                "notify_url": "https://api.example.com/v1/billing/zpay/notify",
                "return_url": "https://app.example.com/payment/result",
            },
        )
        service = AdminSecureConfigService(MagicMock())
        service._get_config = AsyncMock(return_value=config)

        response = await service.get_zpay()
        internal = await service.get_zpay_internal()

        assert response.cid == ""
        assert internal.cid == ""
        assert response.alipay_cid == ""
        assert response.wxpay_cid == ""
        assert internal.alipay_cid == ""
        assert internal.wxpay_cid == ""

    async def test_zpay_empty_key_keeps_existing_ciphertext(self, monkeypatch):
        monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", "test-encryption-key")
        from app.core.config import get_settings
        get_settings.cache_clear()

        existing_ciphertext = encrypt_config_value("old-secret")
        config = mock_config(
            config_key="zpay",
            config_value={
                "enabled": True,
                "gateway_url": "https://zpay.example.com",
                "site_name": "SuiXin Image",
                "pid": "1001",
                "key_ciphertext": existing_ciphertext,
                "sign_type": "MD5",
                "submit_path": "/submit.php",
                "mapi_path": "/mapi.php",
                "api_path": "/api.php",
                "supported_pay_types": ["alipay"],
                "notify_url": "https://api.example.com/v1/billing/zpay/notify",
                "return_url": "https://app.example.com/payment/result",
            },
        )
        session = MagicMock()
        session.flush = AsyncMock()
        session.refresh = AsyncMock()
        service = AdminSecureConfigService(session)
        service._get_config = AsyncMock(return_value=config)

        with patch("app.modules.admin.configs.secure_service.AdminAuditService.log_action", new_callable=AsyncMock):
            await service.update_zpay(
                data=ZpaySecureConfigUpdateRequest(
                    enabled=True,
                    gateway_url="https://zpay.example.com",
                    site_name="SuiXin Image",
                    pid="1001",
                    key="",
                    sign_type="MD5",
                    submit_path="/submit.php",
                    mapi_path="/mapi.php",
                    api_path="/api.php",
                    supported_pay_types=["alipay"],
                    notify_url="https://api.example.com/v1/billing/zpay/notify",
                    return_url="https://app.example.com/payment/result",
                ),
                admin=mock_admin(),
            )

        assert config.config_value["key_ciphertext"] == existing_ciphertext


class TestZpayService:
    async def test_create_order_creates_pending_payment_and_signed_pay_url(self, user_a_id):
        session = MagicMock()
        service = ZpayService(session)
        product = _product()
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        service._load_enabled_config = AsyncMock(return_value=_zpay_config())
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        result = await service.create_order(user_id=user_a_id, product_id="credits_100", pay_type="alipay")

        assert result.order_id == payment.id
        assert result.out_trade_no == payment.order_id
        parsed = urlparse(result.pay_url)
        query = parse_qs(parsed.query)
        assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == "https://zpay.example.com/submit.php"
        assert query["pid"] == ["1001"]
        assert query["type"] == ["alipay"]
        assert query["money"] == ["9.90"]
        assert query["out_trade_no"] == [payment.order_id]
        assert query["sitename"] == ["SuiXin Image"]
        assert query["cid"] == ["1234"]
        assert "sign" in query
        signed_params = {key: values[0] for key, values in query.items() if key != "sign"}
        assert query["sign"][0] == sign_zpay_params(signed_params, "merchant-secret")
        service.repo.create_payment.assert_awaited_once()
        assert service.repo.create_payment.call_args.kwargs["platform"] == "zpay"
        assert service.repo.create_payment.call_args.kwargs["transaction_id"] is None
        assert service.repo.create_payment.call_args.kwargs["raw_receipt"]["cid"] == "1234"

    async def test_create_order_uses_pay_type_specific_wxpay_cid(self, user_a_id):
        session = MagicMock()
        service = ZpayService(session)
        product = _product()
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        service._load_enabled_config = AsyncMock(return_value=_zpay_config())
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        result = await service.create_order(user_id=user_a_id, product_id="credits_100", pay_type="wxpay")

        query = parse_qs(urlparse(result.pay_url).query)
        assert query["type"] == ["wxpay"]
        assert query["cid"] == ["5678"]
        assert service.repo.create_payment.call_args.kwargs["raw_receipt"]["cid"] == "5678"

    async def test_create_order_falls_back_to_global_cid(self, user_a_id):
        session = MagicMock()
        service = ZpayService(session)
        product = _product()
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        config = _zpay_config()
        config.cid = "9999"
        config.alipay_cid = ""
        config.wxpay_cid = ""
        service._load_enabled_config = AsyncMock(return_value=config)
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        result = await service.create_order(user_id=user_a_id, product_id="credits_100", pay_type="alipay")

        query = parse_qs(urlparse(result.pay_url).query)
        assert query["cid"] == ["9999"]
        assert service.repo.create_payment.call_args.kwargs["raw_receipt"]["cid"] == "9999"

    async def test_create_order_api_mode_returns_qr_code(self, user_a_id):
        session = MagicMock()
        service = ZpayService(session)
        product = _product()
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        service._load_enabled_config = AsyncMock(return_value=_zpay_config())
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        with patch.object(
            service,
            "_create_api_payment",
            new=AsyncMock(return_value={
                "qr_code_url": "https://zpay.example.com/qrcode.png",
                "pay_url": "https://zpay.example.com/pay/ZP202606180001",
            }),
        ) as mock_api:
            result = await service.create_order(
                user_id=user_a_id,
                product_id="credits_100",
                pay_type="alipay",
                payment_mode="api",
                client_ip="203.0.113.9",
            )

        assert result.payment_mode == "api"
        assert result.qr_code_url == "https://zpay.example.com/qrcode.png"
        assert result.pay_url == "https://zpay.example.com/pay/ZP202606180001"
        mock_api.assert_awaited_once()
        api_params = mock_api.call_args.args[1]
        assert api_params["clientip"] == "203.0.113.9"
        assert api_params["device"] == "pc"
        assert api_params["cid"] == "1234"
        assert service.repo.create_payment.call_args.kwargs["raw_receipt"]["cid"] == "1234"
        assert service.repo.create_payment.call_args.kwargs["raw_receipt"]["payment_mode"] == "api"

    async def test_create_order_omits_empty_cid(self, user_a_id):
        session = MagicMock()
        service = ZpayService(session)
        product = _product()
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        config = _zpay_config()
        config.cid = ""
        config.alipay_cid = ""
        config.wxpay_cid = ""
        service._load_enabled_config = AsyncMock(return_value=config)
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        result = await service.create_order(user_id=user_a_id, product_id="credits_100", pay_type="alipay")

        query = parse_qs(urlparse(result.pay_url).query)
        assert "cid" not in query
        assert "cid" not in service.repo.create_payment.call_args.kwargs["raw_receipt"]

    async def test_create_order_uses_zpay_product_lookup_compatible_with_web_products(self, user_a_id):
        service = ZpayService(MagicMock())
        product = _product(product_id="sub_monthly", product_type="subscription", monthly_quota=100, price_cents=1990)
        payment = _payment(user_id=user_a_id, product_id=product.product_id, amount_cents=product.price_cents)
        service._load_enabled_config = AsyncMock(return_value=_zpay_config())
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.create_payment = AsyncMock(return_value=payment)
        service._new_out_trade_no = lambda: payment.order_id

        await service.create_order(user_id=user_a_id, product_id="sub_monthly", pay_type="alipay")

        service.repo.get_product.assert_awaited_once_with("zpay", "sub_monthly")

    def test_api_payment_builds_qrcode_image_url_from_qrcode_content(self):
        service = ZpayService(MagicMock())
        response = MagicMock()
        response.json.return_value = {
            "code": "1",
            "qrcode": "https://zpay.example.com/pay/ZP202606180001",
        }

        result = service._parse_api_result(_zpay_config(), response)

        assert result["qr_code_url"].startswith("https://zpay.example.com/qrcode.php?data=")
        assert result["pay_url"] == result["qr_code_url"]

    async def test_notify_success_grants_credits_once(self, user_a_id):
        session = MagicMock()
        session.flush = AsyncMock()
        service = ZpayService(session)
        config = _zpay_config()
        payment = _payment(user_id=user_a_id, verified=False)
        product = _product()
        payload = {
            "pid": config.pid,
            "trade_no": "zpay-trade-1",
            "out_trade_no": payment.order_id,
            "money": "9.90",
            "trade_status": "TRADE_SUCCESS",
        }
        payload["sign"] = sign_zpay_params(payload, config.key)
        payload["sign_type"] = "MD5"

        service._load_enabled_config = AsyncMock(return_value=config)
        service.repo.get_payment_by_order_id = AsyncMock(return_value=payment)
        service.repo.get_product = AsyncMock(return_value=product)
        service.repo.grant_credits = AsyncMock()
        service.repo.mark_payment_verified = AsyncMock()

        assert await service.handle_notify(payload) == "success"

        assert payment.transaction_id == "zpay-trade-1"
        service.repo.grant_credits.assert_awaited_once_with(
            user_id=user_a_id,
            amount=100,
            payment_id=payment.id,
            description="Zpay purchase: 100 credits",
        )
        service.repo.mark_payment_verified.assert_awaited_once_with(
            payment_id=payment.id,
            credits_granted=100,
            subscription_granted=False,
        )

        payment.verified = True
        service.repo.grant_credits.reset_mock()
        service.repo.mark_payment_verified.reset_mock()

        assert await service.handle_notify(payload) == "success"
        service.repo.grant_credits.assert_not_awaited()
        service.repo.mark_payment_verified.assert_not_awaited()

    async def test_notify_rejects_sign_type_mismatch(self, user_a_id):
        service = ZpayService(MagicMock())
        config = _zpay_config()
        payload = {
            "pid": config.pid,
            "trade_no": "zpay-trade-1",
            "out_trade_no": "ZP202606180001",
            "money": "9.90",
            "trade_status": "TRADE_SUCCESS",
            "sign_type": "RSA",
        }
        payload["sign"] = sign_zpay_params(payload, config.key)

        service._load_enabled_config = AsyncMock(return_value=config)

        with pytest.raises(Exception) as exc:
            await service.handle_notify(payload)

        assert getattr(exc.value, "code", "") == "ZPAY_SIGN_TYPE_MISMATCH"

    async def test_enabled_config_requires_notify_and_return_urls(self):
        service = ZpayService(MagicMock())
        config = _zpay_config()
        config.notify_url = ""
        service._load_enabled_config = AsyncMock(wraps=service._load_enabled_config)

        with patch("app.modules.billing.zpay_service.AdminSecureConfigService") as mock_secure:
            mock_secure.return_value.get_zpay_internal = AsyncMock(return_value=config)
            with pytest.raises(Exception) as exc:
                await service._load_enabled_config()

        assert getattr(exc.value, "code", "") == "ZPAY_NOTIFY_URL_MISSING"


def test_admin_payment_filter_accepts_zpay_platform():
    filters = AdminPaymentListFilter(platform="zpay")
    assert filters.platform == "zpay"


def test_zpay_product_lookup_includes_legacy_web_products():
    assert _compatible_product_platforms("zpay") == ["zpay", "web"]
    assert _compatible_product_platforms("android") == ["android"]


class TestZpayAPI:
    @patch("app.modules.billing.router.BillingRepository")
    def test_user_can_list_credit_transactions(self, mock_repo_cls, client, auth_a, user_a_id):
        tx_id = uuid.uuid4()
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        repo = MagicMock()
        repo.get_transaction_history = AsyncMock(return_value=[
            MagicMock(
                id=tx_id,
                type="consume",
                amount=-2,
                balance_after=8,
                description="Generate image",
                related_job_id=job_id,
                related_payment_id=None,
                related_redeem_code_id=None,
                feature_key=None,
                credit_cost=None,
                created_at=now,
            )
        ])
        mock_repo_cls.return_value = repo

        response = client.get("/v1/billing/credit-transactions?limit=20", headers=auth_a)

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["items"][0]["id"] == str(tx_id)
        assert data["items"][0]["delta"] == -2
        assert data["items"][0]["amount"] == -2
        assert data["transactions"] == data["items"]
        assert repo.get_transaction_history.call_args.args[0] == user_a_id
        assert repo.get_transaction_history.call_args.kwargs["limit"] == 20

    @patch("app.modules.billing.zpay_service.ZpayService.create_order")
    def test_create_order_requires_user_token_and_returns_pay_url(self, mock_create_order, client, auth_a, user_a_id):
        order_id = uuid.uuid4()
        mock_create_order.return_value = MagicMock(
            order_id=order_id,
            out_trade_no="ZP202606180001",
            pay_url="https://zpay.example.com/submit.php?pid=1001",
            payment_mode="api",
            qr_code_url="https://zpay.example.com/qrcode.png",
        )

        response = client.post(
            "/v1/billing/zpay/create-order",
            headers=auth_a,
            json={"product_id": "credits_100", "pay_type": "alipay", "payment_mode": "api"},
        )

        assert response.status_code == 200, response.json()
        data = response.json()["data"]
        assert data["order_id"] == str(order_id)
        assert data["payment_mode"] == "api"
        assert data["qr_code_url"] == "https://zpay.example.com/qrcode.png"
        assert mock_create_order.call_args.kwargs["user_id"] == user_a_id
        assert mock_create_order.call_args.kwargs["payment_mode"] == "api"
        assert mock_create_order.call_args.kwargs["client_ip"] == "testclient"

    def test_admin_token_cannot_create_zpay_order(self, client):
        admin = mock_admin()
        token = create_admin_jwt(admin)

        response = client.post(
            "/v1/billing/zpay/create-order",
            headers={"Authorization": f"Bearer {token}"},
            json={"product_id": "credits_100", "pay_type": "alipay"},
        )

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "USER_UNAUTHORIZED"

    @patch("app.modules.billing.zpay_service.ZpayService.get_user_order_status")
    def test_user_can_only_query_order_through_scoped_service(self, mock_status, client, auth_a, user_a_id):
        order_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        mock_status.return_value = MagicMock(
            order_id=order_id,
            out_trade_no="ZP202606180001",
            provider="zpay",
            product_id="credits_100",
            status="pending",
            amount_cents=990,
            currency="CNY",
            paid_at=None,
            created_at=now,
        )

        response = client.get(f"/v1/billing/orders/{order_id}", headers=auth_a)

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["status"] == "pending"
        assert mock_status.call_args.kwargs["user_id"] == user_a_id
        assert mock_status.call_args.kwargs["order_id"] == order_id
