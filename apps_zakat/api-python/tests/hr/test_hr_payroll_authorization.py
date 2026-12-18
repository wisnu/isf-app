"""Otorisasi `hr_payroll_param` & `hr_salary_slip`: kanonikalisasi, guard (hold/validasi/hitung ulang),
dispatcher (satu transaksi), lock pasca-approve, registrasi core. DB di-mock (pola tes Grup 5).

Angka gaji di sini SINTETIS (anonim) — bukan data karyawan nyata.
"""

from __future__ import annotations

import ast
import copy
from datetime import date, datetime

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service as core
from app.modules.hr.payroll import authorization as auth
from app.modules.hr.payroll import repo, service as svc
from tests.hr._fakes import FakeDB

BRANCH = "001"
YEAR = date.today().year


# ══ Parameter ═════════════════════════════════════════════════════════════════

def param(kind, action, data=None, target=None, **extra):
    p = {"kind": kind, "action": action, "target_id": target, "data": data or {}}
    p.update(extra)
    return p


GROUP = {"parameter_group_id": "Staff2", "description": "Grup staf"}
ITEM = {
    "parameter_group_id": "staff", "parameter_name": " Tunjangan X ", "description": "m", "item_type": "r",
    "default_value": "1500000", "period": "b", "default_formula": "KS=T:250Rb;KS=K:0", "is_active": "t",
    "salary_value": 99, "is_valid": True,
}
SCHEME = {
    "scheme_name": "Skema Staff", "position_id": "staff", "is_active": "T",
    "items": [
        {"item_id": None, "item_name": "Gaji Pokok", "description": "M", "item_type": "R", "item_value": 0, "formula": "GP"},
        {"item_id": 5, "item_name": "Jamsostek", "description": "M;P", "item_type": "F", "item_value": 225000,
         "formula": "SPK=K0:225Rb;SPK=TK:175Rb", "is_active": "T"},
    ],
}
VARIABLE = {"code": "BONUS1", "value": 12.5, "description": "Bonus"}


def test_canonicalize_item_normalizes_and_drops_client_columns():
    c = auth.canonicalize_param(param("item", "create", ITEM))
    assert c["target_id"] is None and c["kind"] == "item" and c["action"] == "create"
    d = c["data"]
    assert set(d) == {"parameter_group_id", "parameter_name", "description", "item_type", "default_value",
                      "period", "default_formula", "is_active"}
    assert d["parameter_name"] == "Tunjangan X" and d["description"] == "M" and d["item_type"] == "R"
    assert d["period"] == "B" and d["is_active"] == "T" and d["default_value"] == 1500000.0


def test_canonicalize_group_edit_target_and_immutable_id():
    c = auth.canonicalize_param(param("group", "edit", {"description": "x"}, target="Staff"))
    assert c["target_id"] == "Staff" and c["data"] == {"parameter_group_id": "Staff", "description": "x"}
    with pytest.raises(auth.PayrollValidationError, match="tidak dapat diubah"):
        auth.canonicalize_param(param("group", "edit", {"parameter_group_id": "Other"}, target="Staff"))


def test_canonicalize_scheme_and_variable():
    c = auth.canonicalize_param(param("scheme", "create", SCHEME))
    assert c["data"]["position_id"] == "STAFF" and len(c["data"]["items"]) == 2
    assert c["data"]["items"][0]["is_active"] == "T" and c["data"]["items"][0]["item_id"] is None
    v = auth.canonicalize_param(param("variable", "create", VARIABLE))
    assert v["data"] == {"code": "BONUS1", "value": 12.5, "description": "Bonus"}


def test_canonicalize_delete_and_set_status():
    assert auth.canonicalize_param(param("item", "delete", {"x": 1}, target=3))["data"] == {}
    s = auth.canonicalize_param(param("scheme", "set_status", {"is_active": "f"}, target="7"))
    assert s["target_id"] == 7 and s["data"] == {"is_active": "F"}
    with pytest.raises(auth.PayrollValidationError):
        auth.canonicalize_param(param("group", "set_status", {"is_active": "F"}, target="G"))
    with pytest.raises(auth.PayrollValidationError):
        auth.canonicalize_param(param("variable", "set_status", {"is_active": "F"}, target="G"))


