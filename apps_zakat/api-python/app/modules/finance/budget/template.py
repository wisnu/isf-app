"""Template XLSX import anggaran — kompatibel langsung dengan `parse.parse_workbook`."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .parse import HEADERS

_WIDTHS = [16, 36, 40, 16, 20]
_TEXT_COLUMNS = ("A", "D")  # Kode Pemilik & Kode Budget: teks agar nol di depan tidak hilang
_DATA_ROWS = 1000


def build_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "ImportAnggaran"

    fill = PatternFill("solid", fgColor="1E3A8A")
    font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=idx, value=header)
        cell.fill = fill
        cell.font = font
        cell.border = border
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    for idx, width in enumerate(_WIDTHS):
        ws.column_dimensions[chr(ord("A") + idx)].width = width
    for col in _TEXT_COLUMNS:
        for r in range(2, _DATA_ROWS + 2):
            ws[f"{col}{r}"].number_format = "@"
    for r in range(2, _DATA_ROWS + 2):
        ws[f"E{r}"].number_format = "#,##0.00"

    guide = wb.create_sheet("Petunjuk")
    for line in (
        ["PETUNJUK PENGISIAN TEMPLATE IMPORT ANGGARAN"],
        ["1. Isi data pada sheet ImportAnggaran mulai baris 2. Jangan mengubah baris header."],
        ["2. Kode Pemilik: kode pemilik anggaran level detail (maks. 10 karakter), contoh 0101."],
        ["3. Kelompok Kegiatan: maks. 250 karakter. Rincian Kebutuhan: maks. 60 karakter."],
        ["4. Kode Budget: maks. 10 karakter, unik per pemilik dalam satu tahun anggaran & cabang."],
        ["5. Nilai Anggaran: angka > 0 tanpa 'Rp', maks. 2 desimal."],
        ["6. Satu baris salah membatalkan seluruh file (all-or-nothing). Perbaiki semua error di preview."],
        [],
        ["CONTOH BARIS:"],
        HEADERS,
        ["0101", "Operasional Kantor", "Alat Tulis Kantor", "ATK01", 1500000],
    ):
        guide.append(line)
    guide.column_dimensions["A"].width = 90

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
