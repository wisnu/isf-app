# Fixtures

File uji untuk skenario `needs-fixture`. Tanpa fixture, skenario akan SKIP dengan pesan jelas.
**Jangan commit data donatur asli.** File di sini sudah diacak dengan `tools/scramble_fixtures.py`.

| File | Dipakai | Isi |
|---|---|---|
| `zis-hc.xls` | `upload-hc-zis` | HC rutin 7.229 baris, periode `PERIODE OKTOBER 2026` (di DB dev sudah ada → tampil duplikat) |
| `zis-hc-qa.xls` | `authorization-hc-zis` | 61 baris dari `zis-hc.xls`, periode `PERIODE QA E2E OTORISASI` (submit lalu ditolak) |
| `zis-multi-bank.xls` | `upload-zis-multi-bank`, `authorization-zis-multi-bank` | 12 mutasi, 1 rekening |
| `zis-accountstatement-*.xls/.xlsx/.csv` | `upload-zis-non-routine` (env `ZNR_FIXTURE`) | mutasi Mandiri / BSI / BSM |

## Pengacakan

Yang diacak: nama, NIP/Pernr, no. telp, tgl lahir (geser ±1 tahun), tempat lahir, teks keterangan
transaksi, dan no. rekening pengirim. Yang dipertahankan: jumlah baris, nominal, tanggal transaksi,
business area, rekening yayasan, dan layout file, jadi hasil parse (total per dana, jumlah donatur,
jumlah baris) sama dengan file asli. Seed acak per jalan dan tidak disimpan, jadi pemetaan tidak bisa
dibalik.

```bash
# butuh xlrd, xlwt, openpyxl
python tools/scramble_fixtures.py <folder-file-asli> fixtures/
```

File asli disimpan di luar repo, jangan ditaruh di folder ini.

## Variasi tanggal & nominal (generator)

`tools/generate_fixtures.py` membuat file baru dari fixture di atas dengan tanggal/periode dan nominal
berbeda (layout, nama, dan jumlah baris tetap). Hasilnya ditaruh di `fixtures/generated/`, yang di-gitignore.

```bash
python tools/generate_fixtures.py hc --month 2026-11 --amount random            # PERIODE NOVEMBER 2026
python tools/generate_fixtures.py hc --period "PERIODE QA 01" --amount scale --scale 0.5
python tools/generate_fixtures.py multi-bank --date 2026-12-15 --amount random
python tools/generate_fixtures.py mandiri --month 2026-12 --amount random --seed 7
python tools/generate_fixtures.py all --month 2027-01 --amount random            # semua jenis
```

- `--amount keep|random|scale`: `random` mengalikan tiap nominal ×0,5–2 lalu membulatkannya ke ribuan;
  `scale` mengalikan dengan `--scale`. Dengan `--seed`, hasil acaknya bisa diulang.
- Generator menghitung ulang semua nilai turunan:
  - Total ZIS dan baris GRAND TOTAL (HC).
  - Nominal = Σ produk (Multi Bank; juga Kredit di sheet 2 Mandiri).
  - Saldo berjalan dan total di header (Mandiri/BSI/BSM).
- `--month` memindahkan tanggal ke bulan itu dengan nomor hari yang sama, dipotong ke akhir bulan bila
  perlu. Untuk HC, `--month` juga mengganti periode, jadi batch tidak terdeteksi sebagai duplikat.

Jalankan lewat container bila xlwt belum terpasang di host:
`sudo -n docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v $PWD:/q -w /q isf-zakat-api-python:dev sh -c "pip install -q --target /tmp/x xlwt && PYTHONPATH=/tmp/x python tools/generate_fixtures.py all --month 2027-01 --amount random"`