@pytest.mark.parametrize("payload", [
    param("bogus", "create", GROUP),
    param("group", "bogus", GROUP),
    param("group", "edit", GROUP),                                        # target wajib
    param("item", "edit", ITEM, target="abc"),
    param("item", "edit", ITEM, target=True),
    param("item", "create", {**ITEM, "description": "X"}),
    param("item", "create", {**ITEM, "item_type": "Z"}),
    param("item", "create", {**ITEM, "period": "Q"}),
    param("item", "create", {**ITEM, "default_value": -1}),
    param("item", "create", {**ITEM, "default_value": float("nan")}),
    param("item", "create", {**ITEM, "default_value": float("inf")}),
    param("item", "create", {**ITEM, "default_value": True}),
    param("item", "create", {**ITEM, "default_value": "abc"}),
    param("item", "create", {**ITEM, "default_value": 10 ** 15}),
    param("item", "create", {**ITEM, "parameter_name": ""}),
    param("item", "create", {**ITEM, "parameter_name": "x" * 101}),
    param("item", "create", {**ITEM, "parameter_name": "a\x00b"}),
    param("item", "create", {**ITEM, "default_formula": "__import__('os').system('id')"}),
    param("item", "create", {**ITEM, "default_formula": "().__class__"}),
    param("item", "create", {**ITEM, "default_formula": "G" * 201}),     # melebihi kolom DB (200)
    param("item", "create", {**ITEM, "default_formula": "GP/0"}),
    param("group", "create", {**GROUP, "parameter_group_id": "bad id!"}),
    param("group", "create", {**GROUP, "parameter_group_id": "G" * 21}),
    param("group", "create", {**GROUP, "description": "d" * 201}),
    param("scheme", "create", {**SCHEME, "items": []}),
    param("scheme", "create", {**SCHEME, "items": [SCHEME["items"][0]] * 61}),
    param("scheme", "create", {**SCHEME, "items": [{**SCHEME["items"][0], "formula": "eval('1')"}]}),
    param("scheme", "create", {**SCHEME, "items": [{**SCHEME["items"][0], "item_value": -5}]}),
    param("scheme", "create", {**SCHEME, "items": [{**SCHEME["items"][0], "item_name": "n" * 51}]}),
    param("scheme", "edit", {**SCHEME, "items": [{**SCHEME["items"][1]}, {**SCHEME["items"][1]}]}, target=1),  # id ganda
    param("scheme", "create", {**SCHEME, "scheme_name": ""}),
    param("variable", "create", {**VARIABLE, "code": "THISCODEISTOOLONG"}),
    param("variable", "create", {**VARIABLE, "code": "bad code"}),
    param("variable", "create", {**VARIABLE, "value": -1}),
    param("variable", "create", {**VARIABLE, "description": "d" * 61}),
    "bukan dict",
])
def test_canonicalize_param_rejects_invalid(payload):
    with pytest.raises(auth.PayrollValidationError):
        auth.canonicalize_param(payload)


def test_canonicalize_errors_do_not_echo_input():
    with pytest.raises(auth.PayrollValidationError) as ei:
        auth.canonicalize_param(param("item", "create", {**ITEM, "default_formula": "RAHASIA_TOKEN.attr"}))
    assert "RAHASIA_TOKEN" not in str(ei.value)


def test_variable_type_is_forced_g_in_sql_not_from_payload():
    c = auth.canonicalize_param(param("variable", "create", {**VARIABLE, "tipe_parameter": "H"}))
    assert "tipe_parameter" not in c["data"]


# ── guard parameter ───────────────────────────────────────────────────────────

def pdb(**flags):
    def handler(sql, args):
        if "otorisasi.submission" in sql:
            return {"id": 7} if flags.get("hold") else None
        if "FROM personalia.salaryitemparametergroup" in sql and "FOR UPDATE" in sql:
            return None if flags.get("no_group") else {"gid": "Staff"}
        if "FROM personalia.salaryitemparametergroup" in sql:
            if flags.get("bad_group"):
                return None
            return {"x": 1, "gid": "Staff"} if flags.get("dup_group") or "SELECT parametergroupid" in sql else None
        if "FROM personalia.salaryitemparameter " in sql and "parametergroupid" in sql and "FOR UPDATE" not in sql:
            return {"x": 1} if flags.get("group_in_use") else None
        if "FROM personalia.salaryitemparameter " in sql and "FOR UPDATE" in sql:
            return None if flags.get("no_item") else {"pid": 3, "pname": "Tunjangan"}
        if "FROM personalia.salaryitemscheme WHERE upper(salaryitemschemename)" in sql:
            return {"x": 1} if flags.get("item_in_use") else None
        if "FROM personalia.salaryitemscheme WHERE salaryschemeid" in sql:
            return [{"item_id": 5}, {"item_id": 6}]
        if "FROM personalia.position" in sql:
            return None if flags.get("bad_position") else {"pid": "STAFF"}
        if "FROM personalia.salaryscheme" in sql and "FOR UPDATE" in sql:
            return None if flags.get("no_scheme") else {"sid": 9, "position_id": flags.get("scheme_pos", "STAFF")}
        if "FROM personalia.salaryhistory WHERE salaryschemeid" in sql:
            return {"x": 1} if flags.get("scheme_used") else None
        if "FROM personalia.salaryitemhistory ih" in sql:
            return {"x": 1} if args and args[0] in flags.get("used_items", ()) else None
        if "FROM personalia.parameterglobal" in sql and "FOR UPDATE" in sql:
            return None if flags.get("no_var") else {"code": "BONUS1"}
        if "FROM personalia.parameterglobal" in sql:
            return {"x": 1} if flags.get("dup_var") else None
        return []
    return handler


