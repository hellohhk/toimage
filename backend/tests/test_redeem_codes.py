import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import AppException
from app.modules.billing.models import CreditTransaction, CreditWallet
from app.modules.redeem_codes.models import RedeemCode
from app.modules.redeem_codes.schemas import RedeemCodeGenerateRequest
from app.modules.redeem_codes.service import RedeemCodeService, normalize_redeem_code


class _ScalarResult:
    def __init__(self, value=None):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value

    def all(self):
        return self.value or []


class _FakeSession:
    def __init__(self, execute_results=None):
        self.execute_results = list(execute_results or [])
        self.added = []
        self.flushed = 0

    async def execute(self, _stmt):
        if self.execute_results:
            return self.execute_results.pop(0)
        return _ScalarResult(None)

    def add(self, item):
        if getattr(item, "id", None) is None:
            item.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        if hasattr(item, "created_at") and getattr(item, "created_at", None) is None:
            item.created_at = now
        if hasattr(item, "updated_at") and getattr(item, "updated_at", None) is None:
            item.updated_at = now
        self.added.append(item)

    async def flush(self):
        self.flushed += 1

    async def refresh(self, item):
        if getattr(item, "id", None) is None:
            item.id = uuid.uuid4()


def _admin():
    admin = type("Admin", (), {})()
    admin.id = uuid.uuid4()
    return admin


def _code(**kwargs):
    now = datetime.now(timezone.utc)
    data = {
        "id": uuid.uuid4(),
        "code": "ABCDEFGHJKLM",
        "credit_amount": 10,
        "status": "unused",
        "created_at": now,
        "updated_at": now,
    }
    data.update(kwargs)
    return RedeemCode(**data)


class TestRedeemCodeService:
    async def test_normalize_code_ignores_case_spaces_and_dashes(self):
        assert normalize_redeem_code(" abcd-efgh jklm ") == "ABCDEFGHJKLM"

    async def test_generate_codes_creates_unique_codes(self):
        session = _FakeSession()

        result = await RedeemCodeService(session).generate_codes(
            data=RedeemCodeGenerateRequest.model_validate({"count": 3, "creditAmount": 15}),
            admin=_admin(),
        )

        codes = [item.code for item in result.items]
        assert len(codes) == 3
        assert len(set(codes)) == 3
        assert all(item.credit_amount == 15 for item in result.items)
        assert all(item.status == "unused" for item in result.items)

    async def test_redeem_success_updates_wallet_code_and_ledger(self):
        user_id = uuid.uuid4()
        item = _code(credit_amount=25)
        session = _FakeSession([_ScalarResult(item), _ScalarResult(None)])

        result = await RedeemCodeService(session).redeem_code(
            user_id=user_id,
            raw_code="abcd-efgh jklm",
        )

        assert result.credit_amount == 25
        assert result.new_credit_balance == 25
        assert item.status == "used"
        assert item.used_by_user_id == user_id
        assert item.used_at is not None

        wallet = next(added for added in session.added if isinstance(added, CreditWallet))
        transaction = next(added for added in session.added if isinstance(added, CreditTransaction))
        assert wallet.balance == 25
        assert transaction.type == "redeem_code"
        assert transaction.amount == 25
        assert transaction.balance_after == 25
        assert transaction.related_redeem_code_id == item.id
        assert transaction.idempotency_key == f"redeem_code:{item.id}"

    async def test_used_code_cannot_be_redeemed_again(self):
        session = _FakeSession([_ScalarResult(_code(status="used"))])

        with pytest.raises(AppException) as exc_info:
            await RedeemCodeService(session).redeem_code(user_id=uuid.uuid4(), raw_code="ABCDEFGHJKLM")

        assert exc_info.value.code == "REDEEM_CODE_USED"

    async def test_disabled_code_cannot_be_redeemed(self):
        session = _FakeSession([_ScalarResult(_code(status="disabled"))])

        with pytest.raises(AppException) as exc_info:
            await RedeemCodeService(session).redeem_code(user_id=uuid.uuid4(), raw_code="ABCDEFGHJKLM")

        assert exc_info.value.code == "REDEEM_CODE_DISABLED"

    async def test_expired_code_cannot_be_redeemed(self):
        session = _FakeSession([
            _ScalarResult(_code(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        ])

        with pytest.raises(AppException) as exc_info:
            await RedeemCodeService(session).redeem_code(user_id=uuid.uuid4(), raw_code="ABCDEFGHJKLM")

        assert exc_info.value.code == "REDEEM_CODE_EXPIRED"

    async def test_disable_unused_code(self):
        item = _code()
        session = _FakeSession([_ScalarResult(item)])

        result = await RedeemCodeService(session).disable_code(code_id=item.id, admin=_admin())

        assert result.status == "disabled"
        assert item.status == "disabled"
