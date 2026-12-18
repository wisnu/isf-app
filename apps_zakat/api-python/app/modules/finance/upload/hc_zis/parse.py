"""Parser for HC ZIS Excel upload files.

Paritas legacy `fUploadHCTrans_data.py` (pyFlexcel, indeks 1-based):
- Periode batch  = GetCellValue(2, 1)  → sel **A2** (mis. "PERIODE OKTOBER 2026")
- Data mulai baris 8, berhenti saat kolom 1 (**A**, PA) kosong — baris "GRAND TOTAL"
  di akhir file kolom A-nya kosong sehingga tidak ikut terbaca.
- Kolom (1-based): 3 BusA, 4 BusA desc, 6 NIP, 8 Nama, 10 Birth place, 11 KANWIL,
  12 No Telp, 13 Birth date, 14 Gender, 15 Marital, 16 Position, 17 Org unit,
  18–23 Zakat/Infaq/AnakAsuh/AnakYatim/Wakaf/Taqurma (bernilai negatif → dikali -1).
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timedelta
from io import BytesIO

import xlrd
from openpyxl import load_workbook

from .schema import HCZisItem, HCZisParseResult, HCZisTotals

# getter(row, col) dengan row/col 1-based (seperti pyFlexcel)
CellGetter = Callable[[int, int], object]

_EXCEL_EPOCH = date(1899, 12, 30)


def _to_float(v: object) -> float:
    """Convert value to float, handling None and string formats."""
    if v is None or v == "":
        return 0.0
    try:
        return float(str(v).replace(",", ""))
    except (ValueError, TypeError):
        return 0.0


def _to_str(v: object) -> str:
    """Teks sel; angka bulat (xlrd mengembalikan float) tanpa '.0'."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _to_iso_date(v: object) -> str:
    """Tanggal lahir → ISO YYYY-MM-DD; serial Excel (.xls) dikonversi. Tidak valid → ''."""
    if v is None or v == "":
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (int, float)):
        if 0 < v < 2958466:  # s.d. 9999-12-31
            return (_EXCEL_EPOCH + timedelta(days=int(v))).isoformat()
        return ""
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _normalize_gender(raw: object) -> str:
    """Map MALE/FEMALE to L/P."""
    s = _to_str(raw).upper()
    if s == "FEMALE":
        return "P"
    if s == "MALE":
        return "L"
    return ""


def _normalize_marital_status(raw: object) -> str:
    """Map MARRD./SINGLE/DIVC./WIDOW/WDOWER to K/B/S."""
    s = _to_str(raw).upper()
    if "MARR" in s:
        return "K"
    if "SINGLE" in s:
        return "B"
    if "DIVC" in s or "WIDOW" in s or "WDOWER" in s:
        return "S"
    return ""


def _parse_rows(cell: CellGetter, max_row: int) -> HCZisParseResult:
    batch_period_desc = _to_str(cell(2, 1)) or _to_str(cell(2, 2))
    if not batch_period_desc:
        raise ValueError("Periode batch (sel A2) tidak ditemukan di file")

    items: list[HCZisItem] = []
    for row in range(8, max_row + 1):
        if _to_str(cell(row, 1)) == "":
            break
        employee_number = _to_str(cell(row, 6))
        if not employee_number:
            raise ValueError(f"Baris {row}: NIP (kolom F) kosong")

        amounts = [0.0 - _to_float(cell(row, c)) for c in range(18, 24)]
        zakat, infaq, asuh, yatim, wakaf, taqurma = amounts
        items.append(HCZisItem(
            data_no=len(items) + 1,
            business_area_code=_to_str(cell(row, 3)).upper(),
            business_area_desc=_to_str(cell(row, 4)).upper(),
            employee_number=employee_number,
            employee_name=_to_str(cell(row, 8)),
            birth_place=_to_str(cell(row, 10)),
            work_area_name=_to_str(cell(row, 11)),
            mobile_phone=_to_str(cell(row, 12)),
            birth_date=_to_iso_date(cell(row, 13)),
            gender=_normalize_gender(cell(row, 14)),
            marital_status=_normalize_marital_status(cell(row, 15)),
            position=_to_str(cell(row, 16)).upper(),
            organization_unit=_to_str(cell(row, 17)).upper(),
            zakat_amount=zakat,
            infaq_amount=infaq,
            anak_asuh_amount=asuh,
            anak_yatim_amount=yatim,
            wakaf_amount=wakaf,
            taqurma_amount=taqurma,
            total_amount=sum(amounts),
        ))

    if not items:
        raise ValueError("Tidak ada baris data (mulai baris 8) di file")

    return HCZisParseResult(
        batch_period_desc=batch_period_desc,
        totals=compute_totals(items),
        items=items,
        is_duplicate=False,
    )


def compute_totals(items: list[HCZisItem]) -> HCZisTotals:
    """Rekap per dana dihitung dari item: hanya nominal > 0.

    Nominal negatif (baris koreksi) tidak diposting dispatcher, jadi juga tidak dihitung di
    rekap / grand total — total batch = yang benar-benar diposting (keputusan owner 2026-12-18).
    """
    totals = HCZisTotals()
    for item in items:
        for key in ("zakat", "infaq", "anak_asuh", "anak_yatim", "wakaf", "taqurma"):
            amount = getattr(item, f"{key}_amount")
            if amount > 0:
                setattr(totals, f"{key}_amount", getattr(totals, f"{key}_amount") + amount)
                setattr(totals, f"{key}_count", getattr(totals, f"{key}_count") + 1)
    totals.grand_total = (
        totals.zakat_amount + totals.infaq_amount + totals.anak_asuh_amount
        + totals.anak_yatim_amount + totals.wakaf_amount + totals.taqurma_amount
    )
    totals.grand_count = len(items)
    return totals


def parse_hc_zis_xlsx(data: bytes) -> HCZisParseResult:
    """Parse .xlsx file using openpyxl."""
    wb = load_workbook(BytesIO(data), data_only=True, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))

    def cell(r: int, c: int) -> object:
        if r > len(rows) or c > len(rows[r - 1]):
            return None
        return rows[r - 1][c - 1]

    return _parse_rows(cell, len(rows))


def parse_hc_zis_xls(data: bytes) -> HCZisParseResult:
    """Parse .xls file using xlrd."""
    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)

    def cell(r: int, c: int) -> object:
        if r > sheet.nrows or c > sheet.ncols:
            return None
        if sheet.cell_type(r - 1, c - 1) == xlrd.XL_CELL_DATE:
            return xlrd.xldate.xldate_as_datetime(sheet.cell_value(r - 1, c - 1), book.datemode)
        return sheet.cell_value(r - 1, c - 1)

    return _parse_rows(cell, sheet.nrows)


def parse_hc_zis_file(filename: str, data: bytes) -> HCZisParseResult:
    """Parse HC ZIS file; parser dipilih dari isi file (magic bytes), bukan ekstensi."""
    from app.core.uploads import detect_excel_format

    if detect_excel_format(filename, data) == "xlsx":
        return parse_hc_zis_xlsx(data)
    return parse_hc_zis_xls(data)


async def parse_hc_zis_file_async(filename: str, data: bytes) -> HCZisParseResult:
    """`parse_hc_zis_file` di worker thread — jangan blok event loop (S6)."""
    return await asyncio.to_thread(parse_hc_zis_file, filename, data)
