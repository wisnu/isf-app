from __future__ import annotations

import asyncio

import re
from datetime import date, datetime
from io import BytesIO

from .schema import (
    PRODUCT_COLUMN_MAP,
    InvalidRow,
    ParsedRow,
    ParseResponse,
    ParseSummary,
)

# Pola regex ekstraksi nama donatur dari deskripsi mutasi bank (legacy GetListSearchPattern).
# Urutan penting: pattern spesifik ("TRANSFER SMS DARI", "TRF DARI -") ditempatkan sebelum
# pattern yang lebih umum agar kata tambahan / tanda '-' tidak ikut terekstrak sebagai nama.
DONOR_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r'DARI\s+(?P<NAMA>\D+)\s+TRANSFER'),
    re.compile(r'TRANSFER\s+SMS\s+DARI\s+(?P<NAMA>\D+)'),
    re.compile(r'TRANSFER\s+DARI\s+(?P<NAMA>\D+)'),
    re.compile(r'TRF\s+DARI\s+-\s+(?P<NAMA>\D+)'),
    re.compile(r'TRF\s+DARI\s+(?P<NAMA>\D+)'),
]


def extract_donor_name(description: str) -> str:
    """Ekstrak nama donatur dari keterangan mutasi bank menggunakan 5 pola regex legacy."""
    if not description:
        return ''
    upper = description.upper()
    for pattern in DONOR_PATTERNS:
        match = pattern.search(upper)
        if match:
            return match.group('NAMA').replace('`', '').strip()
    return ''


def _to_float(val: object) -> float:
    if val is None or val == '':
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    try:
        cleaned = str(val).replace(',', '').strip()
        return float(cleaned) if cleaned else 0.0
    except (ValueError, TypeError):
        return 0.0


def _parse_date(raw: object) -> str | None:
    """Konversi nilai tanggal Excel (datetime/date/DD/MM/YYYY/YYYY-MM-DD) -> ISO YYYY-MM-DD."""
    if raw is None or raw == '':
        return None
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if isinstance(raw, date):
        return raw.isoformat()

    text = str(raw).strip()
    m_dmy = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', text)
    if m_dmy:
        day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None

    m_iso = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', text[:10])
    if m_iso:
        year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None

    return None


def _normalize_account(raw: object) -> str:
    if raw is None:
        return ''
    if isinstance(raw, float) and raw.is_integer():
        return str(int(raw))
    return str(raw).strip()


def _validate_row(
    rec_no: int,
    cols: list[object],
    *,
    known_accounts: set[str],
    existing_keys: set[tuple[str, str, float, str]],
    donor_map: dict[str, int],
    default_donor_id: int,
) -> ParsedRow | None:
    """Parse dan validasi satu baris Excel. Return None jika TotalKredit <= 0."""
    def col(idx: int) -> object:
        return cols[idx] if idx < len(cols) else None

    amount = _to_float(col(4))
    if amount <= 0.0:
        return None

    bank_account_no = _normalize_account(col(0))
    tanggal_iso = _parse_date(col(1))
    description = str(col(2) or '').replace('\n', ' ').replace('`', '').strip()
    reference_no = str(col(3) or '').strip()

    product_values: dict[str, float] = {}
    detail_sum = 0.0
    for idx, (_key, json_field, _db_col) in enumerate(PRODUCT_COLUMN_MAP):
        val = _to_float(col(5 + idx))
        product_values[json_field] = val
        detail_sum += val

    errors: list[str] = []
    if tanggal_iso is None:
        errors.append('Format tanggal tidak valid (gunakan DD/MM/YYYY)')

    if not bank_account_no or bank_account_no not in known_accounts:
        errors.append(f'Nomor Rekening Bank {bank_account_no or "(kosong)"} tidak terdaftar di sistem')

    if abs(detail_sum - amount) > 0.01:
        errors.append('Data Nominal tidak sesuai dengan detail dana')

    dup_key = (tanggal_iso or '', description, round(amount, 2), reference_no)
    if tanggal_iso is not None:
        if dup_key in existing_keys:
            errors.append('Data sudah pernah di upload')
        else:
            existing_keys.add(dup_key)

    donor_name_from_desc = extract_donor_name(description)
    matched_donor_id = donor_map.get(donor_name_from_desc) if donor_name_from_desc else None
    if matched_donor_id is not None:
        donor_id = matched_donor_id
        is_donor_registered = 'T'
    else:
        donor_id = default_donor_id
        is_donor_registered = 'F'

    is_valid = len(errors) == 0
    process_message = 'Valid' if is_valid else '; '.join(errors)

    return ParsedRow(
        row_no=rec_no,
        bank_account_no=bank_account_no,
        transaction_date=tanggal_iso or '',
        description=description,
        reference_no=reference_no,
        amount=amount,
        donor_id=donor_id,
        donor_name_from_desc=donor_name_from_desc,
        is_donor_registered=is_donor_registered,
        **product_values,
        is_valid=is_valid,
        process_message=process_message,
    )


