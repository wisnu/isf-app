# Specs: Fund Donor Extras (Generate NPWZ · Histori Transaksi Donatur · Non Aktivasi Donatur)

**Portal**: zakat · **Domain**: `fundraising` · **Tanggal**: 2026-12-04 · **Status**: DRAFT — menunggu keputusan user (§9)
**Legacy**: `docs/legacy-apps/fund/` — lihat `MIGRATION_ANALYSIS.md` (sumber semua klaim; K1–K7 di sana)
**Tipe**: CRUD (aksi baris) + Laporan + Custom (aksi massal) + sebagian Approval (rekomendasi §6)

Naming mengikuti CLAUDE.md rule 11: URL/Python/JSON **English**; label UI Indonesia; kolom DB legacy tidak diubah
(alias di SELECT).

---

## 1. Ruang lingkup & apa yang dipakai ulang

| Kebutuhan | Dipakai ulang (jangan duplikasi) | Baru |
|---|---|---|
| Aksi baris donor (NPWZ) | `fundraising/donors/{router,service,schema}.py`, `bff .../donors.py`, `IndividualDonorView.vue`, `CorporateDonorView.vue`, `ScopeBranch`+`in_scope(DONOR,…)`, `_next_donor_no` (pola counter `custom_idgen FOR UPDATE`), lookup `field-of-work` (sudah punya `fnpwz_code`) | endpoint `generate-npwz` + modal |
| Konfirmasi donasi (detail/ubah/hapus/kwitansi) | `donation_confirm_*` (api, bff), `DonationConfirmPage.vue`, `transaction.transhistoryofchanges`, pola `window.print` `BszPrintPage.vue`, `finance/inquiry/transaction_history` (detail + hapus 2 jalur) | perbaikan C1–C5, endpoint detail, kwitansi |
| Histori per donatur | `TablePagination`, `DateField`, `SearchSelect`, export xlsx pola `export_service.py`/`finance/inquiry/*/export.py` (openpyxl) | endpoint + `DonorTransactionHistoryView.vue` |
| Non aktivasi | `fund.donor.status`, `toggle_status` (per donor), `migration.uploadbatch`/`tmp_donorinactivated` (ada di DB) | 3 endpoint + `DonorInactivationView.vue` |
| Otorisasi (bila dipilih) | `otorisasi.submission` + registry dispatcher (`finance/monitoring/authorization`) | entity_type baru (opsional) |

`web-vue/src/modules/fundraising/views/DonorDetailView.vue` = **file kosong 0 byte, tidak di-route** → rekomendasi:
**hapus** (bukan diisi) dan ganti dengan halaman histori (§4) yang dapat di-deeplink dari baris donor
(`/fundraising/donors/history?donor_no=…`). Menjadikannya "halaman detail donatur" lengkap = scope tambahan tanpa
dasar di legacy (legacy `fViewIndividualDonor`/`fVCorporateDonor` = view read-only form edit — bisa ditambahkan di grup lain).

---

## 2. Fitur 1 — Generate NPWZ

### 2.1 Alur
```mermaid
sequenceDiagram
  actor U as PHP/SPVPHP
  participant V as web-vue (Donor list)
  participant B as bff-api
  participant A as api-python
  participant D as mziss_laz
  U->>V: klik "Generate NPWZ" pada baris
  V->>V: modal konfirmasi (tampilkan NPWZ lama bila ada)
  V->>B: POST /api/fundraising/donors/individual/{id}/generate-npwz {force:false}
  B->>B: require_menu(fundraising.donor.individual, edit) + branch_scope
  B->>A: POST … (scope_branch, user_id dari session)
  A->>D: BEGIN; SELECT donor ⨝ individualdonor ⨝ fieldofwork … FOR UPDATE
  A->>A: validasi (fworkid, npwp, economicsector, fnpwzcode; npwz kosong)
  A->>D: SELECT/UPSERT fund.custom_idgen('DONOR.EconomicSector', sektor) FOR UPDATE → seq
  A->>D: UPDATE fund.donor SET npwz=…; INSERT audit
  A-->>B: {data:{donor_id, npwz}}
  B-->>V: 200 → toast + refresh baris
```

