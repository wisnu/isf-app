"""Tests Inventaris ATK (generalaffair/stationery) — tanpa Postgres live.

`FakeConn` mensimulasikan tabel personalia.* secara in-memory (dispatch per SQL) dan
mencatat urutan lock `FOR UPDATE`. `conn.transaction()` melakukan snapshot/rollback.
"""

from __future__ import annotations

import copy
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.modules.generalaffair.stationery import router as st_router
from app.modules.generalaffair.stationery import service as svc
from app.modules.generalaffair.stationery.schema import ItemBody, TxBody, TxItem, UnitBody
from app.shared import db as db_mod
from app.shared.actor import MissingIdentityError
from app.shared.errors import install_error_handling


def _n(sql: str) -> str:
    return " ".join(sql.split())


class FakeConn:
    def __init__(self) -> None:
        self.s: dict[str, Any] = {
            "units": {1: {"code": "PCS", "name": "Pieces", "status": "A"},
                      2: {"code": "RIM", "name": "Rim", "status": None}},
            "items": {1: {"code": "PEN", "name": "PULPEN", "unit": 1},
                      2: {"code": "KERTAS", "name": "KERTAS A4", "unit": 2},
                      3: {"code": "STAPLES", "name": "STAPLES", "unit": 1}},
            "stocks": [
                {"id": 101, "invid": 1, "branch": "001", "qty": 10.0},
                {"id": 102, "invid": 2, "branch": "001", "qty": 5.0},
            ],
            "tx": {},       # id -> dict(date, no, branch, desc, inputuser, edituser)
            "itx": {},      # id -> dict(type, po, rb)
            "ti": {},       # item id -> dict(txid, desc)
            "xi": {},       # item id -> dict(qty, type, invid, stockid, qb, in_sub, out_sub)
            "idgen": {},    # idcode -> last_id
            "seq": {"seq_transaction": 100, "seq_transactionitem": 500, "seq_inventorystock": 200,
                    "seq_inventoryunit": 2, "seq_inventory": 3},
        }
        self.log: list[tuple[str, tuple]] = []
        self.lock_order: list[int] = []
        self.fail_on: str | None = None

    # -- transaction snapshot --
    @asynccontextmanager
    async def transaction(self):
        snap = copy.deepcopy(self.s)
        try:
            yield
        except BaseException:
            self.s = snap
            raise

    def _stock(self, invid: int, branch: str) -> dict | None:
        rows = [r for r in self.s["stocks"] if r["invid"] == invid and r["branch"] == branch]
        return sorted(rows, key=lambda r: r["id"])[0] if rows else None

    def _max(self, table: str) -> int:
        m = {
            "personalia.transaction": list(self.s["tx"]),
            "personalia.transactionitem": list(self.s["ti"]),
            "personalia.inventorystock": [r["id"] for r in self.s["stocks"]],
            "personalia.inventoryunit": list(self.s["units"]),
            "personalia.inventory": list(self.s["items"]),
        }
        return max(m[table] or [0])

    async def fetchval(self, sql: str, *a: Any):
        q = _n(sql)
        self.log.append((q, a))
        if "pg_advisory_xact_lock" in q:
            return None
        if "COALESCE(MAX(" in q:
            table = q.split(" FROM ")[1].split()[0]
            return self._max(table)
        if "nextval('" in q:
            name = q.split("nextval('personalia.")[1].split("'")[0]
            self.s["seq"][name] += 1
            return self.s["seq"][name]
        if "setval(" in q:
            return a[0]
        if q == "SELECT CAST(LOCALTIMESTAMP AS DATE)":
            return getattr(self, "today", __import__("datetime").date(2026, 12, 6))
        if "CAST(MAX(t.transactiondate) AS DATE)" in q:
            dates = [t["date"] for i, t in self.s["tx"].items()
                     if self.s["itx"][i]["type"] == "S" and t["branch"] == a[0]]
            return max(dates) if dates else None
        if q.startswith("SELECT COUNT(*)"):
            return 0
        raise AssertionError(f"fetchval tak dikenal: {q}")

    async def fetchrow(self, sql: str, *a: Any):
        q = _n(sql)
        self.log.append((q, a))
        if q == _n(svc._LOCK_STOCK_SQL):
            self.lock_order.append(a[0])
            r = self._stock(a[0], a[1])
            return {"invstockid": r["id"], "qty": r["qty"]} if r else None
        if q.startswith("SELECT 1 FROM personalia.inventorystock WHERE invid = $1 AND branchcode = $2"):
            return {"x": 1} if self._stock(a[0], a[1]) else None
        if "FROM personalia.custom_idgen" in q:
            if a[0] in self.s["idgen"]:
                return {"last_id": self.s["idgen"][a[0]]}
            return None
        if "FROM personalia.inventoryunit u WHERE u.invunitid" in q:
            u = self.s["units"].get(a[0])
            if not u:
                return None
            return {"unit_id": a[0], "inv_unit_code": u["code"], "inv_unit_name": u["name"],
                    "status": u["status"] or "A"}
        if q.startswith("SELECT 1 FROM personalia.inventoryunit WHERE UPPER(TRIM(invunitcode))"):
            for i, u in self.s["units"].items():
                if (u["code"].strip().upper() == a[0] and u["name"].strip().upper() == a[1]
                        and (len(a) < 3 or i != a[2])):
                    return {"x": 1}
            return None
        if q.startswith("SELECT 1 FROM personalia.inventory WHERE invunitid"):
            return {"x": 1} if any(i["unit"] == a[0] for i in self.s["items"].values()) else None
        if q.startswith("SELECT 1 FROM personalia.inventory WHERE invtype = 'N' AND UPPER(TRIM(invcode))"):
            for i, it in self.s["items"].items():
                if (it["code"].strip().upper() == a[0] and it["name"].strip().upper() == a[1]
                        and (len(a) < 3 or i != a[2])):
                    return {"x": 1}
            return None
        if q.startswith("SELECT invid FROM personalia.inventory WHERE invid = $1"):
            return {"invid": a[0]} if a[0] in self.s["items"] else None
        if "FROM personalia.transaction t JOIN personalia.inventorytransaction it" in q and "t.transactionid = $2" in q:
            ttype, txid = a[0], a[1]
            t = self.s["tx"].get(txid)
            if not t or self.s["itx"][txid]["type"] != ttype:
                return None
            if len(a) > 2 and t["branch"] != a[2]:
                return None
            it = self.s["itx"][txid]
            return {"transaction_id": txid, "transaction_no": t["no"],
                    "transaction_date": t["date"].isoformat(), "branch_code": t["branch"],
                    "po_number": it["po"], "receive_by": it["rb"], "description": t["desc"],
                    "input_user": t["inputuser"]}
        if q.startswith("SELECT i.invid AS inv_id") and "i.invid = $1" in q:
            it = self.s["items"].get(a[0])
            if not it:
                return None
            tot = sum(r["qty"] for r in self.s["stocks"]
                      if r["invid"] == a[0] and (len(a) < 2 or r["branch"] == a[1]))
            u = self.s["units"][it["unit"]]
            return {"inv_id": a[0], "inv_code": it["code"], "inv_name": it["name"],
                    "inv_unit_id": it["unit"], "unit_code": u["code"], "unit_name": u["name"],
                    "stock_qty": tot}
        raise AssertionError(f"fetchrow tak dikenal: {q}")

    async def fetch(self, sql: str, *a: Any):
        q = _n(sql)
        self.log.append((q, a))
        if "FROM personalia.inventory WHERE invtype = 'N' AND invid = ANY" in q:
            return [{"invid": i, "invcode": self.s["items"][i]["code"], "invname": self.s["items"][i]["name"]}
                    for i in a[0] if i in self.s["items"]]
        if q == _n(svc._ITEMS_SQL):
            rows = []
            for iid, ti in sorted(self.s["ti"].items()):
                if ti["txid"] != a[0]:
                    continue
                x = self.s["xi"][iid]
                inv = self.s["items"][x["invid"]]
                rows.append({"inv_id": x["invid"], "inv_code": inv["code"], "inv_name": inv["name"],
                             "unit_code": self.s["units"][inv["unit"]]["code"], "qty": x["qty"],
                             "qty_before": x["qb"], "description": ti["desc"],
                             "transaction_item_id": iid})
            return rows
        return []

    async def execute(self, sql: str, *a: Any):
        q = _n(sql)
        self.log.append((q, a))
        if self.fail_on and self.fail_on in q:
            raise RuntimeError("boom")
        if "pg_advisory_xact_lock" in q:
            return
        if q.startswith("UPDATE personalia.inventorystock SET qty"):
            for r in self.s["stocks"]:
                if r["id"] == a[0]:
                    r["qty"] = a[1]
            return
        if q.startswith("INSERT INTO personalia.inventorystock"):
            if not self._stock(a[1], a[2]):
                self.s["stocks"].append({"id": a[0], "invid": a[1], "branch": a[2], "qty": 0.0})
            return
        if q.startswith("UPDATE personalia.custom_idgen"):
            self.s["idgen"][a[0]] = a[1]
            return
        if q.startswith("INSERT INTO personalia.custom_idgen"):
            self.s["idgen"][a[0]] = 1
            return
        if q.startswith("INSERT INTO personalia.transaction "):
            self.s["tx"][a[0]] = {"date": a[1].date(), "no": a[3], "desc": a[4], "branch": a[5],
                                  "inputuser": a[2], "edituser": None}
            return
        if q.startswith("INSERT INTO personalia.inventorytransaction "):
            self.s["itx"][a[0]] = {"type": a[1], "po": a[2], "rb": a[3]}
            return
        if q.startswith("INSERT INTO personalia.transactionitem "):
            self.s["ti"][a[0]] = {"txid": a[3], "desc": a[2]}
            return
        if q.startswith("INSERT INTO personalia.inventorytransactionitem"):
            self.s["xi"][a[0]] = {"qty": a[1], "type": a[2], "invid": a[3], "in_sub": a[4],
                                  "out_sub": a[5], "stockid": a[6], "qb": a[7]}
            return
        if q.startswith("DELETE FROM personalia.inventorytransactionitem"):
            ids = [i for i, t in self.s["ti"].items() if t["txid"] == a[0]]
            for i in ids:
                self.s["xi"].pop(i, None)
            return
        if q.startswith("DELETE FROM personalia.transactionitem"):
            for i in [i for i, t in self.s["ti"].items() if t["txid"] == a[0]]:
                self.s["ti"].pop(i)
            return
        if q.startswith("UPDATE personalia.transaction SET"):
            t = self.s["tx"][a[0]]
            t.update(date=a[1].date(), edituser=a[2], desc=a[3])
            return
        if q.startswith("UPDATE personalia.inventorytransaction SET"):
            self.s["itx"][a[0]].update(po=a[1], rb=a[2])
            return
        if q.startswith("INSERT INTO personalia.inventoryunit"):
            self.s["units"][a[0]] = {"code": a[1], "name": a[2], "status": "A"}
            return
        if q.startswith("UPDATE personalia.inventoryunit SET status"):
            self.s["units"][a[0]]["status"] = a[1]
            return
        if q.startswith("UPDATE personalia.inventoryunit SET invunitcode"):
            self.s["units"][a[0]].update(code=a[1], name=a[2])
            return
        if q.startswith("UPDATE personalia.inventory SET invcode"):
            self.s["items"][a[0]].update(code=a[1], name=a[2], unit=a[3])
            return
        if q.startswith("INSERT INTO personalia.inventory "):
            self.s["items"][a[0]] = {"code": a[1], "name": a[2], "unit": a[3]}
            return
        raise AssertionError(f"execute tak dikenal: {q}")


