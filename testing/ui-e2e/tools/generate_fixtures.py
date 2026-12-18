"""Generator variasi fixture upload ZIS: ganti tanggal/periode dan nominal.

Memakai fixture teracak di fixtures/ sebagai template (layout, nama, jumlah baris tetap),
lalu menulis file baru dengan tanggal dan/atau nominal berbeda. Semua turunan dihitung
ulang supaya file tetap konsisten: Total ZIS & baris GRAND TOTAL (HC), Nominal = jumlah
produk (multi bank), Kredit sheet 2 = jumlah produk, saldo berjalan & total header (bank).

Contoh (butuh xlrd, xlwt, openpyxl; jalankan dari testing/ui-e2e):
    python tools/generate_fixtures.py hc --month 2026-11 --amount random
    python tools/generate_fixtures.py multi-bank --date 2026-12-15 --amount scale --scale 1.5
    python tools/generate_fixtures.py mandiri --month 2026-12 --amount random --seed 7
    python tools/generate_fixtures.py all --month 2027-01 --amount random

Opsi:
    --month YYYY-MM     geser tanggal ke bulan ini (tanggal-hari dipertahankan, dipotong ke akhir bulan);
                        untuk HC juga mengganti periode → "PERIODE <BULAN> <TAHUN>"
    --date YYYY-MM-DD   (multi-bank) semua baris memakai tanggal ini
    --period TEXT       (hc) teks periode sel A2, mis. "PERIODE QA NOVEMBER 2026"
    --amount MODE       keep (default) | random (×0,5–2, dibulatkan ribuan) | scale (×--scale)
    --scale F           faktor untuk --amount scale (default 2)
    --seed N            hasil acak bisa diulang (default: acak)
    --out PATH          file/folder hasil (default fixtures/generated/)

Hasil di fixtures/generated/ di-gitignore.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import io
import random
import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl
import xlrd
import xlwt

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / 'fixtures'
BULAN = ['JANUARI', 'FEBRUARI', 'MARET', 'APRIL', 'MEI', 'JUNI', 'JULI',
         'AGUSTUS', 'SEPTEMBER', 'OKTOBER', 'NOVEMBER', 'DESEMBER']
CENT = Decimal('0.01')


# ------------------------------------------------------------------ nominal
class Amounts:
    def __init__(self, mode: str, scale: float, rng: random.Random):
        self.mode, self.scale, self.rng = mode, Decimal(str(scale)), rng

    def new(self, old: Decimal) -> Decimal:
        """Nominal baru dengan tanda yang sama."""
        if self.mode == 'keep' or old == 0:
            return old
        sign, a = (-1 if old < 0 else 1), abs(old)
        if self.mode == 'scale':
            return sign * (a * self.scale).quantize(CENT, ROUND_HALF_UP)
        f = Decimal(str(self.rng.uniform(0.5, 2.0)))
        if a >= 1000:
            return sign * max(Decimal(1000), (a * f / 1000).quantize(Decimal(1), ROUND_HALF_UP) * 1000)
        return sign * max(Decimal(1), (a * f).quantize(Decimal(1), ROUND_HALF_UP))


def split(parts: list[Decimal], old_total: Decimal, new_total: Decimal) -> list[Decimal]:
    """Bagi new_total sesuai proporsi parts; selisih pembulatan masuk ke bagian terbesar."""
    if old_total == 0:
        return parts
    out = [(p * new_total / old_total).quantize(CENT, ROUND_HALF_UP) for p in parts]
    if any(out):
        i = max(range(len(out)), key=lambda k: abs(out[k]))
        out[i] += new_total - sum(out)
    return out


def dec(v) -> Decimal:
    if v in (None, ''):
        return Decimal(0)
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    s = str(v).strip().replace(',', '').replace('IDR', '').strip()
    neg = s.endswith('-')
    d = Decimal(s.rstrip('-') or 0)
    return -d if neg else d


def grouped(d: Decimal) -> str:
    return f'{d:,.2f}'


def like(orig, d: Decimal):
    """Tulis d dengan format sel asal: float tetap float, teks '1,234.00' tetap teks."""
    if isinstance(orig, float):
        return float(d)
    if isinstance(orig, int):
        return int(d)
    return grouped(d)


# ------------------------------------------------------------------ tanggal
def shift(d: date, month: str | None) -> date:
    if not month:
        return d
    y, m = map(int, month.split('-'))
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def month_bounds(month: str) -> tuple[date, date]:
    y, m = map(int, month.split('-'))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


# ------------------------------------------------------------------ xls I/O
def read_xls(path: Path) -> list[tuple[str, list[list]]]:
    book = xlrd.open_workbook(str(path))
    out = []
    for sh in book.sheets():
        rows = [[sh.cell_value(r, c) if sh.cell_type(r, c) != xlrd.XL_CELL_EMPTY else None
                 for c in range(sh.ncols)] for r in range(sh.nrows)]
        out.append((sh.name, rows))
    return out


def write_xls(path: Path, sheets: list[tuple[str, list[list]]]) -> None:
    wb = xlwt.Workbook(encoding='utf-8')
    for name, rows in sheets:
        ws = wb.add_sheet(name, cell_overwrite_ok=True)
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                if v not in (None, ''):
                    ws.write(r, c, v)
    wb.save(str(path))


# ------------------------------------------------------------------ generator per jenis
def gen_hc(src: Path, dst: Path, a: argparse.Namespace, amt: Amounts) -> str:
    (name, rows), *rest = read_xls(src)
    period = a.period or (f'PERIODE {BULAN[int(a.month[5:]) - 1]} {a.month[:4]}' if a.month else rows[1][0])
    rows[1][0] = period
    funds, total_col = range(17, 23), 23
    grand = [Decimal(0)] * 7
    r = 7
    while r < len(rows) and rows[r][0]:
        vals = [amt.new(dec(rows[r][c])) for c in funds]
        for k, c in enumerate(funds):
            rows[r][c] = float(vals[k])
        rows[r][total_col] = float(sum(vals))
        for k, v in enumerate(vals + [sum(vals)]):
            grand[k] += v
        r += 1
    if r < len(rows):  # baris GRAND TOTAL (kolom A kosong)
        for k, c in enumerate(list(funds) + [total_col]):
            rows[r][c] = float(grand[k])
    write_xls(dst, [(name, rows), *rest])
    return f'periode "{period}", {r - 7} baris, grand total {grouped(grand[6])}'


def gen_multi_bank(src: Path, dst: Path, a: argparse.Namespace, amt: Amounts) -> str:
    (name, rows), *rest = read_xls(src)
    total = Decimal(0)
    for row in rows[1:]:
        if not row[0]:
            continue
        d = datetime.strptime(row[1], '%d/%m/%Y').date()
        d = date.fromisoformat(a.date) if a.date else shift(d, a.month)
        row[1] = d.strftime('%d/%m/%Y')
        old = dec(row[4])
        new = amt.new(old)
        parts = split([dec(v) for v in row[5:18]], old, new)
        for k, c in enumerate(range(5, 18)):
            if row[c] not in (None, ''):
                row[c] = like(row[c], parts[k])
        row[4] = like(row[4], new)
        total += new
    write_xls(dst, [(name, rows), *rest])
    return f'{len(rows) - 1} baris, total {grouped(total)}'


def gen_mandiri(src: Path, dst: Path, a: argparse.Namespace, amt: Amounts) -> str:
    (n1, s1), (n2, s2), *rest = read_xls(src)
    first = s1[1]
    balance = dec(first[6]) - dec(first[5]) + dec(first[4])
    credit_total = Decimal(0)
    for i in range(1, len(s1)):
        row = s1[i]
        dt = datetime.strptime(row[0], '%d/%m/%Y %H:%M:%S')
        nd = shift(dt.date(), a.month)
        row[0] = datetime.combine(nd, dt.time()).strftime('%d/%m/%Y %H:%M:%S')
        row[1] = shift(datetime.strptime(row[1], '%d/%m/%Y').date(), a.month).strftime('%d/%m/%Y')
        old_cr, old_db = dec(row[5]), dec(row[4])
        cr, db = amt.new(old_cr), amt.new(old_db)
        balance += cr - db
        row[4], row[5], row[6] = like(row[4], db), like(row[5], cr), like(row[6], balance)
        credit_total += cr
        if i < len(s2):  # sheet 2: baris sama, Kredit Bank = jumlah produk
            r2 = s2[i]
            r2[1] = row[1]
            parts = split([dec(v) for v in r2[5:15]], dec(r2[4]), cr)
            for k, c in enumerate(range(5, 15)):
                if r2[c] not in (None, ''):
                    r2[c] = like(r2[c], parts[k])
            r2[4] = like(r2[4], cr)
    write_xls(dst, [(n1, s1), (n2, s2), *rest])
    return f'{len(s1) - 1} mutasi, kredit {grouped(credit_total)}, saldo akhir {grouped(balance)}'


def gen_bsi(src: Path, dst: Path, a: argparse.Namespace, amt: Amounts) -> str:
    wb = openpyxl.load_workbook(str(src))
    ws = wb.active
    opening = dec(ws['B4'].value)
    balance, cr_sum, db_sum, cr_n, db_n = opening, Decimal(0), Decimal(0), 0, 0
    for row in ws.iter_rows(min_row=13):
        if not row[0].value:
            continue
        dt = datetime.strptime(str(row[0].value), '%Y-%m-%d %H:%M:%S')
        row[0].value = datetime.combine(shift(dt.date(), a.month), dt.time()).strftime('%Y-%m-%d %H:%M:%S')
        new = amt.new(dec(row[4].value))
        row[4].value = like(row[4].value, new)
        if row[5].value == 'DB':
            balance -= new; db_sum += new; db_n += 1
        else:
            balance += new; cr_sum += new; cr_n += 1
        row[7].value = grouped(balance)
    if a.month:
        lo, hi = month_bounds(a.month)
        ws['B3'].value = f'{lo:%d %b %Y} - {hi:%d %b %Y}'
    ws['B5'].value = f'IDR {grouped(balance)}'
    ws['B6'].value = f'IDR {grouped(-db_sum)}'
    ws['B7'].value = db_n
    ws['B8'].value = f'IDR {grouped(cr_sum)}'
    ws['B9'].value = cr_n
    wb.save(str(dst))
    return f'{cr_n} kredit {grouped(cr_sum)}, {db_n} debit, saldo akhir {grouped(balance)}'


def gen_bsm(src: Path, dst: Path, a: argparse.Namespace, amt: Amounts) -> str:
    raw = src.read_text(encoding='utf-8')
    rows = list(csv.reader(io.StringIO(raw, newline='')))
    balance = dec(rows[5][1])
    cr_sum = db_sum = Decimal(0)
    for row in rows[11:]:
        if len(row) < 7:
            continue
        d = shift(datetime.strptime(row[1].strip(), '%Y%m%d').date(), a.month)
        row[1] = f' {d:%Y%m%d}'
        is_debit = row[3].strip() == 'D'
        new = amt.new(abs(dec(row[4])))
        balance += -new if is_debit else new
        if is_debit:
            db_sum += new
        else:
            cr_sum += new
        row[4] = f' {new:.2f}-' if is_debit else f' {new:.2f}'
        row[5] = f' {balance:.2f}'
    if a.month:
        lo, hi = month_bounds(a.month)
        rows[4][1] = f'{lo:%Y%m%d} - {hi:%Y%m%d}'
    rows[6][1] = f'{balance:.2f}'
    rows[7][1] = f'{db_sum:.2f}-'
    rows[8][1] = f'{cr_sum:.2f}'
    nl = '\r\n' if '\r\n' in raw else '\n'
    buf = io.StringIO()
    csv.writer(buf, lineterminator=nl).writerows(rows)
    dst.write_text(buf.getvalue(), encoding='utf-8', newline='')
    return f'kredit {cr_sum:,.2f}, debit {db_sum:,.2f}, saldo akhir {balance:,.2f}'


KINDS = {
    'hc': ('zis-hc.xls', gen_hc),
    'multi-bank': ('zis-multi-bank.xls', gen_multi_bank),
    'mandiri': ('zis-accountstatement-mandiri.xls', gen_mandiri),
    'bsi': ('zis-accountstatement-bsi.xlsx', gen_bsi),
    'bsm': ('zis-accountstatement-bsm-csv.csv', gen_bsm),
}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('kind', choices=[*KINDS, 'all'])
    p.add_argument('--month', help='YYYY-MM')
    p.add_argument('--date', help='YYYY-MM-DD (multi-bank)')
    p.add_argument('--period', help='teks periode HC (sel A2)')
    p.add_argument('--amount', choices=['keep', 'random', 'scale'], default='keep')
    p.add_argument('--scale', type=float, default=2.0)
    p.add_argument('--seed', type=int)
    p.add_argument('--template-dir', type=Path, default=FIXTURES)
    p.add_argument('--out', type=Path, default=FIXTURES / 'generated')
    a = p.parse_args()
    if a.month and not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', a.month):
        p.error('--month harus YYYY-MM')
    if a.date:
        date.fromisoformat(a.date)
    if a.kind != 'multi-bank' and a.kind != 'all' and a.date:
        p.error('--date hanya untuk multi-bank (pakai --month untuk jenis lain)')

    amt = Amounts(a.amount, a.scale, random.Random(a.seed))
    tag = '-'.join(x for x in [a.month or a.date, a.amount if a.amount != 'keep' else None] if x) or 'copy'
    kinds = list(KINDS) if a.kind == 'all' else [a.kind]
    for kind in kinds:
        tpl, fn = KINDS[kind]
        src = a.template_dir / tpl
        stem, ext = tpl.rsplit('.', 1)
        dst = a.out if (a.out.suffix and len(kinds) == 1) else a.out / f'{stem}-{tag}.{ext}'
        dst.parent.mkdir(parents=True, exist_ok=True)
        print(f'{dst}: {fn(src, dst, a, amt)}')


if __name__ == '__main__':
    main()
