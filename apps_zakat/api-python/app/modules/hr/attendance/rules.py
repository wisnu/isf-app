"""Aturan jam kerja absensi: telat, lembur pulang, makan malam (fungsi murni, tanpa DB).

Sumber nilai: `personalia.parameterglobal` — BEGINTIME (jam masuk), ENDTIME (jam pulang),
Lembur1 (uang makan > 20.00). Nominal Lembur1 TIDAK pernah dikembalikan ke client (O7): hanya
dipakai sebagai "berhak / tidak" untuk metrik hari makan malam.

Perbaikan dibanding legacy (`fAddAttendance_data.py`, `fEditAttendance_data.py`):
  - telat = selisih menit (jam datang - BEGINTIME), bukan selisih terbalik; tidak pernah negatif;
  - lembur pulang = selisih menit (jam pulang - ENDTIME), batas bawah 0; tidak ada `totallembur = 1` hardcode;
  - status tidak hadir (I/S/A/C) → jam datang/pulang dikosongkan, telat & lembur = 0 (perilaku legacy).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import time

PRESENT_STATUSES = frozenset({"H", "T"})  # status yang menghitung jam kerja (legacy: H/T)
ATTENDANCE_STATUSES = frozenset({"H", "I", "S", "A", "C", "T"})
MEAL_CUTOFF = time(20, 0)  # uang makan: pulang lewat 20.00 WIB
_HHMM = re.compile(r"^(\d{1,2})[:.](\d{2})$")


@dataclass(frozen=True)
class WorkHours:
    begin: time
    end: time
    meal_entitled: bool  # Lembur1 > 0 (boolean saja, nominal tidak dibawa)


@dataclass(frozen=True)
class AttendanceFields:
    attendance_status: str
    arrival_status: str | None
    arrive_time: time | None
    return_time: time | None
    late_minutes: int
    overtime_minutes: int


def parse_hhmm(value: str | None) -> time | None:
    """'08.00' / '08:00' → time. Kosong atau '-' → None. Format salah → ValueError."""
    if value is None:
        return None
    text = str(value).strip()
    if text in ("", "-"):
        return None
    m = _HHMM.fullmatch(text)
    if not m:
        raise ValueError("format jam tidak valid")
    hour, minute = int(m.group(1)), int(m.group(2))
    if hour > 23 or minute > 59:
        raise ValueError("jam di luar rentang")
    return time(hour, minute)


def fmt_hhmm(value: time | None) -> str | None:
    return value.strftime("%H:%M") if value is not None else None


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def late_minutes(arrive: time | None, hours: WorkHours) -> int:
    if arrive is None:
        return 0
    return max(0, _minutes(arrive) - _minutes(hours.begin))


def overtime_minutes(ret: time | None, hours: WorkHours) -> int:
    if ret is None:
        return 0
    return max(0, _minutes(ret) - _minutes(hours.end))


def is_meal_night(ret: time | None, hours: WorkHours) -> bool:
    return hours.meal_entitled and ret is not None and _minutes(ret) > _minutes(MEAL_CUTOFF)


def arrival_status_for(late: int, arrive: time | None) -> str | None:
    if arrive is None:
        return "NO"
    return "TT" if late > 0 else "NO"


def minutes_to_hours(minutes: int) -> float:
    return round(minutes / 60, 2)


def work_hours(arrive: time | None, ret: time | None) -> float | None:
    if arrive is None or ret is None:
        return None
    return round(max(0, _minutes(ret) - _minutes(arrive)) / 60, 2)


def compute_fields(status: str, arrive: time | None, ret: time | None, hours: WorkHours) -> AttendanceFields:
    """Hitung kolom turunan dari status + jam. Status tidak hadir → jam & telat/lembur dikosongkan."""
    if status not in PRESENT_STATUSES:
        return AttendanceFields(status, None, None, None, 0, 0)
    late = late_minutes(arrive, hours)
    return AttendanceFields(
        attendance_status=status,
        arrival_status=arrival_status_for(late, arrive),
        arrive_time=arrive,
        return_time=ret,
        late_minutes=late,
        overtime_minutes=overtime_minutes(ret, hours),
    )
