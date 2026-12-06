"""Store in-memori untuk tests kehadiran: meniru kontrak `app.modules.hr.attendance.repo` (tanpa DB).

Semantik scope cabang, duplikasi (ON CONFLICT DO NOTHING), guard `returntime IS NULL`, klaim token
(user + cabang + belum dipakai + belum kedaluwarsa) dan pencatatan tulis (`writes`) dibuat sama dengan SQL.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, time
from typing import Any

from app.modules.hr import access
from app.modules.hr.attendance import repo, rules, service
from app.modules.hr.errors import conflict, not_found

_DAY_STATUS_CODES = ("H", "I", "S", "A", "C", "T")


class AttendanceStore:
    def __init__(self, *, now: datetime = datetime(2026, 12, 7, 8, 10, 0), lembur1: float = 12500.0) -> None:
        self.now = now
        self.lembur1 = lembur1
        self.employees: dict[str, dict] = {}
        self.logins: dict[str, str] = {}
        self.rows: dict[int, dict] = {}
        self.symbols = [
            {"symbol": "H", "description": "Hadir", "attendance_status": "H"},
            {"symbol": "I", "description": "Izin", "attendance_status": "I"},
            {"symbol": "C", "description": "Cuti", "attendance_status": "C"},
            {"symbol": "S", "description": "Sakit", "attendance_status": "S"},
            {"symbol": "A", "description": "Tanpa Keterangan", "attendance_status": "A"},
        ]
        self.previews: dict[str, dict] = {}
        self.writes: list[tuple[str, Any]] = []
        self.reads: list[str] = []
        self.seq = 7339

    # ── seed ──
    def add_employee(self, emp: str, *, branch: str = "001", name: str | None = None, nip: str | None = None,
                     login: str | None = None, active: str = "T") -> None:
        self.employees[emp] = {"employee_id": emp, "branch": branch, "full_name": name or emp,
                               "nip": nip or f"NIP{emp}", "active": active}
        if login:
            self.logins[login.upper()] = emp

    def add_row(self, *, emp: str, day: date, status: str = "H", arrive: time | None = None,
                ret: time | None = None, symbol: str | None = None) -> int:
        self.seq += 1
        aid = self.seq
        self.rows[aid] = {
            "attendance_id": aid, "employee_id": emp, "attendance_date": day.isoformat(),
            "_day": day, "attendance_status": status, "arrival_status": None, "arrive_time": arrive,
            "return_time": ret, "attendance_symbol": symbol, "late_minutes": 0, "overtime_hours": 0.0,
            "notes": "seed",
        }
        return aid

    def _hours(self) -> rules.WorkHours:
        return rules.WorkHours(begin=time(8, 0), end=time(17, 0), meal_entitled=self.lembur1 > 0)

    def _branch_ok(self, emp: str, scope: str | None) -> bool:
        return scope is None or self.employees[emp]["branch"] == scope

    def _public(self, row: dict) -> dict:
        out = {k: v for k, v in row.items() if not k.startswith("_")}
        out["branch_code"] = self.employees[row["employee_id"]]["branch"]
        out["full_name"] = self.employees[row["employee_id"]]["full_name"]
        out["work_unit_name"] = "UNIT"
        out["position_name"] = "POS"
        return out

    # ── patch ──
    def install(self, monkeypatch) -> "AttendanceStore":
        s = self

        async def now_ts(conn=None):
            return s.now

        async def get_work_hours(conn=None):
            return s._hours()

        async def get_symbols(conn=None):
            return list(s.symbols)

        async def find_employee_by_nip(nip, scope_branch):
            s.reads.append("find_employee_by_nip")
            return [{"employee_id": e, "full_name": v["full_name"]} for e, v in s.employees.items()
                    if v["nip"] == nip and s._branch_ok(e, scope_branch)]

        async def list_employee_lookup(*, search, scope_branch, self_employee, limit):
            out = []
            for e, v in s.employees.items():
                if v["active"] != "T" or not s._branch_ok(e, scope_branch):
                    continue
                if self_employee and e != self_employee:
                    continue
                if search and search.lower() not in (e + v["full_name"]).lower():
                    continue
                out.append({"employee_id": e, "full_name": v["full_name"], "position_name": "POS",
                            "work_unit_name": "UNIT", "branch_code": v["branch"]})
            return out[:limit]

        async def get_attendance_on_date(emp, on, conn=None, for_update=False):
            s.reads.append("get_attendance_on_date")
            for r in s.rows.values():
                if r["employee_id"] == emp and r["_day"] == on:
                    return {k: v for k, v in s._public(r).items() if k in (
                        "attendance_id", "employee_id", "attendance_date", "attendance_status",
                        "arrival_status", "attendance_symbol", "arrive_time", "return_time")}
            return None

        async def get_attendance_detail(attendance_id, scope_branch, *, employee_id=None, conn=None,
                                        for_update=False):
            s.reads.append(f"get_attendance_detail:{attendance_id}")
            r = s.rows.get(attendance_id)
            if r is None or not s._branch_ok(r["employee_id"], scope_branch) \
                    or (employee_id is not None and r["employee_id"] != employee_id):
                return None
            return s._public(r)

        def _filtered(date_from, date_to, employee_id, status, scope_branch):
            out = []
            for r in s.rows.values():
                if not (date_from <= r["_day"] <= date_to):
                    continue
                if employee_id and r["employee_id"] != employee_id:
                    continue
                if status and r["attendance_status"] != status:
                    continue
                if not s._branch_ok(r["employee_id"], scope_branch):
                    continue
                out.append(r)
            return out

        async def list_attendance(*, date_from, date_to, employee_id, status, scope_branch, page, page_size):
            s.reads.append("list_attendance")
            rows = _filtered(date_from, date_to, employee_id, status, scope_branch)
            rows.sort(key=lambda r: (r["_day"], r["employee_id"]), reverse=True)
            start = (page - 1) * page_size
            return [s._public(r) for r in rows[start:start + page_size]], len(rows)

        async def summary_by_employee(*, date_from, date_to, employee_id, status, scope_branch, limit):
            s.reads.append("summary_by_employee")
            agg: dict[str, dict] = {}
            for r in _filtered(date_from, date_to, employee_id, status, scope_branch):
                a = agg.setdefault(r["employee_id"], {
                    "employee_id": r["employee_id"], "full_name": s.employees[r["employee_id"]]["full_name"],
                    "total_days": 0, "present_count": 0, "leave_count": 0, "permit_count": 0, "sick_count": 0,
                    "absent_count": 0, "ineffective_count": 0, "late_days": 0, "late_minutes_total": 0,
                    "overtime_hours_total": 0.0, "meal_night_days": 0,
                })
                a["total_days"] += 1
                key = {"H": "present_count", "C": "leave_count", "I": "permit_count", "S": "sick_count",
                       "A": "absent_count", "T": "ineffective_count"}[r["attendance_status"]]
                a[key] += 1
                if r["late_minutes"] > 0:
                    a["late_days"] += 1
                a["late_minutes_total"] += r["late_minutes"]
                a["overtime_hours_total"] += r["overtime_hours"]
                if r["return_time"] and r["return_time"] > time(20, 0):
                    a["meal_night_days"] += 1
            return list(agg.values())[:limit]

        async def existing_attendance_dates(emp, a, b):
            return {r["_day"].isoformat() for r in s.rows.values()
                    if r["employee_id"] == emp and a <= r["_day"] <= b}

        async def next_attendance_id(conn):
            s.seq += 1
            return s.seq

        async def insert_attendance(conn, attendance_id, emp, w):
            if any(r["employee_id"] == emp and r["_day"] == w.attendance_date for r in s.rows.values()):
                return None  # ON CONFLICT (employeeid, date) DO NOTHING
            s.rows[attendance_id] = {
                "attendance_id": attendance_id, "employee_id": emp, "_day": w.attendance_date,
                "attendance_date": w.attendance_date.isoformat(), "attendance_status": w.attendance_status,
                "arrival_status": w.arrival_status, "arrive_time": w.arrive_time, "return_time": w.return_time,
                "attendance_symbol": w.symbol, "late_minutes": w.late_minutes,
                "overtime_hours": rules.minutes_to_hours(w.overtime_minutes), "notes": w.notes,
            }
            s.writes.append(("insert", attendance_id))
            return attendance_id

        async def update_attendance(conn, attendance_id, w):
            r = s.rows[attendance_id]
            r.update(attendance_status=w.attendance_status, arrival_status=w.arrival_status,
                     arrive_time=w.arrive_time, return_time=w.return_time, late_minutes=w.late_minutes,
                     overtime_hours=rules.minutes_to_hours(w.overtime_minutes), attendance_symbol=w.symbol,
                     notes=w.notes)
            s.writes.append(("update", attendance_id))

        async def set_clock_out(conn, attendance_id, return_time, overtime_minutes, actor):
            r = s.rows[attendance_id]
            if r["return_time"] is not None:
                return False
            r["return_time"] = return_time
            r["overtime_hours"] = rules.minutes_to_hours(overtime_minutes)
            s.writes.append(("clock_out", attendance_id))
            return True

        async def insert_preview(token, user_id, scope_branch, employee_id, payload):
            s.previews[str(token)] = {"user_id": user_id, "scope": scope_branch or "", "employee_id": employee_id,
                                      "payload": payload, "consumed": False, "expired": False}
            s.writes.append(("preview", str(token)))

        async def claim_preview(conn, token, user_id, scope_branch):
            p = s.previews.get(str(token))
            if not p or p["user_id"] != user_id or p["scope"] != (scope_branch or "") \
                    or p["consumed"] or p["expired"]:
                return None
            p["consumed"] = True
            return {"employee_id": p["employee_id"], "payload": p["payload"]}

        async def lock_employee(conn, employee_id, scope_branch, *, require_active=True):
            e = s.employees.get(employee_id)
            if e is None or not s._branch_ok(employee_id, scope_branch):
                raise not_found("Karyawan tidak ditemukan.")
            if require_active and e["active"] != "T":
                raise conflict("EMPLOYEE_INACTIVE", "Karyawan tidak aktif.")
            return e

        async def resolve_viewer_employee(viewer_user_id, conn=None):
            return s.logins.get((viewer_user_id or "").strip().upper())

        @asynccontextmanager
        async def transaction():
            yield object()

        for name, fn in {
            "now_ts": now_ts, "get_work_hours": get_work_hours, "get_symbols": get_symbols,
            "find_employee_by_nip": find_employee_by_nip, "list_employee_lookup": list_employee_lookup,
            "get_attendance_on_date": get_attendance_on_date, "get_attendance_detail": get_attendance_detail,
            "list_attendance": list_attendance, "summary_by_employee": summary_by_employee,
            "existing_attendance_dates": existing_attendance_dates, "next_attendance_id": next_attendance_id,
            "insert_attendance": insert_attendance, "update_attendance": update_attendance,
            "set_clock_out": set_clock_out, "insert_preview": insert_preview, "claim_preview": claim_preview,
        }.items():
            monkeypatch.setattr(repo, name, fn)
        monkeypatch.setattr(service, "lock_employee", lock_employee)
        monkeypatch.setattr(service, "transaction", transaction)
        monkeypatch.setattr(access, "resolve_viewer_employee", resolve_viewer_employee)
        return self