class FakePool:
    def __init__(self, conn: FakeConn) -> None:
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


@pytest.fixture
def conn(monkeypatch):
    c = FakeConn()
    monkeypatch.setattr(db_mod, "get_pool", lambda: FakePool(c))
    return c


def _body(items, d="2026-12-06", **kw) -> TxBody:
    return TxBody(
        transaction_date=d,
        items=[TxItem(inv_id=i, qty=q) for i, q in items],
        receive_by=kw.pop("receive_by", "Budi"),
        **kw,
    )


def _stock(c: FakeConn, invid: int, branch: str = "001") -> float:
    return c._stock(invid, branch)["qty"]


async def _mk(conn, tx_type, items, d="2026-12-06", branch="001", **kw):
    return await svc.create_transaction(tx_type, _body(items, d, **kw), actor="ADM1", branch=branch)


# ── Penomoran ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_receipt_adds_stock_and_auto_number_from_custom_idgen(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))], po_number="PO-1")
    assert r["transaction_no"] == "202612.001.0000001"
    assert _stock(conn, 1) == 15.0
    assert r["po_number"] == "PO-1" and r["receive_by"] == "Budi"
    r2 = await _mk(conn, "receipts", [(1, Decimal("1"))])
    assert r2["transaction_no"] == "202612.001.0000002"
    sqls = [q for q, _ in conn.log if "custom_idgen" in q and "SELECT last_id" in q]
    assert sqls and all("FOR UPDATE" in q for q in sqls)
    # idcode per cabang & bulan; bulan tanpa zero-pad (legacy '20139.001').
    # Parity InventoryScp.py: prefix dari TANGGAL INPUT (server), bukan transaction_date.
    import datetime as _dt
    conn.today = _dt.date(2027, 1, 3)
    r3 = await _mk(conn, "receipts", [(1, Decimal("1"))], d="2026-12-20")
    assert r3["transaction_no"] == "20271.001.0000001"
    assert r3["transaction_date"] == "2026-12-20"