@pytest.mark.asyncio
async def test_param_guard_replaces_payload_with_canonical(monkeypatch):
    FakeDB(pdb()).install(monkeypatch, auth)
    p = param("item", "create", ITEM, extra="x", rows=[1], before={"a": 1})
    async with auth.param_submit_guard(p, BRANCH):
        pass
    assert set(p) == {"kind", "action", "target_id", "data"}
    assert p["data"]["parameter_name"] == "Tunjangan X" and p["data"]["parameter_group_id"] == "Staff"


@pytest.mark.asyncio
async def test_param_guard_validation_error_422(monkeypatch):
    FakeDB(pdb()).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        async with auth.param_submit_guard(param("item", "create", {**ITEM, "default_formula": "__import__('os')"}), BRANCH):
            pass
    assert ei.value.status_code == 422 and ei.value.code == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_param_guard_hold_409_and_excludes_own(monkeypatch):
    FakeDB(pdb(hold=True)).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        async with auth.param_submit_guard(param("group", "create", GROUP), BRANCH):
            pass
    assert ei.value.status_code == 409 and ei.value.code == "PENDING_SUBMISSION"
    db = FakeDB(pdb())
    db.install(monkeypatch, auth)
    async with auth.param_submit_guard(param("group", "create", GROUP), BRANCH, exclude_submission_id=42):
        pass
    sql, args = next(r for r in db.reads if "otorisasi.submission" in r[0])
    assert "s.id <>" in sql and 42 in args


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,flag,status,code", [
    (param("group", "create", GROUP), "dup_group", 409, "DUPLICATE"),
    (param("group", "edit", {"description": "x"}, target="Staff"), "no_group", 404, "NOT_FOUND"),
    (param("group", "delete", target="Staff"), "group_in_use", 409, "IN_USE"),
    (param("item", "create", ITEM), "bad_group", 422, "VALIDATION_ERROR"),
    (param("item", "edit", ITEM, target=3), "no_item", 404, "NOT_FOUND"),
    (param("item", "delete", target=3), "item_in_use", 409, "IN_USE"),
    (param("scheme", "create", SCHEME), "bad_position", 422, "VALIDATION_ERROR"),
    (param("scheme", "edit", SCHEME, target=9), "no_scheme", 404, "NOT_FOUND"),
    (param("scheme", "edit", SCHEME, target=9), "scheme_pos", 422, "VALIDATION_ERROR"),
    (param("scheme", "delete", target=9), "scheme_used", 409, "IN_USE"),
    (param("variable", "create", VARIABLE), "dup_var", 409, "DUPLICATE"),
    (param("variable", "edit", VARIABLE, target="BONUS1"), "no_var", 404, "NOT_FOUND"),
    (param("variable", "delete", target="BONUS1"), "no_var", 404, "NOT_FOUND"),
])
async def test_param_guard_db_conflicts(monkeypatch, payload, flag, status, code):
    FakeDB(pdb(**{flag: "OTHER" if flag == "scheme_pos" else True})).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        async with auth.param_submit_guard(copy.deepcopy(payload), BRANCH):
            pass
    assert (ei.value.status_code, ei.value.code) == (status, code)


@pytest.mark.asyncio
async def test_param_guard_scheme_edit_rejects_foreign_item_id(monkeypatch):
    FakeDB(pdb()).install(monkeypatch, auth)
    bad = copy.deepcopy(SCHEME)
    bad["items"][1]["item_id"] = 999  # bukan milik skema ini
    with pytest.raises(HTTPException) as ei:
        async with auth.param_submit_guard(param("scheme", "edit", bad, target=9), BRANCH):
            pass
    assert ei.value.status_code == 422


def test_param_lock_key_and_hold_identity_distinguish_create_vs_edit():
    c1 = auth.canonicalize_param(param("item", "create", ITEM))
    c2 = auth.canonicalize_param(param("item", "edit", ITEM, target=3))
    assert auth.param_lock_key(c1) != auth.param_lock_key(c2)
    assert auth.param_lock_key(c2) == "hr_payroll_param:item:e:3"


# ── dispatcher parameter ──────────────────────────────────────────────────────

class IdSeq:
    def __init__(self, start=100):
        self.n, self.calls = start, []

    async def __call__(self, conn, alias, count=1):
        self.calls.append((alias, count))
        out = list(range(self.n + 1, self.n + 1 + count))
        self.n += count
        return out


def install_dispatch(monkeypatch, db: FakeDB) -> IdSeq:
    db.install(monkeypatch, auth)
    seq = IdSeq()
    monkeypatch.setattr(auth, "_next_ids", seq)
    return seq


