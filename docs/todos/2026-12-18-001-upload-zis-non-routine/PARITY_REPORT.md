# PARITY REPORT — Upload ZIS Non Rutin

```
==== PARITY REPORT ====
FITUR:   Upload ZIS Non Rutin (legacy fFundCollectionUploadBank / List / View)
PORTAL:  zakat
TANGGAL: 2026-12-18
HASIL:   PARTIAL  (1 BLOCKER, 4 MAJOR, 8 MINOR)
```

Metode: baca `MIGRATION_ANALYSIS.md` + `specs.md`, legacy asli (`Bank_data.py` authorize/save, `View_data.py` SQL_RESOURCES), lalu
bandingkan dengan implementasi dan **baris SDULBA legacy nyata di `mziss_laz_dev`** (SELECT read-only; contoh transaksi 1690568,
57.669 transaksi SDULBA, 1990 batch `B`). Kode tidak diubah.

Ringkasan: field, parser, donor, discriminator, role, alur UI, urutan/tabel rollback **sesuai legacy**. Gap utama ada pada
**kolom yang tidak ditulis dispatcher** (dibandingkan data legacy), bukan pada logika bisnis.

---

## BLOCKER

### B1 — `transactionitem.rate` & `ekuivalenamount` tidak ditulis → NULL → hilang dari laporan penghimpunan
- `commit.py:240-247` (item kredit produk) dan `commit.py:265-272` (item debet bank): INSERT tanpa `rate`/`ekuivalenamount`
  (juga `transaction.rate` di `commit.py:217-228`).
- Bukti DB: kedua kolom nullable **tanpa default**; legacy selalu terisi (`rate=1`, `ekuivalenamount=amount`; 0 NULL dari 212.678 item terbaru).
  `dwh.v_collection` menghitung `amount` dari `i.ekuivalenamount` (`infra/db/migrations/dwh/v_collection.sql:23`; definisi live sama)
  → `agg_collection_daily`/dashboard & laporan Penghimpunan akan menjumlah NULL untuk batch baru (transaksi "tidak terlihat").
  `fund_collection/service.py:160-164` dan `general/service.py` sudah mengisi kedua kolom — modul ini ketinggalan.
- Perbaikan: tambahkan `rate, ekuivalenamount` (`1`, `amount`) di kedua INSERT item + `rate=1` di header. Tambah test dispatcher yang
  meng-assert `ekuivalenamount = amount`. (Multi Bank `zis_multi_bank/commit.py` tampaknya punya cacat sama — di luar scope, perlu dicek.)

---

## MAJOR

### M1 — `authorizeduser` = maker, bukan approver (legacy: supervisor)
- `commit.py:168-174` memakai `actor` untuk `uploaduser` **dan** `authorizeduser`; core otorisasi memanggil dispatcher dengan
  `user_id=submitted_by` (`authorization/service.py:344-348`). Legacy: `AuthorizedUser = SecurityContext.UserId` (supervisor, `Bank_data.py:760`);
  data legacy: `uploaduser=RAIS`, `authorizeduser=ADM`. Specs "Keamanan" menyebut `authorizeduser` = approver.
  Juga `transhistoryofchanges 'D'` (rollback) memakai maker pengajuan hapus, legacy memakai user eksekutor.
- Dampak: jejak audit maker-checker menunjukkan maker sebagai pengotorisasi (cek maker≠checker B14 tak terlihat di data bisnis).
  Sudah dicatat security review sebagai "parity Multi Bank" — tetap gap terhadap legacy dan specs.
- Perbaikan: `execute_dispatch` meneruskan `authorized_by` (mis. `approved_by` baris submission) ke dispatcher non-routine
  (kwarg opsional / kunci `_authorized_by` yang diisi server), dipakai untuk `authorizeduser` dan history 'D'.

### M2 — `transaction.transactiondate` = tanggal mutasi (legacy: tanggal proses)
- Data legacy: 57.669/57.669 transaksi SDULBA punya `transactiondate = transactiontime::date` (hari otorisasi) dan
  `actualdate = tanggal mutasi file`; `journal.journal_date = actualdate`, `journal.transaction_date = tanggal proses`
  (contoh: td 2026-01-05, ad 2025-02-28, jurnal 2025-02-28).