### 2.2 Endpoint contract (api-python; BFF mem-proxy path sama, menyuntik `scope_branch`/`user_id`)

| Method | Path | Body | Sukses | Error |
|---|---|---|---|---|
| POST | `/api/fundraising/donors/individual/{donor_id}/generate-npwz` | `{ "force": false }` | `200 {data:{donor_id, donor_no, npwz}}` | `404` bukan di cabang/tidak ada; `422 VALIDATION_ERROR` data belum lengkap; `409 NPWZ_EXISTS` bila sudah terisi & `force=false` |
| POST | `/api/fundraising/donors/corporate/{donor_id}/generate-npwz` | idem | idem | idem |

**Aturan (parity + perbaikan):**
1. Format — individu: `{B-code}.{seq:06d}.{economic_sector}.{kpp}.{pkpp}`; `B-code = fieldofwork.fnpwzcode` dengan `'0'→'B'`;
   korporat: `B-code = 'B2'` bila `corporation ∈ {'C','F'}` selain itu `'B1'`.
   `npwp_clean = npwp` tanpa `.`/`-`/spasi; `kpp = npwp_clean[-6:-3]`; `pkpp = npwp_clean[-3:]`.
   Contoh: fnpwzcode `04`, seq 14, sektor `1`, NPWP `01.234.567.8-123.000` → `B4.000014.1.123.000`.
2. Wajib (422, pesan legacy dipertahankan): `economicsector`, `npwp`, dan (individu) `fworkid` — *Donor harus melengkapi data Bidang Pekerjaan, Bidang Usaha Dan NPWP*.
   Tambahan baru: `fnpwzcode` tidak kosong; `len(npwp_clean) ≥ 6`; NULL diperlakukan kosong (legacy crash).
3. Counter: `SELECT last_id FROM fund.custom_idgen WHERE idname='DONOR.EconomicSector' AND idcode=$sektor FOR UPDATE` → `+1` → UPDATE
   (insert `last_id=1,locked='F'` bila belum ada) **dalam transaksi yang sama** dengan UPDATE donor (legacy memakai commit terpisah → nomor bocor bila gagal).
   ⚠ Semantik legacy `GetLastID` belum terverifikasi (MIGRATION_ANALYSIS §6.1) — pakai pola `last_id+1` seperti `_next_donor_no`; konfirmasi dengan user.
4. **Regenerate**: legacy diam-diam menimpa NPWZ & membakar satu nomor. Baru: bila `npwz` sudah terisi → `409 NPWZ_EXISTS` kecuali `force=true` (hanya SPVPHP/ADM; keputusan D1).
5. Cabang: `in_scope(DONOR, donor_id, scope_branch)` (404 bila di luar cabang). Status donor `N` tetap boleh (parity) — atau tolak (keputusan kecil, default parity).
6. Jejak: log `audit_log` (BFF) dengan `actor`, `donor_id`, `npwz_old→new`. Tidak ada otorisasi (parity: legacy langsung tulis).
7. NPWZ tetap bisa diketik manual di form edit (parity: field editable di legacy & baru).

**Menu key**: tanpa key baru — gunakan `fundraising.donor.individual` / `fundraising.donor.corporate`, action `edit`
(`require_menu(_MENU, action='edit')`; tombol `v-if` `usePermission(...).canEdit`).

**UI**: ikon (Lucide `Hash`/`BadgeCheck`) pada kolom aksi `IndividualDonorView.vue` & `CorporateDonorView.vue`, disabled+tooltip bila data belum lengkap
(list perlu field `economic_sector`, `has_npwp`, `has_work`? → tambah ke row schema ringan; atau biarkan server menolak 422 dan tampilkan pesannya).
Modal konfirmasi (`Modal.vue`, `Button`), loading/toast sukses/gagal (rule 9).

---

## 3. Fitur 2 — Histori / Konfirmasi Transaksi Donasi (peragaan · ubah · hapus · kwitansi)

