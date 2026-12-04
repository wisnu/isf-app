"""Excel export laporan Penghimpunan (openpyxl write_only — hemat memori untuk s.d. 100.000 baris).

Semua nilai string (nama donatur, alamat, email, judul, dst.) lewat `safe_cell` (formula injection, M5).
Builder dipanggil via `asyncio.to_thread` oleh router (S6).
"""

from __future__ import annotations

from io import BytesIO
from typing import Any, Callable, Iterable

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

_MONEY_FMT = "#,##0.00"

# (header, width, getter(row)->value, kind) ; kind: text | money | date
Col = tuple[str, int, Callable[[dict], Any], str]


def _dmy(iso: Any) -> str:
    """ISO 'YYYY-MM-DD' → 'DD-MM-YYYY'."""
    if not iso:
        return ""
    parts = str(iso)[:10].split("-")
    return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else str(iso)


def period_label(date_from: str, date_to: str) -> str:
    return _dmy(date_from) if date_from == date_to else f"{_dmy(date_from)} s/d {_dmy(date_to)}"


def _col(key: str, header: str, width: int = 18, kind: str = "text") -> Col:
    return (header, width, (lambda r, k=key: r.get(k)), kind)


def _cell(ws, value: Any, *, bold: bool = False, fmt: str | None = None, header: bool = False):
    c = WriteOnlyCell(ws, value=safe_cell(value))
    if header:
        c.font = Font(bold=True, color="FFFF00")
        c.fill = PatternFill(start_color="0000FF", end_color="0000FF", fill_type="solid")
        c.alignment = Alignment(horizontal="center", vertical="center")
    elif bold:
        c.font = Font(bold=True)
    if fmt:
        c.number_format = fmt
    return c


def _value(kind: str, v: Any) -> Any:
    if kind == "money":
        return float(v or 0)
    if kind == "date":
        return _dmy(v)
    return v