- Baru: `commit.py:223` mengisi `transactiondate = actualdate = trx_date` (`$2` dipakai dua kali) dan `journal.transaction_date` via
  `write_journal(tx_date=trx_date)` = tanggal mutasi. `journal_date` cocok legacy; `transactiondate` tidak.
- Dampak: laporan/inquiry yang memfilter `transactiondate` (mis. transaction history) menempatkan transaksi di tanggal mutasi,
  bukan tanggal proses. DWH koleksi memakai `actualdate` → tidak terpengaruh. Tidak ada keputusan K/A yang membahas ini.
- Perbaikan: butuh keputusan. Parity = `transactiondate` tanggal proses (hari dispatch, zona sistem) + `actualdate` tanggal mutasi;
  bila tanggal mutasi dipertahankan, catat sebagai keputusan baru (A9) dan ubah ADR.

### M3 — `transaction.journalblockid` tidak diisi
- Legacy: terisi pada semua 57.669 transaksi (contoh 1921452). Baru: blok dibuat setelah INSERT transaksi (`commit.py:230-236`) dan
  tidak ada UPDATE balik. `dwh.v_journal_daily` & `dwh.v_general_ledger` memakai `LEFT JOIN transaction t ON t.journalblockid = ji.id_journalblock`
  → kolom turunan transaksi (mis. `inputer` di Jurnal Harian) kosong untuk jurnal batch baru.
- Perbaikan: `UPDATE transaction.transaction SET journalblockid = $block_id WHERE transactionid = $tx` setelah blok dibuat (atau buat blok dulu).

### M4 — Nomor transaksi berpotensi duplikat dengan data legacy
- `commit.py:211-212`: `KM-{tahun tgl mutasi}-{cabang}-{cashcode}-{seq_transactionnumber:07d}`. Format cocok (A8), tetapi penghitung legacy
  per-tahun (2024 s/d 116368, 2025 s/d 38241) sedangkan `seq_transactionnumber` di dev = 229. Terbukti: `KM-2025-001-LAZ-0000230` **sudah ada**
  (SDULBA legacy 2025-07-10) dan seq berikutnya menghasilkan nomor yang sama; tidak ada unique index pada `transactionno` → duplikat senyap.
  Setiap baris juga memakai 2 nilai sequence (nomor jurnal ikut `seq_transactionnumber`, `commit.py:213`) → nomor transaksi berlubang (legacy berurutan).
- Perbaikan: pastikan sequence produksi ≥ max suffix legacy per tahun **atau** generate nomor per (tahun, cabang, cashcode) dengan `MAX+1` di bawah advisory lock;
  pakai sequence terpisah untuk nomor jurnal. Naikkan jadi BLOCKER bila sequence produksi < max legacy (cek sebelum go-live).

---

## MINOR

