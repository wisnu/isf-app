"""Parser Excel import anggaran (validasi tanpa DB, tanpa menulis).

Format (template `template.py`): sheet pertama, baris 1 = header, data mulai baris 2.

| Kolom             | Field        | Aturan                               |
|-------------------|--------------|--------------------------------------|
| Kode Pemilik      | owner_code   | wajib, ≤ 10 karakter                 |
| Kelompok Kegiatan | item_group   | wajib, ≤ 250 karakter                |
| Rincian Kebutuhan | item_name    | wajib, ≤ 60 karakter                 |
| Kode Budget       | budget_code  | wajib, ≤ 10 karakter, unik per owner |
| Nilai Anggaran    | amount       | angka > 0, maks. 2 desimal           |

Kolom dicari berdasarkan nama header (urutan bebas, huruf besar/kecil & spasi diabaikan).
Batas panjang mengikuti kolom DB (`transaction.budget.budgetcode/itemname`,
`budgetitem.budgetitemdescription`, `budgetowner.ownercode`).

Fungsi di sini sinkron (openpyxl/xlrd) — panggil lewat `parse_workbook_async`
(`asyncio.to_thread`) agar tidak memblok event loop (S6).
"""

from __future__ import annotations

import asyncio
import re
from decimal import Decimal, InvalidOperation
from io import BytesIO

from pydantic import BaseModel, Field

MAX_ROWS = 5000

# field → (label header template, alias header yang diterima, panjang maks.)
COLUMNS: dict[str, tuple[str, tuple[str, ...], int | None]] = {
    "owner_code": ("Kode Pemilik", ("kodepemilik", "ownercode", "pemilik"), 10),
    "item_group": ("Kelompok Kegiatan", ("kelompokkegiatan", "itemgroup", "kelompok"), 250),
    "item_name": ("Rincian Kebutuhan", ("rinciankebutuhan", "itemname", "rincian"), 60),
    "budget_code": ("Kode Budget", ("kodebudget", "kodeanggaran", "budgetcode"), 10),
    "amount": ("Nilai Anggaran", ("nilaianggaran", "nilai", "amount", "jumlah"), None),
}
HEADERS: list[str] = [label for label, _, _ in COLUMNS.values()]


class PreviewRow(BaseModel):
    row_number: int
    owner_code: str = ""
    item_group: str = ""
    item_name: str = ""
    budget_code: str = ""
    amount: Decimal | None = None
    errors: list[str] = Field(default_factory=list)


def _norm_header(val: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(val or "").lower())