@pytest.mark.asyncio
async def test_dispatch_group_create_edit_delete(monkeypatch):
    db = FakeDB(pdb())
    install_dispatch(monkeypatch, db)
    # create
    assert await auth.dispatch_param(param("group", "create", GROUP), "maker", BRANCH) is None
    assert db.wrote("INSERT INTO personalia.salaryitemparametergroup")
    assert db.writes[-1][1] == ("Staff2", "Grup staf")
    # edit / delete
    await auth.dispatch_param(param("group", "edit", {"description": "baru"}, target="Staff"), "maker", BRANCH)
    assert db.wrote("UPDATE personalia.salaryitemparametergroup")
    await auth.dispatch_param(param("group", "delete", target="Staff"), "maker", BRANCH)
    assert db.wrote("DELETE FROM personalia.salaryitemparametergroup")


@pytest.mark.asyncio
async def test_dispatch_item_create_uses_sequence_and_returns_id(monkeypatch):
    db = FakeDB(pdb())
    seq = install_dispatch(monkeypatch, db)
    rid = await auth.dispatch_param(param("item", "create", ITEM), "maker", BRANCH)
    assert rid == 101 and seq.calls == [("salaryitemparameter", 1)]
    sql, args = db.wrote("INSERT INTO personalia.salaryitemparameter")[0]
    assert args[0] == 101 and args[1] == "Tunjangan X" and args[3] == "M" and args[5] == "KS=T:250Rb;KS=K:0"
    await auth.dispatch_param(param("item", "set_status", {"is_active": "F"}, target=3), "maker", BRANCH)
    assert db.wrote("UPDATE personalia.salaryitemparameter SET isactive")[0][1] == (3, "F")


@pytest.mark.asyncio
async def test_dispatch_revalidates_malicious_formula_even_if_payload_tampered_in_db(monkeypatch):
    install_dispatch(monkeypatch, FakeDB(pdb()))
    tampered = param("item", "create", {**ITEM, "default_formula": "__import__('os').system('x')"})
    with pytest.raises(ValueError):
        await auth.dispatch_param(tampered, "maker", BRANCH)


@pytest.mark.asyncio
async def test_dispatch_duplicate_group_conflict_at_approval_time(monkeypatch):
    install_dispatch(monkeypatch, FakeDB(pdb(dup_group=True)))
    with pytest.raises(auth.PayrollValidationError) as ei:
        await auth.dispatch_param(param("group", "create", GROUP), "maker", BRANCH)
    assert ei.value.status == 409


@pytest.mark.asyncio
async def test_dispatch_scheme_create_inserts_scheme_and_items(monkeypatch):
    db = FakeDB(pdb())
    seq = install_dispatch(monkeypatch, db)
    sid = await auth.dispatch_param(param("scheme", "create", SCHEME), "maker", BRANCH)
    assert sid == 101
    assert seq.calls == [("salaryscheme", 1), ("salaryitemscheme", 2)]
    assert len(db.wrote("INSERT INTO personalia.salaryitemscheme")) == 2
    assert db.wrote("INSERT INTO personalia.salaryscheme")[0][1][3] == "STAFF"


@pytest.mark.asyncio
async def test_dispatch_scheme_edit_deactivates_used_deletes_unused_inserts_new(monkeypatch):
    # skema punya item 5 & 6; payload hanya mempertahankan 5 + 1 item baru; item 6 terpakai riwayat → nonaktif
    db = FakeDB(pdb(used_items=(6,)))
    seq = install_dispatch(monkeypatch, db)
    p = copy.deepcopy(SCHEME)
    await auth.dispatch_param(param("scheme", "edit", p, target=9), "maker", BRANCH)
    assert db.wrote("UPDATE personalia.salaryscheme SET salaryschemename")
    assert db.wrote("UPDATE personalia.salaryitemscheme SET isactive = 'F'")[0][1] == (6,)
    assert not db.wrote("DELETE FROM personalia.salaryitemscheme")
    assert len(db.wrote("INSERT INTO personalia.salaryitemscheme")) == 1  # item baru
    assert any("itemvalue = $5" in w[0] for w in db.wrote("UPDATE personalia.salaryitemscheme SET salaryitemschemename"))
    # kasus tak terpakai → DELETE
    db2 = FakeDB(pdb())
    install_dispatch(monkeypatch, db2)
    await auth.dispatch_param(param("scheme", "edit", copy.deepcopy(SCHEME), target=9), "maker", BRANCH)
    assert db2.wrote("DELETE FROM personalia.salaryitemscheme")[0][1] == (6,)


@pytest.mark.asyncio
async def test_dispatch_scheme_delete_and_variable_writes(monkeypatch):
    db = FakeDB(pdb())
    install_dispatch(monkeypatch, db)
    await auth.dispatch_param(param("scheme", "delete", target=9), "maker", BRANCH)
    assert db.wrote("DELETE FROM personalia.salaryitemscheme") and db.wrote("DELETE FROM personalia.salaryscheme")
    await auth.dispatch_param(param("variable", "create", {**VARIABLE, "tipe_parameter": "H"}), "maker", BRANCH)
    sql, args = db.wrote("INSERT INTO personalia.parameterglobal")[0]
    assert "'G'" in sql and "H" not in args  # discriminator tetap 'G' (hardcoded)
    await auth.dispatch_param(param("variable", "edit", VARIABLE, target="BONUS1"), "maker", BRANCH)
    assert "tipe_parameter = 'G'" in db.wrote("UPDATE personalia.parameterglobal")[0][0]
    await auth.dispatch_param(param("variable", "delete", target="BONUS1"), "maker", BRANCH)
    assert "tipe_parameter = 'G'" in db.wrote("DELETE FROM personalia.parameterglobal")[0][0]