Sebagian besar sudah ada di `/fundraising/donation-confirm`. Pekerjaan = **perbaiki yang rusak + lengkapi yang kurang**.

### 3.1 Matriks popup legacy → baru

| Popup legacy | Padanan baru | Pekerjaan |
|---|---|---|
| Peragaan Transaksi Detail | Drawer/modal "Detail" di `DonationConfirmPage.vue` memanggil `GET /api/fundraising/donation-confirm/{transaction_id}` (header + item `mutationtype='C'` + kas/bank + status auth/post). Tautan "Lihat jurnal" ke `finance-inquiry transaction-history detail` hanya bila user punya menu finance. | **BARU** |
| Ubah Transaksi → *ganti donatur* (`fEditTransactionDonatur`) | `PUT /api/fundraising/donation-confirm/items/{transaction_item_id}/donor` | **PERBAIKI (C1)** |
| Ubah Transaksi → edit penuh via form sumber | tidak dimigrasi (lihat D7): gunakan **hapus + input ulang** (jika `authstatus='F'`) atau ganti donatur | keputusan |
| Hapus Transaksi | `DELETE /api/fundraising/donation-confirm/{transaction_id}` sudah ada | perbaiki C3/C4 |
| Cetak Kwitansi | `GET /api/fundraising/donation-confirm/{transaction_id}/receipt` (JSON) + halaman cetak FE | **IMPLEMENT (C2)** |
| `pHistoriTransaksiSpv` (hanya Peragaan) | pengguna tanpa aksi `edit`/`hapus` hanya melihat Detail | otomatis via `usePermission` |

### 3.2 Detail — `GET /api/fundraising/donation-confirm/{transaction_id}` (action `detail`)
Response `data`:
`{transaction_id, transaction_no, transaction_date, actual_date, branch_code, branch_name, inputer, auth_status, auth_user, auth_date, is_posted, journal_no,
 description, reference_no, channel:{account_no, account_name}, donor:{donor_id, donor_no, donor_name}, amount,
 items:[{transaction_item_id, account_no, account_name, fund_entity, amount, description}] }`
Diskriminator sama dengan list: `transactioncode IN ('SD001','SD002')` + item `mutationtype='C'`; `in_scope(TRANSACTION,…)`.

### 3.3 Ganti Donatur — `PUT /api/fundraising/donation-confirm/items/{transaction_item_id}/donor` (action `edit`)
Body (English snake_case): `{ "new_donor_id": 123 }` (FE memilih donor via `SearchSelect` yang memanggil list donor; **jangan** kirim `donor_no` string).
Perbaikan atas C1: path param = `transaction_item_id` (row punya `transaction_item_id`); FE mengirim item id, bukan `transaction_id`.

Service (satu transaksi, `FOR UPDATE` pada `transaction.transaction` induk item):
1. Muat item+transaksi; wajib `transactioncode IN ('SD001','SD002')`, `mutationtype='C'`, in-scope cabang (404 bila tidak).
2. Aturan status (rekomendasi D3-A): `authstatus='F'` **dan** `isposted='F'` ⇒ lanjut; selain itu `409` "ajukan lewat otorisasi / Histori Transaksi" (D3-B membuka jalur otorisasi).
3. Donor baru: ada, `status='A'`, in-scope cabang user (IDOR), `donor_id ≠ donor lama` (422 "Donor Transaksi Baru tidak boleh sama…" — pesan legacy), `≠ 1` (donor anonim; D5).
4. `UPDATE transaction.accounttransactionitem SET donorid=$new WHERE transactionitemid=$item`;
   `UPDATE transaction.transaction SET donorid=$new, donorno=$no, donorname=$name, updatedate=now() WHERE transactionid=$tx`
   (legacy mengubah header **dan** item; implementasi lama hanya item & salah tipe).
5. `fund.donortotalfund` — **bila** kebijakan D6 = "dipelihara": kurangi baris donor lama dan tambah donor baru untuk `fundentity` efektif
   (`6` bila `accountno` produk `ProductId==35`, selain itu `ati.fundentity`) **dan** baris total `fundentity=0` (upsert + `fund.seq_donortotalfund`).
