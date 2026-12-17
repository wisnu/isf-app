"""Parser mutasi rekening koran per bank (K1/K1a, specs "Temuan file sampel").

Dua lapis agar logika bank bisa diuji tanpa menulis .xls:
- *reader* — file → list baris nilai mentah (`read_sheet_xls` via xlrd, `read_sheet_xlsx` via
  openpyxl read_only, `read_csv` via modul csv + strip spasi);
- *mapper per bank* — baris mentah → `StatementRow` berdasarkan `Layout` (header dicari, fallback
  indeks legacy). Error per baris ditangkap → baris invalid + pesan, tidak pernah crash.

Bank dipilih server dari `bank.bankcode` rekening (bukan dari client). Bank lain → ditolak.
"""
from __future__ import annotations

import asyncio
import csv
import io
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.core.uploads import UploadError, validate_office_content
# reuse: zis_multi_bank — regex nama donatur (urutan pola sudah dikoreksi)
from app.modules.finance.upload.zis_multi_bank.parse import extract_donor_name

from .schema import InvalidRow, ParsedRow, ParseResponse, ParseSummary

MAX_RAW_ROWS = 20000        # baris mentah yang dibaca dari file (debet + kredit + info)
MAX_DATA_ROWS = 5000        # baris kredit per batch (batch legacy 'B' terbesar di dev: 6336, p99: 1636)
MAX_TRAILING_EMPTY = 1000   # baris kosong beruntun → berhenti membaca (file berformat "kosong" panjang)
HEADER_SCAN_ROWS = 30
DESC_MAX = 200              # transaction.batchuploaditem.description VARCHAR(200)


class UnsupportedFormatError(ValueError):
    """Bank belum didukung / ekstensi tidak cocok dengan bank (router → 422 INVALID_FORMAT)."""


class ParseError(ValueError):
    """File tidak terbaca / melebihi batas (router → 400 PARSE_ERROR)."""


class _RowError(ValueError):
    """Sel tidak valid pada satu baris (ditangkap → baris invalid)."""


@dataclass(frozen=True)
class Layout:
    key: str
    markers: tuple[str, ...]                          # sel (lower) yang wajib ada di baris header
    columns: dict[str, tuple[tuple[str, ...], int]]   # field → (nama header, indeks fallback legacy)
    fallback_start: int                               # indeks (0-based) baris data pertama bila header tak ketemu
    date_formats: tuple[str, ...]                     # 'dmy' | 'iso' | 'ymd'
    credit_indicator: str | None                      # None → kredit = nominal > 0 (Mandiri)
    stop_rule: str                                    # 'two_empty' | 'short_row'


# Mandiri 001: header `Tgl., Tgl. Val., Rincian Transaksi, No. Referensi, Debit, Kredit, Saldo, Branch Code`
MANDIRI_SHEET = Layout(
    key='mandiri',
    markers=('kredit',),
    columns={
        'date': (('tgl. val.', 'tgl val', 'tgl. val'), 1),
        'description': (('rincian transaksi',), 2),
        'amount': (('kredit',), 5),
    },
    fallback_start=1,
    date_formats=('dmy', 'iso'),
    credit_indicator=None,
    stop_rule='two_empty',
)
# BSI 002 (.xls/.xlsx): baris 12 header `Date, FT Number, Description, Currency, Amount, DB, CR, Balance`
BSI_SHEET = Layout(
    key='bsi',
    markers=('amount', 'cr'),
    columns={
        'date': (('date',), 0),
        'description': (('description',), 2),
        'amount': (('amount',), 4),
        'indicator': (('cr',), 6),
    },
    fallback_start=12,
    date_formats=('iso', 'dmy'),
    credit_indicator='CR',
    stop_rule='two_empty',
)
# BSI 002 .csv = layout BSM legacy: baris 11 header `TrxId, Tgl, Trx Time, D/K, Mutasi, Saldo, Keterangan`
BSM_CSV = Layout(
    key='bsm_csv',
    markers=('d/k',),
    columns={
        'date': (('tgl',), 1),
        'description': (('keterangan',), 6),
        'amount': (('mutasi',), 4),
        'indicator': (('d/k',), 3),
    },
    fallback_start=11,
    date_formats=('ymd',),
    credit_indicator='K',
    stop_rule='short_row',
)

# Registry {bank_code: {ekstensi: layout}} — tambah bank baru cukup di sini.
SUPPORTED_LAYOUTS: dict[str, dict[str, Layout]] = {
    '001': {'xls': MANDIRI_SHEET, 'xlsx': MANDIRI_SHEET},
    '002': {'xls': BSI_SHEET, 'xlsx': BSI_SHEET, 'csv': BSM_CSV},
}
ALL_EXTENSIONS: frozenset[str] = frozenset(e for m in SUPPORTED_LAYOUTS.values() for e in m)


