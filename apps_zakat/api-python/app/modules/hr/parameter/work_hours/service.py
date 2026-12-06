"""Jam Kerja (`personalia.parameterglobal` BEGINTIME/ENDTIME, O6): input HH:MM, simpan HH.MM."""

from __future__ import annotations

from app.modules.hr.errors import invalid
from app.modules.hr.parameter.work_hours.schema import WorkHoursBody
from app.shared.db import execute, fetch_all, transaction

_CODES = ("BEGINTIME", "ENDTIME")


def _to_display(stored: str | None) -> str | None:
    """`8.00`/`08.00`/`08:00` → `08:00` (None bila format tidak dikenali)."""
    if not stored:
        return None
    parts = stored.strip().replace(":", ".").split(".")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    h, m = int(parts[0]), int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return f"{h:02d}:{m:02d}"


async def get_work_hours() -> dict:
    rows = await fetch_all(
        "SELECT kode_parameter, nilai_parameter_string FROM personalia.parameterglobal "
        "WHERE tipe_parameter = 'H' AND kode_parameter IN ('BEGINTIME', 'ENDTIME')"
    )
    by_code = {r["kode_parameter"]: _to_display(r["nilai_parameter_string"]) for r in rows}
    return {"start_time": by_code.get("BEGINTIME"), "end_time": by_code.get("ENDTIME")}


async def update_work_hours(body: WorkHoursBody) -> dict:
    if body.end_time <= body.start_time:
        raise invalid("Jam pulang harus lebih besar dari jam masuk.")
    values = {"BEGINTIME": body.start_time, "ENDTIME": body.end_time}
    descriptions = {"BEGINTIME": "Jam mulai kerja", "ENDTIME": "Jam pulang kerja"}
    async with transaction() as conn:
        for code in _CODES:
            await execute(
                "INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, deskripsi, nilai_parameter_string) "
                "VALUES ($1, 'H', $2, $3) "
                "ON CONFLICT (kode_parameter) DO UPDATE SET nilai_parameter_string = EXCLUDED.nilai_parameter_string",
                code,
                descriptions[code],
                values[code].replace(":", "."),
                conn=conn,
            )
    return {"start_time": body.start_time, "end_time": body.end_time}
