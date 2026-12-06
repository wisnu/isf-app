"""Parser file Excel absensi single-karyawan (format legacy `fImportAttendance_data.py`).

Layout (1-based, sama dengan legacy):
  - B7  : NIP mesin absensi (`employee.attendanceid`)
  - baris 12 ke bawah: data harian sampai sel A kosong atau 'TOTAL'
  - A = tanggal (dd/mm/yyyy atau tanggal Excel), B = jam datang, E = jam pulang, L = kode simbol

Kolom telat/lembur/pulang-cepat di file DIABAIKAN: server menghitung ulang dari jam datang/pulang
dan parameter global (sumber kebenaran server, bukan kiriman client).

Keamanan (A8/B1/F-series): ukuran dibatasi, ekstensi whitelist, signature OLE2 (.xls) / ZIP (.xlsx)
dicek di API juga, zip-bomb dibatasi (jumlah entri & total ukuran), parse dari BytesIO di memori
(tanpa file sementara, tanpa eksekusi macro/formula). Pesan error tidak membawa str(exc).
"""

from __future__ import annotations

import io
import logging
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from app.core.uploads import UploadError, file_ext

EXCEL_EXT = frozenset({"xls", "xlsx"})
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 400
_CHUNK = 64 * 1024
_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP = b"PK\x03\x04"
_MAX_ZIP_ENTRIES = 2000
_MAX_ZIP_UNCOMPRESSED = 50 * 1024 * 1024
_MAX_COLS = 12
_NIP_ROW, _NIP_COL = 7, 2
_DATA_ROW = 12
_COL_DATE, _COL_ARRIVE, _COL_RETURN, _COL_SYMBOL = 1, 2, 5, 12
_NIP_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
_DMY_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_TIME_RE = re.compile(r"^(\d{1,2})[:.](\d{2})$")
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImportRow:
    line: int
    attendance_date: date | None
    arrive_time: time | None
    return_time: time | None
    symbol: str
    error: str | None


@dataclass(frozen=True)
class ParsedSheet:
    nip: str
    rows: list[ImportRow]


async def read_excel_upload(file: Any) -> tuple[bytes, str]:
    """Baca upload Excel (stream, berbatas) → (isi, ekstensi). Gagal → UploadError."""
    ext = file_ext(file.filename)
    if ext not in EXCEL_EXT:
        raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Format file tidak didukung. Hanya .xls dan .xlsx yang diterima.")
    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > MAX_IMPORT_BYTES:
            raise UploadError(413, "PAYLOAD_TOO_LARGE", f"Ukuran file melebihi batas {MAX_IMPORT_BYTES // (1024 * 1024)} MB.")
    data = bytes(buf)
    if not data:
        raise UploadError(422, "VALIDATION_ERROR", "File kosong.")
    check_signature(data, ext)
    return data, ext


def check_signature(data: bytes, ext: str) -> None:
    """Isi file harus cocok dengan ekstensi: .xls = OLE2, .xlsx = ZIP (dengan batas entri/ukuran)."""
    if ext == "xls":
        if not data.startswith(_OLE2):
            raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Isi file tidak sesuai dengan ekstensinya.")
        return
    if ext == "xlsx":
        if not data.startswith(_ZIP):
            raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Isi file tidak sesuai dengan ekstensinya.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                infos = zf.infolist()
        except zipfile.BadZipFile:
            raise UploadError(422, "VALIDATION_ERROR", "File tidak dapat dibaca sebagai Excel.") from None
        if len(infos) > _MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > _MAX_ZIP_UNCOMPRESSED:
            raise UploadError(413, "PAYLOAD_TOO_LARGE", "Isi berkas Excel terlalu besar.")
        return
    raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Format file tidak didukung.")


