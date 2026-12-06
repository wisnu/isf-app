"""Kehadiran (service): aturan telat/lembur, absen mandiri, manual HRD, daftar & detail (IDOR/scope),
masking nominal, lookup, dan import preview/commit (token). Store in-memori: `_attendance_fakes.py`."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time

import pytest

from app.modules.hr.attendance import rules, service
from app.modules.hr.attendance.schema import ClockBody, ManualBody, UpdateBody
from app.modules.hr.errors import HrError
from tests.hr._attendance_fakes import AttendanceStore

TODAY = date(2026, 12, 7)
HOURS = rules.WorkHours(begin=time(8, 0), end=time(17, 0), meal_entitled=True)


def make_store(monkeypatch, *, now: datetime = datetime(2026, 12, 7, 8, 10, 0), lembur1: float = 12500.0) -> AttendanceStore:
    s = AttendanceStore(now=now, lembur1=lembur1)
    s.add_employee("E1", branch="001", name="Budi", login="STAFF1")
    s.add_employee("E2", branch="001", name="Sari", login="STAFF2")
    s.add_employee("E3", branch="002", name="Andi")
    s.add_employee("E4", branch="001", name="Dewi", login="HRD1", active="F")
    return s.install(monkeypatch)


def err_code(exc: HrError) -> str:
    return exc.code


# ── aturan jam (murni) ──────────────────────────────────────────────────────

def test_late_minutes_never_negative_and_measured_from_begin_time():
    assert rules.late_minutes(time(8, 20), HOURS) == 20
    assert rules.late_minutes(time(7, 45), HOURS) == 0
    assert rules.late_minutes(None, HOURS) == 0


def test_overtime_zero_before_end_and_minutes_after_end():
    assert rules.overtime_minutes(time(16, 30), HOURS) == 0
    assert rules.overtime_minutes(time(17, 0), HOURS) == 0
    assert rules.overtime_minutes(time(18, 30), HOURS) == 90
    assert rules.overtime_minutes(None, HOURS) == 0


def test_meal_night_needs_entitlement_and_after_2000():
    assert rules.is_meal_night(time(20, 30), HOURS) is True
    assert rules.is_meal_night(time(20, 0), HOURS) is False
    assert rules.is_meal_night(time(20, 30), rules.WorkHours(time(8, 0), time(17, 0), False)) is False


def test_absent_status_clears_times_and_overtime():
    f = rules.compute_fields("C", time(8, 0), time(19, 0), HOURS)
    assert (f.arrive_time, f.return_time, f.late_minutes, f.overtime_minutes, f.arrival_status) == (None, None, 0, 0, None)


# ── absen mandiri ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_clock_in_uses_server_time_and_flags_late(monkeypatch):
    s = make_store(monkeypatch, now=datetime(2026, 12, 7, 8, 10, 42))
    data, code = await service.clock(viewer_user_id="staff1", body=ClockBody(clock_type="IN"), scope_branch=None)
    assert code == 201
    assert data["arrive_time"] == "08:10" and data["attendance_date"] == "2026-12-07"
    row = s.rows[data["attendance_id"]]
    assert row["arrival_status"] == "TT" and row["late_minutes"] == 10 and row["attendance_status"] == "H"
    assert ("insert", data["attendance_id"]) in s.writes


@pytest.mark.asyncio
async def test_clock_in_twice_is_rejected_without_second_write(monkeypatch):
    s = make_store(monkeypatch)
    await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="IN"), scope_branch=None)
    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="IN"), scope_branch=None)
    assert err_code(ei.value) == "ALREADY_CLOCKED_IN"
    assert len([w for w in s.writes if w[0] == "insert"]) == 1


@pytest.mark.asyncio
async def test_clock_out_requires_clock_in_then_records_overtime_once(monkeypatch):
    s = make_store(monkeypatch, now=datetime(2026, 12, 7, 18, 30, 0))
    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="OUT"), scope_branch=None)
    assert err_code(ei.value) == "CLOCK_IN_REQUIRED"

    s.add_row(emp="E1", day=TODAY, arrive=time(8, 0))
    data, code = await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="OUT"), scope_branch=None)
    assert code == 200 and data["return_time"] == "18:30" and data["work_hours"] == 10.5
    row = next(r for r in s.rows.values() if r["employee_id"] == "E1")
    assert row["overtime_hours"] == 1.5

    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="OUT"), scope_branch=None)
    assert err_code(ei.value) == "ALREADY_CLOCKED_OUT"


@pytest.mark.asyncio
async def test_clock_in_refused_over_existing_leave_row_no_overwrite(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E1", day=TODAY, status="C")
    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="STAFF1", body=ClockBody(clock_type="IN"), scope_branch=None)
    assert err_code(ei.value) == "ATTENDANCE_EXISTS"
    assert s.rows[aid]["attendance_status"] == "C" and s.writes == []


@pytest.mark.asyncio
async def test_clock_unlinked_user_gets_explicit_403(monkeypatch):
    make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="NOBODY", body=ClockBody(clock_type="IN"), scope_branch=None)
    assert ei.value.status == 403 and err_code(ei.value) == "EMPLOYEE_NOT_LINKED"


@pytest.mark.asyncio
async def test_clock_out_of_branch_scope_is_404(monkeypatch):
    s = make_store(monkeypatch)
    s.add_employee("E5", branch="002", name="Roni", login="STAFF5")
    with pytest.raises(HrError) as ei:
        await service.clock(viewer_user_id="STAFF5", body=ClockBody(clock_type="IN"), scope_branch="001")
    assert ei.value.status == 404 and s.writes == []


@pytest.mark.asyncio
async def test_today_is_locked_to_session_employee(monkeypatch):
    s = make_store(monkeypatch)
    s.add_row(emp="E2", day=TODAY, arrive=time(8, 0))
    data = await service.today(viewer_user_id="STAFF1")
    assert data["attendance_id"] is None and data["can_clock_in"] is True


# ── absensi manual HRD ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_manual_requires_hr_role_and_writes_nothing_for_staff(monkeypatch):
    s = make_store(monkeypatch)
    body = ManualBody(employee_id="E2", attendance_date=date(2026, 12, 1), attendance_status="A")
    with pytest.raises(HrError) as ei:
        await service.create_manual(body=body, actor_id="STAFF1", is_hr_admin=False, scope_branch=None)
    assert ei.value.status == 403 and s.writes == []


@pytest.mark.asyncio
async def test_manual_computes_late_server_side_and_rejects_duplicate_day(monkeypatch):
    s = make_store(monkeypatch)
    body = ManualBody(employee_id="E2", attendance_date=date(2026, 12, 1), attendance_status="H",
                      arrive_time="08:30", return_time="17:00")
    res = await service.create_manual(body=body, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    row = s.rows[res["attendance_id"]]
    assert row["late_minutes"] == 30 and row["arrival_status"] == "TT"
    with pytest.raises(HrError) as ei:
        await service.create_manual(body=body, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert err_code(ei.value) == "ATTENDANCE_EXISTS"
    assert len([w for w in s.writes if w[0] == "insert"]) == 1


@pytest.mark.asyncio
async def test_manual_rejects_future_date_and_unknown_symbol(monkeypatch):
    make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.create_manual(
            body=ManualBody(employee_id="E2", attendance_date=date(2026, 12, 8), attendance_status="H"),
            actor_id="HRD1", is_hr_admin=True, scope_branch=None)
    assert ei.value.status == 422
    with pytest.raises(HrError) as ei:
        await service.create_manual(
            body=ManualBody(employee_id="E2", attendance_date=date(2026, 12, 1), attendance_status="H",
                            attendance_symbol="ZZ"),
            actor_id="HRD1", is_hr_admin=True, scope_branch=None)
    assert ei.value.status == 422


@pytest.mark.asyncio
async def test_manual_out_of_scope_employee_is_404(monkeypatch):
    s = make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.create_manual(
            body=ManualBody(employee_id="E3", attendance_date=date(2026, 12, 1), attendance_status="H"),
            actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert ei.value.status == 404 and s.writes == []


@pytest.mark.asyncio
async def test_update_recomputes_fields_and_keeps_employee_and_date(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E2", day=date(2026, 12, 1), arrive=time(8, 0), ret=time(17, 0))
    await service.update_attendance(aid, body=UpdateBody(attendance_status="H", arrive_time="08:45",
                                                         return_time="18:00"),
                                    actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    row = s.rows[aid]
    assert row["employee_id"] == "E2" and row["_day"] == date(2026, 12, 1)
    assert row["late_minutes"] == 45 and row["overtime_hours"] == 1.0


@pytest.mark.asyncio
async def test_update_out_of_scope_is_404_and_no_write(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E3", day=date(2026, 12, 1), arrive=time(8, 0))
    with pytest.raises(HrError) as ei:
        await service.update_attendance(aid, body=UpdateBody(attendance_status="A"),
                                        actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert ei.value.status == 404 and s.writes == []


# ── daftar, detail, IDOR, masking ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_staff_list_is_forced_to_own_rows(monkeypatch):
    s = make_store(monkeypatch)
    s.add_row(emp="E1", day=TODAY, arrive=time(8, 0))
    s.add_row(emp="E2", day=TODAY, arrive=time(8, 0))
    own = await service.list_attendance(date_from=TODAY, date_to=TODAY, employee_id=None, status=None, page=1,
                                        page_size=25, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    assert {r["employee_id"] for r in own["rows"]} == {"E1"}
    other = await service.list_attendance(date_from=TODAY, date_to=TODAY, employee_id="E2", status=None, page=1,
                                          page_size=25, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    assert other["rows"] == [] and other["pagination"]["total"] == 0


@pytest.mark.asyncio
async def test_hr_list_respects_branch_scope(monkeypatch):
    s = make_store(monkeypatch)
    s.add_row(emp="E1", day=TODAY, arrive=time(8, 0))
    s.add_row(emp="E3", day=TODAY, arrive=time(8, 0))
    res = await service.list_attendance(date_from=TODAY, date_to=TODAY, employee_id=None, status=None, page=1,
                                        page_size=25, is_hr_admin=True, viewer_user_id="HRD1", scope_branch="002")
    assert {r["employee_id"] for r in res["rows"]} == {"E3"}


@pytest.mark.asyncio
async def test_staff_detail_of_other_employee_is_404_same_as_missing_id(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E2", day=TODAY, arrive=time(8, 0))
    with pytest.raises(HrError) as other:
        await service.get_attendance(aid, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    with pytest.raises(HrError) as missing:
        await service.get_attendance(999999, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    assert other.value.status == missing.value.status == 404
    assert other.value.message == missing.value.message


@pytest.mark.asyncio
async def test_unlinked_staff_gets_403_before_any_row_lookup(monkeypatch):
    s = make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.get_attendance(999999, is_hr_admin=False, viewer_user_id="NOBODY", scope_branch=None)
    assert err_code(ei.value) == "EMPLOYEE_NOT_LINKED"
    assert not any(r.startswith("get_attendance_detail") for r in s.reads)


@pytest.mark.asyncio
async def test_hr_detail_out_of_branch_scope_is_404(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E3", day=TODAY, arrive=time(8, 0))
    with pytest.raises(HrError) as ei:
        await service.get_attendance(aid, is_hr_admin=True, viewer_user_id="HRD1", scope_branch="001")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_detail_hides_hr_notes_from_staff(monkeypatch):
    s = make_store(monkeypatch)
    aid = s.add_row(emp="E1", day=TODAY, arrive=time(8, 0))
    own = await service.get_attendance(aid, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    assert "notes" not in own
    hr = await service.get_attendance(aid, is_hr_admin=True, viewer_user_id="HRD1", scope_branch=None)
    assert "notes" in hr


NOMINAL_KEY = re.compile(r"salary|gaji|nominal|tunj|lembur_rp|makan|amount|rupiah|upah|transport|allowance", re.I)


@pytest.mark.asyncio
async def test_no_nominal_rupiah_in_list_or_summary(monkeypatch):
    s = make_store(monkeypatch, lembur1=12500.0)
    s.add_row(emp="E1", day=TODAY, arrive=time(8, 0), ret=time(21, 0))
    res = await service.list_attendance(date_from=TODAY, date_to=TODAY, employee_id=None, status=None, page=1,
                                        page_size=25, is_hr_admin=True, viewer_user_id="HRD1", scope_branch=None)
    keys = set()
    for block in (res["rows"], res["summary_by_employee"]):
        for item in block:
            keys |= set(item)
    assert not [k for k in keys if NOMINAL_KEY.search(k)]
    assert "12500" not in repr(res)
    assert res["summary_by_employee"][0]["meal_night_days"] == 1


@pytest.mark.asyncio
async def test_meal_night_days_zero_when_meal_not_entitled(monkeypatch):
    s = make_store(monkeypatch, lembur1=0)
    s.add_row(emp="E1", day=TODAY, arrive=time(8, 0), ret=time(21, 0))
    res = await service.list_attendance(date_from=TODAY, date_to=TODAY, employee_id=None, status=None, page=1,
                                        page_size=25, is_hr_admin=True, viewer_user_id="HRD1", scope_branch=None)
    assert res["summary_by_employee"][0]["meal_night_days"] == 0


@pytest.mark.asyncio
async def test_list_rejects_inverted_or_too_long_range(monkeypatch):
    make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.list_attendance(date_from=TODAY, date_to=date(2026, 12, 1), employee_id=None, status=None,
                                      page=1, page_size=25, is_hr_admin=True, viewer_user_id="HRD1", scope_branch=None)
    assert ei.value.status == 422
    with pytest.raises(HrError):
        await service.list_attendance(date_from=date(2025, 1, 1), date_to=TODAY, employee_id=None, status=None,
                                      page=1, page_size=25, is_hr_admin=True, viewer_user_id="HRD1", scope_branch=None)


# ── lookup ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_employee_lookup_staff_sees_only_self_and_hr_sees_scope(monkeypatch):
    make_store(monkeypatch)
    me = await service.lookup_employees(search=None, is_hr_admin=False, viewer_user_id="STAFF1", scope_branch=None)
    assert [r["employee_id"] for r in me] == ["E1"]
    hr = await service.lookup_employees(search=None, is_hr_admin=True, viewer_user_id="HRD1", scope_branch="002")
    assert [r["employee_id"] for r in hr] == ["E3"]


@pytest.mark.asyncio
async def test_symbol_lookup_is_global_master(monkeypatch):
    make_store(monkeypatch)
    syms = await service.lookup_symbols()
    assert {"symbol", "description", "attendance_status"} <= set(syms[0])


# ── import preview & commit ─────────────────────────────────────────────────

def _entry(day: str, arrive: str | None = "08:00", ret: str | None = "17:00", symbol: str = "H") -> dict:
    return {"attendance_date": day, "attendance_status": "H", "attendance_symbol": symbol, "arrival_status": "NO",
            "arrive_time": arrive, "return_time": ret, "late_minutes": 0, "overtime_minutes": 0, "line": 12}


def _sheet_bytes(nip: str, rows: list[tuple]) -> bytes:
    """xlsx sintetis: B7 = NIP, data mulai baris 12 (A tanggal, B datang, E pulang, L simbol)."""
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B7"] = nip
    for i, (day, arrive, ret, sym) in enumerate(rows):
        r = 12 + i
        ws.cell(row=r, column=1, value=day)
        ws.cell(row=r, column=2, value=arrive)
        ws.cell(row=r, column=5, value=ret)
        ws.cell(row=r, column=12, value=sym)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def _preview(data: bytes, *, user: str = "HRD1", scope: str | None = "001"):
    return await service.import_preview(data, "xlsx", actor_id=user, is_hr_admin=True, scope_branch=scope)


@pytest.mark.asyncio
async def test_preview_classifies_rows_and_stores_only_valid_payload(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    data = _sheet_bytes("1234", [
        ("01/12/2026", "08:20", "17:30", "H"),       # valid, telat 20, lembur 30
        ("02/12/2026", "08:00", "17:00", "H"),       # valid
        ("03/12/2026", "08:00", "17:00", "ZZ"),      # simbol tidak valid
        ("20/12/2026", "08:00", "17:00", "H"),       # masa depan
        ("01/12/2026", "08:00", "17:00", "H"),       # duplikat di file
    ])
    res = await _preview(data)
    assert res["employee"]["employee_id"] == "E2"
    assert res["summary"] == {"total_rows": 5, "valid_rows": 2, "invalid_rows": 3}
    reasons = [r["reason"] for r in res["invalid_rows"]]
    assert reasons == ["SIMBOL_TIDAK_VALID", "TANGGAL_MASA_DEPAN", "DUPLIKAT_DI_FILE"]
    token = res["preview_token"]
    assert uuid.UUID(token)
    stored = s.previews[token]["payload"]
    assert stored[0]["late_minutes"] == 20 and stored[0]["overtime_minutes"] == 30
    assert all(e["attendance_status"] == "H" for e in stored)


@pytest.mark.asyncio
async def test_preview_flags_existing_attendance_and_writes_nothing_without_valid_rows(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    s.add_row(emp="E2", day=date(2026, 12, 1), status="H")
    res = await _preview(_sheet_bytes("1234", [("01/12/2026", "08:00", "17:00", "H")]))
    assert res["invalid_rows"][0]["reason"] == "SUDAH_ADA"
    assert res["preview_token"] is None and s.previews == {}


@pytest.mark.asyncio
async def test_preview_nip_outside_branch_scope_is_rejected(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E1"]["nip"] = "7777"  # cabang 001
    with pytest.raises(HrError) as ei:
        await _preview(_sheet_bytes("7777", [("01/12/2026", "08:00", "17:00", "H")]), scope="002")
    assert ei.value.status == 422 and s.previews == {}


@pytest.mark.asyncio
async def test_preview_forbidden_for_staff(monkeypatch):
    make_store(monkeypatch)
    with pytest.raises(HrError) as ei:
        await service.import_preview(b"x", "xlsx", actor_id="STAFF1", is_hr_admin=False, scope_branch=None)
    assert ei.value.status == 403


@pytest.mark.asyncio
async def test_commit_inserts_valid_rows_skips_day_taken_meanwhile_and_never_updates(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    res = await _preview(_sheet_bytes("1234", [("01/12/2026", "08:00", "17:00", "H"),
                                               ("02/12/2026", "08:00", "17:00", "H")]))
    s.add_row(emp="E2", day=date(2026, 12, 2), status="C")  # diisi cuti sebelum commit
    out = await service.import_commit(token=uuid.UUID(res["preview_token"]), actor_id="HRD1",
                                      is_hr_admin=True, scope_branch="001")
    assert out["succeeded_count"] == 1 and out["failed_count"] == 1
    assert out["failed"][0]["reason"] == "SUDAH_ADA"
    assert not [w for w in s.writes if w[0] == "update"]
    assert s.rows[next(r["attendance_id"] for r in s.rows.values() if r["_day"] == date(2026, 12, 2))]["attendance_status"] == "C"


@pytest.mark.asyncio
async def test_commit_token_is_single_use(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    res = await _preview(_sheet_bytes("1234", [("01/12/2026", "08:00", "17:00", "H")]))
    tok = uuid.UUID(res["preview_token"])
    await service.import_commit(token=tok, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    with pytest.raises(HrError) as ei:
        await service.import_commit(token=tok, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert ei.value.status == 409 and err_code(ei.value) == "PREVIEW_INVALID"


@pytest.mark.asyncio
async def test_commit_rejects_other_user_without_consuming_token(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    res = await _preview(_sheet_bytes("1234", [("01/12/2026", "08:00", "17:00", "H")]))
    tok = uuid.UUID(res["preview_token"])
    with pytest.raises(HrError) as ei:
        await service.import_commit(token=tok, actor_id="OTHER", is_hr_admin=True, scope_branch="001")
    assert err_code(ei.value) == "PREVIEW_INVALID"
    assert s.previews[str(tok)]["consumed"] is False
    out = await service.import_commit(token=tok, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert out["succeeded_count"] == 1


@pytest.mark.asyncio
async def test_commit_rejects_expired_token_and_scope_change(monkeypatch):
    s = make_store(monkeypatch)
    s.employees["E2"]["nip"] = "1234"
    res = await _preview(_sheet_bytes("1234", [("01/12/2026", "08:00", "17:00", "H")]))
    tok = uuid.UUID(res["preview_token"])
    with pytest.raises(HrError):
        await service.import_commit(token=tok, actor_id="HRD1", is_hr_admin=True, scope_branch="002")
    s.previews[str(tok)]["expired"] = True
    with pytest.raises(HrError) as ei:
        await service.import_commit(token=tok, actor_id="HRD1", is_hr_admin=True, scope_branch="001")
    assert err_code(ei.value) == "PREVIEW_INVALID"
    assert [w for w in s.writes if w[0] == "insert"] == []