@pytest.mark.asyncio
async def test_transaction_no_ignores_client_value(conn):
    body = _body([(1, Decimal("1"))])
    r = await svc.create_transaction("receipts", body, actor="U", branch="001")
    assert r["transaction_no"].startswith("202612.001.")


# ── Lock / konkurensi ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_stock_rows_locked_for_update_in_ascending_invid_order(conn):
    # item dikirim tak berurutan (3,1,2); inv 3 belum punya baris stok → dibuat
    await _mk(conn, "receipts", [(3, Decimal("2")), (1, Decimal("1")), (2, Decimal("1"))])
    assert conn.lock_order[:3] == [1, 2, 3]
    assert "FOR UPDATE" in svc._LOCK_STOCK_SQL
    assert _stock(conn, 3) == 2.0
    # baris dibuat dengan branchcode benar
    assert conn._stock(3, "001") is not None


@pytest.mark.asyncio
async def test_missing_stock_row_created_under_advisory_lock_then_relocked(conn):
    await _mk(conn, "receipts", [(3, Decimal("2"))])
    qs = [q for q, _ in conn.log]
    i_adv = next(i for i, q in enumerate(qs) if "hashtextextended" in q and "atk-stock" in str(conn.log[i][1]))
    i_ins = next(i for i, q in enumerate(qs) if q.startswith("INSERT INTO personalia.inventorystock"))
    assert i_adv < i_ins
    assert conn.lock_order.count(3) == 1  # dibuat dulu (fase 1), lalu dikunci sekali


