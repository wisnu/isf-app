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