def _iter_xlsx_rows(data: bytes) -> list[list[object]]:
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    raw_rows: list[list[object]] = []
    consecutive_empty = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        cols = list(row)
        first = cols[0] if cols else None
        if first is None or str(first).strip() == '':
            consecutive_empty += 1
            if consecutive_empty >= 2:
                break
            continue
        consecutive_empty = 0
        raw_rows.append(cols)
    wb.close()
    return raw_rows


def _iter_xls_rows(data: bytes) -> list[list[object]]:
    import xlrd

    wb = xlrd.open_workbook(file_contents=data)
    ws = wb.sheet_by_index(0)
    raw_rows: list[list[object]] = []
    consecutive_empty = 0
    for r in range(1, ws.nrows):
        cols: list[object] = [ws.cell_value(r, c) for c in range(ws.ncols)]
        first = cols[0] if cols else ''
        if first is None or str(first).strip() == '':
            consecutive_empty += 1
            if consecutive_empty >= 2:
                break
            continue
        consecutive_empty = 0
        if len(cols) > 1 and isinstance(cols[1], float):
            try:
                t = xlrd.xldate_as_tuple(cols[1], wb.datemode)
                cols[1] = f'{t[2]:02d}/{t[1]:02d}/{t[0]:04d}'
            except Exception:
                pass
        raw_rows.append(cols)
    return raw_rows


def parse_excel_bytes(
    filename: str,
    data: bytes,
    *,
    known_accounts: set[str],
    existing_keys: set[tuple[str, str, float, str]],
    donor_map: dict[str, int],
    default_donor_id: int,
) -> ParseResponse:
    """Parse file .xls atau .xlsx multi-bank menjadi preview & daftar validasi."""
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext == 'xlsx':
        raw_rows = _iter_xlsx_rows(data)
    elif ext == 'xls':
        raw_rows = _iter_xls_rows(data)
    else:
        raise ValueError(f'Format file tidak didukung: .{ext}. Gunakan .xls atau .xlsx')

    seen_keys = set(existing_keys)
    parsed_rows: list[ParsedRow] = []
    invalid_rows: list[InvalidRow] = []
    total_amount = 0.0
    rec_no = 0

    for cols in raw_rows:
        row_obj = _validate_row(
            rec_no + 1,
            cols,
            known_accounts=known_accounts,
            existing_keys=seen_keys,
            donor_map=donor_map,
            default_donor_id=default_donor_id,
        )
        if row_obj is None:
            continue
        rec_no += 1
        parsed_rows.append(row_obj)
        total_amount += row_obj.amount
        if not row_obj.is_valid:
            invalid_rows.append(
                InvalidRow(row_no=row_obj.row_no, invalid_message=row_obj.process_message)
            )

    total_invalid = len(invalid_rows)
    total_valid = len(parsed_rows) - total_invalid
    return ParseResponse(
        filename=filename,
        summary=ParseSummary(
            total_record=len(parsed_rows),
            total_valid=total_valid,
            total_invalid=total_invalid,
            total_amount=total_amount,
        ),
        rows=parsed_rows,
        invalid_rows=invalid_rows,
    )


async def parse_excel_bytes_async(
    filename: str,
    data: bytes,
    *,
    known_accounts: set[str],
    existing_keys: set[tuple[str, str, float, str]],
    donor_map: dict[str, int],
    default_donor_id: int,
) -> ParseResponse:
    """`parse_excel_bytes` di worker thread — jangan blok event loop (S6)."""
    return await asyncio.to_thread(
        parse_excel_bytes,
        filename,
        data,
        known_accounts=known_accounts,
        existing_keys=existing_keys,
        donor_map=donor_map,
        default_donor_id=default_donor_id,
    )