@pytest.mark.asyncio
async def test_all_missing_stock_rows_created_before_any_row_lock(conn):
    # Cegah deadlock: advisory lock global seq inventorystock tidak boleh diambil
    # setelah row lock stok dipegang. inv 3 belum punya baris; inv 1 sudah.
    await _mk(conn, "receipts", [(1, Decimal("1")), (3, Decimal("2"))])
    qs = [q for q, _ in conn.log]
    i_ins = next(i for i, q in enumerate(qs) if q.startswith("INSERT INTO personalia.inventorystock"))
    i_first_lock = next(i for i, q in enumerate(qs) if q == svc._LOCK_STOCK_SQL)
    assert i_ins < i_first_lock
    assert conn.lock_order[:2] == [1, 3]


@pytest.mark.asyncio
async def test_edit_locks_union_of_old_and_new_items_ascending(conn):
    r = await _mk(conn, "receipts", [(2, Decimal("1"))])
    conn.lock_order.clear()
    await svc.update_transaction("receipts", r["transaction_id"],
                                 _body([(3, Decimal("1")), (1, Decimal("1"))]),
                                 actor="ADM2", scope_branch="001")
    assert conn.lock_order[:3] == [1, 2, 3]


# ── Stok tidak boleh negatif ────────────────────────────────────────────────


@pytest.mark.parametrize("tx_type", ["returns", "usages", "disposals"])
@pytest.mark.asyncio
async def test_outgoing_over_stock_rejected_422_and_state_unchanged(conn, tx_type):
    before = copy.deepcopy(conn.s)
    with pytest.raises(svc.StationeryError) as ei:
        await _mk(conn, tx_type, [(1, Decimal("10.01"))])
    assert ei.value.status == 422 and ei.value.code == "INSUFFICIENT_STOCK"
    assert conn.s["stocks"] == before["stocks"] and not conn.s["tx"]


@pytest.mark.parametrize("tx_type,sub,ttype", [("returns", "R", "T"), ("usages", "U", "U"), ("disposals", "D", "D")])
@pytest.mark.asyncio
async def test_outgoing_decreases_stock_down_to_zero_with_discriminators(conn, tx_type, sub, ttype):
    r = await _mk(conn, tx_type, [(1, Decimal("10"))])
    assert _stock(conn, 1) == 0.0
    tid = r["transaction_id"]
    assert conn.s["itx"][tid]["type"] == ttype
    assert conn.s["itx"][tid]["po"] is None and conn.s["itx"][tid]["rb"] is None
    x = next(iter(conn.s["xi"].values()))
    assert (x["type"], x["in_sub"], x["out_sub"]) == ("O", None, sub)
    ins = [q for q, _ in conn.log if q.startswith("INSERT INTO personalia.transaction ")]
    assert "'I'" in ins[0]


@pytest.mark.asyncio
async def test_receipt_discriminators(conn):
    await _mk(conn, "receipts", [(1, Decimal("1"))])
    x = next(iter(conn.s["xi"].values()))
    assert (x["type"], x["in_sub"], x["out_sub"]) == ("I", "R", None)


# ── Validasi input ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("qty", ["0", "-1"])
@pytest.mark.asyncio
async def test_qty_not_positive_rejected(conn, qty):
    with pytest.raises(svc.StationeryError) as ei:
        await _mk(conn, "usages", [(1, Decimal(qty))])
    assert ei.value.status == 422


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_nan_inf_rejected_by_schema(bad):
    with pytest.raises(ValidationError):
        TxItem(inv_id=1, qty=Decimal(bad))
    with pytest.raises(ValidationError):
        TxItem.model_validate({"inv_id": 1, "qty": bad})


@pytest.mark.asyncio
async def test_service_rejects_nonfinite_even_if_schema_bypassed(conn):
    body = TxBody.model_construct(
        transaction_date=date(2026, 12, 6), description=None, po_number=None, receive_by="x",
        items=[TxItem.model_construct(inv_id=1, qty=Decimal("NaN"), description=None)],
    )
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_transaction("usages", body, actor="U", branch="001")
    assert ei.value.status == 422