# ══ Slip ══════════════════════════════════════════════════════════════════════

ITEMS_DB = [
    {"item_id": 1, "item_name": "Gaji Pokok", "direction": "M", "item_value": 0.0, "formula": "GP", "is_active": "T"},
    {"item_id": 2, "item_name": "Tunjangan Hadir", "direction": "M", "item_value": 0.0, "formula": "KS=T:HE*40Rb;KS=K:0", "is_active": "T"},
    {"item_id": 3, "item_name": "Jamsostek", "direction": "M;P", "item_value": 0.0, "formula": "SPK=K0:225Rb;SPK=TK:175Rb", "is_active": "T"},
    {"item_id": 4, "item_name": "Pajak", "direction": "P", "item_value": 100000.0, "formula": None, "is_active": "T"},
]
EMP = {
    "employee_id": "NIP-1", "employee_name": "Fulan", "position_id": "STAFF", "work_unit_id": "IT", "is_active": "T",
    "basic_salary": 4_000_000.0, "rank": 2, "employment_status": "T", "entry_date": datetime(2020, 1, 1),
    "marital": "K0", "branch_code": "001",
}
ATT = {"he": 20, "hte": 22, "ot1": 0, "ot2": 0, "ot3": 0, "ot4": 0, "ot5": 0, "ott": 0, "uml": 0}


def sdb(**flags):
    def handler(sql, args):
        if "otorisasi.submission s WHERE s.entity_type = $1 AND s.status = 'PROCESSING'" in sql:
            return {"id": 77} if flags.get("sub") else None
        if "otorisasi.approval_log" in sql:
            return {"approver": "SPVGA1"} if flags.get("sub") else None
        if "otorisasi.submission" in sql:
            return {"id": 7} if flags.get("hold") else None
        if "FROM personalia.employee e JOIN personalia.individu i" in sql:
            if flags.get("no_emp") or (flags.get("cross_branch") and len(args) > 1):
                return None
            return {**EMP, "is_active": flags.get("is_active", "T"), "position_id": flags.get("emp_pos", "STAFF")}
        if "FROM personalia.salaryscheme WHERE salaryschemeid" in sql:
            return None if flags.get("no_scheme") else {
                "scheme_id": 9, "scheme_name": "S", "position_id": "STAFF", "is_active": flags.get("scheme_active", "T")}
        if "FROM personalia.attendance" in sql:
            return ATT
        if "isactive = 'T' ORDER BY" in sql:
            return [dict(r) for r in ITEMS_DB]
        if "isactive AS is_active FROM personalia.salaryitemscheme" in sql:
            return [dict(r) for r in ITEMS_DB if r["item_id"] not in flags.get("gone_items", ())]
        if "FROM personalia.salaryhistory WHERE employeeid = $1 AND monthperiod" in sql:
            return {"x": 1} if flags.get("dup") else None
        if "ORDER BY CAST(yearperiod AS INTEGER) DESC" in sql:
            return {"hid": flags.get("latest", 101)}
        return []
    return handler


def slip(**over):
    p = {
        "action": "create", "employee_id": "nip-1", "salary_scheme_id": 9, "month_period": 3, "year_period": YEAR,
        "description": "Gaji Maret", "items": [],
        # meta/kolom klien yang HARUS dibuang atau diabaikan:
        "totals": {"gross_total": 999999999, "deduction_total": 0, "net_salary": 999999999},
        "is_valid": True, "net_salary": 1, "branch_code": "999", "before": {"x": 1},
    }
    p.update(over)
    return p


def install_slip(monkeypatch, **flags):
    db = FakeDB(sdb(**flags))
    seq = install_dispatch(monkeypatch, db)
    db.install(monkeypatch, svc, repo)
    return db, seq


# gaji 4.000.000 + hadir 20*40000=800.000 + jamsostek M;P 225.000 (masuk gross & potongan) − (225.000+100.000)
EXPECTED = {"gross_total": 5_025_000.0, "deduction_total": 325_000.0, "net_salary": 4_700_000.0}


