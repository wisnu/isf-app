# TSD Program / Penyaluran — Index, Arsitektur & Konvensi

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Program / Penyaluran** · untuk review DB & alur proses |
| Nama modul di kode | `distribution` — FE `web-vue/src/modules/distribution/`, BFF `bff-api/app/modules/distribution/`, api-python `api-python/app/modules/distribution/` |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) · konvensi cell sama dengan [TSD Finance §4](../finance/README.md#cara-membaca) |
| Sumber kebenaran | Kode di branch `dev` per tanggal dokumen; setiap SQL diberi rujukan `file:baris` (relatif ke `apps_zakat/`) |

> Dokumen ini **tidak untuk dieksekusi**. Tujuannya agar reviewer melihat **tabel apa yang di-INSERT/UPDATE/DELETE,
> kolom diisi dari mana, dan pada langkah mana**, dipisah antara **Front End** dan **Back End**.

Perbedaan utama dengan modul Finance: fungsi-fungsi Program **menulis langsung** ke schema `program` (CRUD dalam satu
transaksi DB) — **tidak** melalui mesin maker-checker `otorisasi.submission`, tanpa jurnal dan tanpa `transhistoryofchanges`.
Saat ini **belum ada keterkaitan data** ke Finance [Penyaluran Dana](../finance/02-fund-distribution.md):
`program.realization.transactionid` tidak pernah diisi (TODO di `distribution/realization/service.py`).

---

## 1. Daftar dokumen

| No | Dokumen | Fungsi (menu) | Menu key | Tabel utama yang ditulis |
|---|---|---|---|---|
| 01 | [01-parameter.md](01-parameter.md) | Jenis Program, Program Penyaluran, Bidang Pekerjaan, Rincian Biaya Realisasi | `distribution.parameter.*` | `program.productgroup`, `product`, `worksector`, `costitem` |
| 02 | [02-mustahiq.md](02-mustahiq.md) | Mustahiq Lembaga & Individu | `distribution.mustahiq.{corporate,personal}` | `program.customer`, `customercorporate`, `customerpersonal`, `mustahiq`, `mustahiqcorporate`, `mustahiqpersonal`, `bankaccountlist`, `mustahiqbankaccount` |
| 03 | [03-partner.md](03-partner.md) | Mitra | `distribution.partner.list` | `program.customer`, `partner` |
| 04 | [04-proposal.md](04-proposal.md) | Proposal Bantuan Dana | `distribution.proposal.list` | `program.proposal` |
| 05 | [05-program-regular-non-regular.md](05-program-regular-non-regular.md) | Program Rutin & Non Rutin | `distribution.program.{regular,non-regular}` | `program.mustahiqproduct` |
| 06 | [06-realization-memo.md](06-realization-memo.md) | Memo Penyaluran Rutin & Non Rutin | `distribution.program.memo-*` | `program.realizationmemo`, `realizationmemodetail` |
| 07 | [07-realization.md](07-realization.md) | Realisasi Program Rutin & Non Rutin | `distribution.realization.*` | `program.realization`, `realizationdetail`, `realizationbudget`, `realizationpartner` |
| 08 | [08-realization-return.md](08-realization-return.md) | Pengembalian Realisasi Program | `distribution.realization-return.list` | `program.realizationreturn`, `realizationreturndetail`, `realizationcost` |
| 09 | [09-monitoring.md](09-monitoring.md) | Monitoring Program Penyaluran (kunjungan) | `distribution.monitoring.list` | `program.visit`, `visitperson`, `visititem` |

Laporan (`/distribution/report/*`) read-only (BFF `reports.py`) — tidak didokumentasikan per tabel.

---

## 2. Arsitektur & alur umum

```mermaid
flowchart LR
    subgraph FE["Front End · web-vue"]
        V["modules/distribution/views/**"] --> C["shared/api/client.ts"]
    end
    subgraph BFF["BFF · bff-api"]
        R["modules/distribution/*.py<br/>require_menu(key, action)"] --> S["scope.py / session_ctx<br/>(cabang)"]
    end
    subgraph API["api-python"]
        RT["distribution/**/router.py"] --> SG["scope_guard.py"]
        SG --> SV["service.py<br/>async with conn.transaction()"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        P[("program.*")]
    end
    C -- "/api/distribution/..." --> R --> RT
    SV -- "INSERT / UPDATE / DELETE langsung" --> P
```

Alur bisnis antar dokumen:

```mermaid
flowchart LR
    PAR["01 Parameter<br/>productgroup · product"] --> PRG["05 Program Rutin/Non Rutin<br/>mustahiqproduct"]
    MUS["02 Mustahiq"] --> PRG
    PROP["04 Proposal"] -.-> PRG
    PRG --> MEMO["06 Memo Penyaluran<br/>realizationmemo"]
    MEMO --> REAL["07 Realisasi<br/>realization*"]
    MITRA["03 Mitra"] -.-> REAL
    REAL --> RET["08 Pengembalian Realisasi"]
    REAL --> MON["09 Monitoring (visit)"]
    REAL -. "belum terhubung (transactionid kosong)" .-> FIN["Finance 02 · Penyaluran Dana"]
```

| Lapisan | Lokasi | Tanggung jawab |
|---|---|---|
| FE | `web-vue/src/modules/distribution/` (`routes.ts`, `menu.ts`, `views/**`) | Form, validasi ringan, payload ISO date, toast, role `v-if` |
| BFF | `bff-api/app/modules/distribution/*.py`, `scope.py` | `require_menu`, kunci cabang, forward ke api-python |
| api-python | `api-python/app/modules/distribution/**`, `scope_guard.py` | Validasi, CRUD transaksional ke `program.*` |

Struktur tiap dokumen, notasi cell (`A` = Front End, `B` = Back End), dan helper pseudo-code sama dengan
[TSD Finance §4](../finance/README.md#cara-membaca).

---

## 3. Peta tabel × dokumen (I = INSERT, U = UPDATE, D = DELETE)

| Tabel | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 |
|---|---|---|---|---|---|---|---|---|---|
| `program.productgroup` / `product` / `worksector` / `costitem` | IUD | | | | | | | | |
| `program.customer` | | IUD | IUD | | | | | | |
| `program.customercorporate` / `customerpersonal` | | IUD | | | | | | | |
| `program.mustahiq` / `mustahiqcorporate` / `mustahiqpersonal` | | IUD | | | | | | | |
| `program.bankaccountlist` / `mustahiqbankaccount` | | ID | | | | | | | |
| `program.partner` | | | IUD | | | | | | |
| `program.proposal` | | | | IUD | | | | | |
| `program.mustahiqproduct` | | | | | IUD | | | | |
| `program.realizationmemo` / `realizationmemodetail` | | | | | | IUD / ID | | | |
| `program.realization` / `realizationdetail` | | | | | | | IUD / ID | | |
| `program.realizationbudget` / `realizationpartner` | | | | | | | ID | | |
| `program.realizationreturn` / `realizationreturndetail` / `realizationcost` | | | | | | | | IUD / ID / ID | |
| `program.visit` / `visitperson` / `visititem` | | | | | | | | | IUD / ID / ID |

Tabel anak (`*detail`, `visitperson`, rekening bank, dll.) di-update dengan pola **DELETE semua + INSERT ulang**.

---

## 4. Ringkasan temuan review (lintas dokumen)

Detail & bukti `file:baris` ada di bagian **Catatan review** tiap dokumen. Sumber: pembacaan kode + skema read-only
`mziss_laz_dev`; belum diuji E2E. ✅ = diverifikasi ulang langsung saat penyusunan index ini.

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 04 | Buat proposal: `SELECT COUNT(*) … FOR UPDATE` ditolak PostgreSQL (aggregate + FOR UPDATE) → create selalu 500; tanggal ISO string ke kolom timestamp juga berisiko `DataError` | ✅ (lock) |
| 2 | 01 | Hapus Program Penyaluran: guard memakai `realization.productid` / `realizationmemo.productid` yang tidak ada → selalu 500 | ✅ |
| 3 | 02 | Mustahiq Individu: `mustahiqformaleducation` integer di-bind string → kemungkinan gagal setiap tambah/ubah; `customer.customerno` tidak pernah diisi | ⚠ |
| 4 | 07 | Edit realisasi mengosongkan `branchcode` (FE tidak kirim, BFF PUT tidak memaksa cabang); `realizationinputuser` selalu NULL; edit membuang budget/partner | ⚠ |
| 5 | 09 | Payload FE monitoring tidak cocok dengan skema server (nama field persons/items) → create/update kemungkinan 422 | ⚠ |
| 6 | 05, 06 | Update program menimpa `ashnaf` = NULL; memo `userinput` selalu NULL; memo bisa diubah/dihapus walau sudah dipakai realisasi | ⚠ |
| 7 | 01–09 | Guard hapus tidak lengkap (Bidang Pekerjaan, Jenis Program, Mitra, Mustahiq); tidak ada cek duplikat/unique index nomor; tanpa lock pada ubah | ⚠ |
| 8 | 08 | Pengembalian realisasi: tidak ada cek "sudah punya pengembalian" & cek cabang di BE; perbandingan total Decimal eksak vs toleransi FE | ⚠ |