def _load_grid(data: bytes, ext: str) -> list[list[Any]]:
    """Baris pertama sheet pertama → grid nilai Python (dibatasi baris & kolom)."""
    limit = _DATA_ROW + MAX_IMPORT_ROWS + 1
    try:
        if ext == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                ws = wb.worksheets[0]
                return [list(r) for r in ws.iter_rows(min_row=1, max_row=limit, max_col=_MAX_COLS, values_only=True)]
            finally:
                wb.close()
        import xlrd

        book = xlrd.open_workbook(file_contents=data)
        sheet = book.sheet_by_index(0)
        grid: list[list[Any]] = []
        for r in range(min(sheet.nrows, limit)):
            line: list[Any] = []
            for c in range(min(sheet.ncols, _MAX_COLS)):
                ctype = sheet.cell_type(r, c)
                value = sheet.cell_value(r, c)
                if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    value = None
                elif ctype == xlrd.XL_CELL_DATE:
                    value = xlrd.xldate.xldate_as_datetime(value, book.datemode)
                line.append(value)
            grid.append(line)
        return grid
    except UploadError:
        raise
    except Exception as exc:  # noqa: BLE001 — jangan bocorkan detail parser ke client
        _LOG.warning("attendance import: parse gagal (%s)", type(exc).__name__)
        raise UploadError(422, "VALIDATION_ERROR", "File tidak dapat dibaca sebagai Excel.") from None


def _cell(grid: list[list[Any]], line: int, col: int) -> Any:
    if line - 1 >= len(grid):
        return None
    row = grid[line - 1]
    return row[col - 1] if col - 1 < len(row) else None


def _as_time(value: Any) -> time | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text in ("", "-"):
            return None
        m = _TIME_RE.fullmatch(text)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise ValueError("jam tidak valid")
        return time(int(m.group(1)), int(m.group(2)))
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0, tzinfo=None)
    if isinstance(value, time):
        return value.replace(microsecond=0, tzinfo=None)
    if isinstance(value, (int, float)) and 0 <= float(value) < 1:
        seconds = round(float(value) * 86400)
        return time((seconds // 3600) % 24, (seconds % 3600) // 60)
    raise ValueError("jam tidak valid")


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        m = _DMY_RE.fullmatch(value.strip())
        if not m:
            raise ValueError("tanggal tidak valid")
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    raise ValueError("tanggal tidak valid")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _parse_row(grid: list[list[Any]], line: int) -> ImportRow:
    try:
        return ImportRow(
            line=line,
            attendance_date=_as_date(_cell(grid, line, _COL_DATE)),
            arrive_time=_as_time(_cell(grid, line, _COL_ARRIVE)),
            return_time=_as_time(_cell(grid, line, _COL_RETURN)),
            symbol=_as_text(_cell(grid, line, _COL_SYMBOL)),
            error=None,
        )
    except ValueError:
        return ImportRow(line=line, attendance_date=None, arrive_time=None, return_time=None,
                         symbol="", error="FORMAT_TIDAK_VALID")


def parse_single_employee_sheet(data: bytes, ext: str) -> ParsedSheet:
    grid = _load_grid(data, ext)
    nip = _as_text(_cell(grid, _NIP_ROW, _NIP_COL))
    if not _NIP_RE.fullmatch(nip):
        raise UploadError(422, "VALIDATION_ERROR", "NIP mesin pada sel B7 tidak valid.")
    rows: list[ImportRow] = []
    line = _DATA_ROW
    while True:
        marker = _cell(grid, line, _COL_DATE)
        if marker is None or (isinstance(marker, str) and marker.strip().upper() in ("", "TOTAL")):
            break
        if len(rows) >= MAX_IMPORT_ROWS:
            raise UploadError(422, "VALIDATION_ERROR", f"Jumlah baris melebihi {MAX_IMPORT_ROWS}.")
        rows.append(_parse_row(grid, line))
        line += 1
    if not rows:
        raise UploadError(422, "VALIDATION_ERROR", "Tidak ada data absensi pada file.")
    return ParsedSheet(nip=nip, rows=rows)