def test_parse_slip_input_drops_dummy_rows_meta_and_dupes():
    inp = auth.parse_slip_input(slip(items=[
        {"salary_item_scheme_id": 1, "item_value": "100", "is_active": "f", "item_name": "x", "direction": "P"},
        {"salary_item_scheme_id": None, "item_name": "Jumlah Penghasilan", "item_value": 5},
        {"salary_item_scheme_id": 0, "item_name": "TOTAL PENDAPATAN", "item_value": 5},
    ]))
    assert inp["employee_id"] == "NIP-1" and len(inp["items"]) == 1
    assert inp["items"][0] == {"salary_item_scheme_id": 1, "item_value": 100.0, "is_active": "F"}
    assert "totals" not in inp and "is_valid" not in inp and "branch_code" not in inp
    with pytest.raises(auth.PayrollValidationError, match="ganda"):
        auth.parse_slip_input(slip(items=[{"salary_item_scheme_id": 1}, {"salary_item_scheme_id": 1}]))


@pytest.mark.parametrize("over", [
    {"action": "edit"}, {"action": "delete"},
    {"employee_id": "bad id!"}, {"employee_id": ""}, {"employee_id": "E" * 21},
    {"salary_scheme_id": 0}, {"salary_scheme_id": "x"},
    {"month_period": 0}, {"month_period": 13}, {"month_period": True},
    {"year_period": 1999}, {"year_period": YEAR + 5}, {"year_period": "abcd"},
    {"description": "d" * 201}, {"items": "x"}, {"items": [1]},
    {"items": [{"salary_item_scheme_id": 1, "item_value": -1}]},
    {"items": [{"salary_item_scheme_id": 1, "item_value": float("nan")}]},
    {"items": [{"salary_item_scheme_id": 1, "item_value": float("inf")}]},
    {"items": [{"salary_item_scheme_id": 1, "item_value": True}]},
    {"items": [{"salary_item_scheme_id": 1, "item_value": "abc"}]},
    {"items": [{"salary_item_scheme_id": 1, "is_active": "X"}]},
])
def test_parse_slip_input_rejects_invalid(over):
    with pytest.raises(auth.PayrollValidationError):
        auth.parse_slip_input(slip(**over))


@pytest.mark.asyncio
async def test_slip_guard_recomputes_items_and_totals_ignoring_client(monkeypatch):
    install_slip(monkeypatch)
    p = slip()
    async with auth.slip_submit_guard(p, BRANCH):
        pass
    assert set(p) == {"action", "employee_id", "salary_scheme_id", "month_period", "year_period",
                      "description", "items", "totals"}
    assert p["totals"] == EXPECTED  # total klien (999999999) diabaikan; M;P masuk pendapatan DAN potongan
    assert p["employee_id"] == "NIP-1"
    names = {i["item_name"]: i for i in p["items"]}
    assert names["Jamsostek"]["item_value"] == 225000 and names["Jamsostek"]["direction"] == "M;P"
    assert all(i["is_active"] == "T" for i in p["items"]) and len(p["items"]) == 4


@pytest.mark.asyncio
async def test_slip_guard_client_override_and_toggle_are_validated_and_totalled_server_side(monkeypatch):
    install_slip(monkeypatch)
    p = slip(items=[
        {"salary_item_scheme_id": 4, "item_value": 50000, "is_active": "T"},
        {"salary_item_scheme_id": 2, "is_active": "F"},           # dicentang nonaktif
    ])
    async with auth.slip_submit_guard(p, BRANCH):
        pass
    # gross = 4.000.000 + 225.000 ; ded = 225.000 + 50.000 ; hadir nonaktif
    assert p["totals"] == {"gross_total": 4_225_000.0, "deduction_total": 275_000.0, "net_salary": 3_950_000.0}


@pytest.mark.asyncio
async def test_slip_guard_rejects_item_not_in_scheme_and_negative_net(monkeypatch):
    install_slip(monkeypatch)
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(items=[{"salary_item_scheme_id": 999, "item_value": 1}]), BRANCH):
            pass
    assert ei.value.status_code == 422
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(items=[{"salary_item_scheme_id": 4, "item_value": 10 ** 11}]), BRANCH):
            pass
    assert ei.value.status_code == 422 and "negatif" in ei.value.detail


@pytest.mark.asyncio
async def test_slip_guard_requires_at_least_one_active_item(monkeypatch):
    install_slip(monkeypatch)
    off = [{"salary_item_scheme_id": i, "is_active": "F"} for i in (1, 2, 3, 4)]
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(items=off), BRANCH):
            pass
    assert ei.value.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("flag,val,status,code", [
    ("hold", True, 409, "PENDING_SUBMISSION"),
    ("dup", True, 409, "DUPLICATE"),
    ("cross_branch", True, 404, "NOT_FOUND"),          # IDOR lintas cabang → 404
    ("no_emp", True, 404, "NOT_FOUND"),
    ("is_active", "F", 422, "VALIDATION_ERROR"),
    ("no_scheme", True, 404, "NOT_FOUND"),
    ("scheme_active", "F", 404, "NOT_FOUND"),
])
async def test_slip_guard_db_failures(monkeypatch, flag, val, status, code):
    install_slip(monkeypatch, **{flag: val})
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(), BRANCH):
            pass
    assert (ei.value.status_code, ei.value.code) == (status, code)


