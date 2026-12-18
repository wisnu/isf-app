"""Acak data sensitif di fixture upload ZIS sebelum di-commit.

Yang diacak: nama, NIP/Pernr, no. telp, tgl lahir, tempat lahir (HC), dan teks
keterangan transaksi + no. rekening pengirim (mutasi bank). Yang dipertahankan:
jumlah baris, nominal, tanggal transaksi, kode business area, rekening yayasan,
header/layout file, sehingga hasil parse (total, jumlah donatur) tetap sama.

Seed acak tiap jalan (tidak disimpan) → pemetaan tidak bisa dibalik. Dalam satu
jalan pemetaan konsisten antar file (nama/rekening yang sama → hasil yang sama).

Pakai (butuh xlrd, xlwt, openpyxl):
    python scramble_fixtures.py <dir-asli> <dir-hasil>
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import sys
from pathlib import Path

import openpyxl
import xlrd
import xlwt

SEED = os.urandom(16)

# Kosakata transaksi yang dibiarkan (bukan data pribadi).
KEEP_WORDS = {
    w.lower() for w in '''
    dari ke auto transfer trf wakaf zakat uang melalui penghasilan phasilan profesi maal mal
    infaq infak sedekah sodakoh shodaqoh sadaqah mcm inhousetrf ft link aja fintek bdn
    mandiri ref atmb credt kredit debit debet pajak biaya bunga bagi hasil idr yatim anak
    asuh qurban fidyah fitrah dpu subuh jan feb mar apr mei jun jul agu agt sep okt oktober
    nov des cuti kc kcp kp kj kr dr cr db kt zt in us an dan atau karena allah bismillah
    almarhum alm mustahiq jual beli giro wadiah institusi rekening nama alamat periode
    saldo awal akhir total date period opening closing balance amount record credit
    branch account yayasan amal insani gd bank lt tbk persero pt currency description
    number tgl val rincian transaksi referensi nominal keterangan nomor kel bsi bsm
    '''.split()
}
# Rekening milik yayasan (dipakai parser untuk mencocokkan rekening bank) — jangan diacak.
KEEP_NUMBERS = {'0700000092895', '0700099007754', '07000000099007754', '7203030309'}

FIRST_M = '''ADI AGUS AHMAD ARIF BAGUS BAYU BUDI DANI DEDI DIMAS EKO FAJAR FERI GALIH HADI
HENDRA IKHSAN IRFAN JOKO KURNIA LUTFI MAULANA NANDA RIZAL RUDI SAEFUL TAUFIK WAHYU YOGA
YUSUF ZAINAL'''.split()
FIRST_F = '''AYU CITRA DEWI DIAH DINA ELSA FITRI GITA HANA INDAH INTAN LARAS LINA MAYA MEGA
NADIA NOVI PUTRI RANI RATNA RINA SARI SINTA SITI TIARA UMI VINA WULAN YANTI YULIA'''.split()
LAST = '''ANGGARA HALIM HIDAYAT KURNIA LESTARI MAHARANI NUGRAHA PERMANA PRATAMA PRASETYO
PURNAMA RAHAYU RAMADHAN SANTOSO SAPUTRA SETIAWAN SURYADI WIBOWO WIJAYA YULIANTI'''.split()

CONS, VOWS = 'bcdfghjklmnprstwy', 'aeiou'


def _h(*parts: str) -> int:
    return int.from_bytes(hashlib.blake2b('|'.join(parts).encode(), key=SEED, digest_size=8).digest(), 'big')


_word_cache: dict[str, str] = {}
_num_cache: dict[str, str] = {}
_used_nums: set[str] = set()


def fake_word(word: str) -> str:
    """Kata palsu dengan panjang & pola huruf besar/kecil yang sama."""
    key = word.lower()
    if key not in _word_cache:
        n = _h('w', key)
        out = []
        for i in range(len(key)):
            pool = CONS if i % 2 == 0 else VOWS
            out.append(pool[n % len(pool)])
            n //= len(pool) or 1
            if n == 0:
                n = _h('w', key, str(i))
        _word_cache[key] = ''.join(out)
    fake = _word_cache[key]
    return ''.join(f.upper() if c.isupper() else f for f, c in zip(fake, word))


def fake_digits(num: str, keep_prefix: int = 0) -> str:
    """Angka palsu dengan panjang sama, unik per angka asli."""
    if num in _num_cache:
        return _num_cache[num]
    salt = 0
    while True:
        n = _h('n', num, str(salt))
        body = ''.join(str((n >> (3 * i)) % 10) for i in range(len(num) - keep_prefix))
        out = num[:keep_prefix] + body
        if out not in _used_nums and out != num:
            break
        salt += 1
    _used_nums.add(out)
    _num_cache[num] = out
    return out


_TOKEN = re.compile(r'[A-Za-z]+|\d+')


def scramble_text(text: str) -> str:
    def sub(m: re.Match) -> str:
        t = m.group(0)
        if t.isdigit():
            if len(t) < 8 or t in KEEP_NUMBERS:
                return t  # kode cabang, jam, tanggal, nominal
            return fake_digits(t)
        if len(t) <= 1 or t.lower() in KEEP_WORDS:
            return t
        return fake_word(t)

    return _TOKEN.sub(sub, text)


def fake_person(orig: str, female: bool) -> str:
    n = _h('p', orig)
    first = (FIRST_F if female else FIRST_M)[n % 30]
    parts = [first]
    if (n >> 8) % 4:  # sebagian besar punya nama belakang
        parts.append(LAST[(n >> 12) % len(LAST)])
    if (n >> 20) % 5 == 0:
        parts.insert(1, (FIRST_F if female else FIRST_M)[(n >> 24) % 30])
    return ' '.join(parts)


# ---------------------------------------------------------------- xls I/O
def _copy_xls(src: Path, dst: Path, transform) -> None:
    """Salin .xls sel per sel (tipe teks/angka dipertahankan) dengan transform(sheet_idx, r, c, v)."""
    rb = xlrd.open_workbook(str(src))
    wb = xlwt.Workbook(encoding='utf-8')
    for si, sh in enumerate(rb.sheets()):
        ws = wb.add_sheet(sh.name, cell_overwrite_ok=True)
        for r in range(sh.nrows):
            for c in range(sh.ncols):
                ctype = sh.cell_type(r, c)
                if ctype == xlrd.XL_CELL_EMPTY:
                    continue
                v = transform(si, r, c, sh.cell_value(r, c), sh)
                if v == '':
                    continue
                ws.write(r, c, v)
    wb.save(str(dst))


def scramble_hc(src: Path, dst: Path) -> None:
    # Kolom 0-based: 5 NIP, 6 Pernr, 7 Nama, 9 Tempat lahir, 11 Telp, 12 Tgl lahir, 13 Gender
    cities: list[str] = []
    sh0 = xlrd.open_workbook(str(src)).sheet_by_index(0)
    cities = sorted({sh0.cell_value(r, 9) for r in range(7, sh0.nrows) if sh0.cell_value(r, 9)})

    def t(si, r, c, v, sh):
        if si != 0 or r < 7 or not sh.cell_value(r, 0):
            return v
        nip = str(sh.cell_value(r, 5))
        if c == 5:
            return fake_digits(nip, keep_prefix=2)
        if c == 6:  # Pernr = '000' + NIP[4:9] di file asli; pertahankan relasinya
            return v[:-5] + fake_digits(nip, keep_prefix=2)[4:9] if len(v) >= 5 else v
        if c == 7:
            return fake_person(str(v), str(sh.cell_value(r, 13)).upper() == 'FEMALE')
        if c == 9 and v:
            return cities[_h('c', nip) % len(cities)]
        if c == 11 and v:
            return re.sub(r'(?<=\s)\d+$', lambda m: fake_digits(m.group(0)), str(v)) if ' ' in str(v) else fake_digits(str(v))
        if c == 12 and isinstance(v, float) and v:
            return v + (_h('d', nip) % 731) - 365  # geser ±1 tahun
        return v

    _copy_xls(src, dst, t)


def scramble_bank_xls(src: Path, dst: Path, text_cols: set[int]) -> None:
    def t(si, r, c, v, sh):
        if r == 0 or c not in text_cols or not isinstance(v, str):
            return v
        return scramble_text(v)

    _copy_xls(src, dst, t)


def scramble_bsi_xlsx(src: Path, dst: Path) -> None:
    wb = openpyxl.load_workbook(str(src))
    ws = wb.active
    for row in ws.iter_rows(min_row=13):
        cell = row[2]
        if isinstance(cell.value, str):
            cell.value = scramble_text(cell.value)
    wb.save(str(dst))


def scramble_bsm_csv(src: Path, dst: Path) -> None:
    raw = src.read_bytes().decode('utf-8')
    rows = list(csv.reader(io.StringIO(raw, newline='')))
    for i, row in enumerate(rows):
        if i >= 11 and len(row) > 6:
            row[6] = scramble_text(row[6])
    nl = '\r\n' if '\r\n' in raw else '\n'
    buf = io.StringIO()
    csv.writer(buf, lineterminator=nl).writerows(rows)
    dst.write_text(buf.getvalue(), encoding='utf-8', newline='')


def main(src_dir: str, dst_dir: str) -> None:
    s, d = Path(src_dir), Path(dst_dir)
    d.mkdir(parents=True, exist_ok=True)
    jobs = {
        'zis-hc.xls': lambda a, b: scramble_hc(a, b),
        'zis-multi-bank.xls': lambda a, b: scramble_bank_xls(a, b, {2, 3}),
        'zis-accountstatement-mandiri.xls': lambda a, b: scramble_bank_xls(a, b, {2, 3}),
        'zis-accountstatement-bsi.xlsx': scramble_bsi_xlsx,
        'zis-accountstatement-bsi-csv.xlsx': scramble_bsi_xlsx,
        'zis-accountstatement-bsm-csv.csv': scramble_bsm_csv,
    }
    for name, fn in jobs.items():
        if (s / name).exists():
            fn(s / name, d / name)
            print('ok', name)


if __name__ == '__main__':
    main(*sys.argv[1:3])