6. `INSERT transaction.transhistoryofchanges (historyid=nextval('transaction.seq_transhistoryofchanges'), transactionid, transactionno, userid, processtime, changetype='E')`.
Respons `{data:{transaction_item_id, transaction_id, donor_id}}`. BFF menyuntik `user_id` dari session (bukan dari body).

### 3.4 Hapus — perbaikan
- Pertahankan 404/409/403 existing. Perbaiki **C4**: `authstatus='T'` ⇒ **jangan** diselesaikan di layar ini; kembalikan `409` + arahan "gunakan Histori Transaksi (hapus 2 jalur)" (di sana sudah ada
  `authoperationmode='D'` → antre SPV). Ini menghapus kebutuhan role `SPVFUND`. Legacy pun praktis memblokirnya (`IsSPV` selalu 0).
- Tambah reverse `donortotalfund` bila D6 = dipelihara (parity `OnDelete`). Tetap menolak `isposted='T'` (legacy meninggalkan jurnal yatim — jangan ditiru).

### 3.5 Kwitansi — `GET /api/fundraising/donation-confirm/{transaction_id}/receipt` (action `detail`)
Mengembalikan JSON (bukan PDF) agar FE mencetak dengan `window.print()` mengikuti `BszPrintPage.vue`:
`{transaction_no, received_from, address_lines[2], amount, amount_in_words, organization_name, printed_by, printed_at, paid_date, description, currency_symbol,
 cash_account:{name, code}, lines:[{line, account_code, description, amount}], total}` — field & aturan dari `Voucher.GetKwitansiVoucherDebet`
(`received_from/address` = donor; `lines` = item `mutationtype='C'`; `cash_account` dari sisi non-'C').
- `amount_in_words` (Terbilang): belum ada helper di project → fungsi kecil `app/shared/terbilang.py` (id-ID) atau tanda tangan hanya angka (D8).
- `organization_name` ← parameter global `COMPNAME` (cari padanan di project; bila tak ada → konfigurasi `env`/tabel parameter) — **bukan hardcode**.
- Cek cabang server-side (legacy hanya klien). Boleh untuk `authstatus='F'` (parity) — namun FE saat ini hanya menampilkan tombol bila `'T'`; selaraskan (D8).
- FE: route `/fundraising/donation-confirm/:id/receipt` (named, `meta.menu_key='fundraising.donation.confirm'`); hapus pemanggilan `downloadBlob(...pdf)`.

---

## 4. Fitur 2b — Histori Transaksi per Donatur (`fDonaturTransHistory`)

Legacy **tidak terjangkau** dari menu aktif (K2) — dimigrasi sebagai laporan operasional baru karena diminta user; kandidat dapat ditunda (D2).
`fHistoryDonor` (daftar donatur baru per `JoinDate`) **bukan** bagian ini → serahkan ke grup 009 ("Laporan Data Donatur").

**Menu key baru**: `fundraising.donor.history` (grup "Kegiatan", label "Histori Transaksi Donatur", route `/fundraising/donors/history`,
named `fundraising-donor-history`). Daftar `MENU_KEYS` di `shared/constants/menu-keys.ts` + `meta.menu_key` + seed (3-way).

### 4.1 Alur
```mermaid
sequenceDiagram
  actor U
  participant V as DonorTransactionHistoryView
  participant B as bff-api
  participant A as api-python
  participant D as mziss_laz
  U->>V: pilih donatur (SearchSelect) + periode (DateField) → "Tampilkan"
  V->>B: GET /api/fundraising/donors/{donor_id}/transactions?begin=…&end=…&page=1&page_size=25
  B->>A: + scope_branch
  A->>D: SELECT … FROM transaction.accounttransactionitem ati ⨝ transactionitem ti ⨝ transaction t WHERE ati.donorid=$1 AND t.actualdate ∈ [begin, end+1)
  A-->>V: rows + pagination + summary{period_total, grand_total}
  U->>V: "Ekspor Excel" / "Cetak"
  V->>B: GET …/transactions/export.xlsx   (blob)
```