def test_empty_items_rejected():
    with pytest.raises(ValidationError):
        TxBody(transaction_date="2026-12-06", items=[])


def test_duplicate_inv_id_rejected_schema_and_service():
    with pytest.raises(ValidationError):
        _body([(1, Decimal("1")), (1, Decimal("2"))])


@pytest.mark.asyncio
async def test_duplicate_inv_id_rejected_by_service_when_schema_bypassed(conn):
    body = TxBody.model_construct(
        transaction_date=date(2026, 12, 6), description=None, po_number=None, receive_by="x",
        items=[TxItem(inv_id=1, qty=Decimal("1")), TxItem(inv_id=1, qty=Decimal("1"))],
    )
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_transaction("receipts", body, actor="U", branch="001")
    assert ei.value.status == 422 and _stock(conn, 1) == 10.0


@pytest.mark.asyncio
async def test_receipt_requires_receive_by(conn):
    body = TxBody(transaction_date="2026-12-06", items=[TxItem(inv_id=1, qty=Decimal("1"))])
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_transaction("receipts", body, actor="U", branch="001")
    assert ei.value.status == 422


@pytest.mark.asyncio
async def test_unknown_inv_id_rejected(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await _mk(conn, "receipts", [(999, Decimal("1"))])
    assert ei.value.status == 422


@pytest.mark.asyncio
async def test_actor_and_branch_required(conn):
    with pytest.raises(MissingIdentityError):
        await svc.create_transaction("receipts", _body([(1, Decimal("1"))]), actor="  ", branch="001")
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_transaction("receipts", _body([(1, Decimal("1"))]), actor="U", branch="")
    assert ei.value.status == 422
    with pytest.raises(MissingIdentityError):
        await svc.update_transaction("receipts", 1, _body([(1, Decimal("1"))]), actor="", scope_branch=None)


@pytest.mark.asyncio
async def test_unknown_tx_type_404(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.list_transactions("bogus", date_from=None, date_to=None, search=None, branch=None,
                                    scope_branch=None, page=1, page_size=25)
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_rollback_when_insert_fails_midway(conn):
    before = copy.deepcopy(conn.s)
    conn.fail_on = "INSERT INTO personalia.inventorytransactionitem"
    with pytest.raises(RuntimeError):
        await _mk(conn, "receipts", [(1, Decimal("5"))])
    assert conn.s["stocks"] == before["stocks"] and conn.s["tx"] == {} and conn.s["idgen"] == {}


# ── Stock opname ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_opname_sets_stock_and_records_qty_before(conn):
    r = await _mk(conn, "stock-opnames", [(1, Decimal("0")), (2, Decimal("7"))])
    assert _stock(conn, 1) == 0.0 and _stock(conn, 2) == 7.0
    by = {i["inv_id"]: i for i in r["items"]}
    assert by[1]["qty_before"] == 10.0 and by[2]["qty_before"] == 5.0
    assert by[1]["qty"] == 0.0
    x = next(iter(conn.s["xi"].values()))
    assert x["type"] == "S" and x["in_sub"] is None and x["out_sub"] is None
    assert r["editable"] is False and "Opname" in r["not_editable_reason"]


@pytest.mark.asyncio
async def test_opname_negative_qty_rejected_zero_allowed(conn):
    with pytest.raises(svc.StationeryError):
        await _mk(conn, "stock-opnames", [(1, Decimal("-1"))])
    await _mk(conn, "stock-opnames", [(1, Decimal("0"))])


@pytest.mark.asyncio
async def test_opname_is_immutable_put_409(conn):
    r = await _mk(conn, "stock-opnames", [(1, Decimal("3"))])
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_transaction("stock-opnames", r["transaction_id"],
                                     _body([(1, Decimal("9"))]), actor="U", scope_branch="001")
    assert ei.value.status == 409
    assert _stock(conn, 1) == 3.0


@pytest.mark.parametrize("tx_type", ["receipts", "returns", "usages", "disposals", "stock-opnames"])
@pytest.mark.asyncio
async def test_create_backdated_before_last_opname_rejected_409(conn, tx_type):
    await _mk(conn, "stock-opnames", [(1, Decimal("8"))], d="2026-12-05")
    before = copy.deepcopy(conn.s["stocks"])
    with pytest.raises(svc.StationeryError) as ei:
        await _mk(conn, tx_type, [(1, Decimal("1"))], d="2026-12-04")
    assert ei.value.status == 409 and ei.value.code == "OPNAME_LOCKED"
    assert conn.s["stocks"] == before  # stok terkini tidak tertimpa/berubah


@pytest.mark.parametrize("tx_type", ["receipts", "usages", "stock-opnames"])
@pytest.mark.asyncio
async def test_create_on_same_day_as_last_opname_allowed(conn, tx_type):
    await _mk(conn, "stock-opnames", [(1, Decimal("8"))], d="2026-12-05")
    await _mk(conn, tx_type, [(1, Decimal("1"))], d="2026-12-05")


@pytest.mark.asyncio
async def test_create_backdated_allowed_when_opname_only_in_other_branch(conn):
    conn.s["stocks"].append({"id": 151, "invid": 1, "branch": "002", "qty": 1.0})
    await _mk(conn, "stock-opnames", [(1, Decimal("3"))], d="2026-12-10", branch="002")
    await _mk(conn, "receipts", [(1, Decimal("1"))], d="2026-12-01", branch="001")


# ── Edit (PUT) ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_edit_receipt_reverses_old_and_applies_new(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5")), (2, Decimal("2"))])
    assert (_stock(conn, 1), _stock(conn, 2)) == (15.0, 7.0)
    out = await svc.update_transaction(
        "receipts", r["transaction_id"],
        _body([(1, Decimal("8")), (3, Decimal("4"))], description="rev", po_number="PO-9"),
        actor="ADM2", scope_branch="001",
    )
    assert (_stock(conn, 1), _stock(conn, 2), _stock(conn, 3)) == (18.0, 5.0, 4.0)
    assert out["transaction_no"] == r["transaction_no"]  # nomor tak berubah
    assert {i["inv_id"] for i in out["items"]} == {1, 3}
    assert out["po_number"] == "PO-9" and out["description"] == "rev"
    assert conn.s["tx"][r["transaction_id"]]["edituser"] == "ADM2"
    assert len(conn.s["ti"]) == 2  # item lama terhapus, baru dimasukkan


@pytest.mark.asyncio
async def test_edit_usage_returns_stock_of_old_items(conn):
    r = await _mk(conn, "usages", [(1, Decimal("4"))])
    assert _stock(conn, 1) == 6.0
    await svc.update_transaction("usages", r["transaction_id"], _body([(1, Decimal("1"))]),
                                 actor="U", scope_branch=None)
    assert _stock(conn, 1) == 9.0


@pytest.mark.asyncio
async def test_edit_rejected_when_would_make_stock_negative(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))])          # stok 15
    await _mk(conn, "usages", [(1, Decimal("14"))])               # stok 1
    before = copy.deepcopy(conn.s["stocks"])
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_transaction("receipts", r["transaction_id"], _body([(1, Decimal("1"))]),
                                     actor="U", scope_branch="001")
    assert ei.value.status == 422 and ei.value.code == "INSUFFICIENT_STOCK"
    assert conn.s["stocks"] == before


