"""ZIS Account Manager (grup FUND-008) — tanpa Postgres (fake DB di level fungsi shared.db)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

import asyncio

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.fundraising.account_manager import authorization as az
from app.modules.fundraising.account_manager import router as am_router
from app.modules.fundraising.account_manager import service as am_svc
from app.modules.fundraising.account_manager.schema import ExternalPayload, InternalPayload

INT, EXT = "zisam_internal", "zisam_external"


class FakeDB:
    def __init__(self):
        self.employees = {
            "E1": {"name": "Budi", "address": "Jl A", "mobile_phone": "08123456789"},
            "E2": {"name": "Sari", "address": "Jl B", "mobile_phone": "0812345678901234567"},  # >14
            "E3": {"name": "Tono", "address": "Jl C", "mobile_phone": ""},
        }
        # id → row
        self.marketers: dict[int, dict] = {}
        self.targets: dict[int, list[dict]] = {}
        self.pending: list[dict] = []  # {id, key, value}
        self.executed: list[tuple[str, tuple]] = []
        self.code_last: dict[str, int] = {}
        self._seq = {"MARKETER": 100, "MARKETERTARGET": 500}

    def add_marketer(self, mid, mtype="I", branch="001", status="A", employee=None, sup=None):
        self.marketers[mid] = {"marketerid": mid, "marketertype": mtype, "branchcode": branch,
                               "status": status, "employeeid": employee, "supervisiorid": sup}

    async def fetch_one(self, sql, *a, conn=None):
        if "pg_advisory_xact_lock" in sql:
            return {"locked": ""}
        if "FROM personalia.employee" in sql:
            return self.employees.get(a[0])
        if "supervisiorid FROM fund.marketer WHERE marketerid = $1" in sql:
            r = self.marketers.get(a[0])
            return dict(r) if r else None
        if "SELECT marketerid, status FROM fund.marketer WHERE marketerid = $1 AND marketertype" in sql:
            r = self.marketers.get(a[0])
            if r and r["marketertype"] == a[1] and r["branchcode"] == a[2]:
                return {"marketerid": r["marketerid"], "status": r["status"]}
            return None
        if "marketertype = 'I' AND employeeid = $1" in sql:
            for r in self.marketers.values():
                if r["marketertype"] == "I" and r["employeeid"] == a[0] and (len(a) < 2 or r["marketerid"] != a[1]):
                    return {"marketerid": r["marketerid"]}
            return None
        if "FROM otorisasi.submission" in sql:
            key = "account_manager_id" if "'account_manager_id'" in sql else "employee_id"
            excl = a[3] if len(a) > 3 else None
            for p in self.pending:
                if p["entity"] == a[0] and p["key"] == key and p["value"] == a[2] and p["id"] != excl:
                    return {"id": p["id"]}
            return None
        if "FROM fund.custom_idgen" in sql:
            last = self.code_last.get(a[0])
            return {"last_id": last} if last is not None else None
        if "MAX(CASE WHEN SUBSTRING(marketercode" in sql:
            return {"mx": 0}
        raise AssertionError(f"fetch_one tak dikenal: {sql}")

    async def fetch_all(self, sql, *a, conn=None):
        if "FROM fund.marketertarget" in sql:
            return [dict(t) for t in self.targets.get(a[0], [])]
        raise AssertionError(sql)

    async def execute(self, sql, *a, conn=None):
        self.executed.append((sql, a))
        if "UPDATE fund.custom_idgen" in sql:
            self.code_last[a[1]] = a[0]
        if "INSERT INTO fund.custom_idgen" in sql:
            self.code_last[a[0]] = a[1]

    async def next_id(self, conn, id_code, table="", pk_col=""):
        self._seq[id_code] += 1
        return self._seq[id_code]

    def sqls(self, word):
        return [(s, a) for s, a in self.executed if word in s]


@pytest.fixture
def db(monkeypatch):
    d = FakeDB()

    @asynccontextmanager
    async def tx():
        yield object()

    monkeypatch.setattr(az, "fetch_one", d.fetch_one)
    monkeypatch.setattr(az, "fetch_all", d.fetch_all)
    monkeypatch.setattr(az, "execute", d.execute)
    monkeypatch.setattr(az, "transaction", tx)
    monkeypatch.setattr(az, "_next_id_gen", d.next_id)
    return d


def _int(**o):
    p = {"action": "create", "employee_id": "E1", "supervisor_id": None, "join_date": "2026-01-15",
         "targets": [{"year": 2026, "target_amount": "1000.50"}]}
    p.update(o)
    return p


def _ext(**o):
    p = {"action": "create", "name": "PT Maju", "address": "Jl X", "mobile_phone": "0811",
         "marketer_kind": "C", "cp_name": "Ani", "cp_phone": "0899",
         "targets": [{"year": 2026, "target_amount": "10"}]}
    p.update(o)
    return p


# ── Validasi payload ──────────────────────────────────────────────────────────

def test_payload_internal_requires_employee_and_target():
    with pytest.raises(ValueError, match="karyawan"):
        az.parse_payload(INT, _int(employee_id=" "))
    with pytest.raises(ValueError, match="target"):
        az.parse_payload(INT, _int(targets=[]))


def test_payload_internal_ignores_client_identity():
    m = az.parse_payload(INT, _int(name="HACK", mobile_phone="1", address="x"))
    assert not hasattr(m, "name") and m.employee_id == "E1"


def test_payload_action_update_rejected_and_edit_needs_id():
    with pytest.raises(ValueError):
        az.parse_payload(INT, _int(action="update"))
    with pytest.raises(ValueError, match="account_manager_id"):
        az.parse_payload(INT, _int(action="edit"))
    assert az.parse_payload(INT, _int(action="edit", account_manager_id="7")).account_manager_id == 7


def test_payload_external_lengths_and_required():
    with pytest.raises(ValueError, match="maksimal 40"):
        az.parse_payload(EXT, _ext(name="x" * 41))
    with pytest.raises(ValueError, match="maksimal 14"):
        az.parse_payload(EXT, _ext(mobile_phone="1" * 15))
    with pytest.raises(ValueError, match="maksimal 200"):
        az.parse_payload(EXT, _ext(address="x" * 201))
    with pytest.raises(ValueError, match="maksimal 20"):
        az.parse_payload(EXT, _ext(cp_phone="1" * 21))
    with pytest.raises(ValueError, match="Alamat wajib"):
        az.parse_payload(EXT, _ext(address=""))
    with pytest.raises(ValueError, match="Nama wajib"):
        az.parse_payload(EXT, _ext(name=""))
    # edit: hanya nama wajib
    az.parse_payload(EXT, _ext(action="edit", account_manager_id=3, address="", mobile_phone=""))


def test_payload_external_kind_c_p():
    with pytest.raises(ValueError):
        az.parse_payload(EXT, _ext(marketer_kind="X"))
    p = az.parse_payload(EXT, _ext(marketer_kind="P"))
    assert p.cp_name == "" and p.cp_phone == ""
    c = az.parse_payload(EXT, _ext(marketer_kind="C"))
    assert c.cp_name == "Ani"


def test_payload_targets_year_unique_amount_nonneg():
    with pytest.raises(ValueError, match="duplikat"):
        az.parse_payload(INT, _int(targets=[{"year": 2026, "target_amount": 1}, {"year": 2026, "target_amount": 2}]))
    with pytest.raises(ValueError, match="negatif"):
        az.parse_payload(INT, _int(targets=[{"year": 2026, "target_amount": -1}]))
    with pytest.raises(ValueError, match="4 digit"):
        az.parse_payload(INT, _int(targets=[{"year": 26, "target_amount": 1}]))
    m = az.parse_payload(INT, _int(targets=[{"year": 2026, "target_amount": 0, "realization_amount": 999}]))
    assert not hasattr(m.targets[0], "realization_amount")


# ── Registry ──────────────────────────────────────────────────────────────────

def test_registry_registered_hold_guarded_no_limit():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS[INT] is az.create_internal_from_payload
    assert auth_svc._DISPATCHERS[EXT] is az.create_external_from_payload
    assert {INT, EXT} <= auth_svc.HOLD_GUARDED_ENTITIES
    assert INT not in auth_svc.ENTITY_TRANSACTION_CODE and EXT not in auth_svc.ENTITY_TRANSACTION_CODE
    assert auth_svc._submit_guard(INT, _int(), "001") is not None


# ── Submit guard ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_guard_invalid_payload_422(db):
    with pytest.raises(HTTPException) as e:
        async with az.internal_submit_guard(_int(employee_id=""), "001"):
            pass
    assert e.value.status_code == 422


@pytest.mark.asyncio
async def test_guard_internal_create_ok_and_canonical_employee(db):
    p = _int(employee_id=" E1 ")
    async with az.internal_submit_guard(p, "001"):
        pass
    assert p["employee_id"] == "E1"


@pytest.mark.asyncio
async def test_guard_internal_employee_unknown_hp_long_hp_empty_422(db):
    for emp, frag in (("ZZ", "tidak ditemukan"), ("E2", "melebihi 14"), ("E3", "tidak boleh kosong")):
        with pytest.raises(HTTPException) as e:
            async with az.internal_submit_guard(_int(employee_id=emp), "001"):
                pass
        assert e.value.status_code == 422 and frag in e.value.detail


@pytest.mark.asyncio
async def test_guard_internal_existing_employee_409(db):
    db.add_marketer(1, "I", employee="E1")
    with pytest.raises(HTTPException) as e:
        async with az.internal_submit_guard(_int(), "001"):
            pass
    assert e.value.status_code == 409


@pytest.mark.asyncio
async def test_guard_internal_create_hold_by_employee_and_exclude_self(db):
    db.pending.append({"id": 11, "entity": INT, "key": "employee_id", "value": "E1"})
    with pytest.raises(HTTPException) as e:
        async with az.internal_submit_guard(_int(), "001"):
            pass
    assert e.value.status_code == 409
    async with az.internal_submit_guard(_int(), "001", exclude_submission_id=11):  # revisi dirinya sendiri
        pass


@pytest.mark.asyncio
async def test_guard_edit_hold_409_exclude_self_canonical_id(db):
    db.add_marketer(7, "E", branch="001")
    db.pending.append({"id": 21, "entity": EXT, "key": "account_manager_id", "value": "7"})
    p = _ext(action="edit", account_manager_id="07")  # non-kanonik
    with pytest.raises(HTTPException) as e:
        async with az.external_submit_guard(p, "001"):
            pass
    assert e.value.status_code == 409 and p["account_manager_id"] == 7  # kanonik int
    async with az.external_submit_guard(_ext(action="edit", account_manager_id=7), "001", exclude_submission_id=21):
        pass


@pytest.mark.asyncio
async def test_guard_edit_other_branch_or_type_422(db):
    db.add_marketer(7, "E", branch="002")
    for entity_guard, mid in ((az.external_submit_guard, 7), (az.internal_submit_guard, 7)):
        payload = _ext(action="edit", account_manager_id=mid) if entity_guard is az.external_submit_guard \
            else _int(action="edit", account_manager_id=mid)
        with pytest.raises(HTTPException) as e:
            async with entity_guard(payload, "001"):
                pass
        assert e.value.status_code == 422


@pytest.mark.asyncio
async def test_guard_supervisor_inactive_and_self_and_cycle(db):
    db.add_marketer(7, "E", branch="001", sup=None)
    db.add_marketer(8, "E", branch="001", sup=7)       # 8 → 7
    db.add_marketer(9, "E", branch="001", status="N")
    # supervisor nonaktif
    with pytest.raises(HTTPException) as e:
        async with az.external_submit_guard(_ext(supervisor_id=9), "001"):
            pass
    assert e.value.status_code == 422 and "aktif" in e.value.detail
    # diri sendiri
    with pytest.raises(HTTPException) as e:
        async with az.external_submit_guard(_ext(action="edit", account_manager_id=7, supervisor_id=7), "001"):
            pass
    assert "diri sendiri" in e.value.detail
    # siklus: 7 diberi supervisor 8 (yang supervisornya 7)
    with pytest.raises(HTTPException) as e:
        async with az.external_submit_guard(_ext(action="edit", account_manager_id=7, supervisor_id=8), "001"):
            pass
    assert "siklus" in e.value.detail
    # tanpa siklus: 8 → supervisor 7 lolos
    async with az.external_submit_guard(_ext(action="edit", account_manager_id=8, supervisor_id=7), "001"):
        pass


@pytest.mark.asyncio
async def test_guard_edit_target_not_owned_422(db):
    db.add_marketer(7, "E", branch="001")
    db.targets[7] = [{"targetid": 1}]
    with pytest.raises(HTTPException) as e:
        async with az.external_submit_guard(
            _ext(action="edit", account_manager_id=7, targets=[{"target_id": 99, "year": 2026, "target_amount": 1}]),
            "001",
        ):
            pass
    assert e.value.status_code == 422


# ── Dispatcher: create ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_internal_code_status_branch_identity_from_personalia(db):
    mid = await az.create_internal_from_payload(
        _int(name="HACK", mobile_phone="1", branch_code="999"), user_id="MAKER", branch_code="002",
    )
    assert mid == 101
    (sql, a), = db.sqls("INSERT INTO fund.marketer(")
    assert "'A'" in sql
    # (id, type, code, name, address, phone, employeeid, sup, jenis, cpname, cpphone, joindate, branch)
    assert a[0] == 101 and a[1] == "I" and a[2] == "I0000001"
    assert a[3] == "Budi" and a[4] == "Jl A" and a[5] == "08123456789" and a[6] == "E1"
    assert a[-1] == "002"  # cabang submission
    tg = db.sqls("INSERT INTO fund.marketertarget")
    assert len(tg) == 1 and tg[0][1][0] == 501 and tg[0][1][3] == Decimal("1000.50") and "0)" in tg[0][0]


@pytest.mark.asyncio
async def test_create_code_uses_custom_idgen_increment(db):
    db.code_last["E"] = 6
    await az.create_external_from_payload(_ext(), "M", "001")
    (sql, a), = db.sqls("INSERT INTO fund.marketer(")
    assert a[1] == "E" and a[2] == "E0000007"
    assert db.code_last["E"] == 7


@pytest.mark.asyncio
async def test_create_internal_revalidates_duplicate_employee(db):
    db.add_marketer(1, "I", employee="E1")
    with pytest.raises(ValueError, match="sudah terdaftar"):
        await az.create_internal_from_payload(_int(), "M", "001")
    assert not db.sqls("INSERT INTO fund.marketer(")


@pytest.mark.asyncio
async def test_create_external_personal_clears_cp(db):
    await az.create_external_from_payload(_ext(marketer_kind="P"), "M", "001")
    (sql, a), = db.sqls("INSERT INTO fund.marketer(")
    assert a[8] == "P" and a[9] == "" and a[10] == "" and a[6] is None


@pytest.mark.asyncio
async def test_dispatch_never_updates_submission(db):
    await az.create_external_from_payload(_ext(), "M", "001")
    assert not db.sqls("otorisasi.submission")


# ── Dispatcher: edit ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edit_external_replace_set_keeps_realization_and_untouched_columns(db):
    db.add_marketer(7, "E", branch="001")
    db.targets[7] = [{"targetid": 1}, {"targetid": 2}, {"targetid": 3}]
    payload = _ext(action="edit", account_manager_id=7, marketer_kind="P", join_date="2026-02-02", targets=[
        {"target_id": 1, "year": 2025, "target_amount": "5", "realization_amount": 9999},
        {"year": 2027, "target_amount": "7"},
    ])
    assert await az.create_external_from_payload(payload, "M", "001") == 7
    (usql, ua), = db.sqls("UPDATE fund.marketer SET")
    low = usql.lower()
    assert "status" not in low.replace("statusedit", "") and "marketertype =" in low.split("where")[1]
    assert "marketercode" not in low.split("where")[0] and "joindate" in low
    assert ua[4] == "P" and ua[5] == "" and ua[6] == ""  # P → CP dikosongkan
    assert ua[-1] == "001" and ua[-3] == 7
    upd = db.sqls("UPDATE fund.marketertarget")
    assert len(upd) == 1 and "realizationamount" not in upd[0][0] and upd[0][1][2] == 1
    ins = db.sqls("INSERT INTO fund.marketertarget")
    assert len(ins) == 1 and ins[0][1][2] == 2027
    dele = {a[0] for _, a in db.sqls("DELETE FROM fund.marketertarget")}
    assert dele == {2, 3}


@pytest.mark.asyncio
async def test_edit_other_branch_or_type_rejected(db):
    db.add_marketer(7, "E", branch="002")
    with pytest.raises(ValueError, match="tidak ditemukan di cabang submission"):
        await az.create_external_from_payload(_ext(action="edit", account_manager_id=7), "M", "001")
    db.add_marketer(8, "I", branch="001")
    with pytest.raises(ValueError, match="tidak ditemukan"):
        await az.create_external_from_payload(_ext(action="edit", account_manager_id=8), "M", "001")
    assert not db.sqls("UPDATE fund.marketer SET")


@pytest.mark.asyncio
async def test_edit_internal_change_employee_checks_duplicate(db):
    db.add_marketer(7, "I", branch="001", employee="E9")
    db.add_marketer(8, "I", branch="001", employee="E1")
    with pytest.raises(ValueError, match="sudah terdaftar"):
        await az.create_internal_from_payload(_int(action="edit", account_manager_id=7, employee_id="E1"), "M", "001")
    # employee sendiri tidak dihitung duplikat
    await az.create_internal_from_payload(_int(action="edit", account_manager_id=8, employee_id="E1"), "M", "001")
    (usql, ua), = db.sqls("UPDATE fund.marketer SET")
    assert ua[0] == "Budi" and ua[3] == "E1"


@pytest.mark.asyncio
async def test_edit_supervisor_cycle_rejected_in_dispatcher(db):
    db.add_marketer(7, "E", branch="001")
    db.add_marketer(8, "E", branch="001", sup=7)
    with pytest.raises(ValueError, match="siklus"):
        await az.create_external_from_payload(_ext(action="edit", account_manager_id=7, supervisor_id=8), "M", "001")


# ── set_status ────────────────────────────────────────────────────────────────

@pytest.fixture
def status_db(monkeypatch):
    state = {"row": {"marketerid": 7, "status": "A"}, "pending": None, "calls": [], "sql": []}

    @asynccontextmanager
    async def tx():
        yield object()

    async def f1(sql, *a, conn=None):
        state["sql"].append((sql, a))
        if "FROM fund.marketer" in sql:
            return state["row"]
        return state["pending"]

    async def ex(sql, *a, conn=None):
        state["calls"].append(a)

    monkeypatch.setattr(am_svc, "fetch_one", f1)
    monkeypatch.setattr(am_svc, "execute", ex)
    monkeypatch.setattr(am_svc, "transaction", tx)
    return state


@pytest.mark.asyncio
async def test_set_status_changes(status_db):
    assert await am_svc.set_status("external", 7, "N", "U") == {"account_manager_id": 7, "status": "N"}
    assert status_db["calls"] == [("N", 7)]


@pytest.mark.asyncio
async def test_set_status_idempotent_noop(status_db):
    assert (await am_svc.set_status("external", 7, "A"))["status"] == "A"
    assert status_db["calls"] == []


@pytest.mark.asyncio
async def test_set_status_pending_409(status_db):
    status_db["pending"] = {"id": 1}
    with pytest.raises(HTTPException) as e:
        await am_svc.set_status("internal", 7, "N")
    assert e.value.status_code == 409 and status_db["calls"] == []


@pytest.mark.asyncio
async def test_set_status_out_of_scope_none_and_scope_applied(status_db):
    status_db["row"] = None
    assert await am_svc.set_status("internal", 7, "N", scope_branch="002") is None
    sql, args = status_db["sql"][0]
    assert "branchcode = $3" in sql and args == (7, "I", "002") and "marketertype = $2" in sql


# ── Router ────────────────────────────────────────────────────────────────────

def _client(monkeypatch):
    async def ping():
        return True

    monkeypatch.setattr(am_router, "ping", ping)
    app = FastAPI()
    app.include_router(am_router.router)
    return TestClient(app)


def test_router_lookup_before_kind_and_kind_allowlist(monkeypatch):
    async def emp(search, limit, exclude):
        return [{"employee_id": "E1"}]

    async def lst(kind, **kw):
        return {"rows": [], "pagination": {}}

    monkeypatch.setattr(am_svc, "lookup_employees", emp)
    monkeypatch.setattr(am_svc, "list_account_managers", lst)
    c = _client(monkeypatch)
    r = c.get("/fundraising/account-managers/lookup/employees")
    assert r.status_code == 200 and r.json()["data"]["data"][0]["employee_id"] == "E1"
    assert c.get("/fundraising/account-managers/bogus").status_code == 404
    assert c.get("/fundraising/account-managers/bogus/5").status_code == 404
    assert c.patch("/fundraising/account-managers/bogus/5/status", json={"status": "A"}).status_code == 404
    assert c.get("/fundraising/account-managers/internal").json()["data"] == {"rows": [], "pagination": {}}


def test_router_no_direct_write_and_status_validation(monkeypatch):
    c = _client(monkeypatch)
    assert c.post("/fundraising/account-managers/internal", json={}).status_code == 405
    assert c.put("/fundraising/account-managers/internal/1", json={}).status_code == 405
    assert c.patch("/fundraising/account-managers/internal/1/status", json={"status": "X"}).status_code == 422


def test_router_status_scope_404(monkeypatch):
    async def ss(kind, mid, status, actor, scope_branch=None):
        assert scope_branch == "002" and actor == "U1"
        return None

    monkeypatch.setattr(am_svc, "set_status", ss)
    c = _client(monkeypatch)
    r = c.patch("/fundraising/account-managers/internal/1/status?user_id=U1&scope_branch=002", json={"status": "N"})
    assert r.status_code == 404


def test_lookup_employees_tidak_membocorkan_pii(monkeypatch):
    """Review keamanan M1: lookup karyawan hanya id/nama/flag validitas HP (tanpa alamat/HP)."""
    captured: dict = {}

    async def fake_fetch_all(sql, *params, **kw):
        captured['sql'] = sql
        return [{'employee_id': 'E1', 'name': 'Budi', 'mobile_phone_valid': True}]

    monkeypatch.setattr(am_svc, 'fetch_all', fake_fetch_all)
    out = asyncio.run(am_svc.lookup_employees(search='b', limit=10))
    assert out == [{'employee_id': 'E1', 'name': 'Budi', 'mobile_phone_valid': True}]
    assert 'addressstreet' not in captured['sql']
    assert 'AS mobile_phone ' not in captured['sql']