### 4.2 Endpoint
| Method | Path | Query | Respons |
|---|---|---|---|
| GET | `/api/fundraising/donors/{donor_id}/transactions` | `begin`, `end` (ISO, wajib; `begin ≤ end` else 422 — pesan legacy), `page`, `page_size` (≤200) | `{rows:[{transaction_item_id, transaction_id, transaction_no, actual_date, transaction_code, branch_code, mutation_type, amount, fund_entity, reference_no, description, inputer}], pagination, summary:{period_total, grand_total}}` |
| GET | `/api/fundraising/donors/{donor_id}/transactions/export.xlsx` | sama | xlsx (header: No Donatur, Nama, Periode; kolom: No, Tanggal(DD-MM-YYYY), Jumlah, Keterangan, No Transaksi) |
| GET | `/api/fundraising/donors/lookup/search?q=` | | pencarian donor ringan untuk SearchSelect (cek apakah list donor yang ada sudah cukup — hindari endpoint ganda) |

SQL inti (parameterisasi; tanggal ISO; `CAST` bukan `::`):
```sql
SELECT ti.transactionitemid AS transaction_item_id, t.transactionid AS transaction_id, t.transactionno AS transaction_no,
       to_char(t.actualdate,'YYYY-MM-DD') AS actual_date, t.transactioncode AS transaction_code, t.branchcode AS branch_code,
       ti.mutationtype AS mutation_type, CAST(ti.amount AS float) AS amount, ati.fundentity AS fund_entity,
       t.referenceno AS reference_no, ti.description AS description, t.inputer AS inputer
FROM transaction.accounttransactionitem ati
JOIN transaction.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
JOIN transaction.transaction t ON t.transactionid = ti.transactionid
WHERE ati.donorid = $1 AND t.actualdate >= CAST($2 AS date) AND t.actualdate < CAST($3 AS date) + 1
  [AND t.branchcode = $scope_branch]
ORDER BY t.actualdate, ti.transactionitemid
```
Keputusan perilaku: legacy **tanpa** filter cabang/auth/mutasi — baru: filter `scope_branch` untuk user single-branch (transaksi cabang lain tak terlihat) ⇒ perbedaan **disengaja** (security).
`summary.period_total` = Σ `amount` untuk `mutationtype='C'` dan `fund_entity NOT IN (4,5)` (aturan cetak legacy); `grand_total` = Σ seluruh `C` donor (tanpa batas periode, dibuat konsisten & berlabel) — legacy `TOTALDONASI` mencampur semua entity/mutasi (D2).
Label `fund_entity`: 1 ZAKAT, 2 INFAQ, 3 WAKAF (FROZEN; 4/5 ditampilkan "Lainnya"/disembunyikan di cetak).
Cetak surat ("Laporan Transaksi Donatur" RTF legacy): halaman cetak HTML `window.print()` dengan header donor (no, nama, alamat, NPWZ, NPWP), periode, tabel, total.
Tanda tangan **tidak** di-hardcode (legacy: nama + gambar tetap) — konfigurasi parameter/penanda tangan dari user (D8).

### 4.3 UI (`vue-primevue-zakat-ui`)
`views/donor/DonorTransactionHistoryView.vue`: `PageHeader`; filter (`SearchSelect` donor, `DateField` ×2, tombol "Tampilkan"); **tidak auto-load** (rule 7), empty-state prompt; ekspor disabled sampai ada data;
Paginator di atas tabel, default 25, "Showing X–Y of Z records"; kolom tanggal lewat `dmy()`; deeplink `?donor_no=` mengisi donor & langsung menunggu klik Tampilkan.
Tambah item sidebar di `fundraising/menu.ts` (grup Kegiatan) + route di `routes.ts`.

---

## 5. Fitur 3 — Non Aktivasi Donatur (Autodebet)

Label UI: **"Non Aktivasi Donatur (Autodebet)"** — catatan: SQL legacy tidak memfilter autodebet (K6). Keputusan D4 menyangkut apakah menambah filter
(mis. hanya donatur dengan `fund.donorcommitment`/rekening autodebet) — **tanpa persetujuan user jangan ubah semantik**; parity = semua kandidat.

