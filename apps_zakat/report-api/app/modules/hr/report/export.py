"""Excel export laporan HR (`safe_cell()` pada semua sel teks — B16). Tanpa kolom PII sensitif."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

_GENDER = {"L": "Laki-laki", "P": "Perempuan"}
_STATUS = {"T": "Tetap", "K": "Kontrak", "M": "Magang", "S": "Sementara"}
_ACTIVE = {"T": "Aktif", "F": "Nonaktif"}

EMPLOYEE_LIST_HEADERS = [
    "NIP", "NAMA", "JENIS KELAMIN", "NO. HP", "GRADE", "BIDANG KERJA", "JABATAN",
    "STATUS KEPEGAWAIAN", "STATUS", "TGL MASUK", "KOTA", "CABANG",
]
TRAINING_CARD_HEADERS = ["NO", "TGL MULAI", "TGL SELESAI", "MATERI", "LEMBAGA", "LOKASI", "SERTIFIKAT", "BIAYA"]


def _dmy(iso: str | None) -> str:
    if not iso:
        return ""
    parts = str(iso)[:10].split("-")
    return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else str(iso)


def _header(ws, row: int, titles: list[str]) -> None:
    for idx, title in enumerate(titles, 1):
        c = ws.cell(row=row, column=idx, value=safe_cell(title))
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(idx)].width = 20
    ws.freeze_panes = f"A{row + 1}"


def build_employee_list_xlsx(rows: list[dict], filters_label: str = "") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Daftar Karyawan"
    ws.cell(row=1, column=1, value=safe_cell("Laporan Daftar Karyawan")).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(filters_label or "Semua Data")).font = Font(italic=True)
    _header(ws, 4, EMPLOYEE_LIST_HEADERS)
    for idx, r in enumerate(rows):
        n = 5 + idx
        values = [
            r.get("employee_id"),
            r.get("full_name"),
            _GENDER.get(str(r.get("gender") or ""), r.get("gender")),
            r.get("mobile_phone"),
            r.get("rank"),
            r.get("work_unit_name"),
            r.get("position_name"),
            _STATUS.get(str(r.get("employment_status") or ""), r.get("employment_status")),
            _ACTIVE.get(str(r.get("is_active") or ""), r.get("is_active")),
            _dmy(r.get("entry_date")),
            r.get("address_city"),
            r.get("branch_code"),
        ]
        for col, v in enumerate(values, 1):
            ws.cell(row=n, column=col, value=safe_cell("" if v is None else v))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _num(v) -> object:
    try:
        return float(v)
    except (TypeError, ValueError):
        return safe_cell("" if v is None else str(v))


def build_training_card_xlsx(card: dict) -> bytes:
    emp = card["employee"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Kartu Pelatihan"
    ws.cell(row=1, column=1, value=safe_cell("Kartu Pelatihan Karyawan")).font = Font(bold=True, size=14)
    for i, (label, key) in enumerate(
        [("NIP", "employee_id"), ("Nama", "full_name"), ("Bidang Kerja", "work_unit_name"), ("Jabatan", "position_name")]
    ):
        ws.cell(row=2 + i, column=1, value=safe_cell(label)).font = Font(bold=True)
        ws.cell(row=2 + i, column=2, value=safe_cell(emp.get(key) or ""))
    _header(ws, 7, TRAINING_CARD_HEADERS)
    for idx, t in enumerate(card["trainings"], 1):
        n = 7 + idx
        ws.cell(row=n, column=1, value=idx)
        ws.cell(row=n, column=2, value=safe_cell(_dmy(t.get("start_date"))))
        ws.cell(row=n, column=3, value=safe_cell(_dmy(t.get("end_date"))))
        ws.cell(row=n, column=4, value=safe_cell(t.get("topic") or ""))
        ws.cell(row=n, column=5, value=safe_cell(t.get("institution") or ""))
        ws.cell(row=n, column=6, value=safe_cell(t.get("location") or ""))
        ws.cell(row=n, column=7, value=safe_cell(t.get("certificate") or ""))
        ws.cell(row=n, column=8, value=_num(t.get("cost_amount")))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
