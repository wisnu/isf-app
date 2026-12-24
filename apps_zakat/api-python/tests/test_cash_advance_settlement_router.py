"""Router LPJ Uang Muka: urutan route, preview submit, mapping error, 404 detail/kwitansi."""
from __future__ import annotations

import contextlib
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

_MOD = "app.modules.finance.transaction.cash_advance_settlement"
BODY = {
    "actual_date": "2026-12-24", "ref_transaction_item_id": 9, "employee_id": "E1",
    "cash_account_no": "K1", "ref_amount": 1, "amount": 1, "fund_entity": 5, "items": [],
}
Q = {"user_id": "RAIS", "branch_code": "001"}


@pytest.fixture
def client():
    return TestClient(app)


@contextlib.contextmanager
def fake_pool():
    @contextlib.asynccontextmanager
    async def _acq():
        yield object()

    class Pool:
        acquire = staticmethod(_acq)

    with patch(f"{_MOD}.router.get_pool", new=lambda: Pool()):
        yield


def test_static_lookup_not_shadowed_by_transaction_id(client):
    with patch(f"{_MOD}.service.lookup_gl_account", new=AsyncMock(return_value=[{"account_code": "530310"}])):
        r = client.get("/api/transaction/cash-advance-settlement/lookup/gl-account", params={"search": "x"})
    assert r.status_code == 200 and r.json()["data"]["rows"] == [{"account_code": "530310"}]


def test_lookup_without_branch_is_422(client):
    r = client.get("/api/transaction/cash-advance-settlement/lookup/open-cash-advance", params={"employee_id": "E1"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_submit_sends_normalized_payload_and_returns_preview(client):
    normalized = {"ref_amount": 100.0, "total_amount": 30.0, "amount": 70.0}
    submit = AsyncMock(return_value={"id": 5, "status": "PENDING"})
    norm = AsyncMock(return_value=normalized)
    with fake_pool(), patch(f"{_MOD}.service.normalize_payload", new=norm), \
            patch("app.modules.finance.monitoring.authorization.service.save_and_submit", new=submit):
        r = client.post("/api/transaction/cash-advance-settlement", json=BODY, params=Q)
    assert r.status_code == 200, r.text
    assert r.json()["data"] == {"id": 5, "status": "PENDING",
                                "preview": {"ref_amount": 100.0, "total_items": 30.0, "cash_amount": 70.0}}
    sent = norm.await_args.args[1]
    assert "ref_amount" not in sent and "amount" not in sent and "fund_entity" not in sent  # nilai klien dibuang
    assert submit.await_args.kwargs["payload"] is normalized
    assert submit.await_args.kwargs["user_id"] == "RAIS"


def test_submit_validation_error_is_422_without_submit(client):
    submit = AsyncMock()
    with fake_pool(), patch(f"{_MOD}.service.normalize_payload", new=AsyncMock(side_effect=ValueError("Uang muka milik karyawan lain"))), \
            patch("app.modules.finance.monitoring.authorization.service.save_and_submit", new=submit):
        r = client.post("/api/transaction/cash-advance-settlement", json=BODY, params=Q)
    assert r.status_code == 422 and "milik karyawan lain" in r.json()["error"]["message"]
    submit.assert_not_awaited()


@pytest.mark.parametrize("suffix", ["", "/receipt"])
def test_detail_and_receipt_404_and_scope_forwarded(client, suffix):
    fn = "get_receipt" if suffix else "get_detail"
    mock = AsyncMock(return_value=None)
    with patch(f"{_MOD}.service.{fn}", new=mock):
        r = client.get(f"/api/transaction/cash-advance-settlement/12{suffix}", params={"scope_branch": "001"})
    assert r.status_code == 404
    assert mock.await_args.kwargs["scope_branch"] == "001"