### 5.1 Alur
```mermaid
sequenceDiagram
  actor U as SPVPHP/ADM
  participant V as DonorInactivationView
  participant B as bff-api
  participant A as api-python
  participant D as mziss_laz
  U->>V: isi Batas Tanggal Donasi Terakhir (default today−3 bulan) → "Tampilkan"
  V->>B: GET /api/fundraising/donors/inactivation/candidates?cutoff_date=…
  B->>A: (+ scope_branch bila single-branch)
  A->>D: query kandidat (5 JOIN) LIMIT page
  A-->>V: rows + pagination + total_count
  U->>V: "Proses Nonaktifasi" → modal: "{total_count} donatur akan dinonaktifkan" (ketik jumlah / centang)
  V->>B: POST /api/fundraising/donors/inactivation/process {cutoff_date, expected_count}
  B->>A: user_id dari session
  A->>D: BEGIN; hitung ulang; bandingkan expected_count (409 bila beda); INSERT uploadbatch; INSERT tmp_donorinactivated; UPDATE donor; COMMIT
  A-->>V: {batch_id, affected}
```

### 5.2 Endpoint
| Method | Path | Request | Respons / Error |
|---|---|---|---|
| GET | `/api/fundraising/donors/inactivation/candidates` | `cutoff_date` (ISO, ≤ hari ini, wajib), `page`, `page_size` | `{rows:[{donor_id, donor_no, donor_name, last_transaction_date}], pagination, total_count}`; `422` bila `cutoff_date > today` ("Tanggal Batas tidak bisa lebih dari tanggal hari ini") |
| GET | `/api/fundraising/donors/inactivation/candidates/export.xlsx` | `cutoff_date` | xlsx: A3 "Tanggal Batas Donasi Akhir DD-MM-YYYY"; kolom No, Tgl Transaksi Terakhir, ID Donatur, Nama Donatur; kosong → 404 "Tidak ada data laporan…" |
| POST | `/api/fundraising/donors/inactivation/process` | `{cutoff_date, expected_count}` | `200 {data:{batch_id, affected}}`; `409 COUNT_MISMATCH` (data berubah sejak preview); `422` tanggal; `403` role |

Query kandidat = SQL pada MIGRATION_ANALYSIS (Fitur 3) dengan nama kolom nyata `fund.donor/individualdonor`, `transaction.*`; parameter `cutoff_date`.
Proses (satu transaksi asyncpg): `batch_id = nextval('migration.seq_uploadbatch')` (sudah ada di DB dev);
`INSERT migration.uploadbatch(id_batch, upload_date, user_input)` (`user_input` = `inputer_id.upper()[:20]`); `INSERT migration.tmp_donorinactivated … SELECT` kandidat;
`UPDATE fund.donor SET status='N', nonactivedate=now(), nonactiveuser=$user WHERE donorid IN (SELECT donorid FROM migration.tmp_donorinactivated WHERE id_batch=$b)`.
Pertahankan penulisan ke tabel `migration.*` agar riwayat & laporan lama (35.710 baris, 6 batch) tetap konsisten (tidak membuat tabel baru).
Guard baru: `expected_count`, `cutoff_date ≤ today` **di server** (legacy hanya klien dan handler-nya bug), batas atas `max 20_000`? (opsional D4), scope cabang bila user single-branch (legacy: tidak ada).
Parity "Aktifkan kembali": tetap per donor lewat `PATCH …/status` yang ada (opsional: isi `nonactivedate/nonactiveuser` juga di `toggle_status` — di luar parity, catat sebagai improvement).

**Menu key baru**: `fundraising.donor.inactivation` (route `/fundraising/donors/inactivation`, name `fundraising-donor-inactivation`).
Actions: `view` (preview+export), `edit` (proses). Role usulan: ADM + SPVPHP (PHP view saja / tanpa akses) — legacy mengizinkan PHP penuh (D4).