@pytest.mark.asyncio
async def test_slip_guard_scheme_must_match_employee_position(monkeypatch):
    install_slip(monkeypatch, emp_pos="MANAGER")
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(), BRANCH):
            pass
    assert ei.value.status_code == 422


@pytest.mark.asyncio
async def test_slip_guard_edit_action_is_locked_422(monkeypatch):
    install_slip(monkeypatch)
    with pytest.raises(HTTPException) as ei:
        async with auth.slip_submit_guard(slip(action="edit"), BRANCH):
            pass
    assert ei.value.status_code == 422 and "terkunci" in ei.value.detail


@pytest.mark.asyncio
async def test_slip_guard_hold_excludes_own_submission_and_keys_on_period(monkeypatch):
    db, _ = install_slip(monkeypatch)
    async with auth.slip_submit_guard(slip(), BRANCH, exclude_submission_id=5):
        pass
    sql, args = next(r for r in db.reads if "otorisasi.submission" in r[0])
    assert "month_period" in sql and "year_period" in sql and "s.id <>" in sql and 5 in args
    assert auth.slip_lock_key("nip-1", 3, 2026) == "hr_salary_slip:NIP-1:2026-03"


@pytest.mark.asyncio
async def test_slip_guard_branch_required(monkeypatch):
    install_slip(monkeypatch)
    with pytest.raises(HTTPException):
        async with auth.slip_submit_guard(slip(), " "):
            pass


async def canonical_slip(monkeypatch, **flags):
    install_slip(monkeypatch, **flags)
    p = slip()
    async with auth.slip_submit_guard(p, BRANCH):
        pass
    return p


@pytest.mark.asyncio
async def test_dispatch_slip_writes_in_one_transaction_with_meta(monkeypatch):
    canon = await canonical_slip(monkeypatch)
    db, seq = install_slip(monkeypatch, sub=True)
    hid = await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    assert hid == 101 and seq.calls == [("salaryhistory", 1), ("salaryitemhistory", 4)]
    sql, a = db.wrote("INSERT INTO personalia.salaryhistory")[0]
    assert "created_by" in sql and "approved_by" in sql and "submission_id" in sql
    assert a[0] == 101 and isinstance(a[1], datetime)            # SalaryReceivedDate = waktu server
    assert a[2] == "IT" and a[3] == "STAFF" and a[5] == EXPECTED["net_salary"] and a[6] == "NIP-1"
    assert a[8] == 3 and a[9] == str(YEAR) and a[10] == "maker1" and a[11] == "SPVGA1" and a[12] == 77
    items = db.wrote("INSERT INTO personalia.salaryitemhistory")
    assert len(items) == 4 and {w[1][4] for w in items} == {"M", "P", "M;P"}  # M;P disimpan SATU baris
    assert sum(1 for w in items if w[1][4] == "M;P") == 1
    assert db.wrote("UPDATE personalia.employee SET salaryhistoryid")[0][1] == (101, "NIP-1")


@pytest.mark.asyncio
async def test_dispatch_slip_updates_employee_pointer_only_if_latest(monkeypatch):
    canon = await canonical_slip(monkeypatch)
    db, _ = install_slip(monkeypatch, latest=999)  # periode lain lebih baru
    await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    assert not db.wrote("UPDATE personalia.employee SET salaryhistoryid")


@pytest.mark.asyncio
async def test_dispatch_slip_stores_only_active_items(monkeypatch):
    install_slip(monkeypatch)
    p = slip(items=[{"salary_item_scheme_id": 2, "is_active": "F"}])
    async with auth.slip_submit_guard(p, BRANCH):
        pass
    db, _ = install_slip(monkeypatch)
    await auth.dispatch_slip(copy.deepcopy(p), "maker1", BRANCH)
    assert len(db.wrote("INSERT INTO personalia.salaryitemhistory")) == 3


@pytest.mark.asyncio
async def test_dispatch_slip_without_submission_context_leaves_approver_null(monkeypatch):
    canon = await canonical_slip(monkeypatch)
    db, _ = install_slip(monkeypatch)
    await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    a = db.wrote("INSERT INTO personalia.salaryhistory")[0][1]
    assert a[11] is None and a[12] is None


@pytest.mark.asyncio
async def test_dispatch_slip_rejects_tampered_totals_and_stale_items(monkeypatch):
    canon = await canonical_slip(monkeypatch)
    install_slip(monkeypatch)
    forged = copy.deepcopy(canon)
    forged["totals"]["net_salary"] += 1_000_000
    with pytest.raises(auth.PayrollValidationError) as ei:
        await auth.dispatch_slip(forged, "maker1", BRANCH)
    assert ei.value.status == 409
    forged = copy.deepcopy(canon)
    forged["items"][0]["item_value"] = 1  # nilai item diubah, total tidak cocok
    with pytest.raises(auth.PayrollValidationError):
        await auth.dispatch_slip(forged, "maker1", BRANCH)
    install_slip(monkeypatch, gone_items=(4,))
    with pytest.raises(auth.PayrollValidationError) as ei:
        await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    assert ei.value.code == "STALE_PAYLOAD"


