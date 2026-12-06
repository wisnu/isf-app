"""Pemeriksaan SQL kehadiran: tanpa `::`, parameter `$n`, scope cabang di list/detail/summary, ON CONFLICT
DO NOTHING (tanpa upsert), dan klaim token preview (user + cabang + belum dipakai + belum kedaluwarsa)."""

from __future__ import annotations

import re
import uuid
from datetime import date
from pathlib import Path

import pytest

from app.modules.hr.attendance import repo

ATT_DIR = Path(__file__).resolve().parents[2] / "app" / "modules" / "hr" / "attendance"


class Capture:
    def __init__(self, rows=None):
        self.calls: list[tuple[str, tuple]] = []
        self.rows = rows

    async def fetch_all(self, sql, *args, conn=None):
        self.calls.append((sql, args))
        return self.rows or []

    async def fetch_one(self, sql, *args, conn=None):
        self.calls.append((sql, args))
        if self.rows is not None:
            return self.rows[0] if self.rows else None
        if "COUNT(*)" in sql:
            return {"cnt": 0}
        return {"cnt": 0, "cur": 0, "val": 1}

    async def execute(self, sql, *args, conn=None):
        self.calls.append((sql, args))


@pytest.fixture
def cap(monkeypatch):
    c = Capture()
    monkeypatch.setattr(repo, "fetch_all", c.fetch_all)
    monkeypatch.setattr(repo, "fetch_one", c.fetch_one)
    monkeypatch.setattr(repo, "execute", c.execute)
    return c


def test_no_double_colon_cast_in_attendance_package():
    for path in ATT_DIR.glob("*.py"):
        assert "::" not in path.read_text(encoding="utf-8"), path.name


def test_no_select_star_in_attendance_package():
    for path in ATT_DIR.glob("*.py"):
        assert not re.search(r"SELECT\s+\*", path.read_text(encoding="utf-8")), path.name


def test_only_on_conflict_do_nothing_is_used_for_attendance_insert():
    text = (ATT_DIR / "repo.py").read_text(encoding="utf-8")
    assert "ON CONFLICT (employeeid, CAST(attendancedate AS DATE)) DO NOTHING" in text
    assert "DO UPDATE" not in text


@pytest.mark.asyncio
async def test_list_applies_branch_scope_on_individu_and_parameters_only(cap):
    await repo.list_attendance(date_from=date(2026, 12, 1), date_to=date(2026, 12, 7), employee_id="E1",
                               status="H", scope_branch="001", page=1, page_size=25)
    sql, args = cap.calls[0]
    assert "i.branchcode = $" in sql and "JOIN personalia.individu i" in sql
    assert "001" in args and "E1" in args
    assert "001" not in sql and "E1" not in sql


@pytest.mark.asyncio
async def test_detail_and_lock_apply_branch_scope(cap):
    await repo.get_attendance_detail(5, "002", for_update=True)
    sql, args = cap.calls[-1]
    assert "i.branchcode = $2" in sql and "FOR UPDATE OF a" in sql and args == (5, "002")
    await repo.get_attendance_detail(5, "002", employee_id="E1")
    sql, args = cap.calls[-1]
    assert "a.employeeid = $2" in sql and "i.branchcode = $3" in sql and args == (5, "E1", "002")
    await repo.lock_employee_for_attendance(object(), "E1", "001")
    sql, args = cap.calls[-1]
    assert "i.branchcode = $2" in sql and "FOR UPDATE OF e" in sql


@pytest.mark.asyncio
async def test_summary_has_branch_filter_and_meal_cutoff_as_parameter(cap):
    await repo.summary_by_employee(date_from=date(2026, 12, 1), date_to=date(2026, 12, 7), employee_id=None,
                                   status=None, scope_branch="001", limit=500)
    sql, args = cap.calls[-1]
    assert "i.branchcode = $" in sql and "a.returntime > $" in sql
    assert "20:00" not in sql


@pytest.mark.asyncio
async def test_claim_preview_checks_user_branch_consumed_and_expiry(cap):
    cap.rows = [{"employee_id": "E1", "payload": "[]"}]
    tok = uuid.uuid4()
    await repo.claim_preview(object(), tok, "HRD1", "001")
    sql, args = cap.calls[-1]
    for fragment in ("preview_token = $1", "user_id = $2", "branch_scope = $3",
                     "consumed_at IS NULL", "expires_at > now()", "SET consumed_at = now()"):
        assert fragment in sql, fragment
    assert args == (tok, "HRD1", "001")


@pytest.mark.asyncio
async def test_preview_insert_stores_branch_scope_column_name(cap):
    await repo.insert_preview(uuid.uuid4(), "HRD1", None, "E1", [{"a": 1}])
    insert_sql = [c for c in cap.calls if "INSERT INTO personalia.attendance_import_preview" in c[0]][0][0]
    assert "branch_scope" in insert_sql and "CAST($5 AS JSONB)" in insert_sql
    assert "now() + INTERVAL" in insert_sql


@pytest.mark.asyncio
async def test_attendance_id_comes_from_sequence_under_advisory_lock(cap):
    await repo.next_attendance_id(object())
    joined = " ".join(c[0] for c in cap.calls)
    assert "pg_advisory_xact_lock" in joined and "nextval('personalia.seq_attendance')" in joined


@pytest.mark.asyncio
async def test_work_hours_query_reads_only_three_parameters(cap):
    cap.rows = [
        {"code": "BEGINTIME", "numeric_value": None, "text_value": "08.00"},
        {"code": "ENDTIME", "numeric_value": None, "text_value": "17.00"},
        {"code": "Lembur1", "numeric_value": 12500.0, "text_value": None},
    ]
    hours = await repo.get_work_hours()
    sql, _ = cap.calls[-1]
    assert "kode_parameter IN ('BEGINTIME', 'ENDTIME', 'Lembur1')" in sql
    assert hours.meal_entitled is True
    assert hours.begin.hour == 8 and hours.end.hour == 17