### 5.3 UI
`views/donor/DonorInactivationView.vue`: filter `DateField` (max = today), "Tampilkan" (tanpa auto-load), `TablePagination` di atas, tabel (`dmy()`), "Ekspor Excel" (disabled sebelum data), tombol "Proses Nonaktifasi" (`v-if canEdit`, disabled bila 0 baris) → `Modal.vue` konfirmasi memuat jumlah & tanggal batas; loading + toast; setelah sukses muat ulang preview.

---

## 6. Rekomendasi Maker-Checker (permintaan user)

Konteks (CLAUDE.md "Otorisasi"): transaksi keuangan idealnya lewat `otorisasi.submission`. Namun layar ini beroperasi pada baris **yang sudah ada** di `transaction.transaction` dengan
state legacy `authstatus F/T` + `authoperationmode` (mekanisme otorisasi *legacy*, bukan `otorisasi.submission`). Rekomendasi per operasi:

| Operasi | Legacy | Rekomendasi | Alasan |
|---|---|---|---|
| Hapus donasi `authstatus='F'`, belum diposting | langsung | **Langsung** (existing) + `transhistoryofchanges 'D'` + scope cabang + inputer/role | Belum diotorisasi = setara draft; checker nanti tetap menahan |
| Hapus donasi `authstatus='T'` atau `isposted='T'` | blok praktis (IsSPV=0) | **Jangan di layar ini** → Histori Transaksi (jalur 2 yang sudah ada: tandai `authoperationmode='D'` → SPV menyetujui; membalik jurnal/saldo) | Reuse maker-checker yang ada; hilangkan role `SPVFUND` |
| Ganti donatur `F` + belum posting | langsung | **Langsung** + audit `E` | Dampak = siapa yang menerima kredit donasi; sebelum otorisasi masih diperiksa checker |
| Ganti donatur `T`/posted | langsung, tanpa kontrol (celah legacy) | **MVP: blok (409)**. Tahap 2: **entity_type baru `donation_donor_change`** lewat `save-and-submit` → PENDING → SPV approve → dispatcher mengubah donor + `donortotalfund` (daftarkan di `registry`/`service._register_defaults`, seed `otorisasi.entity_config`, renderer payload) | Mengubah penerima kredit pada transaksi ter-otorisasi/bukti setor adalah perubahan sensitif; checker wajib |
| Generate NPWZ | langsung | **Langsung**, audit; `force` regenerate hanya SPV/ADM | Identitas pajak-zakat; bukan keuangan; konsisten dgn edit donor (langsung) |
| Non aktivasi massal | langsung (tanpa kontrol) | **Opsi A (rekomendasi MVP):** langsung tapi SPVPHP/ADM saja + preview + `expected_count` + audit batch. **Opsi B:** via `otorisasi.submission` entity `donor_inactivation_batch` (payload = `{cutoff_date, count, batch preview id}`) agar dua orang menyetujui | Operasi massal reversibel per donor, tapi dampak besar (10.572 di dev) |
| Kwitansi, histori, detail | baca | tanpa checker; scope cabang | — |

> Catatan lintas grup: grup 011 (otorisasi FUND parity) memutuskan apakah **donatur/marketer** itu sendiri wajib lewat otorisasi; jika ya, nonaktivasi/NPWZ idealnya ikut kebijakan itu (cek sebelum build).

---

## 7. Perubahan file (ringkasan — detail di plan.md)

| Layer | File |
|---|---|
| api-python | `fundraising/donors/{router,service,schema}.py` (NPWZ, histori, inactivation — pecah `inactivation/` & `history/` submodul bila >250 baris); `fundraising/donation_confirm_{router,service,schema}.py` (detail, ganti donatur, kwitansi, hapus fix) |
| bff-api | `fundraising/donors.py` (+ route baru), `fundraising/donation_confirm.py` (+ detail; ubah path edit donor) |
| web-vue | `fundraising/views/donor/DonorTransactionHistoryView.vue`, `DonorInactivationView.vue`; `DonationConfirmPage.vue` (detail drawer, edit donor, print); `…/DonationReceiptPage.vue`; list donor (aksi NPWZ); `routes.ts`, `menu.ts`, `shared/constants/menu-keys.ts`; hapus `DonorDetailView.vue` |
| seed | `seed-menu-fundraising-donor-extras.sql` (+ role_menu) |
| DB migration | tidak ada tabel/sekuens baru |
| e2e | `testing/api-e2e/e2e-fund-donor-extras.sh`; pytest `tests/fundraising/` |

