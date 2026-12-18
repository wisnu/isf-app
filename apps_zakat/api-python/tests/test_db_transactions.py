"""[DB-TX] Tulis multi-tabel/multi-statement memakai SATU koneksi + SATU transaksi.

Pola test: jalankan fungsi sekali (sukses) untuk menghitung jumlah statement N, lalu untuk
setiap k = 1..N jalankan ulang dengan fake conn yang raise di statement ke-k. Harus:
- semua statement dieksekusi di koneksi yang sama (1× acquire) dan di dalam transaksi;
- transaksi terluar berakhir ROLLBACK (tidak pernah COMMIT) → tidak ada commit parsial;
- jalur sukses berakhir COMMIT.
Fake pool dipasang ke `app.shared.db._pool`, sehingga `db.transaction()` dan
`fetch_one/execute(..., conn=...)` yang asli ikut teruji.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.shared import db
from app.modules.finance.budget import service as budget_service
from app.modules.finance.budget.schema import (
    BudgetImportRequest,
    BudgetImportRow,
    BudgetNewRequest,
    BudgetReviseItem,
    BudgetReviseRequest,
)
from app.modules.distribution.realization import service as realization_service
from app.modules.distribution.realization.schema import (
    CreateRealizationBody,
    RealizationDetailInput,
    UpdateRealizationBody,
)
from app.modules.distribution.realization_memo import service as memo_service
from app.modules.distribution.realization_memo.schema import (
    CreateMemoBody,
    MemoDetailInput,
    UpdateMemoBody,
)
from app.modules.finance.master.petty_cash import service as petty_cash_service
from app.modules.finance.master.petty_cash.schema import PettyCashCreate, PettyCashUpdate
from app.modules.finance.master.bank import service as bank_service
from app.modules.finance.master.parameter import service as parameter_service
from app.modules.appadmin.branch import service as branch_service
from app.modules.appadmin.branch.schema import BranchCreateRequest


class Boom(RuntimeError):
    pass


# Baris generik (truthy) dengan kolom yang dibaca service; "tidak ada duplikat/anak/retur".
_DEFAULT_ROW = {
    "itemid": 1, "parentitemid": 2, "budgetid": 1, "revisionid": 1, "periodid": 1,
    "ownerid": 1, "seq": 1, "bankshortname": "BCA", "c": 0, "cnt": 0, "x": False,
    "level": 1, "is_detail": "F", "statusreceivables": "T", "statusreclpj": "T",
    "realmemoid": 1, "realizationid": 1, "productid": 1, "accountno": "A", "ashnaf": "F",
    "realmemodetailamount": 1.0, "kode_cabang": "001",
}


def _Row():
    return dict(_DEFAULT_ROW)


class FakeTx:
    def __init__(self, conn: "FakeConn"):
        self.conn = conn
        self.depth = None

    async def __aenter__(self):
        self.depth = self.conn.depth
        self.conn.depth += 1
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.conn.depth -= 1
        self.conn.tx_log.append((self.depth, "rollback" if exc_type else "commit"))
        return False


class FakeConn:
    def __init__(self, rules=(), fail_at: int | None = None):
        self.rules = list(rules)
        self.fail_at = fail_at
        self.depth = 0
        self.statements: list[tuple[str, str, bool]] = []
        self.tx_log: list[tuple[int, str]] = []

    def transaction(self):
        return FakeTx(self)

    async def _run(self, kind: str, query: str, default):
        self.statements.append((kind, query, self.depth > 0))
        if self.fail_at is not None and len(self.statements) == self.fail_at:
            raise Boom(f"gagal di statement ke-{self.fail_at}")
        for sub, value in self.rules:
            if sub in query:
                if isinstance(value, Exception):
                    raise value
                return value
        return default

    async def fetchrow(self, query, *args):
        return await self._run("fetchrow", query, _Row())

    async def fetchval(self, query, *args):
        return await self._run("fetchval", query, 1)

    async def fetch(self, query, *args):
        return await self._run("fetch", query, [])

    async def execute(self, query, *args):
        return await self._run("execute", query, "OK 1")

    @property
    def outer_outcome(self):
        outer = [o for d, o in self.tx_log if d == 0]
        return outer


class FakePool:
    def __init__(self, conn: FakeConn):
        self.conn = conn
        self.acquires = 0

    def acquire(self):
        pool = self

        @asynccontextmanager
        async def _cm():
            pool.acquires += 1
            yield pool.conn

        return _cm()


def _install(monkeypatch, conn: FakeConn) -> FakePool:
    pool = FakePool(conn)
    monkeypatch.setattr(db, "_pool", pool)
    return pool


# ── Kasus: (id, factory coroutine, rules) ────────────────────────────────────

_REALIZATION_RULES = [("COUNT(*) AS cnt", {"cnt": 0})]
_DETAILS = [
    RealizationDetailInput(mustahiq_product_id=11, realization_amount=100.0),
    RealizationDetailInput(mustahiq_product_id=12, realization_amount=50.0),
]
_REAL_KW = dict(
    realization_date="2026-01-02", description="d", location="l", memo_id=7,
    status_receivables="Y", employee_id="E1", branch_code="001",
    details=_DETAILS, budgets=[3, 4], partners=[5],
)
_MEMO_KW = dict(
    memo_number="M-1", memo_subject="s", memo_from="a", memo_to="b", memo_date="2026-01-02",
    details=[MemoDetailInput(mustahiq_product_id=11, amount=10.0),
             MemoDetailInput(mustahiq_product_id=12, amount=20.0)],
)
_PARAM_CREATE_RULES = [
    ("WHERE ownercode = $1", None),
    ("SELECT level, is_detail", {"level": 1, "is_detail": "F"}),
    ("FROM transaction.budgetownerhierarchy\n", [{"parentownerid": 9, "level": 0}]),
]
_PARAM_DELETE_RULES = [("EXISTS(", {"x": False})]

CASES = [
    ("budget.create_budget", lambda: budget_service.create_budget(
        BudgetNewRequest(owner_id=1, period_id=2, budget_code="B1", item_group="G",
                         item_name="N", amount=Decimal("10")), "001", "U"), []),
    ("budget.edit_budget", lambda: budget_service.edit_budget(
        1, "B1", "G", "N", Decimal("10"), "U"), []),
    ("budget.delete_budget", lambda: budget_service.delete_budget(1, branch_code="001"), []),
    ("budget.revise_budget", lambda: budget_service.revise_budget(
        BudgetReviseRequest(items=[BudgetReviseItem(budget_id=1, amount=Decimal("5")),
                                   BudgetReviseItem(budget_id=2, amount=Decimal("6"))]), "U"), []),
    ("budget.delete_master_item", lambda: budget_service.delete_master_item(5), []),
    ("budget.create_master_period", lambda: budget_service.create_master_period(2030),
     [("parentperiodid IS NULL", None)]),
    ("realization.create", lambda: realization_service.create_realization(
        "D", CreateRealizationBody(**_REAL_KW), "U"), _REALIZATION_RULES),
    ("realization.update", lambda: realization_service.update_realization(
        9, "D", UpdateRealizationBody(**_REAL_KW)), _REALIZATION_RULES),
    ("realization.delete", lambda: realization_service.delete_realization(9, "D"),
     _REALIZATION_RULES),
    ("memo.create", lambda: memo_service.create_memo(
        "D", CreateMemoBody(branch_code="001", **_MEMO_KW), "U"), [("realmemonumber = $1", None)]),
    ("memo.update", lambda: memo_service.update_memo(
        3, "D", UpdateMemoBody(**_MEMO_KW)), [("realmemonumber = $1", None)]),
    ("memo.delete", lambda: memo_service.delete_memo(3, "D"), []),
    ("petty_cash.create", lambda: petty_cash_service.create_petty_cash(
        PettyCashCreate(account_name="PC", cash_code="K1", account_interface="1101",
                        currency_code="IDR", branch_code="001", opening_date="2026-01-01")), []),
    ("petty_cash.update", lambda: petty_cash_service.update_petty_cash(
        "PC.001.IDR.0001", PettyCashUpdate(account_name="PC", cash_code="K1",
                                           account_interface="1101", currency_code="IDR")), []),
    ("petty_cash.delete", lambda: petty_cash_service.delete_petty_cash("PC.001.IDR.0001"), []),
    ("bank.create", lambda: bank_service.create_from_payload(
        {"action": "create", "bank_code": "BCA", "account_name": "A"}, "U", "001"), []),
    ("bank.edit", lambda: bank_service.create_from_payload(
        {"action": "edit", "account_no": "BANK0001", "bank_code": "BCA"}, "U", "001"), []),
    ("bank.delete", lambda: bank_service.create_from_payload(
        {"action": "delete", "account_no": "BANK0001"}, "U", "001"),
     [("accounttransactionitem", None)]),  # belum punya transaksi → boleh dihapus
    ("parameter.create", lambda: parameter_service.create_from_payload(
        {"action": "create", "owner_code": "X", "owner_name": "X", "is_detail": "T",
         "parent_owner_id": 9}, "U", "001"), _PARAM_CREATE_RULES),
    ("parameter.edit", lambda: parameter_service.create_from_payload(
        {"action": "edit", "owner_id": 4, "owner_name": "X"}, "U", "001"), []),
    ("parameter.delete", lambda: parameter_service.create_from_payload(
        {"action": "delete", "owner_id": 4}, "U", "001"), _PARAM_DELETE_RULES),
    ("branch.create", lambda: branch_service.create_branch(
        BranchCreateRequest(branch_code="099", branch_name="B", branch_type="CP",
                            parent_branch_code="001"), "U"),
     [("SELECT kode_cabang FROM enterprise.cabang", None)]),
]


@pytest.fixture(autouse=True)
def _stub_get_branch(monkeypatch):
    # create_branch membaca ulang cabang SETELAH commit lewat koneksi baru; di luar cakupan test ini.
    async def _get_branch(code):
        return {"branch_code": code}

    monkeypatch.setattr(branch_service, "get_branch", _get_branch)


async def _run_ok(monkeypatch, factory, rules):
    conn = FakeConn(rules)
    pool = _install(monkeypatch, conn)
    await factory()
    return conn, pool


@pytest.mark.asyncio
@pytest.mark.parametrize("name,factory,rules", CASES, ids=[c[0] for c in CASES])
async def test_success_single_connection_single_commit(monkeypatch, name, factory, rules):
    conn, pool = await _run_ok(monkeypatch, factory, rules)
    assert pool.acquires == 1, "semua statement harus lewat SATU koneksi"
    assert len(conn.statements) >= 2
    assert all(in_tx for _, _, in_tx in conn.statements), "ada statement di luar transaksi"
    assert conn.outer_outcome == ["commit"]


@pytest.mark.asyncio
@pytest.mark.parametrize("name,factory,rules", CASES, ids=[c[0] for c in CASES])
async def test_failure_at_each_statement_rolls_back(monkeypatch, name, factory, rules):
    ok_conn, _ = await _run_ok(monkeypatch, factory, rules)
    n = len(ok_conn.statements)
    writes = [i for i, (_, q, _) in enumerate(ok_conn.statements, 1)
              if q.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))]
    assert writes, f"{name}: tidak ada statement tulis?"

    for k in range(1, n + 1):
        conn = FakeConn(rules, fail_at=k)
        pool = _install(monkeypatch, conn)
        with pytest.raises(Boom):
            await factory()
        assert pool.acquires == 1
        assert len(conn.statements) == k
        assert all(in_tx for _, _, in_tx in conn.statements)
        # Transaksi terluar di-rollback dan tidak pernah di-commit → tulis sebelum k ikut batal.
        assert conn.outer_outcome == ["rollback"], f"{name}: gagal di statement {k}"


# ── Kasus khusus ─────────────────────────────────────────────────────────────

def _import_req():
    return BudgetImportRequest(period_id=2, rows=[
        BudgetImportRow(row_number=1, owner_code="O", item_group="G", item_name="N",
                        budget_code="A", amount=Decimal("1")),
        BudgetImportRow(row_number=2, owner_code="O", item_group="G", item_name="N",
                        budget_code="B", amount=Decimal("2")),
    ])


@pytest.mark.asyncio
async def test_import_budgets_any_row_error_rolls_back_whole_file(monkeypatch):
    """Keputusan 2026-12-04: all-or-nothing. Baris 1 gagal di INSERT budget → baris 2 tetap
    divalidasi/dicoba (SAVEPOINT), lalu transaksi luar ROLLBACK: tidak ada data yang masuk."""
    # Per baris: SELECT owner, SELECT dup, INSERT item grp, INSERT item detail, INSERT budget.
    conn = FakeConn(fail_at=5)  # baris 1, INSERT budget
    pool = _install(monkeypatch, conn)
    res = await budget_service.import_budgets(_import_req(), "001", "U")

    assert pool.acquires == 1
    assert res["imported_count"] == 0
    assert res["rolled_back"] is True
    assert [e["row"] for e in res["errors"]] == [1]
    assert conn.tx_log == [(1, "rollback"), (1, "commit"), (0, "rollback")]
    assert conn.outer_outcome == ["rollback"]
    assert all(in_tx for _, _, in_tx in conn.statements)


@pytest.mark.asyncio
async def test_import_budgets_validation_error_rolls_back_whole_file(monkeypatch):
    """Error validasi (kode owner tidak ditemukan) di satu baris juga membatalkan seluruh file."""
    calls = {"n": 0}

    class OwnerMissingOnRow2(FakeConn):
        async def fetchrow(self, query, *args):
            if "FROM transaction.budgetowner WHERE ownercode" in query:
                calls["n"] += 1
                if calls["n"] == 2:
                    self.statements.append(("fetchrow", query, self.depth > 0))
                    return None
            return await super().fetchrow(query, *args)

    conn = OwnerMissingOnRow2()
    _install(monkeypatch, conn)
    res = await budget_service.import_budgets(_import_req(), "001", "U")

    assert res["imported_count"] == 0
    assert res["rolled_back"] is True
    assert [e["row"] for e in res["errors"]] == [2]
    assert conn.outer_outcome == ["rollback"]


@pytest.mark.asyncio
async def test_import_budgets_all_rows_ok_commits_once(monkeypatch):
    conn = FakeConn()
    _install(monkeypatch, conn)
    res = await budget_service.import_budgets(_import_req(), "001", "U")

    assert res == {"imported_count": 2, "errors": [], "rolled_back": False}
    assert conn.outer_outcome == ["commit"]


@pytest.mark.asyncio
async def test_parameter_delete_checks_budget_ownerid_column(monkeypatch):
    """Keputusan 2026-12-04: cek "owner masih punya anggaran" memakai kolom nyata `ownerid`
    (dulu `budgetownerid` yang tidak ada → cek tak pernah jalan)."""
    conn = FakeConn([("FROM transaction.budget WHERE ownerid", {"x": True}), ("EXISTS(", {"x": False})])
    _install(monkeypatch, conn)
    with pytest.raises(HTTPException) as ei:
        await parameter_service.create_from_payload({"action": "delete", "owner_id": 4}, "U", "001")
    assert ei.value.status_code == 409
    assert conn.outer_outcome == ["rollback"]
    assert not any(q.lstrip().startswith("DELETE") for _, q, _ in conn.statements)
    assert not any("budgetownerid" in q for _, q, _ in conn.statements)


@pytest.mark.asyncio
async def test_parameter_delete_without_budget_deletes(monkeypatch):
    conn = FakeConn([("EXISTS(", {"x": False})])
    _install(monkeypatch, conn)
    await parameter_service.create_from_payload({"action": "delete", "owner_id": 4}, "U", "001")
    assert conn.outer_outcome == ["commit"]
    assert sum(q.lstrip().startswith("DELETE") for _, q, _ in conn.statements) == 2


@pytest.mark.asyncio
async def test_validation_error_inside_tx_rolls_back(monkeypatch):
    """ValueError bisnis (duplikat) di dalam blok transaksi → rollback, tidak ada tulis."""
    conn = FakeConn([("SELECT COUNT(*) AS c", {"c": 1})])
    _install(monkeypatch, conn)
    with pytest.raises(ValueError, match="already exists"):
        await budget_service.create_budget(
            BudgetNewRequest(owner_id=1, period_id=2, budget_code="B1", item_group="G",
                             item_name="N", amount=Decimal("10")), "001", "U")
    assert conn.outer_outcome == ["rollback"]
    assert len(conn.statements) == 1


@pytest.mark.asyncio
async def test_db_helpers_without_conn_still_acquire_from_pool(monkeypatch):
    """Kompatibilitas: fetch_one/fetch_all/execute tanpa `conn` tetap acquire per panggilan."""
    conn = FakeConn()
    pool = _install(monkeypatch, conn)
    await db.fetch_one("SELECT 1")
    await db.fetch_all("SELECT 1")
    await db.execute("UPDATE x SET y = 1")
    assert pool.acquires == 3
    assert not any(in_tx for _, _, in_tx in conn.statements)