@dataclass(frozen=True)
class BankFormat:
    bank_code: str
    bank_name: str
    layouts: dict[str, Layout]


@dataclass
class StatementRow:
    row_no: int                 # nomor baris fisik di file (1-based)
    transaction_date: str       # ISO, '' bila tak terbaca
    description: str            # sudah dibersihkan (bisa kosong)
    amount: Decimal | None
    error: str | None = None


def accepted_extensions(bank_code: str) -> list[str]:
    return sorted(SUPPORTED_LAYOUTS.get(bank_code or '', {}))


def is_supported(bank_code: str) -> bool:
    return (bank_code or '') in SUPPORTED_LAYOUTS


def get_bank_format(bank_code: str, bank_name: str) -> BankFormat:
    layouts = SUPPORTED_LAYOUTS.get(bank_code or '')
    name = (bank_name or '').strip() or (bank_code or '-')
    if not layouts:
        raise UnsupportedFormatError(f'Format mutasi bank {name} belum didukung')
    return BankFormat(bank_code=bank_code, bank_name=name, layouts=layouts)


def ensure_extension(fmt: BankFormat, ext: str) -> Layout:
    layout = fmt.layouts.get((ext or '').lower())
    if layout is None:
        daftar = ', '.join(f'.{e}' for e in sorted(fmt.layouts))
        raise UnsupportedFormatError(f'{fmt.bank_name} hanya mendukung file {daftar}')
    return layout


# ── Normalisasi sel ───────────────────────────────────────────────────────────

def _text(v: object) -> str:
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _norm(v: object) -> str:
    return _text(v).strip().lower()


def _is_blank(v: object) -> bool:
    return _text(v).strip() == ''


def clean_description(raw: object, fallback: str = '') -> str:
    """Newline/tab → spasi, backtick dibuang, strip; kosong → `fallback`; maks 200 karakter."""
    text = _text(raw)
    for ch in ('\r\n', '\n', '\r', '\t'):
        text = text.replace(ch, ' ')
    text = text.replace('`', '').strip()
    if not text:
        text = (fallback or '').replace('`', '').strip()
    return text[:DESC_MAX]


_AMOUNT_GROUPED = re.compile(r'-?\d{1,3}(,\d{3})+(\.\d+)?')
_AMOUNT_PLAIN = re.compile(r'-?\d+(\.\d+)?')


def parse_amount(v: object) -> Decimal:
    """Nominal: angka (int/float) atau teks dengan pemisah ribuan ',' dan desimal '.' (parity legacy).
    Format lokal Indonesia ('1.234,56') ditolak — tidak ditebak."""
    if isinstance(v, bool) or v is None:
        raise _RowError('nominal kosong')
    if isinstance(v, Decimal):
        value = v
    elif isinstance(v, (int, float)):
        if isinstance(v, float) and not math.isfinite(v):
            raise _RowError('nominal tidak valid')
        value = Decimal(str(v))
    else:
        s = str(v).strip().replace(' ', '')
        if not s:
            raise _RowError('nominal kosong')
        if not (_AMOUNT_GROUPED.fullmatch(s) or _AMOUNT_PLAIN.fullmatch(s)):
            raise _RowError('format nominal tidak dikenali')
        try:
            value = Decimal(s.replace(',', ''))
        except InvalidOperation:
            raise _RowError('nominal tidak valid') from None
    if not value.is_finite():
        raise _RowError('nominal tidak valid')
    return value


_DMY = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})(?:\s.*)?')
_ISO = re.compile(r'(\d{4})-(\d{1,2})-(\d{1,2})(?:[\sT].*)?')
_YMD = re.compile(r'(\d{4})(\d{2})(\d{2})')


def parse_date(v: object, formats: tuple[str, ...]) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = _text(v).strip()
    for fmt in formats:
        if fmt == 'dmy' and (m := _DMY.fullmatch(s)):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif fmt == 'iso' and (m := _ISO.fullmatch(s)):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif fmt == 'ymd' and (m := _YMD.fullmatch(s)):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            continue
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            break
    raise _RowError('tanggal tidak valid')


def dup_key(transaction_date: str, description: str, amount: object) -> tuple[str, str, Decimal]:
    """Kunci duplikat (K3): (tanggal, keterangan, nominal) — rekening dibatasi di query."""
    return (
        str(transaction_date or '')[:10],
        str(description or '').strip(),
        Decimal(str(amount)).quantize(Decimal('0.01')),
    )


# ── Reader ────────────────────────────────────────────────────────────────────