## 8. Ketergantungan ke grup lain
- **007 fund-parameter-master**: `fnpwzcode` kosong pada 4 dari 11 bidang pekerjaan → CRUD Bidang Pekerjaan diperlukan agar NPWZ bisa digenerate untuk semuanya (sementara: 422).
- **009 collection-target-reports**: "Laporan Data Donatur" / `fHistoryDonor` (daftar donatur per JoinDate) dan "Laporan Transaksi Per Donatur" (`LapTransaksiAllDonatur`) beririsan dengan histori donatur — koordinasikan agar tidak ada dua halaman serupa.
- **011 fund-otorisasi-parity**: kebijakan maker-checker donatur menentukan jalur NPWZ/nonaktivasi (D3/D4).
- Finance `transaction_history` (hapus 2 jalur, detail jurnal) — dipakai sebagai tujuan rujukan.

## 9. Keputusan yang dibutuhkan dari user
| # | Pertanyaan | Rekomendasi |
|---|---|---|
| D1 | Generate NPWZ masih dipakai? (di menu aktif legacy tidak terjangkau — K1). Kebijakan regenerate bila NPWZ sudah ada | Migrasikan sebagai aksi baris; tolak regenerate kecuali `force` oleh SPV/ADM |
| D2 | Bangun halaman Histori per Donatur walau legacy tersembunyi? `fHistoryDonor` → 009? total donasi: definisi konsisten? hapus `DonorDetailView.vue`? | Ya bangun (kecil), serahkan `fHistoryDonor` ke 009, hapus file kosong |
| D3 | Ganti donatur / hapus pada transaksi sudah otorisasi: MVP blok (A), otorisasi `donation_donor_change` (B), atau lewat Histori Transaksi saja | MVP A; B tahap 2 |
| D4 | Non aktivasi massal: role (legacy ADM;PHP;SPVPHP), langsung vs otorisasi, filter "autodebet" benar-benar ditambahkan? | ADM+SPVPHP, langsung + preview + expected_count (Opsi A); filter autodebet **tidak** diubah tanpa persetujuan |
| D5 | Donor anonim `donorid=1` (HAMBA ALLAH) boleh jadi target "ganti donatur"? | Tolak (parity non-aktivasi mengecualikan) — atau izinkan bila dipakai operasional |
| D6 | `fund.donortotalfund` dipelihara oleh input manual? (dev: 0 baris; hanya upload yang memelihara) | Pertahankan perilaku saat ini; jangan menambah/mengurangi total kecuali baris ada (selaras `transaction_history/delete.py`) |
| D7 | "Ubah Transaksi" penuh (edit lewat form sumber): tidak dimigrasi — ganti dgn hapus+input ulang | Setuju? |
| D8 | Format kwitansi (cetak HTML vs file .docx/.pdf), Terbilang, sumber nama lembaga & penanda tangan (legacy hardcode), boleh cetak saat `authstatus='F'`? | Cetak HTML; perlu contoh kwitansi legacy dari user |
| D9 | Role: `PHP/SPVPHP/BIG/SPVFUND` vs `ADM/FUND/…` (K7) | Ikuti seed yang ada (`ADM/PHP/SPVPHP`); hapus pemeriksaan `SPVFUND` |

## 10. Verifikasi sebelum build (read-only)
(sekuens `migration.seq_uploadbatch`, `fund.seq_donortotalfund` sudah terverifikasi ada); `SELECT … FROM fund.custom_idgen WHERE idname='DONOR.EconomicSector'` vs semantik `GetLastID`;
sample transaksi SD001 dgn `ati.donorid` untuk uji histori; data korporat uji untuk NPWZ.
