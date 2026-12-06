"""Helper bersama Kinerja & Pengembangan (Grup 8): subfolder file, slot upload whitelist, template xlsx.

Visibilitas karyawan memakai `hr/access.py` (`employee_level` / `visibility_clause`):
STAFF/self = diri sendiri; MGR/GM/DIR/supervisor = diri + bawahan langsung; full = semua dalam scope cabang.
"""

from __future__ import annotations

import asyncio
import io
import re
from pathlib import Path
from typing import Any

from app.core import uploads
from app.modules.hr.errors import HrError, conflict, invalid
from app.shared.config import settings
from app.shared.db import fetch_one
from app.shared.xlsx import safe_cell

PERF_SUBDIR = "performance"
_YEAR_RE = re.compile(r"^(19|20)\d{2}$")
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# slot → (kolom file, kolom tanggal | None, kelompok ekstensi). Whitelist konstan (BUKAN input user).
TARGET_SLOTS: dict[str, tuple[str, str, str]] = {
    "target": ("targetfile", "targetdate", "doc"),
    "target_legal": ("targetlegalfile", "targetdate", "pdf"),
    "achievement": ("achievementfile", "achievementdate", "doc"),
    "achievement_legal": ("achievementlegalfile", "achievementdate", "pdf"),
}
EDP_SLOTS: dict[str, tuple[str, str, str]] = {
    "edp": ("edpfile", "edpdate", "edp"),
    "edp_legal": ("edplegalfile", "edpdate", "pdf"),
}
_EXT_GROUPS = {"doc": uploads.HR_DOC_EXT, "pdf": uploads.PDF_EXT, "edp": uploads.EDP_EXT}


def perf_dir() -> Path:
    """Base dir file kinerja: `<jobdesk_repo_dir>/performance` (503 bila storage belum dikonfigurasi)."""
    return uploads.subdir(settings.jobdesk_repo_dir, PERF_SUBDIR)


def norm_year(value: str | int | None) -> str:
    v = str(value or "").strip()
    if not _YEAR_RE.fullmatch(v):
        raise invalid("Tahun periode harus 4 digit (mis. 2026).")
    return v


LEGAL_SLOTS = frozenset({"target_legal", "achievement_legal", "edp_legal"})


def require_legal_writer(slot: str, pii_tier: str) -> None:
    """Slot arsip legal (`*_legal`) hanya boleh diunggah HR (tier `full`) — keputusan user 2026-12-06.

    Pemilik/atasan tetap boleh mengunggah slot dokumen kerja (target/achievement/edp) dan mengunduh legal."""
    if (slot or "").strip() in LEGAL_SLOTS and pii_tier != "full":
        raise HrError(403, "FORBIDDEN", "File legal hanya dapat diunggah oleh HR.")


def slot_spec(slots: dict[str, tuple[str, str, str]], slot: str) -> tuple[str, str, str]:
    spec = slots.get((slot or "").strip())
    if spec is None:
        raise invalid("Slot file tidak dikenal.")
    return spec


async def read_slot_upload(file: Any, kind: str) -> tuple[bytes, str]:
    """Baca & validasi upload (ext + magic + ukuran + isi Office + parse xlsx aman)."""
    data, ext = await uploads.read_upload(file, allowed_ext=_EXT_GROUPS[kind])
    if ext in ("xlsx", "docx"):
        await asyncio.to_thread(uploads.validate_office_content, data, ext)
    if ext == "xlsx":
        await asyncio.to_thread(uploads.parse_xlsx_safely, data)
    return data, ext


async def employee_snapshot(conn: Any, employee_id: str) -> dict:
    """Snapshot kolom non-sensitif karyawan (TANPA gaji). Pemanggil sudah lolos `employee_level`."""
    row = await fetch_one(
        "SELECT e.employeeid AS employee_id, e.isactive AS is_active, e.workunitid AS work_unit_id, "
        "e.positionid AS position_id, e.rank AS rank, e.supervisorid AS supervisor_id, "
        "i.individuname AS full_name, w.description AS work_unit_name, p.description AS position_name "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
        "WHERE e.employeeid = $1",
        employee_id, conn=conn,
    )
    if not row:
        from app.modules.hr.errors import not_found

        raise not_found("Karyawan tidak ditemukan.")
    if row["is_active"] != "T":
        raise conflict("EMPLOYEE_INACTIVE", "Karyawan tidak aktif.")
    return row


def build_template_xlsx(title: str, info: list[tuple[str, Any]], columns: list[str], blank_rows: int = 10) -> bytes:
    """Template xlsx: semua sel teks lewat `safe_cell()` (cegah formula injection)."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Template"
    ws.append([safe_cell(title)])
    for label, value in info:
        ws.append([safe_cell(label), safe_cell(value)])
    ws.append([])
    ws.append([safe_cell(c) for c in columns])
    for _ in range(blank_rows):
        ws.append([None] * len(columns))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