| # | Gap | Lokasi | Saran |
|---|---|---|---|
| m1 | `accounttitype` item bank = `'A'`; data legacy **NULL** (distribusi seluruh DB: NULL/D/Z/C/P, nilai `'A'` tidak pernah ada). Analisis §9 salah mengasumsikan `'A'`. Rollback aman (filter `'D'`). | `commit.py:274-277` | NULL untuk parity, atau konfirmasi tidak ada konsumen. |
| m2 | `channelcode='A'` sesuai kode legacy, tetapi **data legacy persisten NULL** (57.669 baris). `v_collection.channel`: NULL→"Aktiva", `'A'`→"Bank" → batch baru berlabel kanal berbeda dari histori. | `commit.py:223` | Putuskan: pertahankan `'A'` (dokumentasikan) atau NULL. |
| m3 | Audit header tidak diisi: `authuser='AUTO APPROVAL'`, `authaction='A'`, `authdate`, `authoperationmode='I'`, `updatedate` (legacy terisi). | `commit.py:217-228` | Isi dengan nilai AutoApproval legacy. |
| m4 | `transaction.batchid` berisi `batchupload.batchid`; legacy = `transactionbatch.batchid` (mis. 142314). Tanpa FK; 1970 id batch 'B' bertabrakan dengan id `transactionbatch` → join ke `transactionbatch` salah batch. (Rollback tak terpengaruh, memakai `batchuploaditem.transactionid`.) | `commit.py:223-225` | Dokumentasikan atau isi dengan batch transaksi seperti legacy. |
| m5 | `batchuploaditem.authstatus='A'`; legacy `'F'` (356.726/356.726). `validationstatus 'T'` sudah keputusan A3, `authstatus` tidak dibahas. | `commit.py:204-206` | Konfirmasi tidak ada konsumen; catat di specs. |
| m6 | `SubmissionDetailDrawer.vue` tak punya cabang `et === 'zis_non_routine_*'` (Multi Bank punya, `:184,:196`); specs UX-D mewajibkan. Detail tetap tampil lewat `ZisNonRoutinePayload` (renderer). | `SubmissionDetailDrawer.vue:175-205` | Tambah 2 blok info seperti Multi Bank. |
| m7 | Guard anomali hapus legacy (specs Risiko #5: blok bila jumlah transaksi ≠ `totalrecord`) belum ada di `delete_from_payload`/`can_delete`. | `commit.py:323-359` | Hitung item vs `totalrecord` vs transaksi SDULBA; blok bila beda. |
| m8 | Dispatcher `get_bank_account(account_no, None)` tanpa scope cabang `branch_code` submission (validasi hanya di submit; revisi REJECTED sudah dicatat security review, saat ini tak bisa dieksploitasi). | `commit.py:106` | Defense in depth: cocokkan `fa.branchcode` dengan `eff_branch`. |

---

## Dimensi validasi

### 1. Field coverage — ✅ lengkap
Bank (SearchSelect, kode+nama+no rek, wajib) ✅ · Produk Default RO ✅ · Donatur Default RO ✅ · File (accept per bank) ✅ · Keterangan wajib, UPPER, ≤200 ✅ (legacy String(100) → DB 200, disengaja) ·
grid No/Tgl/Keterangan/Nominal/Nama Donatur/Status Donatur/Keterangan Proses ✅ · footer Total Data/Nominal ✅ · hint 3 poin ✅ · tombol Proses/Reset(=Batal) ✅.
`NomorRekening` (kolom grid legacy, diisi bank terpilih) tidak ditampilkan — kolom redundan, ditampilkan di header bank (disengaja, MINOR kosmetik).
Disengaja: Download Template dihapus (K1), `row_no` = nomor baris fisik file, pesan "Transaksi nomor N tidak valid: …" (legacy "Transaksi Nomor N tidak valid, …").

### 2. Role coverage — ✅ (seed `seed-menu-upload-zis-non-routine.sql`)
| Legacy | Seed | Status |
|---|---|---|
| Upload: ACC | ACC view+tambah; KEU, ADM view+tambah | ✅ (KEU/ADM tambahan = **disengaja**, A4 ikut Multi Bank) |
| List: warisan `ADM;SPVKEU;KEU;ACC;SPVACC` | semua 5 role (view/detail; hapus kecuali SPVACC) | ✅ |
| Approve SPVKEU | via `finance.monitoring.authorization` (tidak di seed ini) | ✅ disengaja |
3-way key (`menu-keys.ts` 60-61, `routes.ts` 371-387 dengan `/list` sebelum `/:id`, `menu.ts` 98-99, seed) konsisten ✅. `entity_config` seed ✅ (`keuangan.monitoring.otorisasi`, pola Multi Bank).

### 3. Discriminator — ✅
| Discriminator | Lokasi | |
|---|---|---|
| `batchuploadtype='B'` | list `repository.py:197`, by-id `:231`, insert `commit.py:172`, hapus `:343,488`, dup-check `:108` | ✅ |
| `transactioncode='SDULBA'` | insert `commit.py:223`, rollback `:389` | ✅ |
| `parameterjournalid='10'`, journal code `'10'` | `:244,:269,:287` | ✅ |
| `accounttitype 'D'` produk + filter rollback | `:251,:388` | ✅ (bank `'A'` → m1) |
| `fundentity` map Z1 T2 I2 W3 A4 N5 + 0 | `FUND_ENTITY_MAP`, `:260-261` (2 baris DonorTotalFund) | ✅ |
| `channelcode='A'` | `:223` | ✅ kode / m2 data |
| `authstatus='A'` batch, `validationstatus='T'` (A3) | `:172,:206` | ✅ disengaja |
| `DEF_DONOR` | `get_default_donor_id` / `_get_default_donor` | ✅ |
| `PercentageOfAmil` = `product.percentageofamilfunds` | `repository.py:66`, `commit.py:252` | ✅ |

### 4. Save logic — ✅ dengan catatan
- Maker-checker `save_and_submit('zis_non_routine_upload')`, `ENTITY_TRANSACTION_CODE='SDULBA'`, extractor Σ rows fail-closed (`authorization/service.py`) ✅ (K4).
- Dispatcher: periode semua tanggal → default donor → batch 'B' (`accountno`) → donor baru (JoinDate terawal) → per baris item, transaksi (ref `''`, donor no/name/id, actualdate), kredit produk + debet bank, saldo, DonorTotalFund 2 baris, `write_journal` type `SDULBA`, link item→transaksi, history `I` ✅; satu transaksi asyncpg + advisory lock + re-cek duplikat (A6) ✅.
- Perbedaan **disengaja**: A1 tanpa fallback '001', A2 donor UPPER + abaikan status N + regex terkoreksi (legacy menyimpan `donornamefromdesc='- NAMA'` dan donor bernama "- NAMA"), A7 cabang `primary_branch`, K3 duplikat per rekening, history `I` (legacy SDULBA tak punya baris 'I').
- Tidak sesuai: B1, M1–M4, m1–m5.

### Rollback vs `View_data.py SQL_RESOURCES` — ✅ (16 langkah, tabel sama)
Urutan: tmp group (`'D'`, SDULBA, `batchuploaditem.transactionid`) → lock DonorTotalFund & FinancialAccount NOWAIT → kurangi DonorTotalFund (entitas **dan** 0) → saldo bank/channel & produk → hapus journalitem/block/journal/ati/item/transaksi/batchitem/batch → history `D`. Urutan DELETE sedikit berbeda (FK-safe) tetapi himpunan tabel sama.
Perbedaan (**perbaikan, bukan gap**): (a) pengurang DonorTotalFund di-GROUP per (donor, fundentity) — legacy `UPDATE…FROM` tanpa GROUP hanya menerapkan satu baris bila donor punya >1 transaksi; (b) item bank & ati-nya ikut dihapus (legacy hanya menghapus item 'D', item bank yatim — dibaca dari SQL, tidak diverifikasi di data); (c) re-cek periode (K2) + `can_delete`.
Gap: m7 (guard anomali).

### 5. Parser & UI flow — ✅
Mandiri: header dicari, fallback kol-2 value date `d/m/Y`, desc kol-3, kredit kol-6 >0, stop 2 baris kosong ✅ · BSI xls/xlsx: tgl kol-1, desc kol-3, nominal kol-5, `CR` kol-7 ✅ (K1a) · CSV BSM: baris mulai 12, tgl `YYYYMMDD` [1], `K` [3], nominal [4], desc [6], pakai modul `csv` ✅ · bank lain → "Format mutasi bank X belum didukung" (K1) ✅ · exception per baris → invalid (perbaikan risiko legacy) ✅ · desc kosong→nama produk, newline/backtick dibuang ✅ · pesan "Valid"/periode/"Data sudah pernah di upload" (duplikat menimpa periode) ✅ · all-or-nothing saat submit ✅.
UI: pre-fill defaults saat pilih bank ✅, ganti bank reset ✅, preview 25/50/100 `TablePagination` di atas ✅, `dmy()` ✅, list tanpa auto-load + default 60 hari ✅, detail + status donatur 0/1/2 + Nomor Transaksi ✅, hapus via Modal + `v-if canDelete` ✅.

### Cek keamanan minimum
Scope cabang: banks/defaults/list/detail/delete/parse/submit ✅ (list legacy tak memfilter cabang → **disengaja, keamanan**) · extractor limit = Σ nominal posting, dihitung server ✅ · maker≠checker: default core ✅, tetapi M1 (audit) · pelaku dari session BFF, `_STRIP_BODY_KEYS` ✅ · revalidasi server (nominal, tanggal, periode, duplikat, bank, produk, donor) ✅ · tanpa `v-html`, upload allowlist + signature + batas ukuran/baris ✅.

---

## REKOMENDASI
**CRITICAL (sebelum go-live):** B1 (rate/ekuivalenamount); M4 (verifikasi sequence produksi / unique nomor).
**MEDIUM:** M1 (authorizeduser approver), M3 (journalblockid), M2 (keputusan transactiondate).
**LOW:** m1–m8.

Gap yang sama kemungkinan ada di `zis_multi_bank/commit.py` (B1, M1, M3) — disarankan todo terpisah.

==== END PARITY REPORT ====
