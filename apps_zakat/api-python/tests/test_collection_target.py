"""Target Penghimpunan via otorisasi (grup FUND-009) — tanpa Postgres.

Yang diuji: registry (dispatcher, hold guard, tanpa limit-bypass), dispatcher (upsert idempoten,
validasi ulang, SUM -> periodamount, periode tidak saling bocor), submit guard (422/409/
exclude-self), router baca saja.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.modules.finance.monitoring.authorization import repo as auth_repo
from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.fundraising.collection_target import authorization as ct_auth
from app.modules.fundraising.collection_target import router as ct_router
from app.modules.fundraising.collection_target import service as ct_svc

ENTITY = "collection_target"


class FakeDb:
    """Simulasi minimal fund.colltargetperiod / fund.colltarget / transaction.product / submission."""

    def __init__(self):
        self.periods: dict[int, Decimal] = {1: Decimal(0), 2: Decimal(0)}
        self.targets: dict[tuple[int, int], Decimal] = {}
        # product_id -> (producttype, isdetail)
        self.products = {10: ("C", "T"), 11: ("Z", "T"), 12: ("D", "T"), 13: ("C", "F")}
        self.pending: list[dict] = []   # submission aktif: {id, period_id}
        self.tx_entered = 0
        self.locked: list[str] = []

    async def fetch_one(self, sql, *args, conn=None):
        if "FROM fund.colltargetperiod" in sql and "periodid = $1" in sql:
            if "FOR UPDATE" in sql:
                self.locked.append(sql)
            pid = args[0]
            return {"periodid": pid} if pid in self.periods else None
        if "FROM otorisasi.submission" in sql:
            excl = args[3] if len(args) > 3 else None
            for s in self.pending:
                if str(s["period_id"]) == args[2] and s["id"] != excl:
                    return {"id": s["id"]}
            return None
        raise AssertionError(sql)

    async def fetch_all(self, sql, *args, conn=None):
        if "FROM transaction.product" in sql:
            ids, types, detail = args
            return [
                {"productid": i} for i in ids
                if i in self.products and self.products[i][0] in types and self.products[i][1] == detail
            ]
        raise AssertionError(sql)

    async def execute(self, sql, *args):
        if sql.startswith("INSERT INTO fund.colltarget"):
            product_id, period_id, amount = args
            assert "ON CONFLICT (periodid, productid)" in sql
            self.targets[(period_id, product_id)] = amount
        elif sql.startswith("UPDATE fund.colltargetperiod"):
            pid = args[0]
            self.periods[pid] = sum(
                (a for (p, _), a in self.targets.items() if p == pid), Decimal(0),
            )
        else:
            raise AssertionError(sql)

    @asynccontextmanager
    async def transaction(self):
        self.tx_entered += 1
        yield self


@pytest.fixture
def db(monkeypatch):
    d = FakeDb()
    monkeypatch.setattr(ct_auth, "fetch_one", d.fetch_one)
    monkeypatch.setattr(ct_auth, "fetch_all", d.fetch_all)
    monkeypatch.setattr(ct_auth, "transaction", d.transaction)
    return d


def _payload(period_id=1, items=None, **over):
    p = {
        "action": "edit", "period_id": period_id,
        "items": items if items is not None else [
            {"product_id": 10, "target_amount": 1000},
            {"product_id": 11, "target_amount": "2500.50"},
        ],
    }
    p.update(over)
    return p


# ── Registry ──────────────────────────────────────────────────────────────────


def test_registered_with_hold_guard_and_no_limit_bypass():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS[ENTITY] is ct_auth.create_collection_target_from_payload
    assert ENTITY not in auth_svc.ENTITY_TRANSACTION_CODE
    assert ENTITY in auth_svc.HOLD_GUARDED_ENTITIES
    assert {"budget_update", "donor_individual"} <= auth_svc.HOLD_GUARDED_ENTITIES  # tak berubah


@pytest.mark.asyncio
async def test_never_auto_authorized_even_with_huge_limit(monkeypatch):
    dispatcher = AsyncMock()
    monkeypatch.setitem(auth_svc._DISPATCHERS, ENTITY, dispatcher)
    monkeypatch.setattr(auth_repo, "submit_submission", AsyncMock(return_value=True))
    res = await auth_svc._decide_and_finalize(
        7, ENTITY, _payload(), "MAKER", "001", nilai_limit=10**12,
    )
    assert res["status"] == "PENDING" and res["bypassed_auth"] is False
    dispatcher.assert_not_called()


# ── Dispatcher ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_dispatch_upserts_and_sets_periodamount_to_sum(db):
    out = await ct_auth.create_collection_target_from_payload(_payload(), "MAKER", "001")
    assert out == 1
    assert db.targets == {(1, 10): Decimal("1000.00"), (1, 11): Decimal("2500.50")}
    assert db.periods[1] == Decimal("3500.50")
    assert db.tx_entered == 1                       # satu transaksi
    assert db.locked                                # baris periode dikunci


@pytest.mark.asyncio
async def test_dispatch_is_idempotent_when_run_twice(db):
    await ct_auth.create_collection_target_from_payload(_payload(), "MAKER", "001")
    snap = (dict(db.targets), dict(db.periods))
    await ct_auth.create_collection_target_from_payload(_payload(), "MAKER", "001")
    assert (db.targets, db.periods) == snap


@pytest.mark.asyncio
async def test_dispatch_update_overwrites_and_untouched_products_still_counted(db):
    await ct_auth.create_collection_target_from_payload(_payload(), "M", "001")
    await ct_auth.create_collection_target_from_payload(
        _payload(items=[{"product_id": 10, "target_amount": 0}]), "M", "001",
    )
    assert db.targets[(1, 10)] == Decimal("0.00") and db.targets[(1, 11)] == Decimal("2500.50")
    assert db.periods[1] == Decimal("2500.50")


@pytest.mark.asyncio
async def test_periods_do_not_leak_into_each_other(db):
    await ct_auth.create_collection_target_from_payload(_payload(1), "M", "001")
    await ct_auth.create_collection_target_from_payload(
        _payload(2, items=[{"product_id": 10, "target_amount": 7}]), "M", "001",
    )
    assert db.periods[1] == Decimal("3500.50") and db.periods[2] == Decimal("7.00")
    assert (2, 11) not in db.targets


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [-1, "-0.01", "abc", None, "", True, "NaN", "Infinity", 10**20])
async def test_dispatch_rejects_bad_amount(db, amount):
    with pytest.raises(ValueError):
        await ct_auth.create_collection_target_from_payload(
            _payload(items=[{"product_id": 10, "target_amount": amount}]), "M", "001",
        )
    assert db.targets == {} and db.tx_entered == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("product_id", [12, 13, 999])  # tipe D, bukan detail, tidak ada
async def test_dispatch_rejects_non_collection_product(db, product_id):
    with pytest.raises(ValueError, match="bukan produk target"):
        await ct_auth.create_collection_target_from_payload(
            _payload(items=[{"product_id": product_id, "target_amount": 1}]), "M", "001",
        )
    assert db.targets == {}


@pytest.mark.asyncio
async def test_dispatch_rejects_unknown_period(db):
    with pytest.raises(ValueError, match="tidak ditemukan"):
        await ct_auth.create_collection_target_from_payload(_payload(99), "M", "001")
    assert db.targets == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,needle", [
    (_payload(items=[]), "tidak boleh kosong"),
    ({"action": "edit", "period_id": 1}, "tidak boleh kosong"),
    (_payload(items=[{"product_id": 10, "target_amount": 1}, {"product_id": 10, "target_amount": 2}]), "duplikat"),
    (_payload(period_id="x"), "period_id"),
    (_payload(period_id=0), "period_id"),
    (_payload(action="delete"), "action"),
    (_payload(items=[{"product_id": "x", "target_amount": 1}]), "product_id"),
])
async def test_dispatch_rejects_invalid_payload(db, payload, needle):
    with pytest.raises(ValueError, match=needle):
        await ct_auth.create_collection_target_from_payload(payload, "M", "001")
    assert db.targets == {}


# ── Submit guard ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [
    _payload(items=[{"product_id": 10, "target_amount": -5}]),
    _payload(items=[{"product_id": 12, "target_amount": 5}]),
    _payload(99),
    _payload(items=[]),
])
async def test_guard_invalid_payload_is_422(db, payload):
    with pytest.raises(HTTPException) as ei:
        async with ct_auth.collection_target_submit_guard(payload, "001"):
            pytest.fail("tidak boleh masuk blok")
    assert ei.value.status_code == 422


@pytest.mark.asyncio
async def test_guard_valid_passes_and_locks_period(db):
    p = _payload(period_id="1")
    async with ct_auth.collection_target_submit_guard(p, "001"):
        pass
    assert p["period_id"] == 1 and db.locked


@pytest.mark.asyncio
async def test_guard_409_when_pending_for_same_period_only(db):
    db.pending = [{"id": 5, "period_id": 1}]
    with pytest.raises(HTTPException) as ei:
        async with ct_auth.collection_target_submit_guard(_payload(1), "001"):
            pytest.fail("tidak boleh masuk blok")
    assert ei.value.status_code == 409
    # periode lain tidak terblokir
    async with ct_auth.collection_target_submit_guard(_payload(2), "001"):
        pass


@pytest.mark.asyncio
async def test_guard_exclude_self_for_resubmit(db):
    db.pending = [{"id": 5, "period_id": 1}]
    async with ct_auth.collection_target_submit_guard(_payload(1), "001", exclude_submission_id=5):
        pass


@pytest.mark.asyncio
async def test_guard_canonicalizes_period_id_so_hold_cannot_be_bypassed(db):
    db.pending = [{"id": 5, "period_id": 1}]
    with pytest.raises(HTTPException) as ei:
        async with ct_auth.collection_target_submit_guard(_payload("01"), "001"):
            pytest.fail("tidak boleh masuk blok")
    assert ei.value.status_code == 409


@pytest.mark.asyncio
async def test_guard_body_exceptions_are_not_translated(db):
    with pytest.raises(KeyError):
        async with ct_auth.collection_target_submit_guard(_payload(1), "001"):
            raise KeyError("x")


def test_core_resolves_guard_for_entity():
    cm = auth_svc._submit_guard(ENTITY, _payload(), "001", None)
    assert hasattr(cm, "__aenter__")


# ── Service baca + router ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_period_detail_joins_per_period_and_maps_rows(monkeypatch):
    seen: dict = {}

    async def fake_one(sql, *args, **kw):
        return {"period_id": 2, "period_year": 2026, "period_code": "2026", "total_target": Decimal("30")}

    async def fake_all(sql, *args, **kw):
        seen["sql"], seen["args"] = sql, args
        return [{"product_id": 10, "product_name": "Zakat Maal", "target_amount": Decimal("30")}]

    monkeypatch.setattr(ct_svc, "fetch_one", fake_one)
    monkeypatch.setattr(ct_svc, "fetch_all", fake_all)
    d = await ct_svc.get_period_detail(2)
    assert d.items[0].target_amount == 30.0 and d.total_target == 30.0
    assert "c.periodid = $1" in seen["sql"] and "isdetail" in seen["sql"]
    assert seen["args"] == (2, ["C", "Z"], "T")


def _client(monkeypatch):
    monkeypatch.setattr(ct_router, "ping", AsyncMock(return_value=True))
    app = FastAPI()
    app.include_router(ct_router.router, prefix="/api")
    return TestClient(app)


def test_router_is_read_only_and_404_for_unknown_period(monkeypatch):
    monkeypatch.setattr(ct_svc, "list_periods", AsyncMock(return_value=[]))
    monkeypatch.setattr(ct_svc, "get_period_detail", AsyncMock(return_value=None))
    c = _client(monkeypatch)
    assert c.get("/api/fundraising/collection-targets/periods").json()["data"] == {"data": []}
    r = c.get("/api/fundraising/collection-targets/periods/9")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    base = "/api/fundraising/collection-targets"
    for path in (f"{base}/periods", f"{base}/periods/1"):
        for method in ("post", "put", "patch", "delete"):
            assert c.request(method.upper(), path).status_code == 405
