"""Endpoint finance yang rusak sejak sebelumnya (branch `fix/finance-broken`) — tanpa Postgres.

1. Route mati `transaction/fund-collection` & `transaction/fund-distribution` (memanggil
   service yang tidak ada → 500) dihapus; layanan sebenarnya di router `upload/collection`.
2. Create cash-advance / cash-advance-settlement / inter-account-transfer dulu membaca
   `request.state.session` (tidak pernah ada di api-python → 500). Kini identitas & cabang
   dari query `user_id`/`branch_code` (diisi BFF dari session), kosong → 400.
3. GET amil-expense detail dulu memilih `ti.accountname` (kolom tidak ada → 500).
"""

from __future__ import annotations

import contextlib
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.finance.transaction.amil_expense import service as amil_expense_service


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


# ── 1. route mati dihapus ────────────────────────────────────────────────────

@pytest.mark.parametrize("path", [
    "/api/finance/transaction/fund-collection",
    "/api/finance/transaction/fund-collection/lookup/account",
    "/api/finance/transaction/fund-collection/lookup/product",
    "/api/finance/transaction/fund-collection/{transaction_id}",
    "/api/finance/transaction/fund-distribution",
    "/api/finance/transaction/fund-distribution/lookup/ashnaf",
    "/api/finance/transaction/fund-distribution/lookup/account",
    "/api/finance/transaction/fund-distribution/lookup/product",
    "/api/finance/transaction/fund-distribution/{transaction_id}",
    "/api/finance/transaction/fund-distribution/save-and-submit",
])
def test_dead_fund_routes_removed(path):
    assert path not in app.openapi()["paths"]


def test_working_fund_routes_still_mounted():
    paths = app.openapi()["paths"]
    for kind in ("fund-collection", "fund-distribution"):
        for sub in ("/", "/lookup/account", "/lookup/product", "/{transaction_id}"):
            assert f"/api/finance/{kind}{sub}" in paths
    assert "/api/finance/transaction/fund-collection/lookup/donor" in paths


# ── 2. create via otorisasi: identitas dari query ────────────────────────────

_CREATE = [
    ("/api/transaction/cash-advance", {
        "actual_date": "2026-12-01", "employee_id": "3", "employee_name": "A",
        "cash_account_no": "K1", "amount": 1000,
    }, "uang_muka"),
    ("/api/transaction/cash-advance-settlement", {
        "actual_date": "2026-12-01", "ref_transaction_no": "KK-1", "ref_transaction_item_id": 9,
        "ref_amount": 1000, "employee_id": "3", "employee_name": "A", "cash_account_no": "K1",
        "amount": 1000,
    }, "uang_muka_pengembalian"),
    ("/api/finance/transaction/inter-account-transfer", {
        "actual_date": "2026-12-01", "source_account_no": "K1", "dest_account_no": "K2", "amount": 1000,
    }, "transfer_antar_rekening"),
]
_SVC = "app.modules.finance.monitoring.authorization.service.save_and_submit"
_LPJ = "app.modules.finance.transaction.cash_advance_settlement"


@contextlib.contextmanager
def _lpj_normalize_stub():
    """LPJ menghitung ulang payload dari DB sebelum submit (specs D1) → stub tanpa DB."""
    @contextlib.asynccontextmanager
    async def _acquire():
        yield object()

    class _Pool:
        acquire = staticmethod(_acquire)

    normalized = {"ref_amount": 1000.0, "total_amount": 0.0, "amount": 1000.0}
    with patch(f"{_LPJ}.router.get_pool", new=lambda: _Pool()), \
            patch(f"{_LPJ}.service.normalize_payload", new=AsyncMock(return_value=normalized)):
        yield


@pytest.mark.parametrize("path,body,entity", _CREATE, ids=[c[2] for c in _CREATE])
def test_create_uses_identity_and_branch_from_query(client, path, body, entity):
    mock = AsyncMock(return_value={"submission_id": 1, "status": "PENDING"})
    with patch(_SVC, new=mock), _lpj_normalize_stub():
        r = client.post(path, json=body, params={"user_id": "U1", "branch_code": "009"})
    assert r.status_code == 200, r.text
    kw = mock.await_args.kwargs
    assert kw["entity_type"] == entity
    assert kw["user_id"] == "U1"
    assert kw["branch_code"] == "009"


@pytest.mark.parametrize("missing", ["user_id", "branch_code"])
@pytest.mark.parametrize("path,body,entity", _CREATE, ids=[c[2] for c in _CREATE])
def test_create_without_identity_is_400_before_submit(client, path, body, entity, missing):
    params = {"user_id": "U1", "branch_code": "009"}
    params.pop(missing)
    mock = AsyncMock()
    with patch(_SVC, new=mock):
        r = client.post(path, json=body, params=params)
    assert r.status_code == 400, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert missing in r.json()["error"]["message"]
    mock.assert_not_awaited()


# ── 3. amil-expense detail ───────────────────────────────────────────────────

class _Conn:
    def __init__(self):
        self.sql: list[str] = []

    async def fetchrow(self, sql, *args):
        self.sql.append(sql)
        return {"transactionid": 5, "branch_code": "001"}

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        return [{"transaction_item_id": 1, "account_name": "GAJI PEGAWAI"}]


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _Ctx:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return _Ctx()


@pytest.mark.asyncio
async def test_amil_expense_detail_selects_existing_item_columns(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr(amil_expense_service, "get_pool", lambda: _Pool(conn))
    row = await amil_expense_service.get_amil_expense(5)
    assert row["items"][0]["account_name"] == "GAJI PEGAWAI"
    item_sql = conn.sql[1]
    # transaction.transactionitem tidak punya kolom `accountname` (information_schema dev).
    assert "ti.accountname" not in item_sql
    assert "ti.refaccountname" in item_sql and "ti.glname" in item_sql