@pytest.mark.asyncio
async def test_edit_blocked_on_or_before_last_opname_date(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))], d="2026-12-05")
    await _mk(conn, "stock-opnames", [(1, Decimal("20"))], d="2026-12-05")  # tanggal sama
    stock = _stock(conn, 1)
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_transaction("receipts", r["transaction_id"], _body([(1, Decimal("1"))], d="2026-12-05"),
                                     actor="U", scope_branch="001")
    assert ei.value.status == 409 and ei.value.code == "OPNAME_LOCKED"
    assert _stock(conn, 1) == stock
    detail = await svc.get_transaction("receipts", r["transaction_id"], scope_branch="001")
    assert detail["editable"] is False and "Stock Opname" in detail["not_editable_reason"]


@pytest.mark.asyncio
async def test_edit_blocked_when_new_date_moves_before_opname(conn):
    await _mk(conn, "stock-opnames", [(1, Decimal("20"))], d="2026-12-05")
    r = await _mk(conn, "receipts", [(1, Decimal("5"))], d="2026-12-06")
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_transaction("receipts", r["transaction_id"], _body([(1, Decimal("1"))], d="2026-12-04"),
                                     actor="U", scope_branch="001")
    assert ei.value.status == 409
    # tanggal setelah opname boleh
    ok_ = await svc.update_transaction("receipts", r["transaction_id"], _body([(1, Decimal("1"))], d="2026-12-07"),
                                       actor="U", scope_branch="001")
    assert ok_["editable"] is True and ok_["transaction_date"] == "2026-12-07"


@pytest.mark.asyncio
async def test_opname_in_other_branch_does_not_block_edit(conn):
    conn.s["stocks"].append({"id": 150, "invid": 1, "branch": "002", "qty": 1.0})
    await _mk(conn, "stock-opnames", [(1, Decimal("3"))], d="2026-12-10", branch="002")
    r = await _mk(conn, "receipts", [(1, Decimal("5"))], d="2026-12-06", branch="001")
    out = await svc.update_transaction("receipts", r["transaction_id"], _body([(1, Decimal("2"))]),
                                       actor="U", scope_branch="001")
    assert out["editable"] is True


