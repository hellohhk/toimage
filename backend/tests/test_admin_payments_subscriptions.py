import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.admin.auth.service import create_admin_jwt
from app.modules.admin.models import AdminUser
from app.modules.admin.payments.service import AdminPaymentService


def mock_admin(admin_id: uuid.UUID | None = None, permissions: list[str] | None = None) -> AdminUser:
    admin = MagicMock(spec=AdminUser)
    admin.id = admin_id or uuid.uuid4()
    admin.email = "admin@example.com"
    admin.role_id = uuid.uuid4()
    admin.status = "active"
    permission_items = []
    for code in permissions or []:
        permission = MagicMock()
        permission.code = code
        role_permission = MagicMock()
        role_permission.permission = permission
        permission_items.append(role_permission)
    admin.role = MagicMock()
    admin.role.name = "finance"
    admin.role.role_permissions = permission_items
    return admin


def mock_payment(**kwargs):
    payment = MagicMock()
    payment.id = kwargs.get("id", uuid.uuid4())
    payment.user_id = kwargs.get("user_id", uuid.uuid4())
    payment.platform = kwargs.get("platform", "android")
    payment.product_id = kwargs.get("product_id", "credits_100")
    payment.order_id = kwargs.get("order_id", "order-1")
    payment.transaction_id = kwargs.get("transaction_id", "txn-1")
    payment.purchase_token = kwargs.get("purchase_token", "purchase-token-secret")
    payment.amount_cents = kwargs.get("amount_cents", 999)
    payment.currency = kwargs.get("currency", "USD")
    payment.credits_granted = kwargs.get("credits_granted", 0)
    payment.subscription_granted = kwargs.get("subscription_granted", False)
    payment.raw_receipt = kwargs.get("raw_receipt", {"token": "secret", "store": "google_play"})
    payment.verified = kwargs.get("verified", True)
    payment.verified_at = kwargs.get("verified_at", datetime.now(timezone.utc))
    payment.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    payment.user = kwargs.get("user")
    return payment


def mock_transaction(payment_id: uuid.UUID, amount: int = 100):
    transaction = MagicMock()
    transaction.id = uuid.uuid4()
    transaction.type = "recharge"
    transaction.amount = amount
    transaction.balance_after = amount
    transaction.related_job_id = None
    transaction.related_payment_id = payment_id
    transaction.description = "existing grant"
    transaction.created_at = datetime.now(timezone.utc)
    return transaction


class TestAdminPaymentsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.payments.service.AdminPaymentService.list_payments")
    def test_list_payments_uses_view_permission_and_filters(
        self,
        mock_list_payments,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["payments:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"payments:view"}
        mock_list_payments.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/payments?platform=android&verified=true&transaction_id=txn-1",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_payments.call_args.args[0]
        assert filters.platform == "android"
        assert filters.verified is True
        assert filters.transaction_id == "txn-1"

    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.payments.service.AdminPaymentService.repair_grant")
    def test_repair_grant_uses_repair_permission(
        self,
        mock_repair_grant,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["payments:repair_grant"])
        payment_id = uuid.uuid4()
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"payments:repair_grant"}
        mock_repair_grant.return_value = MagicMock(
            model_dump=lambda: {
                "payment": {
                    "id": str(payment_id),
                    "user_id": str(uuid.uuid4()),
                    "platform": "android",
                    "product_id": "credits_100",
                    "order_id": "order-1",
                    "transaction_id": "txn-1",
                    "purchase_token": "purc***cret",
                    "amount_cents": 999,
                    "currency": "USD",
                    "credits_granted": 100,
                    "subscription_granted": False,
                    "verified": True,
                    "verified_at": datetime.now(timezone.utc).isoformat(),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "raw_receipt_summary": {"keys": ["store"], "has_receipt": True, "dev_mode": None, "store": "google_play"},
                },
                "repaired": True,
                "already_granted": False,
                "credit_transaction": None,
                "subscription": None,
                "message": "credits granted",
            }
        )
        token = create_admin_jwt(admin)

        response = client.post(
            f"/v1/admin/payments/{payment_id}/repair-grant",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        assert mock_repair_grant.call_args.kwargs["admin"] == admin


class TestAdminSubscriptionsAPI:
    @patch("app.modules.admin.dependencies.get_admin_permissions")
    @patch("app.modules.admin.dependencies._load_admin")
    @patch("app.modules.admin.subscriptions.service.AdminSubscriptionService.list_subscriptions")
    def test_list_subscriptions_uses_view_permission_and_filters(
        self,
        mock_list_subscriptions,
        mock_load_admin,
        mock_get_permissions,
        client,
    ):
        admin = mock_admin(permissions=["subscriptions:view"])
        mock_load_admin.return_value = admin
        mock_get_permissions.return_value = {"subscriptions:view"}
        mock_list_subscriptions.return_value = MagicMock(
            model_dump=lambda: {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        )
        token = create_admin_jwt(admin)

        response = client.get(
            "/v1/admin/subscriptions?platform=android&status=active&page=1&page_size=20",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.json()
        filters = mock_list_subscriptions.call_args.args[0]
        assert filters.platform == "android"
        assert filters.status == "active"


class TestAdminPaymentService:
    async def test_repair_grant_is_idempotent_when_ledger_exists_but_flag_missing(self):
        session = AsyncMock()
        service = AdminPaymentService(session)
        admin = mock_admin(permissions=["payments:repair_grant"])
        payment = mock_payment(credits_granted=0)
        transaction = mock_transaction(payment.id, amount=100)
        product = MagicMock()
        product.product_type = "credit_pack"
        product.credits = 100
        product.name = "100 credits"

        service._get_payment_or_404 = AsyncMock(return_value=payment)
        service._assert_no_other_grant = AsyncMock()
        service._get_payment_credit_transaction = AsyncMock(return_value=transaction)
        service._get_payment_subscription = AsyncMock(return_value=None)
        service._get_product = AsyncMock(return_value=product)
        service._grant_missing_credits = AsyncMock()

        with patch("app.modules.admin.payments.service.AdminAuditService.log_action", new_callable=AsyncMock) as mock_log:
            response = await service.repair_grant(
                payment_id=payment.id,
                admin=admin,
                request=None,
            )

        assert response.repaired is False
        assert response.already_granted is True
        assert payment.credits_granted == 100
        service._grant_missing_credits.assert_not_awaited()
        mock_log.assert_awaited_once()

    def test_payment_payload_masks_sensitive_receipt_and_purchase_token(self):
        payment = mock_payment(
            purchase_token="abcdefghijklmnopqrstuvwxyz",
            raw_receipt={"token": "very-secret", "store": "google_play", "dev_mode": True},
        )

        payload = AdminPaymentService._payment_payload(payment)

        assert payload.purchase_token == "abcd***wxyz"
        assert payload.raw_receipt_summary == {
            "keys": ["dev_mode", "store", "token"],
            "has_receipt": True,
            "dev_mode": True,
            "store": "google_play",
        }