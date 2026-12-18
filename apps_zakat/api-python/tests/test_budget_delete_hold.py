"""Hapus anggaran via otorisasi + hold perubahan tertunda (branch `fix/budget-delete-hold`).

Keputusan user 2026-12-04:
1. Hapus anggaran = submission otorisasi `budget_delete`; dispatcher `delete_from_payload`
   menghapus secara atomik dengan `branchcode = <cabang submission>` + cek realisasi.
2. Selama budget punya `budget_update`/`budget_delete` PENDING/PROCESSING: revisi nominal
   langsung dan pengajuan perubahan baru untuk budget itu → 409 `BUDGET_ON_HOLD`.

`HoldDB` mensimulasikan Postgres secukupnya: `SELECT ... FOR UPDATE` mengambil kunci per
budget yang ditahan sampai transaksi koneksi itu selesai (asyncio.Lock), dan tabel
`otorisasi.submission` di memori — sehingga race dua submit bersamaan benar-benar diuji.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.modules.finance.budget import router as budget_router
from app.modules.finance.budget import service as budget_svc
from app.modules.finance.budget.schema import BudgetReviseItem, BudgetReviseRequest
from app.modules.finance.monitoring.authorization import router as auth_router
from app.modules.finance.monitoring.authorization import service as auth_svc
from app.shared import db as shared_db
from tests.test_budget_single import FakeDB, _install as install_fake_db, submitted  # noqa: F401
from tests.test_db_transactions import FakeConn, _install as install_pool


# ── HoldDB ────────────────────────────────────────────────────────────────────


class HoldConn:
    def __init__(self, db: "HoldDB"):
        self.db = db
        self.held: list[asyncio.Lock] = []

    @asynccontextmanager
    async def transaction(self):
        try:
            yield self
        finally:
            for lock in self.held:
                lock.release()
            self.held.clear()

    async def fetch(self, sql, *args):
        self.db.log.append(sql)
        if "FOR UPDATE" in sql:
            ids = list(args[0])
            branch = args[1] if len(args) > 1 else None
            rows = []
            for bid in sorted(ids):
                budget = self.db.budgets.get(bid)
                if budget is None or (branch is not None and budget["branchcode"] != branch):
                    continue
                lock = self.db.locks.setdefault(bid, asyncio.Lock())
                await lock.acquire()
                self.held.append(lock)
                rows.append(dict(budget))
            return rows
        if "otorisasi.submission" in sql:
            types, statuses, ids = args[0], args[1], args[2]
            exclude = args[3] if len(args) > 3 else None
            return [
                {"budget_id": str(s["payload"]["budget_id"])}
                for s in self.db.subs.values()
                if s["entity_type"] in types and s["status"] in statuses
                and str(s["payload"].get("budget_id")) in ids and s["id"] != exclude
            ]
        raise AssertionError(sql)

    async def fetchrow(self, sql, *args):
        self.db.log.append(sql)
        if "SELECT COUNT(*) AS c FROM transaction.budget b" in sql:  # budgets_in_scope
            return {"c": sum(1 for i in args[0] if i in self.db.budgets)}
        if sql.lstrip().startswith("INSERT INTO transaction.budgetrevision"):
            self.db.writes.append(("revision", args[0], args[1]))
            return {"revisionid": len(self.db.writes)}
        raise AssertionError(sql)

    async def execute(self, sql, *args):
        self.db.log.append(sql)
        self.db.writes.append(("execute", sql.split()[0], args))
        return "OK"


class HoldDB:
    def __init__(self):
        self.budgets = {
            5: {"budgetid": 5, "budgetcode": "B5", "branchcode": "002"},
            6: {"budgetid": 6, "budgetcode": "B6", "branchcode": "002"},
        }
        self.locks: dict[int, asyncio.Lock] = {}
        self.subs: dict[int, dict] = {}
        self.writes: list = []
        self.log: list[str] = []

    @asynccontextmanager
    async def _acquire(self):
        yield HoldConn(self)

    def acquire(self):
        return self._acquire()

    def add_sub(self, entity_type, budget_id, status, branch="002", submitted_by="MAKER") -> int:
        sid = len(self.subs) + 100
        self.subs[sid] = {"id": sid, "entity_type": entity_type, "status": status,
                          "payload": {"budget_id": budget_id}, "branch_code": branch,
                          "submitted_by": submitted_by}
        return sid


@pytest.fixture
def hold(monkeypatch):
    db = HoldDB()
    monkeypatch.setattr(shared_db, "_pool", db)
    repo = auth_svc.repo

    async def get_entity_config(et):
        return {"entity_type": et}

    async def create_submission(entity_type, module, branch_code, payload, submitted_by):
        await asyncio.sleep(0)  # beri kesempatan submit lain menyela (race)
        sid = len(db.subs) + 100
        db.subs[sid] = {"id": sid, "entity_type": entity_type, "status": "DRAFT", "payload": payload,
                        "branch_code": branch_code, "submitted_by": submitted_by}
        await asyncio.sleep(0)
        return sid

    async def submit_submission(sid, payload=None):  # payload: display ikut disimpan (repo asli menerimanya)
        await asyncio.sleep(0)
        db.subs[sid]["status"] = "PENDING"
        return True

    async def get_submission(sid, scope_branch=None):
        return dict(db.subs[sid]) if sid in db.subs else None

    async def update_payload_if_status(sid, payload, status, submitted_by):
        s = db.subs[sid]
        if s["status"] != status:
            return False
        s["payload"], s["status"] = payload, "DRAFT"
        return True

    monkeypatch.setattr(repo, "get_entity_config", get_entity_config)
    monkeypatch.setattr(repo, "create_submission", create_submission)
    monkeypatch.setattr(repo, "submit_submission", submit_submission)
    monkeypatch.setattr(repo, "get_submission", get_submission)
    monkeypatch.setattr(repo, "update_payload_if_status", update_payload_if_status)
    return db


async def _save(entity_type="budget_update", budget_id=5, branch="002", user="MAKER"):
    return await auth_svc.save_and_submit(
        entity_type=entity_type, module="keuangan", payload={"budget_id": budget_id, "amount": "10"},
        user_id=user, branch_code=branch,
    )


def _revise_req(*ids):
    return BudgetReviseRequest(items=[BudgetReviseItem(budget_id=i, amount=Decimal("7")) for i in ids])


# ── Hold: submit ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("first,second", [
    ("budget_update", "budget_update"), ("budget_update", "budget_delete"),
    ("budget_delete", "budget_update"), ("budget_delete", "budget_delete"),
])
async def test_second_pending_change_same_budget_409(hold, first, second):
    assert (await _save(first))["status"] == "PENDING"
    with pytest.raises(budget_svc.BudgetOnHoldError) as ei:
        await _save(second)
    assert ei.value.status_code == 409 and ei.value.code == "BUDGET_ON_HOLD"
    assert "B5" in ei.value.detail and "menunggu otorisasi" in ei.value.detail
    assert len(hold.subs) == 1
    # budget lain tidak terpengaruh
    assert (await _save(second, budget_id=6))["status"] == "PENDING"


@pytest.mark.asyncio
@pytest.mark.parametrize("final", ["AUTHORIZED", "REJECTED"])
async def test_hold_released_after_final_status(hold, final):
    res = await _save("budget_update")
    hold.subs[res["submission_id"]]["status"] = "PROCESSING"
    with pytest.raises(budget_svc.BudgetOnHoldError):
        await _save("budget_delete")
    hold.subs[res["submission_id"]]["status"] = final
    assert (await _save("budget_delete"))["status"] == "PENDING"


@pytest.mark.asyncio
async def test_race_two_concurrent_submits_only_one_passes(hold):
    results = await asyncio.gather(
        _save("budget_update"), _save("budget_delete"), _save("budget_update"),
        return_exceptions=True,
    )
    ok = [r for r in results if isinstance(r, dict)]
    held = [r for r in results if isinstance(r, budget_svc.BudgetOnHoldError)]
    assert len(ok) == 1 and len(held) == 2, results
    assert [s["status"] for s in hold.subs.values()] == ["PENDING"]


@pytest.mark.asyncio
async def test_race_without_guard_lock_would_double_submit(hold, monkeypatch):
    """Kontrol: tanpa kunci FOR UPDATE, fake ini memang meloloskan dua submit (test race valid)."""
    real_fetch = HoldConn.fetch

    async def no_lock_fetch(self, sql, *args):
        if "FOR UPDATE" in sql:
            return [dict(hold.budgets[i]) for i in args[0] if i in hold.budgets]
        return await real_fetch(self, sql, *args)

    monkeypatch.setattr(HoldConn, "fetch", no_lock_fetch)
    results = await asyncio.gather(_save("budget_update"), _save("budget_delete"), return_exceptions=True)
    assert all(isinstance(r, dict) for r in results)


@pytest.mark.asyncio
async def test_guard_rejects_bad_budget_id_and_other_branch(hold):
    for bad in ("5", "05", True, 0, None):
        with pytest.raises(HTTPException) as ei:
            await auth_svc.save_and_submit("budget_delete", "keuangan", {"budget_id": bad}, "M", "002")
        assert ei.value.status_code == 422
    with pytest.raises(HTTPException) as ei:
        await _save("budget_delete", branch="001")  # budget 5 milik 002
    assert ei.value.status_code == 422
    assert hold.subs == {}


@pytest.mark.asyncio
async def test_resubmit_rejected_change_is_guarded(hold):
    """Revisi submission REJECTED (update_and_submit) juga dijaga; dirinya sendiri tidak dihitung."""
    rejected = hold.add_sub("budget_update", 5, "REJECTED")
    res = await auth_svc.update_and_submit(rejected, {"budget_id": 5, "amount": "3"}, "MAKER")
    assert res["status"] == "PENDING"

    other = hold.add_sub("budget_delete", 5, "REJECTED")
    with pytest.raises(budget_svc.BudgetOnHoldError):
        await auth_svc.update_and_submit(other, {"budget_id": 5, "amount": "3"}, "MAKER")
    assert hold.subs[other]["status"] == "REJECTED"  # payload tidak ditimpa


@pytest.mark.asyncio
async def test_submit_draft_is_guarded(hold):
    hold.add_sub("budget_update", 5, "PENDING")
    draft = hold.add_sub("budget_delete", 5, "DRAFT")
    with pytest.raises(budget_svc.BudgetOnHoldError):
        await auth_svc.submit_for_auth(draft, "MAKER")
    assert hold.subs[draft]["status"] == "DRAFT"
    draft6 = hold.add_sub("budget_delete", 6, "DRAFT")
    assert (await auth_svc.submit_for_auth(draft6, "MAKER"))["status"] == "PENDING"


@pytest.mark.asyncio
async def test_guarded_entities_never_bypass_limit(hold, monkeypatch):
    """Walau user punya limit, budget_update/budget_delete selalu PENDING (maker ≠ checker)."""
    monkeypatch.setattr(auth_svc, "get_user_limit_for_entity", AsyncMock(return_value=1e12))
    claim = AsyncMock(return_value=True)
    monkeypatch.setattr(auth_svc.repo, "claim_for_bypass_dispatch", claim)
    assert (await _save("budget_delete"))["status"] == "PENDING"
    claim.assert_not_called()


# ── Hold: revisi nominal langsung ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_revise_on_hold_batch_rejected_nothing_written(hold):
    hold.add_sub("budget_delete", 6, "PROCESSING")
    with pytest.raises(budget_svc.BudgetOnHoldError) as ei:
        await budget_svc.revise_budget(_revise_req(5, 6), "U")
    assert ei.value.budget_ids == [6]
    assert "B6 (id 6)" in ei.value.detail
    assert hold.writes == []


@pytest.mark.asyncio
async def test_revise_after_hold_released_ok(hold):
    sid = hold.add_sub("budget_update", 5, "PENDING")
    with pytest.raises(budget_svc.BudgetOnHoldError):
        await budget_svc.revise_budget(_revise_req(5), "U")
    hold.subs[sid]["status"] = "AUTHORIZED"
    assert await budget_svc.revise_budget(_revise_req(5, 6), "U") == {"revised_count": 2}
    assert [w[0] for w in hold.writes].count("revision") == 2


@pytest.mark.asyncio
async def test_revise_waits_for_concurrent_submit(hold):
    """Revisi bersamaan dengan submit edit: revisi menunggu kunci lalu melihat hold → 409."""
    results = await asyncio.gather(_save("budget_update"), budget_svc.revise_budget(_revise_req(5), "U"),
                                   return_exceptions=True)
    # Submit selalu lolos (revisi bukan perubahan tertunda). Revisi: bila mendapat kunci
    # setelah submit → 409; bila lebih dulu → menulis sebelum submission dibuat. Tidak boleh
    # ada revisi yang ditulis SETELAH submission PENDING tercatat.
    assert isinstance(results[0], dict)
    assert isinstance(results[1], (dict, budget_svc.BudgetOnHoldError))
    if isinstance(results[1], budget_svc.BudgetOnHoldError):
        assert hold.writes == []


# ── Router ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client(monkeypatch):
    async def fake_ping():
        return True

    monkeypatch.setattr(budget_router, "ping", fake_ping)
    app = FastAPI()
    app.include_router(budget_router.router, prefix="/api")
    app.include_router(auth_router.router, prefix="/api")
    return TestClient(app)


def test_router_revise_on_hold_409(client, hold):
    hold.add_sub("budget_update", 5, "PENDING")
    r = client.post("/api/finance/budget/revise", params={"user_id": "U"},
                    json={"items": [{"budget_id": 5, "amount": 1}, {"budget_id": 6, "amount": 2}]})
    assert r.status_code == 409, r.text
    e = r.json()["error"]
    assert e["code"] == "BUDGET_ON_HOLD" and e["details"] == {"budget_ids": [5]}
    assert hold.writes == []


def test_router_generic_save_and_submit_on_hold_409(client, hold):
    hold.add_sub("budget_update", 5, "PENDING")
    r = client.post("/api/finance/monitoring/authorization/save-and-submit/",
                    params={"user_id": "M", "branch_code": "002"},
                    json={"entity_type": "budget_delete", "module": "keuangan",
                          "payload": {"budget_id": 5}})
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "BUDGET_ON_HOLD"


# ── Submit delete ─────────────────────────────────────────────────────────────


class DeleteDB(FakeDB):
    def __init__(self, *, realization=0, trans=0, **kw):
        super().__init__(**kw)
        self.realization = realization
        self.trans = trans

    async def fetch_one(self, q, *args, **kw):
        if "SELECT realization FROM transaction.budget" in q:
            return {"realization": self.realization}
        if "budgettransaction" in q:
            return {"c": self.trans}
        return await super().fetch_one(q, *args, **kw)


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["002", None])
async def test_submit_delete_branch_from_budget(monkeypatch, submitted, scope):
    install_fake_db(monkeypatch, DeleteDB())
    res = await budget_svc.submit_delete(5, "MAKER", scope)
    assert res["status"] == "PENDING"
    (call,) = submitted
    assert call["entity_type"] == "budget_delete"
    assert (call["user_id"], call["branch_code"], call["module"]) == ("MAKER", "002", "keuangan")
    assert call["payload"] == {"budget_id": 5, "owner_id": 1, "period_id": 170, "budget_code": "OLD",
                               "item_group": "G0", "item_name": "N0", "amount": "100.0"}
    assert auth_svc.compute_total_amount("budget_delete", call["payload"]) == pytest.approx(100)


@pytest.mark.asyncio
async def test_submit_delete_out_of_scope_none(monkeypatch, submitted):
    install_fake_db(monkeypatch, DeleteDB())
    assert await budget_svc.submit_delete(5, "MAKER", "001") is None
    assert await budget_svc.submit_delete(404, "MAKER", None) is None
    assert submitted == []


@pytest.mark.asyncio
@pytest.mark.parametrize("kw", [{"realization": 10}, {"trans": 1}])
async def test_submit_delete_with_realization_rejected(monkeypatch, submitted, kw):
    install_fake_db(monkeypatch, DeleteDB(**kw))
    with pytest.raises(ValueError, match="realisasi"):
        await budget_svc.submit_delete(5, "MAKER", None)
    assert submitted == []


def test_router_submit_delete(monkeypatch, client, submitted):
    install_fake_db(monkeypatch, DeleteDB())
    r = client.post("/api/finance/budget/5/submit-delete", params={"user_id": "M", "scope_branch": "001"})
    assert r.status_code == 404
    r = client.post("/api/finance/budget/5/submit-delete", params={"user_id": "M", "scope_branch": "002"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["entity_type"] == "budget_delete"
    install_fake_db(monkeypatch, DeleteDB(realization=1))
    r = client.post("/api/finance/budget/5/submit-delete", params={"user_id": "M"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(submitted) == 1


def test_no_direct_delete_route():
    routes = {(m, r.path) for r in budget_router.router.routes for m in getattr(r, "methods", ())}
    assert ("DELETE", "/finance/budget/{budget_id}") not in routes
    assert ("POST", "/finance/budget/{budget_id}/submit-delete") in routes


# ── Dispatcher `budget_delete` ────────────────────────────────────────────────


def test_delete_dispatcher_and_extractor_registered():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS["budget_delete"] is budget_svc.delete_from_payload
    assert "budget_delete" not in auth_svc.ENTITY_TRANSACTION_CODE  # selalu PENDING
    assert auth_svc.compute_total_amount("budget_delete", {"amount": "0"}) == 0
    assert auth_svc.compute_total_amount("budget_delete", {}) is None
    assert {"budget_update", "budget_delete"} <= auth_svc.HOLD_GUARDED_ENTITIES


@pytest.mark.asyncio
async def test_delete_from_payload_success_atomic(monkeypatch):
    conn = FakeConn()
    install_pool(monkeypatch, conn)
    assert await budget_svc.delete_from_payload({"budget_id": 5}, "MAKER", "002") == 5
    qs = [q for _, q, _ in conn.statements]
    assert "FOR UPDATE" in qs[0] and "branchcode = $2" in qs[0]
    deletes = [q for q in qs if q.lstrip().startswith("DELETE")]
    assert len(deletes) == 2 and "parentbudgetid" in deletes[0]
    assert conn.outer_outcome == ["commit"]


@pytest.mark.asyncio
async def test_delete_other_branch_or_already_deleted_rolls_back(monkeypatch):
    """Budget bukan milik cabang submission / sudah terhapus (dispatch ulang) → tanpa DELETE."""
    conn = FakeConn([("FOR UPDATE", None)])
    install_pool(monkeypatch, conn)
    with pytest.raises(ValueError, match="not found"):
        await budget_svc.delete_from_payload({"budget_id": 5}, "MAKER", "001")
    assert not any(q.lstrip().startswith("DELETE") for _, q, _ in conn.statements)
    assert conn.outer_outcome == ["rollback"]


@pytest.mark.asyncio
@pytest.mark.parametrize("rules", [
    [("FOR UPDATE", {"budgetid": 5, "realization": 25})],
    [("budgettransaction", {"c": 3})],
])
async def test_delete_with_realization_rolls_back(monkeypatch, rules):
    conn = FakeConn(rules)
    install_pool(monkeypatch, conn)
    with pytest.raises(ValueError, match="realisasi"):
        await budget_svc.delete_from_payload({"budget_id": 5}, "MAKER", "002")
    assert not any(q.lstrip().startswith("DELETE") for _, q, _ in conn.statements)
    assert conn.outer_outcome == ["rollback"]


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,branch,match", [
    ({"budget_id": "5"}, "002", "budget_id"),
    ({}, "002", "budget_id"),
    ({"budget_id": 5}, "", "tanpa cabang"),
])
async def test_delete_from_payload_rejects_bad_input(monkeypatch, payload, branch, match):
    conn = FakeConn()
    install_pool(monkeypatch, conn)
    with pytest.raises(ValueError, match=match):
        await budget_svc.delete_from_payload(payload, "MAKER", branch)
    assert conn.statements == []


@pytest.mark.asyncio
async def test_execute_dispatch_delete_failure_reverts_pending(monkeypatch):
    sub = {"status": "PROCESSING", "entity_type": "budget_delete", "submitted_by": "MAKER",
           "branch_code": "001", "payload": {}, "result_entity_id": None, "dispatch_error": None,
           "dispatch_started_at": None, "dispatched_at": None}
    revert = AsyncMock()
    monkeypatch.setattr(auth_svc.repo, "get_submission", AsyncMock(return_value=sub))
    monkeypatch.setattr(auth_svc.repo, "claim_dispatch", AsyncMock(return_value=True))
    monkeypatch.setattr(auth_svc.repo, "revert_processing", revert)
    monkeypatch.setitem(auth_svc._DISPATCHERS, "budget_delete",
                        AsyncMock(side_effect=ValueError("Budget 5 not found")))
    await auth_svc.execute_dispatch(1, "budget_delete", {"budget_id": 5}, "MAKER", "001")
    assert revert.await_args.args[:2] == (1, "PENDING")


# ── List: on_hold ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_budgets_exposes_on_hold(monkeypatch):
    seen: list[str] = []

    async def fake_one(q, *a, **k):
        return {"c": 1}

    async def fake_all(q, *a, **k):
        seen.append(q)
        return [{"budgetid": 5, "budgetcode": "B5", "ownerid": 1, "ownername": "O", "periodid": 1,
                 "periodvalue": 2026, "itemid": 1, "budgetitemcode": "I", "item_name": "N",
                 "item_group": "G", "amount": 10, "realization": 0, "currencycode": "IDR",
                 "branchcode": "002", "budgettype": "Y", "isdetail": "F", "on_hold": True}]

    monkeypatch.setattr(budget_svc, "fetch_one", fake_one)
    monkeypatch.setattr(budget_svc, "fetch_all", fake_all)
    res = await budget_svc.list_budgets()
    assert res.rows[0].on_hold is True
    assert "'budget_delete'" in seen[0] and "('PENDING', 'PROCESSING')" in seen[0]
