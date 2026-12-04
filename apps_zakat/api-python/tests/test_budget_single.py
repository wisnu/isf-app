"""Anggaran tunggal (branch `fix/budget-single`) — tanpa Postgres.

Tambah (TRANS038) → submission otorisasi `budget`; Edit (TRANS037) → `budget_update`.
Data anggaran hanya ditulis dispatcher (`create_from_payload` / `update_from_payload`)
setelah disetujui supervisor. Dispatcher memvalidasi ulang payload dan menegakkan cabang
submission (payload bisa diubah lewat revisi submission REJECTED / save-and-submit generik).
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.budget import router as budget_router
from app.modules.finance.budget import service as budget_svc
from app.modules.finance.budget.schema import BudgetEditRequest, BudgetNewRequest
from app.modules.finance.monitoring.authorization import service as auth_svc
from tests.test_db_transactions import FakeConn, _install as install_pool

SVC = "app.modules.finance.monitoring.authorization.service"


class FakeDB:
    """fetch_one palsu (read-only); `execute` = gagal test."""

    def __init__(self, *, owners=(1, 2), existing=(), budgets=None, period=None):
        self.owners = set(owners)
        # (period_id, owner_id, branch, lower(code), budget_id)
        self.existing = set(existing)
        self.budgets = budgets if budgets is not None else {
            5: {"budgetid": 5, "periodid": 170, "ownerid": 1, "branchcode": "002",
                "budgetcode": "OLD", "amount": 100.0, "item_name": "N0", "item_group": "G0"},
        }
        self.period = period if period is not None else {"periodvalue": 2026, "isopen": "T"}

    async def fetch_one(self, q, *args, **kw):
        assert not q.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")), q
        if "budgetperiod" in q:
            return self.period or None
        if "transaction.budgetowner" in q:
            return {"ok": 1} if args[0] in self.owners else None
        if "COUNT(*) AS c" in q:
            period, owner, branch, code = args[:4]
            exclude = args[4] if len(args) > 4 else None
            hit = any(
                (p, o, b, c) == (period, owner, branch, code.lower()) and bid != exclude
                for p, o, b, c, bid in self.existing
            )
            return {"c": 1 if hit else 0}
        if "LEFT JOIN transaction.budgetitem" in q:
            row = self.budgets.get(args[0])
            if row and len(args) > 1 and row["branchcode"] != args[1]:
                return None  # scope_branch
            return row
        raise AssertionError(q)


def _install(monkeypatch, db: FakeDB) -> FakeDB:
    monkeypatch.setattr(budget_svc, "fetch_one", db.fetch_one)

    async def no_execute(*a, **k):
        raise AssertionError("tidak boleh menulis")

    monkeypatch.setattr(budget_svc, "execute", no_execute)
    return db


@pytest.fixture
def submitted(monkeypatch):
    calls: list[dict] = []

    async def fake_save_and_submit(**kw):
        calls.append(kw)
        return {"submission_id": 88, "status": "PENDING", "transaction_id": None, "bypassed_auth": False}

    monkeypatch.setattr(auth_svc, "save_and_submit", fake_save_and_submit)
    return calls


def _new(**kw) -> BudgetNewRequest:
    base = dict(owner_id=1, period_id=170, budget_code=" B1 ", item_group=" G ", item_name=" N ",
                amount=Decimal("1500.50"))
    return BudgetNewRequest(**{**base, **kw})


def _edit(**kw) -> BudgetEditRequest:
    base = dict(budget_code="NEW", item_group="G1", item_name="N1", amount=Decimal("250"))
    return BudgetEditRequest(**{**base, **kw})


# ── Submit create ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_submit_create_makes_budget_submission(monkeypatch, submitted):
    _install(monkeypatch, FakeDB())
    res = await budget_svc.submit_create(_new(), "001", "MAKER")
    assert res["status"] == "PENDING"
    (call,) = submitted
    assert call["entity_type"] == "budget"
    assert (call["user_id"], call["branch_code"], call["module"]) == ("MAKER", "001", "keuangan")
    assert call["payload"] == {
        "owner_id": 1, "period_id": 170, "period_value": 2026, "budget_code": "B1",
        "item_group": "G", "item_name": "N", "amount": "1500.50",
    }
    assert auth_svc.compute_total_amount("budget", call["payload"]) == pytest.approx(1500.5)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "db_kw,req_kw,match",
    [
        ({"existing": {(170, 1, "001", "b1", 9)}}, {}, "sudah ada"),
        ({"owners": ()}, {}, "Pemilik anggaran tidak ditemukan"),
        ({"period": {"periodvalue": 2020, "isopen": "F"}}, {}, "ditutup"),
        ({"period": {}}, {}, "Tahun anggaran tidak ditemukan"),
        ({}, {"budget_code": "B12345678901"}, "maksimal 10"),
        ({}, {"item_name": "x" * 61}, "maksimal 60"),
        ({}, {"item_group": "   "}, "Kelompok Kegiatan wajib diisi"),
    ],
)
async def test_submit_create_rejects_invalid(monkeypatch, submitted, db_kw, req_kw, match):
    _install(monkeypatch, FakeDB(**db_kw))
    with pytest.raises(ValueError, match=match):
        await budget_svc.submit_create(_new(**req_kw), "001", "MAKER")
    assert submitted == []


@pytest.mark.asyncio
async def test_submit_create_duplicate_is_per_branch(monkeypatch, submitted):
    """Kode sama di cabang lain → boleh (aturan legacy: periode + pemilik + cabang)."""
    _install(monkeypatch, FakeDB(existing={(170, 1, "002", "b1", 9)}))
    await budget_svc.submit_create(_new(), "001", "MAKER")
    assert len(submitted) == 1


# ── Submit edit ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_submit_update_out_of_scope_is_none(monkeypatch, submitted):
    _install(monkeypatch, FakeDB())
    assert await budget_svc.submit_update(5, _edit(), "MAKER", "001") is None  # budget milik 002
    assert await budget_svc.submit_update(404, _edit(), "MAKER", None) is None
    assert submitted == []


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["002", None])
async def test_submit_update_branch_from_budget(monkeypatch, submitted, scope):
    """Cabang submission = cabang budget (bukan input client), single maupun all-access."""
    _install(monkeypatch, FakeDB())
    res = await budget_svc.submit_update(5, _edit(budget_code=" NEW "), "MAKER", scope)
    assert res["status"] == "PENDING"
    (call,) = submitted
    assert call["entity_type"] == "budget_update"
    assert (call["user_id"], call["branch_code"]) == ("MAKER", "002")
    p = call["payload"]
    assert (p["budget_id"], p["owner_id"], p["period_id"], p["budget_code"]) == (5, 1, 170, "NEW")
    assert p["amount"] == "250"
    assert p["previous"] == {"budget_code": "OLD", "item_group": "G0", "item_name": "N0", "amount": "100.0"}
    assert auth_svc.compute_total_amount("budget_update", p) == pytest.approx(250)


@pytest.mark.asyncio
async def test_submit_update_duplicate_code_other_budget(monkeypatch, submitted):
    _install(monkeypatch, FakeDB(existing={(170, 1, "002", "taken", 6), (170, 1, "002", "old", 5)}))
    with pytest.raises(ValueError, match="sudah ada"):
        await budget_svc.submit_update(5, _edit(budget_code="TAKEN"), "MAKER", None)
    # kode milik budget itu sendiri bukan duplikat
    await budget_svc.submit_update(5, _edit(budget_code="old"), "MAKER", None)
    assert len(submitted) == 1


# ── Registry & extractor ──────────────────────────────────────────────────────


def test_dispatchers_and_extractors_registered():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS["budget"] is budget_svc.create_from_payload
    assert auth_svc._DISPATCHERS["budget_update"] is budget_svc.update_from_payload
    for et in ("budget", "budget_update"):
        assert et in auth_svc.ENTITY_AMOUNT_EXTRACTOR
        # Tanpa kode transaksi limit → tidak pernah bypass maker-checker.
        assert et not in auth_svc.ENTITY_TRANSACTION_CODE
        assert auth_svc.compute_total_amount(et, {"amount": "-1"}) is None
        assert auth_svc.compute_total_amount(et, {}) is None


# ── Dispatcher `budget` ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_dispatcher_revalidates_and_creates(monkeypatch):
    db = _install(monkeypatch, FakeDB())
    created: list = []

    async def fake_create(data, branch_code, user_id):
        created.append((data, branch_code, user_id))
        db.existing.add((data.period_id, data.owner_id, branch_code, data.budget_code.lower(), 99))
        return {"budget_id": 99, "budget_code": data.budget_code}

    monkeypatch.setattr(budget_svc, "create_budget", fake_create)
    payload = {"owner_id": 1, "period_id": 170, "period_value": 2026, "budget_code": "B1",
               "item_group": "G", "item_name": "N", "amount": "1500.50"}
    assert await budget_svc.create_from_payload(payload=payload, user_id="MAKER", branch_code="001") == 99
    ((data, branch, user),) = created
    assert (data.owner_id, data.budget_code, data.amount, branch, user) == (
        1, "B1", Decimal("1500.50"), "001", "MAKER")

    # Idempoten: dispatch ulang setelah tercatat → duplikat, tidak membuat anggaran kedua.
    with pytest.raises(ValueError, match="sudah ada"):
        await budget_svc.create_from_payload(payload=payload, user_id="MAKER", branch_code="001")
    assert len(created) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tamper,match",
    [
        ({"owner_id": 77}, "Pemilik anggaran"),
        ({"budget_code": "X" * 11}, "maksimal 10"),
        ({"amount": "0"}, "greater than 0"),
    ],
)
async def test_create_dispatcher_rejects_tampered_payload(monkeypatch, tamper, match):
    _install(monkeypatch, FakeDB())
    create = AsyncMock()
    monkeypatch.setattr(budget_svc, "create_budget", create)
    payload = {"owner_id": 1, "period_id": 170, "budget_code": "B1", "item_group": "G",
               "item_name": "N", "amount": "10", **tamper}
    with pytest.raises(ValueError, match=match):
        await budget_svc.create_from_payload(payload=payload, user_id="U", branch_code="001")
    create.assert_not_called()


# ── Dispatcher `budget_update` ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_update_dispatcher_enforces_submission_branch(monkeypatch):
    edit = AsyncMock(return_value={"budget_id": 5})
    monkeypatch.setattr(budget_svc, "edit_budget", edit)
    payload = {"budget_id": 5, "budget_code": " NEW ", "item_group": "G1", "item_name": "N1",
               "amount": "250", "previous": {"amount": "100"}}
    assert await budget_svc.update_from_payload(payload=payload, user_id="MAKER", branch_code="002") == 5
    edit.assert_awaited_once_with(5, "NEW", "G1", "N1", Decimal("250"), "MAKER", branch_code="002")

    with pytest.raises(ValueError, match="tanpa budget_id"):
        await budget_svc.update_from_payload(payload={**payload, "budget_id": None}, user_id="U",
                                             branch_code="002")
    with pytest.raises(ValueError, match="tanpa cabang"):
        await budget_svc.update_from_payload(payload=payload, user_id="U", branch_code="")
    with pytest.raises(ValueError, match="maksimal 60"):
        await budget_svc.update_from_payload(payload={**payload, "item_name": "x" * 61}, user_id="U",
                                             branch_code="002")
    assert edit.await_count == 1


@pytest.mark.asyncio
async def test_edit_budget_other_branch_writes_nothing(monkeypatch):
    """Budget bukan milik cabang submission → baris tidak ditemukan → rollback, tanpa UPDATE."""
    conn = FakeConn([("FOR UPDATE", None)])
    install_pool(monkeypatch, conn)
    with pytest.raises(ValueError, match="not found"):
        await budget_svc.edit_budget(5, "NEW", "G", "N", Decimal("1"), "U", branch_code="001")
    (first,) = [q for _, q, _ in conn.statements]
    assert "branchcode = $2" in first and "budgettype = 'Y'" in first
    assert conn.outer_outcome == ["rollback"]


@pytest.mark.asyncio
async def test_edit_budget_duplicate_code_rolls_back(monkeypatch):
    conn = FakeConn([("COUNT(*) AS c", {"c": 1})])
    install_pool(monkeypatch, conn)
    with pytest.raises(ValueError, match="already exists"):
        await budget_svc.edit_budget(5, "DUP", "G", "N", Decimal("1"), "U", branch_code="002")
    assert not any(q.lstrip().startswith("UPDATE") for _, q, _ in conn.statements)
    assert conn.outer_outcome == ["rollback"]


@pytest.mark.asyncio
async def test_edit_budget_success_updates_in_one_tx(monkeypatch):
    conn = FakeConn()
    install_pool(monkeypatch, conn)
    assert await budget_svc.edit_budget(5, "NEW", "G", "N", Decimal("1"), "U", branch_code="002") == {
        "budget_id": 5}
    updates = [q for _, q, _ in conn.statements if q.lstrip().startswith("UPDATE")]
    assert len(updates) == 3 and conn.outer_outcome == ["commit"]


# ── Idempotensi dispatch (S14) ────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("entity_type", ["budget", "budget_update"])
async def test_execute_dispatch_already_started_not_rerun(entity_type):
    sub = {"status": "PROCESSING", "entity_type": entity_type, "submitted_by": "MAKER",
           "branch_code": "002", "payload": {}, "result_entity_id": None, "dispatch_error": None,
           "dispatch_started_at": "2026-12-04T10:00:00", "dispatched_at": None}
    dispatcher = AsyncMock(return_value=5)
    with patch(f"{SVC}.repo.get_submission", AsyncMock(return_value=sub)), \
         patch(f"{SVC}.repo.claim_dispatch", AsyncMock(return_value=True)) as claim, \
         patch.dict(f"{SVC}._DISPATCHERS", {entity_type: dispatcher}):
        await auth_svc.execute_dispatch(1, entity_type, {}, "MAKER", "002")
    dispatcher.assert_not_called()
    claim.assert_not_called()


@pytest.mark.asyncio
async def test_execute_dispatch_failure_reverts_to_pending():
    sub = {"status": "PROCESSING", "entity_type": "budget_update", "submitted_by": "MAKER",
           "branch_code": "001", "payload": {}, "result_entity_id": None, "dispatch_error": None,
           "dispatch_started_at": None, "dispatched_at": None}
    revert = AsyncMock()
    with patch(f"{SVC}.repo.get_submission", AsyncMock(return_value=sub)), \
         patch(f"{SVC}.repo.claim_dispatch", AsyncMock(return_value=True)), \
         patch(f"{SVC}.repo.revert_processing", revert), \
         patch.dict(f"{SVC}._DISPATCHERS",
                    {"budget_update": AsyncMock(side_effect=ValueError("Budget 5 not found"))}):
        await auth_svc.execute_dispatch(1, "budget_update", {"budget_id": 5}, "MAKER", "001")
    revert.assert_awaited_once()
    assert revert.await_args.args[:2] == (1, "PENDING")


# ── Router ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client(monkeypatch):
    async def fake_ping():
        return True

    monkeypatch.setattr(budget_router, "ping", fake_ping)
    app = FastAPI()
    app.include_router(budget_router.router, prefix="/api")
    return TestClient(app)


_BODY = {"owner_id": 1, "period_id": 170, "budget_code": "B1", "item_group": "G", "item_name": "N",
         "amount": 10}


def test_router_submit_create(monkeypatch, client, submitted):
    _install(monkeypatch, FakeDB())
    r = client.post("/api/finance/budget/submit", params={"branch_code": "001", "user_id": "MAKER"},
                    json=_BODY)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["entity_type"] == "budget"
    assert r.json()["data"]["submission_id"] == 88

    _install(monkeypatch, FakeDB(owners=()))
    r = client.post("/api/finance/budget/submit", params={"branch_code": "001", "user_id": "MAKER"},
                    json=_BODY)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(submitted) == 1


def test_router_submit_edit_scope(monkeypatch, client, submitted):
    _install(monkeypatch, FakeDB())
    body = {"budget_code": "NEW", "item_group": "G", "item_name": "N", "amount": 5}
    r = client.post("/api/finance/budget/5/submit-edit",
                    params={"user_id": "MAKER", "scope_branch": "001"}, json=body)
    assert r.status_code == 404
    assert submitted == []
    r = client.post("/api/finance/budget/5/submit-edit",
                    params={"user_id": "MAKER", "scope_branch": "002"}, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["entity_type"] == "budget_update"
    assert submitted[0]["branch_code"] == "002"


def test_router_unknown_entity_config_passthrough(monkeypatch, client):
    """Seed entity_config belum dijalankan → save_and_submit 400 diteruskan (bukan 500)."""
    _install(monkeypatch, FakeDB())
    from fastapi import HTTPException

    async def boom(**kw):
        raise HTTPException(400, "entity_type 'budget' tidak dikenal")

    monkeypatch.setattr(auth_svc, "save_and_submit", boom)
    r = client.post("/api/finance/budget/submit", params={"branch_code": "001", "user_id": "M"}, json=_BODY)
    assert r.status_code == 400
    assert "tidak dikenal" in r.json()["error"]["message"]


def test_no_direct_write_routes():
    """Tulis langsung (tanpa maker-checker) dihapus: hanya submit → otorisasi."""
    routes = {(m, r.path) for r in budget_router.router.routes for m in getattr(r, "methods", ())}
    assert ("POST", "/finance/budget") not in routes
    assert ("PUT", "/finance/budget/{budget_id}") not in routes
    assert ("POST", "/finance/budget/submit") in routes
    assert ("POST", "/finance/budget/{budget_id}/submit-edit") in routes
