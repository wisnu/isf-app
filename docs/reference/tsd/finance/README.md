# TSD Finance — Index, Arsitektur & Konvensi

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Finance** · untuk review DB & alur proses |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`). Wakaf menyusul (lihat [Cakupan](#cakupan)) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) (struktur *cell* berurutan: penjelasan → pseudo-code → SQL → output) |
| Sumber kebenaran | Kode di branch `dev` per tanggal dokumen. Setiap SQL dikutip dari kode dan diberi rujukan `file:baris` |

> Dokumen ini **tidak untuk dieksekusi**. Tujuannya agar reviewer (BA, DBA, auditor, developer) bisa melihat
> **tabel apa yang di-INSERT/UPDATE/DELETE, kolom diisi dari mana, dan pada langkah mana**, untuk setiap fungsi
> Finance — dipisah antara **Front End** (layar Vue) dan **Back End** (BFF + api-python + DB).

---

<a id="daftar-dokumen"></a>
## 1. Daftar dokumen

| No | Dokumen | Fungsi | `entity_type` otorisasi | Kode transaksi | Tabel utama yang ditulis |
|---|---|---|---|---|---|
| 00 | [00-authorization.md](00-authorization.md) | Mesin maker-checker (save-and-submit, approve/reject, dispatcher, sweeper) + layar Otorisasi & Riwayat | semua | – | `otorisasi.submission`, `otorisasi.approval_log`, `otorisasi.batch_processing` |
| D | [../dispatcher/](../dispatcher/README.md) | **Katalog SQL dispatcher**: semua SQL tiap dispatcher `entity_type` (39 zakat + 1 wakaf) | semua | – | lihat katalog |
| 01 | [01-fund-collection.md](01-fund-collection.md) | Penghimpunan Dana | `penghimpunan` | SD001 | `transaction.transaction`, `transactionitem`, `accounttransactionitem`, `journal*`, `transactionbatch`, `transhistoryofchanges` |
| 02 | [02-fund-distribution.md](02-fund-distribution.md) | Penyaluran Dana | `penyaluran` | DD001 | idem 01 |
| 03 | [03-general-transaction.md](03-general-transaction.md) | Transaksi Umum | `transaksi_umum` | GT | idem 01 |
| 04 | [04-inter-account-transfer.md](04-inter-account-transfer.md) | Transfer Antar Rekening | `transfer_antar_rekening` | TI | idem 01 |
| 05 | [05-amil-income.md](05-amil-income.md) | Penerimaan Amil | `amil_income` | CI | idem 01 |
| 06 | [06-amil-expense.md](06-amil-expense.md) | Pengeluaran Amil | `amil_expense` | CO | idem 01 |
| 07 | [07-cash-advance.md](07-cash-advance.md) | Penyerahan Uang Muka + LPJ/Pengembalian | `uang_muka`, `uang_muka_pengembalian` | CA / CAR (limit: `KK`) | + `accountreceivable`, `financialaccount`, `cashadvancememoinfo`, `cashadvancereturninfo`, `transactionbudget` |
| 08 | [08-receivable.md](08-receivable.md) | Piutang (Pinjam/Bayar) + Debitur Non Karyawan | `piutang` | EAR (pinjam) / PEAR (bayar) | + `accountreceivable`, `financialaccount` |
| 09 | [09-upload-collection.md](09-upload-collection.md) | Upload Penghimpunan (batch, jalur terpisah dari submission) | – (batch `authstatus`) | SDMULTI | `transaction.batchupload`, `batchuploaditem`, `otorisasi.batch_processing`, `fund.donortotalfund` + posting |
| 10 | [10-upload-zis-multi-bank.md](10-upload-zis-multi-bank.md) | Upload ZIS Multi Bank | `zis_multi_bank_upload`, `zis_multi_bank_delete` | SDMULTI | + `fund.donor`, `fund.individualdonor`, `fund.custom_idgen` |
| 11 | [11-upload-hc-zis.md](11-upload-hc-zis.md) | Upload ZIS Rutin (HC ZIS) | `hc_zis_upload`, `hc_zis_delete`, `hc_zis_update_date` | SD002 | + `transaction.humancapitalbatch`, `humancapitalbatchitem` |
| 12 | [12-master-data.md](12-master-data.md) | COA, Kas, Bank, Kas Kecil, Pemilik Anggaran | `bank`, `budget_owner` | – | `transaction.cashaccount`, `financialaccount`, `budgetowner`, `budgetownerhierarchy` |
| 13 | [13-budget.md](13-budget.md) | Anggaran: import, revisi, item, periode | `budget_import`, `budget`, `budget_update`, `budget_delete` | – | `transaction.budget`, `budgetitem`, `budgetperiod`, `budgetrevision` |
| 14 | [14-transaction-history.md](14-transaction-history.md) | Histori Transaksi: hapus transaksi (hapus fisik / tandai) & repost jurnal | – | – | `transaction.transhistoryofchanges`, `journal*` |

Laporan (`/finance/reports/*`), Dashboard, dan Inquiry (kecuali hapus di 14) **read-only** — tidak menulis ke DB
bisnis; katalognya di [§6](#laporan).

---

<a id="cakupan"></a>
## 2. Cakupan

| Termasuk | Tidak termasuk |
|---|---|
| Semua jalur **tulis** modul Finance portal Zakat: FE (layar, payload) → BFF (otorisasi menu & cabang) → api-python (validasi, submission, dispatcher, posting) → DB | Portal Wakaf (mirror sebagian; dokumen terpisah menyusul) |
| SQL INSERT/UPDATE/DELETE **aktual** dari kode, dengan sumber nilai tiap kolom | report-api (read-only, DWH) |
| Matriks skenario → baris yang terbentuk | Modul non-finance yang juga memakai mesin otorisasi (fundraising, GA, HR) — hanya disebut di 00 |

---

<a id="arsitektur"></a>
## 3. Arsitektur & alur umum

```mermaid
flowchart LR
    subgraph FE["Front End · web-vue :5173"]
        V["View Vue<br/>modules/finance/views/**"] --> C["shared/api/client.ts<br/>GET / POST / blob"]
    end
    subgraph BFF["BFF · bff-api :7000"]
        R["modules/finance/*.py<br/>require_menu(key, action)"] --> S["session_ctx<br/>resolve_branch / branch_scope"]
        S --> P["proxy / _forward.py<br/>X-Internal-Token"]
    end
    subgraph API["api-python :8000"]
        RT["router.py"] --> SV["service.py / commit.py / posting.py"]
        SV --> OT["monitoring/authorization<br/>save-and-submit · approve · dispatcher"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T1[("otorisasi.*")]
        T2[("transaction.*")]
        T3[("fund.*")]
    end
    C -- "VITE_API_BASE_URL /api/finance/..." --> R
    P --> RT
    SV --> T2
    SV --> T3
    OT --> T1
    OT -. "dispatcher saat AUTHORIZED" .-> SV
```

Pola tulis transaksi keuangan (maker-checker) — dirinci di [00-authorization.md](00-authorization.md):

```mermaid
flowchart TD
    subgraph F1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        FA(["FE · Isi form, klik Simpan/Ajukan"]) --> B1["BFF · require_menu + resolve_branch"]
        B1 --> A1["api-python · validasi payload"]
        A1 --> S1[("INSERT otorisasi.submission<br/>status PENDING")]
        S1 --> L{"total ≤ limit user?"}
    end
    L -- "Ya (auto-authorize)" --> D
    L -- "Tidak" --> Q(["Antrian Otorisasi (supervisor)"])
    Q -- Reject --> RJ(["REJECTED → bisa revisi ke DRAFT"])
    Q -- Approve --> PR[("UPDATE status PROCESSING")]
    PR -. BackgroundTask .-> D
    subgraph F2["② SESUDAH APPROVE — dispatcher (satu transaksi DB)"]
        D["dispatcher(entity_type)<br/>create_from_payload"] --> W[("INSERT transaction / transactionitem /<br/>accounttransactionitem / journal* / ...")]
        W --> AU[("UPDATE submission AUTHORIZED<br/>result_entity_id")]
        D -- gagal --> PE[("PENDING + dispatch_error")]
    end
```

| Lapisan | Lokasi | Tanggung jawab |
|---|---|---|
| FE | `apps_zakat/web-vue/src/modules/finance/` (`routes.ts`, `views/**`, `components/**`) | Form, validasi ringan, payload ISO date, toast, role `v-if` dari `auth.menus` |
| BFF | `apps_zakat/bff-api/app/modules/finance/{transaction,master,budget,upload,monitoring,inquiry}.py` | `require_menu(menu_key, action)`, kunci cabang (`resolve_branch` / `branch_scope`), inject `user_id`, forward ke api-python |
| api-python | `apps_zakat/api-python/app/modules/finance/**` | Validasi bisnis, simpan submission, dispatcher/posting, jurnal |
| Otorisasi | `api-python/app/modules/finance/monitoring/authorization/` | Lifecycle submission, limit, dispatcher registry (`service.py:_register_defaults`), sweeper |
| DB | `mziss_laz` schema `transaction`, `otorisasi`, `fund`, `accounting`, `enterprise` | Data bisnis. Auth (`isf_auth.audit_log`) di DB auth terpisah |

---

<a id="cara-membaca"></a>
## 4. Cara membaca (berlaku untuk semua dokumen 00–14)

Setiap dokumen fitur memiliki struktur tetap:

1. **Tabel header** (fungsi, menu key, entity_type, kode transaksi, file acuan).
2. **Peta alur** (Mermaid) dipartisi FE / BFF / api-python / DB dan fase sebelum/sesudah approve.
3. **Daftar cell**.
4. **Bagian A · Front End** — cell `A1…An` (route & akses, layar & field, lookup, payload simpan, aksi lain).
5. **Bagian B · Back End** — cell `B1…Bn` (BFF, model input, validasi, submission, dispatch/posting per tabel, hasil & error).
6. **Matriks skenario → data terbentuk**.
7. **Keterlacakan** langkah → cell → `file:baris` → SQL.
8. **Catatan review** — temuan ⚠ (potensi bug, inkonsistensi, pertanyaan terbuka).

| Elemen | Arti |
|---|---|
| `### Cell A3 · Judul` / `### Cell B5 · Judul` | Satu langkah. `A` = Front End, `B` = Back End. Anchor `cell-a3`, `cell-b5` |
| Blok `python` | Pseudo-code alur keputusan yang diringkas dari kode asli (if/else dipertahankan). Bukan kode produksi |
| Blok `sql` | SQL **PostgreSQL** seperti di kode (asyncpg, bind `$1, $2…`). Komentar `-- $1 = …` menjelaskan sumber bind |
| Blok `ts` / `json` | Potongan FE atau contoh payload request/response |
| `> 🧭` | Navigasi: tahap (FE / SIMPAN / APPROVE / DISPATCH / HASIL / Referensi), cell sebelum & sesudah |
| `> Output:` | Baris/tabel yang terbentuk setelah cell |
| `Rujukan:` | `path/file.py:baris` relatif ke `apps_zakat/` |
| ⚠ | Temuan review / perlu verifikasi ke DDL atau data aktual |

Notasi helper di pseudo-code:

| Helper | Arti |
|---|---|
| `sql("B5.a", …)` | Menjalankan SQL berlabel `B5.a` di cell yang sama |
| `tolak(http, kode, pesan)` | Menghentikan proses dengan error (mis. `422 VALIDATION_ERROR`) |
| `async with conn.transaction():` | Batas transaksi DB (rollback otomatis bila exception) |
| `nextval('seq')` | Sequence PostgreSQL |

---

<a id="konvensi-data"></a>
## 5. Konvensi data lintas fitur

| Topik | Aturan |
|---|---|
| Tanggal | FE kirim ISO `YYYY-MM-DD`; tampil `DD-MM-YYYY` via `dmy()`. DB menyimpan `date`/`timestamp` |
| User | `inputer`/`authorizer` disimpan UPPERCASE (dinormalisasi di BFF) |
| Cabang | User `branch_access='single'` dikunci ke `primary_branch` oleh BFF; api-python menerima `branch_code` / `scope_branch` |
| Flag | Kolom flag legacy memakai `'T'`/`'F'` (bukan boolean) — mis. `isclosed`, `isposted` |
| Kolom Indonesia | Tidak di-rename; di-alias saat SELECT. INSERT/WHERE memakai nama asli |
| `entity_type` | Nilai FROZEN (`penghimpunan`, `penyaluran`, …) — kunci `otorisasi.entity_config` & registry dispatcher |
| Jurnal | Satu transaksi bisnis → `transaction.journalblock` (1) → `transaction.journal` (1) → `transaction.journalitem` (≥2, D = K) |
| Riwayat | Perubahan/penghapusan dicatat di `transaction.transhistoryofchanges` |

---

<a id="laporan"></a>
## 6. Katalog fungsi read-only (tidak menulis DB bisnis)

| Grup | Route FE | Sumber data |
|---|---|---|
| Dashboard | `/`, `/dashboard/{consolidated,finance,distribution,collection}` | BFF → api-python / report-api (DWH) |
| Laporan | `/finance/reports/*` (Jurnal Harian, List Transaksi Umum, Kas/Bank Harian, Rekap Kas/Bank, Saldo Bulanan, Trial Balance, Neraca, Arus Kas, Buku Besar, Perubahan Dana (+Detail), Penerimaan/Pengeluaran Amil, Penghimpunan, Penyaluran, Piutang, UPZ, Uang Muka, Realisasi Memo) | BFF `stream_report_api` → report-api :8010 → `dwh.v_*` |
| Inquiry | `/finance/budget/inquiry*`, `/finance/inquiry/{cash-advance,receivable}`, `/finance/transactions/history` (lihat) | api-python `finance/inquiry/**` (SELECT) |

---

<a id="peta-tabel"></a>
## 7. Peta tabel × dokumen

Hasil penelusuran kode per dokumen (I = INSERT, U = UPDATE, D = DELETE). `○` = lewat mesin otorisasi ([00](00-authorization.md)).

| Tabel | 00 | 01 | 02 | 03 | 04 | 05 | 06 | 07① | 07② | 08 | 09 | 10 | 11 | 12 | 13 | 14 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `otorisasi.submission` | IUD | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | | ○ | ○ | ○ | ○ | |
| `otorisasi.approval_log` | I | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | | ○ | ○ | ○ | ○ | |
| `otorisasi.batch_processing` | IUD | | | | | | | | | | IUD | | | | | |
| `transaction.transactionbatch` | | I | I | | | | | | | I | | | | | | |
| `transaction.transaction` | | IU | IU | I | I | I | I | I | I | IU | IU | ID | IUD | | | UD |
| `transaction.transactionitem` | | I | I | I | I | I | I | I | I | I | I | ID | ID | | | D |
| `transaction.accounttransactionitem` | | I | I | I | I | I | I | I | IU | I | I | ID | ID | | | D |
| `transaction.journalblock` / `journal` / `journalitem` | | I | I | I | I | I | I | | I | ID | I | ID | IUD | | | ID |
| `transaction.financialaccount` | | U | U | U | U | U | U | I | U | IU | U | U | U | IUD | | U |
| `transaction.transhistoryofchanges` | | I | I | I | I | I | I | | I | I | I | I | | | | I |
| `transaction.accountreceivable` | | | | | | | | I | | I | | | | | | |
| `transaction.cashadvancememoinfo` / `cashadvancereturninfo` | | | | | | | | I | I | | | | | | | |
| `transaction.transactionbudget` | | | | | | | | I | | | | | | | | |
| `transaction.cashaccount` | | | | | | | | | | | | | | IUD | | |
| `transaction.budgetowner` / `budgetownerhierarchy` | | | | | | | | | | | | | | IUD / ID | | |
| `transaction.budget` / `budgetitem` | | | | | | | | | | | | | | | IUD | |
| `transaction.budgetperiod` / `budgetrevision` | | | | | | | | | | | | | | | I | |
| `transaction.batchupload` / `batchuploaditem` | U | | | | | | | | | | IU | IUD | | | | |
| `transaction.humancapitalbatch` / `humancapitalbatchitem` | | | | | | | | | | | | | IUD | | | |
| `fund.donortotalfund` | | | | | | | | | | | IU | IU | IU | | | U |
| `fund.donor` / `individualdonor` | | | | | | | | | | | | I | I | | | |
| `fund.custom_idgen` | | | | | | | | | | | | IU | | | | |

07① = Penyerahan Uang Muka, 07② = LPJ/Pengembalian. Hanya-baca (tidak ditulis): `otorisasi.entity_config`,
`enterprise.limittransaksi`, `transaction.transactiontype`, `transaction.externaldebtor`, `transaction.budgettransaction`.

---

<a id="temuan"></a>
## 8. Ringkasan temuan review (lintas dokumen)

Detail, bukti `file:baris`, dan dampak ada di bagian **Catatan review** tiap dokumen. Temuan berasal dari pembacaan kode
dan pengecekan skema **read-only** di `mziss_laz_dev` — **belum** diuji E2E dan skema produksi belum dicek.
Status: ✅ = diverifikasi ulang langsung (kode + DDL dev) saat penyusunan index ini; ⚠ = dari penelusuran per dokumen.

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 14 | Repost jurnal: `UPDATE transaction.transaction SET journalno, is_posted='T' WHERE transaction_id=…` — kolom sebenarnya `isposted` / `transactionid` → repost pasti gagal & rollback | ✅ |
| 2 | 13 | INSERT `transaction.budget` (dan `budgetitem`, `budgetperiod`, `budgetrevision`) tidak mengisi PK; kolom NOT NULL tanpa default/trigger di dev → `NotNullViolation` | ✅ (`budget`) |
| 3 | 01, 02 | Dispatcher menulis `authstatus='P'`, `isposted='F'` dan tidak diubah sesudah AUTHORIZED; data legacy & dispatcher lain memakai nilai terotorisasi → transaksi baru bisa tak muncul di laporan yang memfilter `authstatus` | ✅ (kode) |
| 4 | 07 | Dispatcher Penyerahan Uang Muka merujuk banyak kolom/sequence/relasi yang tidak ada di DB dev; tidak membentuk jurnal maupun update saldo | ⚠ |
| 5 | 00, 03–13 | `otorisasi.entity_config` dev tidak memuat beberapa entity terdaftar (`transfer_antar_rekening`, `budget*`); beberapa entity tidak ada di `ENTITY_TRANSACTION_CODE` (selalu PENDING) atau `_ENTITY_MENU` BFF (maker 403 di daftar pengajuan) | ⚠ |
| 6 | 03 | Transaksi Umum: arah UPDATE saldo kas/bank terbalik dibanding fitur lain; item tipe C (penghimpunan) memicu `KeyError` di `total_amount` | ⚠ |
| 7 | 05, 06 | Pengeluaran Amil tanpa mapping limit (tak pernah auto-authorize); leg sumber C20 Penerimaan Amil membuat jurnal tidak seimbang; anggaran per item CO tidak diposting | ⚠ |
| 8 | 09–11 | URL FE upload tidak cocok dengan route BFF; dispatch HC ZIS tidak atomik (retry → posting ganda); server mempercayai hasil validasi klien (ZIS Multi Bank) | ⚠ |
| 9 | 01–08 | Validasi payload baru dijalankan di dispatcher (sesudah approve), bukan saat submit; tidak ada cek saldo / kepemilikan cabang rekening pada beberapa transaksi keluar | ⚠ |
| 10 | 14 | Hapus transaksi = hapus fisik jurnal/item + balik saldo (bukan jurnal balik); hapus transaksi terotorisasi hanya menandai `authstatus='F'` tanpa pemroses | ⚠ |
