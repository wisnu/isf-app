"""Store in-memori untuk tests cuti kerja: meniru kontrak `app.modules.hr.leave.repo` (tanpa DB).

- `transaction()` memegang lock global (meniru serialisasi FOR UPDATE) dan ROLLBACK snapshot bila exception.
- Semua fungsi repo yang dipakai service tersedia dengan nama & signature yang sama.
"""

from __future__ import annotations

import asyncio
import copy
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

from app.modules.hr.errors import HrError, conflict, not_found

_STAGE = {
    "pending_review": lambda o: o["applicationstatus"] == "B" and o["offworkstatus"] == "B",
    "pending_activation": lambda o: o["applicationstatus"] == "S" and o["offworkstatus"] == "B",
    "history": lambda o: (o["applicationstatus"] == "S" and o["offworkstatus"] in ("A", "K"))
    or o["applicationstatus"] == "T",
    "mine": lambda o: True,
}


class LeaveStore:
    def __init__(self) -> None:
        self.employees: dict[str, dict] = {}   # id → branch, supervisor, active, entry, name
        self.logins: dict[str, str] = {}       # LOGIN → employee id
        self.quotas: dict[str, dict] = {}      # employee id → plafond
        self.offwork: dict[int, dict] = {}     # offworkid → header (+ "subtype")
        self.attendance: dict[tuple[str, date], dict] = {}
        self.rollover_log: set[tuple[str, str]] = set()
        self.counters = {"offwork": 100, "attendance": 5000}
        self.tx_lock = asyncio.Lock()
        self.reads: list[str] = []

    # ── seed helpers ──
    def add_employee(self, emp: str, *, branch: str = "001", supervisor: str | None = None,
                     active: str = "T", entry: date = date(2020, 1, 1), login: str | None = None,
                     name: str | None = None) -> None:
        self.employees[emp] = {"branch": branch, "supervisor": supervisor, "active": active,
                               "entry": entry, "name": name or emp}
        if login:
            self.logins[login.upper()] = emp

    def add_quota(self, emp: str, *, year: str = "2026", prev: int = 0, cur: int = 12) -> None:
        self.quotas[emp] = {"current_year": year, "prev": prev, "cur": cur, "prev_taken": "F",
                            "prev_date": None, "cur_taken": "F", "cur_date": None, "cb": "T",
                            "allowance": "50", "cb_begin": None}

    def add_request(self, oid: int, *, emp: str, ap: str = "B", os_: str = "B", lt: str = "R",
                    begin: date = date(2026, 12, 14), end: date = date(2026, 12, 18), requested_by: str = "STAFFU",
                    reviewed_by: str | None = None, days: int | None = None, sub: dict | None = None) -> None:
        if days is None:
            days = sum(1 for i in range((end - begin).days + 1)
                       if (begin.toordinal() + i - 1) % 7 < 5)  # ordinal 1 = Senin
        subtype = sub or ({"offwork_year": "2026", "is_allowance_taken": "F", "note": None} if lt == "R"
                          else {"permit_description": 0, "description": None} if lt == "P"
                          else {"maternity_type": "M", "children": 0, "estimate_date": None})
        self.offwork[oid] = {"offwork_id": oid, "employee_id": emp, "applicationstatus": ap,
                             "offworkstatus": os_, "offworktype": lt, "offwork_begin": begin, "offwork_end": end,
                             "interval_day": days, "requested_by": requested_by, "reviewed_by": reviewed_by,
                             "address": "Jl. Contoh 1", "rejection_reason": None, "subtype": subtype,
                             "application_date": date(2026, 12, 1)}

    def state(self) -> dict:
        return copy.deepcopy({k: getattr(self, k) for k in (
            "employees", "logins", "quotas", "offwork", "attendance", "rollover_log", "counters")})

    def restore(self, snap: dict) -> None:
        for k, v in snap.items():
            setattr(self, k, v)

    # ── transaction & lock ──
    @asynccontextmanager
    async def transaction(self):
        async with self.tx_lock:
            snap = self.state()
            try:
                yield object()
            except BaseException:
                self.restore(snap)  # ROLLBACK
                raise

    def _in_scope(self, emp: str, scope: str | None) -> bool:
        e = self.employees.get(emp)
        return e is not None and (not scope or e["branch"] == scope)

    # ── service-level helpers (dipatch ke service.*) ──
    async def resolve_viewer_employee(self, login: str | None, conn: Any = None) -> str | None:
        return self.logins.get((login or "").strip().upper())

    async def lock_employee(self, conn, emp: str, scope: str | None, *, require_active: bool = True) -> dict:
        if not self._in_scope(emp, scope):
            raise not_found("Karyawan tidak ditemukan.")
        if require_active and self.employees[emp]["active"] != "T":
            raise conflict("EMPLOYEE_INACTIVE", "Karyawan tidak aktif.")
        return {"employee_id": emp}

    # ── plafond ──
    def _quota_row(self, emp: str) -> dict:
        q = self.quotas[emp]
        return {"employee_id": emp, "current_year": q["current_year"], "previous_year_plafond": q["prev"],
                "current_year_plafond": q["cur"], "is_previous_allowance_taken": q["prev_taken"],
                "previous_allowance_date": q["prev_date"], "is_current_allowance_taken": q["cur_taken"],
                "current_allowance_date": q["cur_date"]}

    async def list_quotas(self, *, year, search, allowance_taken, scope_branch, page, page_size):
        rows = [self._quota_row(e) for e in sorted(self.quotas) if self._in_scope(e, scope_branch)
                and (not year or self.quotas[e]["current_year"] == year)
                and (allowance_taken not in ("T", "F") or self.quotas[e]["cur_taken"] == allowance_taken)]
        return rows[(page - 1) * page_size: page * page_size], len(rows)

    async def get_quota(self, conn, emp: str):
        return self._quota_row(emp) if emp in self.quotas else None

    async def lock_quota(self, conn, emp: str, scope: str | None = None):
        if emp not in self.quotas or not self._in_scope(emp, scope):
            return None
        return self._quota_row(emp)

    async def insert_quota(self, conn, *, employee_id, current_year, current_year_plafond, previous_year_plafond,
                           is_previous_allowance_taken, is_cuti_besar, allowance) -> bool:
        if employee_id in self.quotas:
            return False
        self.quotas[employee_id] = {"current_year": current_year, "prev": previous_year_plafond,
                                    "cur": current_year_plafond, "prev_taken": is_previous_allowance_taken,
                                    "prev_date": None, "cur_taken": "F", "cur_date": None,
                                    "cb": "B" if is_cuti_besar else "T", "allowance": allowance, "cb_begin": None}
        return True

    async def update_quota(self, conn, emp: str, v: dict) -> bool:
        if emp not in self.quotas:
            return False
        q = self.quotas[emp]
        q.update(prev=v["previous_year_plafond"], cur=v["current_year_plafond"],
                 prev_taken=v["is_previous_allowance_taken"], cur_taken=v["is_current_allowance_taken"])
        return True

    async def list_missing_quota_candidates(self, conn, *, cutoff, scope_branch):
        return [{"employee_id": e, "entry_date": d["entry"]} for e, d in sorted(self.employees.items())
                if d["active"] == "T" and d["entry"] <= cutoff and e not in self.quotas
                and self._in_scope(e, scope_branch)]

    async def reset_previous(self, conn, scope_branch) -> int:
        n = 0
        for e, q in self.quotas.items():
            if self._in_scope(e, scope_branch):
                q.update(prev=0, prev_taken="T")
                n += 1
        return n

    async def claim_rollover(self, conn, *, year, scope_key, actor) -> bool:
        if (year, scope_key) in self.rollover_log:
            return False
        self.rollover_log.add((year, scope_key))
        return True

    async def list_rollover_rows(self, conn, *, year, scope_branch):
        return [{"employee_id": e, "current_year_plafond": q["cur"], "is_current_allowance_taken": q["cur_taken"],
                 "current_allowance_date": q["cur_date"], "entry_date": self.employees[e]["entry"]}
                for e, q in sorted(self.quotas.items())
                if q["current_year"] == year and self._in_scope(e, scope_branch)]

    async def apply_rollover(self, conn, *, employee_id, from_year, v) -> bool:
        q = self.quotas.get(employee_id)
        if q is None or q["current_year"] != from_year:  # WHERE employeeid AND currentyear
            return False
        q.update(prev=v["previous_year_plafond"], prev_taken=v["is_previous_allowance_taken"],
                 prev_date=v["previous_allowance_date"], current_year=v["new_year"], cur=v["current_year_plafond"],
                 cur_taken="F", cur_date=None, cb="B" if v["iscutibesar"] == "B" else "T",
                 allowance=v["allowance"], cb_begin=v["cutibesarbegin"])
        return True

    async def set_plafond(self, conn, emp: str, previous: int, current: int) -> None:
        self.quotas[emp].update(prev=previous, cur=current)

    async def set_allowance_taken(self, conn, emp: str, bucket: str, taken_on: date) -> None:
        if bucket == "previous":
            self.quotas[emp].update(prev_taken="T", prev_date=taken_on)
        else:
            self.quotas[emp].update(cur_taken="T", cur_date=taken_on)

    # ── pengajuan ──
    def _header(self, o: dict) -> dict:
        emp = o["employee_id"]
        return {"offwork_id": o["offwork_id"], "employee_id": emp, "full_name": self.employees[emp]["name"],
                "branch_code": self.employees[emp]["branch"], "supervisor_id": self.employees[emp]["supervisor"],
                "leave_type": o["offworktype"], "application_date": "2026-12-01",
                "offwork_begin": o["offwork_begin"].isoformat(), "offwork_end": o["offwork_end"].isoformat(),
                "interval_day": o["interval_day"], "application_status": o["applicationstatus"],
                "offwork_status": o["offworkstatus"], "offwork_address": o["address"],
                "rejection_reason": o["rejection_reason"], "requested_by": o["requested_by"],
                "reviewed_by": o["reviewed_by"], "reviewed_at": None, "activated_by": None, "activated_at": None}

    async def list_requests(self, *, stage, search, leave_type, mode, viewer_emp, scope_branch, page, page_size):
        rows = []
        for oid in sorted(self.offwork, reverse=True):
            o = self.offwork[oid]
            emp = o["employee_id"]
            if not self._in_scope(emp, scope_branch) or not _STAGE[stage](o):
                continue
            sup = self.employees[emp]["supervisor"]
            if stage == "mine" or mode == "self":
                if emp != viewer_emp:
                    continue
            elif mode == "supervised" and not (emp == viewer_emp or sup == viewer_emp):
                continue
            if leave_type and o["offworktype"] != leave_type:
                continue
            if search and search.strip().upper() not in (emp.upper(), self.employees[emp]["name"].upper()):
                continue
            rows.append({k: v for k, v in self._header(o).items() if k != "offwork_address"})  # list tanpa alamat
        return rows[(page - 1) * page_size: page * page_size], len(rows)

    async def get_request(self, conn, offwork_id: int, scope_branch):
        o = self.offwork.get(offwork_id)
        if o is None or not self._in_scope(o["employee_id"], scope_branch):
            return None
        return self._header(o)

    async def get_subtype(self, conn, leave_type: str, offwork_id: int):
        o = self.offwork.get(offwork_id)
        return copy.deepcopy(o["subtype"]) if o and o["offworktype"] == leave_type else None

    async def lock_request(self, conn, offwork_id: int, scope_branch):
        o = self.offwork.get(offwork_id)
        if o is None or not self._in_scope(o["employee_id"], scope_branch):
            return None
        return {"offwork_id": offwork_id, "employee_id": o["employee_id"], "requested_by": o["requested_by"],
                "reviewed_by": o["reviewed_by"], "application_status": o["applicationstatus"],
                "offwork_status": o["offworkstatus"], "leave_type": o["offworktype"],
                "interval_day": o["interval_day"], "offwork_begin": o["offwork_begin"],
                "offwork_end": o["offwork_end"], "supervisor_id": self.employees[o["employee_id"]]["supervisor"]}

    async def find_overlap(self, conn, emp: str, begin: date, end: date) -> int:
        n = 0
        for o in self.offwork.values():
            live = (o["applicationstatus"] == "B" and o["offworkstatus"] == "B") or (
                o["applicationstatus"] == "S" and o["offworkstatus"] in ("B", "A"))
            if o["employee_id"] == emp and live and o["offwork_begin"] <= end and o["offwork_end"] >= begin:
                n += 1
        return n

    async def reserve_ids(self, conn, alias: str, n: int) -> list[int]:
        start = self.counters[alias] + 1
        self.counters[alias] += n
        return list(range(start, start + n))

    async def insert_offwork(self, conn, *, offwork_id, application_date, begin, end, interval_day, employee_id,
                             leave_type, address, actor) -> None:
        self.offwork[offwork_id] = {"offwork_id": offwork_id, "employee_id": employee_id, "applicationstatus": "B",
                                    "offworkstatus": "B", "offworktype": leave_type, "offwork_begin": begin,
                                    "offwork_end": end, "interval_day": interval_day, "requested_by": actor,
                                    "reviewed_by": None, "address": address, "rejection_reason": None,
                                    "subtype": {}, "application_date": application_date}

    async def insert_subtype(self, conn, leave_type: str, offwork_id: int, part: dict) -> None:
        self.offwork[offwork_id]["subtype"] = dict(part)

    async def claim_review(self, conn, *, offwork_id, decision, reason, actor) -> bool:
        o = self.offwork.get(offwork_id)
        if o is None or o["applicationstatus"] != "B" or o["offworkstatus"] != "B":
            return False
        o.update(applicationstatus=decision, rejection_reason=reason if decision == "T" else None, reviewed_by=actor)
        return True

    async def claim_activation(self, conn, *, offwork_id, actor) -> bool:
        o = self.offwork.get(offwork_id)
        if o is None or o["applicationstatus"] != "S" or o["offworkstatus"] != "B":
            return False
        o["offworkstatus"] = "A"
        return True

    async def set_regular_allowance_flag(self, conn, offwork_id: int) -> None:
        self.offwork[offwork_id]["subtype"]["is_allowance_taken"] = "T"

    async def insert_attendance_day(self, conn, *, attendance_id, employee_id, day, status, description) -> bool:
        key = (employee_id, day)
        if key in self.attendance:  # ON CONFLICT DO NOTHING
            return False
        self.attendance[key] = {"attendance_id": attendance_id, "status": status, "description": description}
        return True


def install(monkeypatch, store: LeaveStore, *, service_mod, access_mod=None):
    """Pasang store sebagai `repo`, `transaction`, `lock_employee`, dan resolver login pada service."""
    import app.modules.hr.access as access

    class _Repo:
        def __getattr__(self, name):
            return getattr(store, name)

    monkeypatch.setattr(service_mod, "repo", _Repo())
    monkeypatch.setattr(service_mod, "transaction", store.transaction)
    monkeypatch.setattr(service_mod, "lock_employee", store.lock_employee)
    monkeypatch.setattr(service_mod, "resolve_viewer_employee", store.resolve_viewer_employee)
    monkeypatch.setattr(access, "resolve_viewer_employee", store.resolve_viewer_employee)
    return store


__all__ = ["LeaveStore", "install"]