# ── Scope cabang & cross-type ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_cross_type_and_cross_branch_return_none(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))])
    tid = r["transaction_id"]
    assert await svc.get_transaction("receipts", tid, scope_branch="001") is not None
    assert await svc.get_transaction("receipts", tid, scope_branch=None) is not None
    assert await svc.get_transaction("usages", tid, scope_branch="001") is None      # cross-type
    assert await svc.get_transaction("receipts", tid, scope_branch="002") is None    # cross-branch


@pytest.mark.asyncio
async def test_put_cross_type_and_cross_branch_404_no_side_effects(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))])
    tid = r["transaction_id"]
    for tx_type, scope in (("usages", "001"), ("receipts", "002")):
        with pytest.raises(svc.StationeryError) as ei:
            await svc.update_transaction(tx_type, tid, _body([(1, Decimal("1"))]), actor="U", scope_branch=scope)
        assert ei.value.status == 404
    assert _stock(conn, 1) == 15.0


@pytest.mark.asyncio
async def test_edit_uses_branch_from_db_not_body(conn):
    r = await _mk(conn, "receipts", [(1, Decimal("5"))])
    body = _body([(1, Decimal("6"))], branch_code="002")  # body branch diabaikan
    await svc.update_transaction("receipts", r["transaction_id"], body, actor="U", scope_branch=None)
    assert _stock(conn, 1) == 16.0 and conn._stock(1, "002") is None


@pytest.mark.asyncio
async def test_list_sql_has_discriminators_and_branch_filters(conn):
    await svc.list_transactions("usages", date_from=date(2026, 12, 1), date_to=date(2026, 12, 31),
                                search="ab_c", branch="001", scope_branch="001", page=2, page_size=500)
    q, a = next((q, a) for q, a in conn.log if "ORDER BY t.transactiondate DESC" in q)
    assert "t.transactiontype = 'I'" in q and "it.invtranstype = $1" in q
    assert a[0] == "U" and a.count("001") == 2 and "%ab\\_c%" in a
    assert a[-2:] == (200, 200)  # page_size di-clamp 200, offset (2-1)*200
    assert "::" not in q


# ── Satuan & Master ATK ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_unit_create_duplicate_409_and_ok(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_unit(UnitBody(inv_unit_code="pcs ", inv_unit_name="pieces"), actor="U")
    assert ei.value.status == 409
    # kode sama, nama beda → sah (pola legacy 11x 'PCS')
    same_code = await svc.create_unit(UnitBody(inv_unit_code="PCS", inv_unit_name="Souvenir"), actor="U")
    assert same_code["inv_unit_code"] == "PCS"
    u = await svc.create_unit(UnitBody(inv_unit_code="box", inv_unit_name="Box"), actor="U")
    assert u["inv_unit_code"] == "BOX" and u["status"] == "A"