def _too_many() -> ParseError:
    return ParseError(f'File melebihi batas {MAX_RAW_ROWS} baris')


def read_sheet_xls(data: bytes) -> list[list[object]]:
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=data, on_demand=True)
    except Exception:  # noqa: BLE001 — pesan library tidak dibocorkan
        raise ParseError('File .xls tidak dapat dibaca') from None
    try:
        ws = wb.sheet_by_index(0)  # sheet pertama (file Mandiri punya 2 sheet)
        if ws.nrows > MAX_RAW_ROWS:
            raise _too_many()
        rows: list[list[object]] = []
        for r in range(ws.nrows):
            vals: list[object] = []
            for c in range(ws.ncols):
                cell = ws.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        vals.append(xlrd.xldate_as_datetime(cell.value, wb.datemode))
                    except Exception:  # noqa: BLE001
                        vals.append(cell.value)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    vals.append(None)
                else:
                    vals.append(cell.value)
            rows.append(vals)
        return rows
    except ParseError:
        raise
    except Exception:  # noqa: BLE001
        raise ParseError('File .xls tidak dapat dibaca') from None
    finally:
        wb.release_resources()


def read_sheet_xlsx(data: bytes) -> list[list[object]]:
    try:
        validate_office_content(data, 'xlsx')  # zip-bomb / macro / struktur
    except UploadError:
        raise ParseError('File .xlsx tidak valid atau tidak aman') from None
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
    except Exception:  # noqa: BLE001
        raise ParseError('File .xlsx tidak dapat dibaca') from None
    try:
        ws = wb.worksheets[0]
        rows: list[list[object]] = []
        empty_run = 0
        for row in ws.iter_rows(values_only=True):
            vals = list(row)
            if all(_is_blank(v) for v in vals):
                empty_run += 1
                if empty_run > MAX_TRAILING_EMPTY:
                    break
            else:
                empty_run = 0
            if len(rows) >= MAX_RAW_ROWS:
                raise _too_many()
            rows.append(vals)
        return rows
    except ParseError:
        raise
    except Exception:  # noqa: BLE001
        raise ParseError('File .xlsx tidak dapat dibaca') from None
    finally:
        wb.close()


def read_csv(data: bytes) -> list[list[object]]:
    if b'\x00' in data:
        raise ParseError('File .csv tidak valid (berisi data biner)')
    text = None
    for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:  # pragma: no cover — latin-1 selalu berhasil
        raise ParseError('Encoding file .csv tidak dikenali')
    rows: list[list[object]] = []
    try:
        for row in csv.reader(io.StringIO(text, newline=''), skipinitialspace=True):
            if len(rows) >= MAX_RAW_ROWS:
                raise _too_many()
            rows.append([c.strip() for c in row])
    except csv.Error:
        raise ParseError('File .csv tidak dapat dibaca') from None
    return rows


_READERS = {'xls': read_sheet_xls, 'xlsx': read_sheet_xlsx, 'csv': read_csv}


# ── Mapper ────────────────────────────────────────────────────────────────────

def _locate(layout: Layout, rows: list[list[object]]) -> tuple[int, dict[str, int]]:
    for idx, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        cells = [_norm(v) for v in row]
        if all(m in cells for m in layout.markers):
            cols: dict[str, int] = {}
            for field, (names, fallback) in layout.columns.items():
                pos = next((i for i, c in enumerate(cells) if c in names), None)
                cols[field] = fallback if pos is None else pos
            return idx + 1, cols
    return layout.fallback_start, {f: fb for f, (_n, fb) in layout.columns.items()}


def _map_one(layout: Layout, cols: dict[str, int], row: list[object], row_no: int) -> StatementRow | None:
    def cell(field: str) -> object:
        idx = cols.get(field)
        return row[idx] if idx is not None and idx < len(row) else None

    try:
        if layout.credit_indicator is not None:
            if _text(cell('indicator')).strip().upper() != layout.credit_indicator:
                return None  # bukan baris kredit
            amount = parse_amount(cell('amount'))
        else:
            raw = cell('amount')
            if _is_blank(raw):
                return None
            amount = parse_amount(raw)
            if amount <= 0:
                return None  # Mandiri: hanya Kredit > 0
        return StatementRow(
            row_no=row_no,
            transaction_date=parse_date(cell('date'), layout.date_formats),
            description=clean_description(cell('description')),
            amount=amount,
        )
    except _RowError as exc:
        reason = str(exc)
    except Exception:  # noqa: BLE001 — defensif: baris rusak tidak boleh menggagalkan parse
        reason = 'data tidak terbaca'
    try:
        desc = clean_description(cell('description'))
    except Exception:  # noqa: BLE001
        desc = ''
    return StatementRow(row_no=row_no, transaction_date='', description=desc, amount=None,
                        error=f'Format baris tidak valid: {reason}')