@pytest.mark.asyncio
async def test_dispatch_slip_rechecks_duplicate_period_and_branch(monkeypatch):
    canon = await canonical_slip(monkeypatch)
    install_slip(monkeypatch, dup=True)
    with pytest.raises(auth.PayrollValidationError) as ei:
        await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    assert ei.value.status == 409 and ei.value.code == "DUPLICATE"
    install_slip(monkeypatch, cross_branch=True)
    with pytest.raises(auth.PayrollValidationError) as ei:
        await auth.dispatch_slip(copy.deepcopy(canon), "maker1", BRANCH)
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_dispatch_slip_edit_action_locked(monkeypatch):
    install_slip(monkeypatch)
    with pytest.raises(auth.PayrollValidationError):
        await auth.dispatch_slip(slip(action="edit"), "maker1", BRANCH)


# ══ Registrasi core ═══════════════════════════════════════════════════════════

def test_entities_registered_in_hold_guard_and_without_limit_code():
    assert core._HOLD_GUARD_PROVIDERS["hr_payroll_param"] == "app.modules.hr.payroll.authorization:param_submit_guard"
    assert core._HOLD_GUARD_PROVIDERS["hr_salary_slip"] == "app.modules.hr.payroll.authorization:slip_submit_guard"
    for et in ("hr_payroll_param", "hr_salary_slip"):
        assert et in core.HOLD_GUARDED_ENTITIES
        assert et not in core.ENTITY_TRANSACTION_CODE  # tanpa limit → tak pernah bypass approval


def test_register_defaults_registers_both_dispatchers(monkeypatch):
    monkeypatch.setattr(core, "_DISPATCHERS", {})
    core._register_defaults()
    assert core._DISPATCHERS["hr_payroll_param"] is auth.dispatch_param
    assert core._DISPATCHERS["hr_salary_slip"] is auth.dispatch_slip


@pytest.mark.asyncio
async def test_core_start_approve_rejects_maker_equals_checker_for_slip(monkeypatch):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def tx():
        yield object()

    async def lock(conn, sid):
        return {"id": sid, "status": "PENDING", "entity_type": "hr_salary_slip", "submitted_by": "maker1",
                "payload": {}, "branch_code": BRANCH}

    monkeypatch.setattr(core.repo, "transaction", tx)
    monkeypatch.setattr(core.repo, "lock_submission", lock)
    with pytest.raises(HTTPException) as ei:
        await core.start_approve(1, " MAKER1 ", allow_entity_types=["hr_salary_slip"])
    assert ei.value.status_code == 403


@pytest.mark.asyncio
async def test_core_save_and_submit_persists_guarded_slip_payload(monkeypatch):
    # Core fail-closed: entity tanpa dispatcher ditolak → daftarkan dispatcher palsu.
    monkeypatch.setitem(core._DISPATCHERS, "hr_salary_slip", lambda **kw: None)
    install_slip(monkeypatch)
    persisted: dict = {}

    async def get_cfg(et):
        return {"entity_type": et}

    async def create_sub(entity_type, module, branch, payload, user):
        persisted.update(copy.deepcopy(payload))
        return 5

    async def submit(sid, **kw):
        return True

    async def limit(user, code):
        return 0.0

    monkeypatch.setattr(core.repo, "get_entity_config", get_cfg)
    monkeypatch.setattr(core.repo, "create_submission", create_sub)
    monkeypatch.setattr(core.repo, "submit_submission", submit)
    monkeypatch.setattr(core.repo, "get_user_limit", limit)
    res = await core.save_and_submit("hr_salary_slip", "hr", slip(), "maker1", BRANCH)
    assert res["status"] == "PENDING" and res["bypassed_auth"] is False
    assert persisted["totals"] == EXPECTED and "is_valid" not in persisted and "before" not in persisted


# ══ Higiene keamanan (statis) ════════════════════════════════════════════════

def test_payroll_package_has_no_logging_of_values_and_no_pg_cast_operator():
    import pathlib
    import re

    root = pathlib.Path(auth.__file__).parent
    for f in root.glob("*.py"):
        src = f.read_text()
        assert not re.search(r"\blogger\.|\bprint\(|logging\.", src), f"{f.name}: logging nominal dilarang"
        assert "::" not in src, f"{f.name}: pakai CAST(x AS type), bukan ::"
        assert not re.search(r"SELECT\s+\*\s+FROM", src, re.IGNORECASE), f"{f.name}: SELECT * dilarang"
        assert not re.search(r"SELECT\s+(DISTINCT\s+)?\w+\.\*", src, re.IGNORECASE), f"{f.name}: alias.* dilarang"
        assert "str(e)" not in src and "str(exc)" not in src
        called = {n.func.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert not (called & {"eval", "exec", "compile", "__import__"}), f"{f.name}: eval/exec dilarang"