@pytest.mark.asyncio
async def test_unit_deactivate_in_use_409_unused_ok(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.set_unit_status(1, "N", actor="U")      # dipakai item 1 & 3
    assert ei.value.status == 409 and ei.value.code == "IN_USE"
    assert conn.s["units"][1]["status"] == "A"
    nu = await svc.create_unit(UnitBody(inv_unit_code="DUS", inv_unit_name="Dus"), actor="U")
    r = await svc.set_unit_status(nu["unit_id"], "N", actor="U")
    assert r["status"] == "N"
    r = await svc.set_unit_status(nu["unit_id"], "A", actor="U")
    assert r["status"] == "A"


@pytest.mark.asyncio
async def test_unit_update_dup_and_missing(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_unit(2, UnitBody(inv_unit_code="PCS", inv_unit_name="pieces"), actor="U")
    assert ei.value.status == 409
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_unit(99, UnitBody(inv_unit_code="ZZ", inv_unit_name="Z"), actor="U")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_create_item_creates_stock_row_with_correct_branch(conn):
    body = ItemBody(inv_code="map", inv_name="map folder", inv_unit_id=1)
    await svc.create_item(body, actor="U", branch="001")
    new_id = max(conn.s["items"])
    assert conn.s["items"][new_id] == {"code": "MAP", "name": "MAP FOLDER", "unit": 1}
    row = conn._stock(new_id, "001")
    assert row is not None and row["qty"] == 0
    assert all(r["branch"] is not None for r in conn.s["stocks"])


@pytest.mark.asyncio
async def test_create_item_rejects_dup_code_inactive_unit_and_missing_branch(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_item(ItemBody(inv_code="pen", inv_name="pulpen", inv_unit_id=1), actor="U", branch="001")
    assert ei.value.status == 409
    # kode kategori sama, nama beda → sah (legacy BLPN/KRTS)
    await svc.create_item(ItemBody(inv_code="pen", inv_name="pulpen gel", inv_unit_id=1), actor="U", branch="001")
    conn.s["units"][1]["status"] = "N"
    with pytest.raises(svc.StationeryError) as ei:
        await svc.create_item(ItemBody(inv_code="new", inv_name="x", inv_unit_id=1), actor="U", branch="001")
    assert ei.value.status == 422
    conn.s["units"][1]["status"] = "A"
    with pytest.raises(svc.StationeryError):
        await svc.create_item(ItemBody(inv_code="new", inv_name="x", inv_unit_id=1), actor="U", branch="")
    with pytest.raises(MissingIdentityError):
        await svc.create_item(ItemBody(inv_code="new", inv_name="x", inv_unit_id=1), actor="", branch="001")


@pytest.mark.asyncio
async def test_update_legacy_item_sharing_category_code_allowed(conn):
    # dua item legacy berbagi kode kategori; edit salah satunya tidak boleh 409
    conn.s["items"][7] = {"code": "PEN", "name": "PULPEN GEL", "unit": 1}
    await svc.update_item(7, ItemBody(inv_code="PEN", inv_name="PULPEN GEL 0.5", inv_unit_id=1),
                          actor="U", branch="001")
    assert conn.s["items"][7]["name"] == "PULPEN GEL 0.5"
    with pytest.raises(svc.StationeryError) as ei:  # jadi kembar persis dengan item 1 → 409
        await svc.update_item(7, ItemBody(inv_code="pen", inv_name="pulpen", inv_unit_id=1),
                              actor="U", branch="001")
    assert ei.value.status == 409


@pytest.mark.asyncio
async def test_update_item_non_atk_404(conn):
    with pytest.raises(svc.StationeryError) as ei:
        await svc.update_item(999, ItemBody(inv_code="a", inv_name="b", inv_unit_id=1), actor="U", branch=None)
    assert ei.value.status == 404


# ── Router ───────────────────────────────────────────────────────────────────


@pytest.fixture
def client(monkeypatch):
    async def _ping():
        return True

    monkeypatch.setattr(st_router, "ping", _ping)
    app = FastAPI()
    install_error_handling(app)
    app.include_router(st_router.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=False)


def test_router_fixed_paths_not_swallowed_by_tx_type(client, monkeypatch):
    called = {}

    async def fake_units(**kw):
        called["units"] = kw
        return {"rows": [], "pagination": {}}

    async def fake_tx(tx_type, **kw):
        called["tx"] = tx_type
        return {"rows": [], "pagination": {}}

    monkeypatch.setattr(svc, "list_units", fake_units)
    monkeypatch.setattr(svc, "list_transactions", fake_tx)
    assert client.get("/api/generalaffair/stationery/units").status_code == 200
    assert "units" in called and "tx" not in called
    assert client.get("/api/generalaffair/stationery/usages").status_code == 200
    assert called["tx"] == "usages"


def test_router_unknown_tx_type_404_and_missing_actor_400(client, conn):
    assert client.get("/api/generalaffair/stationery/bogus").status_code == 404
    body = {"transaction_date": "2026-12-06", "receive_by": "x", "branch_code": "001",
            "items": [{"inv_id": 1, "qty": 1}]}
    r = client.post("/api/generalaffair/stationery/receipts", json=body)
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post("/api/generalaffair/stationery/receipts", json={**body, "inputuser": "ADM1"})
    assert r.status_code == 201 and r.json()["data"]["transaction_no"] == "202612.001.0000001"


def test_router_validation_and_conflict_responses(client, conn):
    base = {"transaction_date": "2026-12-06", "inputuser": "U", "branch_code": "001", "receive_by": "x"}
    for items in ([], [{"inv_id": 1, "qty": 0}], [{"inv_id": 1, "qty": "NaN"}],
                  [{"inv_id": 1, "qty": 1}, {"inv_id": 1, "qty": 1}]):
        r = client.post("/api/generalaffair/stationery/usages", json={**base, "items": items})
        assert r.status_code == 422, items
    r = client.post("/api/generalaffair/stationery/usages", json={**base, "items": [{"inv_id": 1, "qty": 99}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    r = client.post("/api/generalaffair/stationery/stock-opnames",
                    json={**base, "items": [{"inv_id": 1, "qty": 2}]})
    tid = r.json()["data"]["transaction_id"]
    r = client.put(f"/api/generalaffair/stationery/stock-opnames/{tid}",
                   json={**base, "edituser": "U", "items": [{"inv_id": 1, "qty": 3}]})
    assert r.status_code == 409
    r = client.get(f"/api/generalaffair/stationery/usages/{tid}?scope_branch=001")
    assert r.status_code == 404  # cross-type
    r = client.get(f"/api/generalaffair/stationery/stock-opnames/{tid}?scope_branch=002")
    assert r.status_code == 404  # cross-branch
    r = client.get(f"/api/generalaffair/stationery/stock-opnames/{tid}?scope_branch=001")
    assert r.status_code == 200 and r.json()["data"]["editable"] is False