def _cell_text(val: object) -> str:
    """Nilai sel → teks. Angka bulat (mis. kode 101 tersimpan numeric) → '101'."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _parse_amount(val: object) -> tuple[Decimal | None, str | None]:
    if val is None or (isinstance(val, str) and not val.strip()):
        return None, "Nilai Anggaran wajib diisi"
    if isinstance(val, bool):
        return None, "Nilai Anggaran harus berupa angka"
    try:
        if isinstance(val, (int, float)):
            amount = Decimal(str(val))
        else:
            text = str(val).strip().replace("Rp", "").replace("rp", "").replace(" ", "")
            # Format Indonesia "1.500.000,50" → 1500000.50; "1,500,000.50" → 1500000.50
            if "," in text and "." in text:
                if text.rfind(",") > text.rfind("."):
                    text = text.replace(".", "").replace(",", ".")
                else:
                    text = text.replace(",", "")
            elif "," in text:
                text = text.replace(",", ".") if re.fullmatch(r"-?\d+,\d{1,2}", text) else text.replace(",", "")
            elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
                text = text.replace(".", "")
            amount = Decimal(text)
    except (InvalidOperation, ValueError):
        return None, "Nilai Anggaran harus berupa angka"
    if not amount.is_finite():
        return None, "Nilai Anggaran harus berupa angka"
    if amount <= 0:
        return None, "Nilai Anggaran harus lebih dari 0"
    if amount != amount.quantize(Decimal("0.01")):
        return None, "Nilai Anggaran maksimal 2 angka desimal"
    return amount.quantize(Decimal("0.01")), None


def _iter_xlsx(data: bytes) -> list[list[object]]:
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _iter_xls(data: bytes) -> list[list[object]]:
    import xlrd

    wb = xlrd.open_workbook(file_contents=data)
    ws = wb.sheet_by_index(0)
    return [[ws.cell_value(r, c) for c in range(ws.ncols)] for r in range(ws.nrows)]


def _read_rows(filename: str, data: bytes) -> list[list[object]]:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    try:
        if ext == "xlsx":
            return _iter_xlsx(data)
        if ext == "xls":
            return _iter_xls(data)
    except Exception as exc:  # noqa: BLE001 — file rusak / bukan Excel
        raise ValueError("File tidak dapat dibaca sebagai Excel") from exc
    raise ValueError("Format file tidak didukung. Gunakan .xlsx atau .xls")


def _map_header(header: list[object]) -> dict[str, int]:
    normalized = [_norm_header(h) for h in header]
    mapping: dict[str, int] = {}
    for field, (_label, aliases, _max) in COLUMNS.items():
        for idx, h in enumerate(normalized):
            if h and h in aliases:
                mapping[field] = idx
                break
    missing = [COLUMNS[f][0] for f in COLUMNS if f not in mapping]
    if missing:
        raise ValueError(
            "Kolom wajib tidak ditemukan di baris header: " + ", ".join(missing)
            + ". Gunakan template import anggaran."
        )
    return mapping


def validate_rows(rows: list[PreviewRow]) -> list[PreviewRow]:
    """Validasi tanpa DB (wajib isi, panjang, duplikat Kode Budget per pemilik dalam file).
    Menambah pesan ke `row.errors` (in-place) dan mengembalikan daftar yang sama."""
    seen: dict[tuple[str, str], int] = {}
    for row in rows:
        for field, (label, _aliases, max_len) in COLUMNS.items():
            if field == "amount":
                continue
            value = getattr(row, field)
            if not value:
                row.errors.append(f"{label} wajib diisi")
            elif max_len is not None and len(value) > max_len:
                row.errors.append(f"{label} maksimal {max_len} karakter")
        if row.owner_code and row.budget_code:
            key = (row.owner_code, row.budget_code.lower())
            if key in seen:
                row.errors.append(
                    f"Kode Budget '{row.budget_code}' duplikat dengan baris {seen[key]}"
                )
            else:
                seen[key] = row.row_number
    return rows


def parse_workbook(filename: str, data: bytes) -> list[PreviewRow]:
    """Baca sheet pertama → baris preview + error validasi per baris (tanpa DB).

    ValueError untuk kesalahan tingkat file (bukan Excel, header/kolom hilang,
    tidak ada data, terlalu banyak baris)."""
    raw = _read_rows(filename, data)
    # Header = baris tidak kosong pertama.
    start = next((i for i, r in enumerate(raw) if any(_cell_text(c) for c in r)), None)
    if start is None:
        raise ValueError("File kosong")
    mapping = _map_header(raw[start])

    rows: list[PreviewRow] = []
    for offset, cols in enumerate(raw[start + 1:], start=start + 2):
        if not any(_cell_text(c) for c in cols):
            continue  # baris kosong dilewati

        def cell(field: str) -> object:
            idx = mapping[field]
            return cols[idx] if idx < len(cols) else None

        amount, amount_err = _parse_amount(cell("amount"))
        row = PreviewRow(
            row_number=offset,
            owner_code=_cell_text(cell("owner_code")),
            item_group=_cell_text(cell("item_group")),
            item_name=_cell_text(cell("item_name")),
            budget_code=_cell_text(cell("budget_code")),
            amount=amount,
        )
        if amount_err:
            row.errors.append(amount_err)
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError(f"Maksimal {MAX_ROWS} baris data per file")

    if not rows:
        raise ValueError("Tidak ada baris data di bawah header")
    return validate_rows(rows)


async def parse_workbook_async(filename: str, data: bytes) -> list[PreviewRow]:
    """`parse_workbook` di worker thread — jangan blok event loop (S6)."""
    return await asyncio.to_thread(parse_workbook, filename, data)