def _write_sheet(
    wb: Workbook,
    title: str,
    head_lines: list[tuple[str, str]],
    cols: list[Col],
    rows: Iterable[dict],
    *,
    total: dict[int, float] | None = None,
    total_label: str = "TOTAL",
    numbered: bool = True,
) -> None:
    """Satu sheet: judul/filter, header kolom, baris data, (opsional) baris total.

    `total` = {indeks kolom 0-based: nilai}. Kolom pertama bernomor urut bila `numbered`."""
    ws = wb.create_sheet(title=title)
    all_cols = ([("No", 6, lambda r: None, "text")] if numbered else []) + cols
    for i, (_h, width, _g, _k) in enumerate(all_cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    header_row = len(head_lines) + 2
    ws.freeze_panes = f"A{header_row + 1}"
    for label, value in head_lines:
        ws.append([_cell(ws, label, bold=True), _cell(ws, value)])
    ws.append([])
    ws.append([_cell(ws, h, header=True) for h, *_ in all_cols])
    off = 1 if numbered else 0
    for n, r in enumerate(rows, 1):
        line = []
        if numbered:
            line.append(n)
        for _h, _w, getter, kind in cols:
            v = _value(kind, getter(r))
            line.append(_cell(ws, v, fmt=_MONEY_FMT) if kind == "money" else safe_cell(v))
        ws.append(line)
    if total is not None:
        line = [None] * len(all_cols)
        line[off] = _cell(ws, total_label, bold=True)
        for idx, val in total.items():
            line[idx + off] = _cell(ws, float(val or 0), bold=True, fmt=_MONEY_FMT)
        ws.append(line)


def _finish(wb: Workbook) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _new() -> Workbook:
    return Workbook(write_only=True)


# ── B1 ───────────────────────────────────────────────────────────────────────

DONOR_COLS: list[Col] = [
    _col("donor_no", "NO DONATUR", 16), _col("donor_type_label", "JENIS DONATUR", 18),
    _col("work_identity_number", "NIP", 16), _col("donor_name", "NAMA DONATUR", 30),
    _col("address_street", "ALAMAT", 32), _col("address_kelurahan", "KELURAHAN", 18),
    _col("address_kecamatan", "KECAMATAN", 18), _col("address_city", "KOTA", 18),
    _col("phone_number", "TELEPON", 16), _col("mobile_phone", "HP", 16), _col("fax", "FAX", 14),
    _col("email", "EMAIL", 26), _col("gender", "JENIS KELAMIN", 14),
    _col("join_date", "TANGGAL BERGABUNG", 16, "date"), _col("marital_state", "STATUS PERNIKAHAN", 18),
    _col("birth_place", "TEMPAT LAHIR", 16), _col("birth_date", "TANGGAL LAHIR", 14, "date"),
    _col("npwp", "NPWP", 20), _col("npwz", "NPWZ", 20), _col("donor_group", "KELOMPOK DONATUR", 16),
    _col("status", "STATUS", 12), _col("is_internal_employee", "KARYAWAN MANDIRI", 18),
    _col("work_area_initial_name", "WILAYAH KERJA AWAL", 20), _col("work_area_name", "WILAYAH KERJA", 20),
    _col("work_unit", "UNIT KERJA", 20), _col("work_business_area", "BUSINESS AREA", 20),
    _col("work_position", "JABATAN", 20), _col("field_of_work_name", "BIDANG PEKERJAAN", 20),
    _col("economic_sector", "SEKTOR EKONOMI", 24), _col("corporate_name", "NAMA PERUSAHAAN", 26),
    _col("job_position", "POSISI KERJA", 20), _col("office_address", "ALAMAT KANTOR", 32),
    _col("office_kelurahan", "KELURAHAN KANTOR", 18), _col("office_kecamatan", "KECAMATAN KANTOR", 18),
    _col("office_city", "KOTA KANTOR", 18), _col("office_phone_number", "TELEPON KANTOR", 16),
]


def build_donor_data_xlsx(rows: Iterable[dict], donor_type_label: str, join_label: str, branch_label: str) -> bytes:
    wb = _new()
    _write_sheet(wb, "DataDonatur", [
        ("LAPORAN DATA DONATUR", ""), ("Cabang", branch_label),
        ("JENIS DONATUR", donor_type_label), ("TANGGAL BERGABUNG", join_label),
    ], DONOR_COLS, rows)
    return _finish(wb)


# ── B2 ───────────────────────────────────────────────────────────────────────

def build_top_donor_xlsx(rows: Iterable[dict], period: str, branch_label: str) -> bytes:
    wb = _new()
    _write_sheet(wb, "Detail", [
        ("LAPORAN TOP DONATUR", ""), ("Cabang", branch_label), ("Periode", period),
    ], [
        _col("donor_no", "NO DONATUR", 16), _col("donor_name", "NAMA DONATUR", 30),
        _col("donor_type_label", "JENIS DONATUR", 18), _col("work_identity_number", "NIP", 16),
        _col("total_donation", "TOTAL DONASI", 20, "money"),
    ], list(rows), numbered=True)
    return _finish(wb)


# ── B3 ───────────────────────────────────────────────────────────────────────

def build_donor_transaction_xlsx(rows: list[dict], summary: dict, period: str, branch_label: str) -> bytes:
    wb = _new()
    head = [("LAPORAN TRANSAKSI PER DONATUR", ""), ("Cabang", branch_label), ("Periode", period),
            ("Total Donasi Rutin", f"{summary.get('total_routine', 0):,.2f}"),
            ("Total Donasi Non Rutin", f"{summary.get('total_non_routine', 0):,.2f}"),
            ("Total Donasi", f"{summary.get('total', 0):,.2f}")]
    _write_sheet(wb, "Detail", head, [
        _col("donor_no", "NO DONATUR", 16), _col("donor_name", "NAMA DONATUR", 30),
        _col("work_identity_number", "NIP", 16), _col("transaction_date", "TANGGAL", 14, "date"),
        _col("amount", "JUMLAH", 20, "money"), _col("account_name", "NAMA AKUN", 30),
        _col("donor_kind", "JENIS", 12),
    ], rows, total={4: summary.get("total", 0)}, total_label="TOTAL DONASI")
    # Rekap per donor (urutan kemunculan; baris sudah diurut donor_no)
    recap: dict[tuple, dict] = {}
    for r in rows:
        key = (r.get("donor_no"), r.get("donor_name"), r.get("work_identity_number"))
        agg = recap.setdefault(key, {"donor_no": key[0], "donor_name": key[1], "work_identity_number": key[2], "total": 0.0})
        agg["total"] += float(r.get("amount") or 0)
    _write_sheet(wb, "Rekap", [("REKAP TRANSAKSI PER DONATUR", ""), ("Periode", period)], [
        _col("donor_no", "NO DONATUR", 16), _col("donor_name", "NAMA DONATUR", 30),
        _col("work_identity_number", "NIP", 16), _col("total", "TOTAL", 20, "money"),
    ], recap.values(), total={3: summary.get("total", 0)}, total_label="TOTAL")
    return _finish(wb)


# ── B4 ───────────────────────────────────────────────────────────────────────

def build_collection_target_xlsx(data: dict, branch_label: str) -> bytes:
    wb = _new()
    s = data["summary"]
    _write_sheet(wb, "Target", [
        ("LAPORAN TARGET PENGHIMPUNAN", ""), ("Periode", str(data.get("period_code") or data.get("year"))),
        ("Cabang (realisasi)", branch_label), ("Catatan", "Target berlaku global; realisasi mengikuti cabang"),
    ], [
        _col("product_name", "PROGRAM", 34), _col("target_amount", "TARGET", 20, "money"),
        _col("realization_amount", "REALISASI", 20, "money"),
        ("PENCAPAIAN (%)", 16, lambda r: r.get("achievement_percent"), "text"),
    ], data["rows"], total={1: s["total_target"], 2: s["total_realization"]})
    return _finish(wb)


# ── B5 ───────────────────────────────────────────────────────────────────────

def _amount_cols() -> list[Col]:
    return [
        _col("amount_zakat", "ZAKAT", 18, "money"), _col("amount_infaq", "INFAQ", 18, "money"),
        _col("amount_anak_asuh", "ANAK ASUH", 18, "money"), _col("amount_anak_yatim", "ANAK YATIM", 18, "money"),
        _col("amount_wakaf", "WAKAF", 18, "money"), _col("amount_qurban", "QURBAN", 18, "money"),
    ]


def build_hc_upload_xlsx(batch: dict, donation_rows: list[dict], new_donors: list[dict],
                         resigned_donors: list[dict], not_yet_si: list[dict], summary: dict, branch_label: str) -> bytes:
    wb = _new()
    head = [("LAPORAN UPLOAD DATA HUMAN CAPITAL", ""), ("Batch", batch.get("batch_period_desc") or ""),
            ("Cabang", branch_label)]
    keys = ("amount_zakat", "amount_infaq", "amount_anak_asuh", "amount_anak_yatim", "amount_wakaf", "amount_qurban")
    _write_sheet(wb, "DataDonasi", head, [
        _col("donor_no", "NO DONATUR", 16), _col("employee_number", "NIP", 16), _col("donor_name", "NAMA DONATUR", 30),
        *_amount_cols(),
    ], donation_rows, total={3 + i: summary.get(k, 0) for i, k in enumerate(keys)}, total_label="TOTAL DONASI")
    simple = [_col("donor_no", "NO DONATUR", 16), _col("employee_number", "NIP", 16), _col("donor_name", "NAMA DONATUR", 30)]
    _write_sheet(wb, "DonaturBaru", [("DONATUR BARU", ""), ("Batch", batch.get("batch_period_desc") or "")], simple, new_donors)
    _write_sheet(wb, "DonaturResign", [("DONATUR RESIGN", ""), ("Batch", batch.get("batch_period_desc") or "")], simple, resigned_donors)
    _write_sheet(wb, "DonaturBelumSI", [("DONATUR BELUM SI", ""), ("Batch", batch.get("batch_period_desc") or "")], [
        _col("donor_no", "NO DONATUR", 16), _col("work_identity_number", "NIP", 16), _col("donor_name", "NAMA DONATUR", 30),
        _col("commitment_zakat", "KOMITMEN ZAKAT", 18, "money"), _col("commitment_infaq", "KOMITMEN INFAQ", 18, "money"),
        _col("commitment_anak_asuh", "KOMITMEN ANAK ASUH", 18, "money"), _col("commitment_anak_yatim", "KOMITMEN ANAK YATIM", 18, "money"),
        _col("commitment_wakaf", "KOMITMEN WAKAF", 18, "money"), _col("commitment_qurban", "KOMITMEN QURBAN", 18, "money"),
    ], not_yet_si)
    return _finish(wb)


# ── B6 ───────────────────────────────────────────────────────────────────────

def build_hc_recap_xlsx(rows: Iterable[dict], summary: dict, period: str, branch_label: str) -> bytes:
    wb = _new()
    keys = ("amount_zakat", "amount_infaq", "amount_anak_asuh", "amount_anak_yatim", "amount_wakaf", "amount_qurban")
    _write_sheet(wb, "DataDonasi", [
        ("REKAP DATA HUMAN CAPITAL", ""), ("Periode", period), ("Cabang", branch_label),
    ], [
        _col("donor_no", "NO DONATUR", 16), _col("employee_number", "NIP", 16), _col("donor_name", "NAMA DONATUR", 30),
        *_amount_cols(),
    ], rows, total={3 + i: summary.get(k, 0) for i, k in enumerate(keys)}, total_label="TOTAL DONASI")
    return _finish(wb)


# ── B7 ───────────────────────────────────────────────────────────────────────

def build_marketer_data_xlsx(rows: Iterable[dict], type_label: str, join_label: str, branch_label: str) -> bytes:
    wb = _new()
    _write_sheet(wb, "DataMarketer", [
        ("LAPORAN DATA ZIS ACCOUNT MANAGER", ""), ("Jenis", type_label),
        ("Tanggal Bergabung", join_label), ("Cabang", branch_label),
    ], [
        _col("marketer_code", "KODE", 16), _col("marketer_name", "NAMA", 30), _col("marketer_address", "ALAMAT", 40),
    ], rows)
    return _finish(wb)


# ── B8 ───────────────────────────────────────────────────────────────────────

def build_marketer_target_xlsx(rows: Iterable[dict], summary: dict, year: int, branch_label: str) -> bytes:
    wb = _new()
    _write_sheet(wb, "Target", [
        ("LAPORAN TARGET ZIS ACCOUNT MANAGER", ""), ("Tahun", str(year)), ("Cabang", branch_label),
    ], [
        _col("marketer_name", "NAMA", 30), _col("marketer_type_label", "JENIS", 14),
        _col("target_amount", "TARGET", 20, "money"), _col("realization_amount", "REALISASI", 20, "money"),
    ], rows, total={2: summary.get("total_target", 0), 3: summary.get("total_realization", 0)})
    return _finish(wb)
