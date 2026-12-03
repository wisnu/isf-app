from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HEADERS: list[str] = [
    'NoRekening',
    'Tanggal',
    'Keterangan',
    'NoRef',
    'TotalKredit',
    'ZakatProfesi',
    'ZakatMaal',
    'ZakatFitrah',
    'ZakatPerusahaan',
    'Infaq',
    'InfaqTerikat',
    'DPU',
    'AnakYatim',
    'AnakAsuh',
    'TitipanWakaf',
    'TitipanQurban',
    'Qurban',
    'NonHalal',
    'Fidyah',
]


def build_template() -> bytes:
    """Generate template XLSX 19 kolom kompatibel langsung dengan parse_excel_bytes()."""
    wb = Workbook()

    # Sheet 1: Data utama — Row 1 = header, data mulai Row 2 (persis legacy tplUploadMultiBank)
    ws = wb.active
    ws.title = 'UploadMultiBank'

    header_fill = PatternFill('solid', fgColor='1E3A8A')
    header_font = Font(bold=True, color='FFFFFF', size=10)
    thin = Side(style='thin', color='CBD5E1')
    header_border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = header_border

    ws.row_dimensions[1].height = 28
    ws.freeze_panes = 'E2'

    widths = {1: 20, 2: 16, 3: 36, 4: 18, 5: 16}
    for col_idx in range(1, len(HEADERS) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = widths.get(col_idx, 15)

    # Sheet 2: Petunjuk pengisian & contoh format
    guide = wb.create_sheet('Petunjuk')
    guide.append(['PETUNJUK PENGISIAN TEMPLATE UPLOAD ZIS MULTI BANK'])
    guide.append(['1. Isi data transaksi pada sheet UploadMultiBank mulai Baris 2.'])
    guide.append(['2. Kolom Tanggal wajib format DD/MM/YYYY (contoh: 01/12/2026).'])
    guide.append(['3. Kolom TotalKredit harus sama persis dengan jumlah 14 kolom produk (ZakatProfesi s/d Fidyah).'])
    guide.append(['4. Nomor rekening (NoRekening) harus sudah terdaftar pada Master Bank / Kas di sistem.'])
    guide.append(['5. Ekstraksi otomatis nama donatur mendukung pola keterangan: TRANSFER DARI <NAMA>, TRF DARI <NAMA>, DARI <NAMA> TRANSFER.'])
    guide.append([])
    guide.append(['CONTOH BARIS:'])
    guide.append(HEADERS)
    guide.append([
        '1234567890', '01/12/2026', 'TRANSFER DARI BUDI SANTOSO', 'REF-001', 500000,
        300000, 200000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ])
    guide.column_dimensions['A'].width = 24
    guide.column_dimensions['B'].width = 16
    guide.column_dimensions['C'].width = 36

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