def _map(layout: Layout, rows: list[list[object]]) -> list[StatementRow]:
    start, cols = _locate(layout, rows)
    out: list[StatementRow] = []
    empty_run = 0
    for i in range(start, len(rows)):
        row = rows[i]
        if layout.stop_rule == 'short_row':
            if len(row) < 2:  # legacy: berhenti bila len(split) <= 1
                break
        else:
            if _is_blank(row[0] if row else None):
                empty_run += 1
                if empty_run >= 2:  # legacy: kolom-1 kosong 2 baris berturut-turut
                    break
                continue
            empty_run = 0
        rec = _map_one(layout, cols, row, i + 1)
        if rec is None:
            continue
        out.append(rec)
        if len(out) > MAX_DATA_ROWS:
            raise ParseError(f'Jumlah transaksi kredit melebihi batas {MAX_DATA_ROWS} baris per upload')
    return out


def map_rows(bank_code: str, kind: str, rows: list[list[object]]) -> list[StatementRow]:
    """Mapper per bank untuk baris mentah (`kind` = 'sheet' untuk xls/xlsx, 'csv')."""
    layouts = SUPPORTED_LAYOUTS.get(bank_code or '')
    layout = layouts.get('csv' if kind == 'csv' else 'xls') if layouts else None
    if layout is None:
        raise UnsupportedFormatError('Format mutasi bank belum didukung')
    return _map(layout, rows)


def parse_statement(bank_code: str, ext: str, data: bytes) -> list[StatementRow]:
    """Baca file mutasi (sinkron, CPU-bound) → baris kredit."""
    ext = (ext or '').lower()
    layout = SUPPORTED_LAYOUTS.get(bank_code or '', {}).get(ext)
    if layout is None:
        raise UnsupportedFormatError(f'Format file .{ext} tidak didukung untuk bank ini')
    return _map(layout, _READERS[ext](data))


async def parse_statement_async(bank_code: str, ext: str, data: bytes) -> list[StatementRow]:
    """`parse_statement` di worker thread — jangan blok event loop (S6)."""
    return await asyncio.to_thread(parse_statement, bank_code, ext, data)


# ── Preview (pasca-parse, tanpa DB) ───────────────────────────────────────────

def build_preview(
    rows: list[StatementRow],
    *,
    filename: str,
    bank_code: str,
    bank_name: str,
    bank_account_no: str,
    product_name: str,
    existing_keys: set[tuple[str, str, Decimal]],
    period_errors: dict[str, str],
    donor_map: dict[str, int],
    default_donor_id: int,
) -> ParseResponse:
    """Validasi per baris (1 pesan/baris): format → nominal → periode → duplikat (menimpa periode).
    Duplikat hanya dicek terhadap DB (`existing_keys`), bukan antarbaris file yang sama (A6)."""
    parsed: list[ParsedRow] = []
    invalid: list[InvalidRow] = []
    total_amount = Decimal('0')
    for sr in rows:
        desc = clean_description(sr.description, fallback=product_name)
        donor_name = extract_donor_name(desc)
        matched = donor_map.get(donor_name) if donor_name else None
        if sr.error:
            msg: str | None = sr.error
        elif sr.amount is None or not sr.amount.is_finite() or sr.amount <= 0:
            msg = 'Nominal tidak valid'
        else:
            msg = period_errors.get(sr.transaction_date)
            if dup_key(sr.transaction_date, desc, sr.amount) in existing_keys:
                msg = 'Data sudah pernah di upload'
        if sr.amount is not None and sr.amount.is_finite():
            total_amount += sr.amount
        row = ParsedRow(
            row_no=sr.row_no,
            bank_account_no=bank_account_no,
            transaction_date=sr.transaction_date,
            description=desc,
            amount=float(sr.amount) if sr.amount is not None and sr.amount.is_finite() else 0.0,
            donor_id=matched if matched is not None else default_donor_id,
            donor_name_from_desc=donor_name,
            is_donor_registered='T' if matched is not None else 'F',
            is_valid=msg is None,
            process_message=msg or 'Valid',
        )
        parsed.append(row)
        if msg:
            invalid.append(InvalidRow(row_no=row.row_no, invalid_message=msg))
    return ParseResponse(
        filename=filename,
        bank_code=bank_code,
        bank_name=bank_name,
        summary=ParseSummary(
            total_record=len(parsed),
            total_valid=len(parsed) - len(invalid),
            total_invalid=len(invalid),
            total_amount=float(total_amount),
        ),
        rows=parsed,
        invalid_rows=invalid,
    )
