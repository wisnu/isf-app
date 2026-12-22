# TSD Laporan — Grup 04: General Affair & HR

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL laporan (read-only) · portal **Zakat** · grup `ga-hr` (`generalaffair` + `hr`) |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode / file migrasi dan diberi rujukan `file:baris`. Path relatif ke `apps_zakat/` kecuali diawali `infra/` atau `docs/` |
| Portal | Zakat saja (`mziss_laz` / dev `mziss_laz_dev`). Modul Personalia/GA/HR tidak ada di `apps_wakaf/report-api/app/modules/` (hanya `dashboard`, `finance`, `report`); header view: "JANGAN apply ke mziss_wakaf" (`v_ga_fixed_asset.sql:2`, `v_hr_*.sql`) |
| Laporan | GA: 2 laporan dokumen + 1 daftar aset + 5 laporan ATK. HR: daftar karyawan, rekap absensi, rekap gaji, + 2 export per-orang (slip gaji, kartu pelatihan) = 13 entri |
| Di luar cakupan | Dashboard (dikerjakan worker lain). Laporan Finance. Program/Fundraising → [03-program-fundraising.md](03-program-fundraising.md) |

> Dokumen ini **tidak untuk dieksekusi**. Format mengikuti [`TSD_sample.md`](../../TSD_sample.md) dan
> [`finance/README.md` §4 "Cara membaca"](../finance/README.md#cara-membaca). `⚠` = temuan review / perlu verifikasi ke DB.
> Tidak ada query ke DB yang dijalankan saat menyusun dokumen ini; seluruh isi berasal dari pembacaan kode.

## Daftar isi

| Laporan (label menu FE) | Anchor | Menu key | Endpoint report-api | View / tabel utama |
|---|---|---|---|---|
| Laporan Dokumen Masuk | [#incoming-document](#incoming-document) | `generalaffair.report.incoming-document` | `GET /api/generalaffair/report/incoming-document` | `personalia.dokumenmasuk` ⋈ `dokumen` ⋈ `jenisdokumen` (**tabel langsung**) |
| Laporan Dokumen Keluar | [#outgoing-document](#outgoing-document) | `generalaffair.report.outgoing-document` | `…/outgoing-document` | `personalia.dokumenkeluar` ⋈ `dokumen` ⋈ `jenisdokumen` (**tabel langsung**) |
| Laporan Daftar Aset | [#assets](#assets) | `generalaffair.report.asset-list` | `GET /api/generalaffair/report/assets` | `dwh.v_ga_fixed_asset` |
| Lap. Penerimaan ATK | [#stationery-receipt](#stationery-receipt) | `generalaffair.report.stationery-receipt` | `…/stationery-receipt` | `dwh.v_ga_atk_receipt` |
| Lap. Retur ATK | [#stationery-return](#stationery-return) | `generalaffair.report.stationery-return` | `…/stationery-return` | `dwh.v_ga_atk_return` |
| Lap. Pemakaian ATK | [#stationery-usage](#stationery-usage) | `generalaffair.report.stationery-usage` | `…/stationery-usage` | `dwh.v_ga_atk_usage` |
| Lap. ATK Hilang/Rusak | [#stationery-disposal](#stationery-disposal) | `generalaffair.report.stationery-disposal` | `…/stationery-disposal` | `dwh.v_ga_atk_disposal` |
| Lap. Rekap ATK | [#stationery-recap](#stationery-recap) | `generalaffair.report.stationery-recap` | `…/stationery-recap` | `dwh.v_ga_atk_mutation` |
| Laporan Daftar Karyawan | [#employee-list](#employee-list) | `hr.report.employee-list` | `GET /api/hr/report/employee-list` | `dwh.v_hr_employee_list` |
| Rekap Absensi (Laporan Rekapitulasi Absensi) | [#attendance-recap](#attendance-recap) | `hr.report.attendance-recap` | `GET /api/hr/report/attendance-recap` | `dwh.v_hr_attendance_recap` |
| Laporan Rekap Gaji Karyawan | [#payroll-recap](#payroll-recap) | `hr.report.payroll-recap` | `GET /api/hr/report/payroll-recap` | `dwh.v_hr_payroll_recap` |
| Slip & Riwayat Penggajian → export slip gaji | [#payroll-slip](#payroll-slip) | `hr.payroll.slips` (aksi `detail`) | `GET /api/hr/payroll/slips/{slip_id}/export.xlsx` | `personalia.salaryhistory`, `salaryitemhistory`, … (**tabel langsung**) |
| Data Karyawan → export Kartu Pelatihan | [#training-card](#training-card) | `hr.trainings` *atau* `hr.employees` (aksi `view`) | `GET /api/hr/report/training-card/{employee_id}/export.xlsx` | `personalia.employee`, `employeetraining`, … (**tabel langsung**) |
| *(bagian bersama)* | [#view-dwh](#view-dwh) | – | – | definisi semua view DWH grup ini |
| *(ringkasan temuan)* | [#temuan](#temuan) | – | – | – |

<a id="fakta-umum"></a>
## Fakta umum

| Fakta | Nilai | Sumber |
|---|---|---|
| Alur | web-vue (route + `meta.menu_key`) → bff-api (`require_menu`, resolusi cabang) → `get_report_api` (JSON) / `stream_report_export` (xlsx) → report-api → SQL | – |
| Mount router report-api | Semua modul grup ini di-mount `prefix="/api"`: dokumen `main.py:69`, aset `:70`, ATK `:71`, HR report `:72`, absensi `:73`, rekap gaji `:74`, slip `:75` | `report-api/app/main.py:69-75` |
| Dua pool DB | **Pool DWH** (`fetch_all_dwh`, `ping_dwh`) untuk laporan berbasis `dwh.v_*`; **pool bisnis** (`fetch_all`, `fetch_one`, `ping`) untuk laporan yang membaca tabel `personalia.*` langsung (dokumen, slip, kartu pelatihan). Keduanya `max_size=10`, `command_timeout=30` dtk, `default_transaction_read_only=on` | `report-api/app/shared/db.py:20, 48-62, 102-116` |
| Timeout BFF | JSON `get_report_api` 30 dtk; export `stream_report_export` 60 dtk | `bff-api/app/services/proxy.py:10, 50-55, 66-79` |
| Auth menu di BFF | `require_menu(key, action)`; bila `action` kosong diturunkan dari method (`GET` ⇒ `view`) | `bff-api/app/services/auth.py:359-365` |
| Cabang di BFF | Tidak ada satu helper seragam — lihat tiap entri: dokumen memakai `_resolve_branch` lokal (`document.py:22-39`); aset `_resolve_optional_branch` (`assets.py:55-65`); ATK `_branch_filter` (`stationery.py:92-104`); HR `_report_branch` + `session_ctx.resolve_branch` / `branch_scope` (`session_ctx.py:56-79, 138-153`) | – |
| Aturan `session_ctx.resolve_branch` | `all` ⇒ `requested or primary or default`; `single` ⇒ hanya `primary_branch`, cabang lain ⇒ 403 `BRANCH_DENIED` | `bff-api/app/services/session_ctx.py:56-79` |
| `session_ctx.branch_scope` | `all` ⇒ `{}`; `single` ⇒ `{"scope_branch": primary}` (403 bila `primary` kosong) | `session_ctx.py:138-153` |
| Sumber nilai bind | Semua filter user lewat parameter bind `$n`; fragmen yang diinterpolasi (`{clause}`, `{where}`, `{view}`, `{CAP}`) hanya konstanta / hasil builder internal (view dari whitelist `TX_REPORTS`) | – |
| Mode FE | Mount hanya memuat lookup filter (`loadAssetTypes`, `loadWorkUnits`, …); data laporan baru diminta setelah tombol "Tampilkan" (mis. `PayrollRecapReportView.vue:135` "data laporan TIDAK dimuat otomatis"; `EmployeeReportView.vue:116`; `AttendanceRecapReportView.vue:110`; `AssetReportView.vue:145`). Halaman ATK/Dokumen: teks "Tampilkan" ada di Dokumen Masuk/Keluar & Rekap ATK; empat laporan transaksi ATK tidak mengandung kata itu ⚠ (perilaku muat belum diverifikasi) | – |
| Tidak ada audit di BFF | Berbeda dengan fundraising, laporan GA/HR tidak menulis `audit_log` per tampil/ekspor (⚠ termasuk rekap gaji dan slip yang sensitif) | – |

---

# Bagian I — General Affair

BFF: `bff-api/app/modules/generalaffair/{document,assets,stationery}.py` (prefix `/api/generalaffair`).
Desain: `docs/todos/2026-12-06-004-ga-atk-inventory/`, `docs/todos/2026-12-06-002-ga-fixed-asset-depreciation/`.

<a id="incoming-document"></a>
## Laporan Dokumen Masuk

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.incoming-document` (`web-vue/src/shared/constants/menu-keys.ts:113`) |
| Route FE | `/generalaffair/report/incoming-document` (`generalaffair/routes.ts:113-116`) → `modules/generalaffair/views/document/LaporanDokumenMasukView.vue`; menu `generalaffair/menu.ts:67` |
| Endpoint BFF | `GET /api/generalaffair/report/incoming-document` (`document.py:291-317`), `…/export.xlsx` (`:320-345`); `require_menu("generalaffair.report.incoming-document")` (`:18`), tanpa `action` ⇒ `view` |
| Cabang | `_resolve_branch(request, None)` (`document.py:22-39`): param klien **tidak dibaca** — `all` ⇒ `None` (semua cabang); `single` ⇒ `primary_branch` (403 bila kosong). Hasil diteruskan sebagai `branch=` |
| Endpoint report-api | `GET /api/generalaffair/report/incoming-document` (`generalaffair/document/router.py:36-46`), `…/export.xlsx` (`:49-66`) |
| Parameter → bind | `date_from`,`date_to` (wajib; `date_to + 1 hari`) → `$1`,`$2`; `id_jenis_dokumen` → `$3` bila truthy; `branch` → `$n` bila truthy |
| Paginasi / urutan | **Tanpa paginasi**: report-api mengembalikan **semua** baris `{rows, total: len(rows)}` (`router.py:46`); BFF meneruskan `page`/`page_size` tetapi report-api tidak mendeklarasikannya (diabaikan). `ORDER BY dm.tanggalterima DESC, d.dokumenid DESC`. Tidak ada CAP |

```sql
-- DI.1 (generalaffair/document/service.py:39-53) satu-satunya query; dipakai data & export (router.py:43, :56)
SELECT
    d.nomor,
    jd.namajenisdokumen AS nama_jenis_dokumen,
    dm.pengirim,
    d.perihal,
    CAST(d.tanggaldokumen AS VARCHAR) AS tanggal_dokumen,
    CAST(dm.tanggalterima AS VARCHAR) AS tanggal_terima,
    d.keterangan,
    d.branchcode
FROM personalia.dokumenmasuk dm
JOIN personalia.dokumen d ON dm.dokumenid = d.dokumenid
JOIN personalia.jenisdokumen jd ON d.idjenisdokumen = jd.idjenisdokumen
WHERE {clause}
ORDER BY dm.tanggalterima DESC, d.dokumenid DESC;
-- {clause} (service.py:27-35), urutan:
--   dm.tanggalterima >= $1 AND dm.tanggalterima < $2          -- $1 = date_from ; $2 = date_to + 1 hari
--   [ AND d.idjenisdokumen = $3 ]                             -- bila id_jenis_dokumen
--   [ AND d.branchcode = $n ]                                 -- bila branch
-- Python (service.py:57-60): tanggal_dokumen/tanggal_terima dipotong ke 10 karakter (YYYY-MM-DD)
```

**Sumber**: tabel langsung (bukan DWH) — `personalia.dokumenmasuk`, `personalia.dokumen`, `personalia.jenisdokumen`. Tipe: `tanggalterima`/`tanggaldokumen` = `timestamp` (`datadictionary/personalia.md:569, 635`) ⇒ rentang `>= $1 AND < $2+1` tepat.
Ekspor: SQL sama (`router.py:56`); xlsx `build_incoming_document_xlsx` tanpa SQL.

**Catatan review**
- Cabang = `dokumen.branchcode` (cabang dokumen). Param `branch` di report-api dipercaya apa adanya.
- ⚠ **Tanpa batas baris / paginasi**: rentang lebar menarik seluruh dokumen ke memori dan ke respons JSON (BFF `page_size` tak berefek). Tidak ada `CAP`/`REPORT_TOO_LARGE`.
- Pembeda jenis dokumen hanya lewat join `dokumenmasuk` (tidak ada `d.tipedokumen='M'`), sedangkan Keluar memakai `d.tipedokumen='K'`.
- Query langsung ke tabel transaksional (bukan datamart) memakai pool bisnis dengan `command_timeout=30`.

---

<a id="outgoing-document"></a>
## Laporan Dokumen Keluar

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.outgoing-document` (`menu-keys.ts:114`) |
| Route FE | `/generalaffair/report/outgoing-document` (`routes.ts:119-122`) → `views/document/LaporanDokumenKeluarView.vue`; menu `menu.ts:68` |
| Endpoint BFF | `GET /api/generalaffair/report/outgoing-document` (`document.py:349-375`), `…/export.xlsx` (`:378-402`); `require_menu("generalaffair.report.outgoing-document")` (`:19`) |
| Cabang | `_resolve_branch(request, None)` (seperti Dokumen Masuk) |
| Endpoint report-api | `router.py:69-79`, export `:82-99` |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2` (`date_to + 1 hari`); `id_jenis_dokumen` → `$3`; `branch` → `$n` |
| Paginasi / urutan | Tanpa paginasi/CAP; `ORDER BY d.tanggaldokumen DESC, d.dokumenid DESC` |

```sql
-- DO.1 (generalaffair/document/service.py:86-101) satu-satunya query; dipakai data & export (router.py:76, :89)
SELECT
    d.nomor,
    jd.namajenisdokumen AS nama_jenis_dokumen,
    dk.tujuan,
    d.perihal,
    CAST(d.tanggaldokumen AS VARCHAR) AS tanggal_dokumen,
    CAST(dk.tanggalkirim AS VARCHAR) AS tanggal_kirim,
    d.keterangan,
    dk.workunitid,
    dk.statuskirim
FROM personalia.dokumenkeluar dk
JOIN personalia.dokumen d ON dk.dokumenid = d.dokumenid
JOIN personalia.jenisdokumen jd ON d.idjenisdokumen = jd.idjenisdokumen
WHERE {clause}
ORDER BY d.tanggaldokumen DESC, d.dokumenid DESC;
-- {clause} (service.py:74-82):
--   d.tipedokumen = 'K' AND d.tanggaldokumen >= $1 AND d.tanggaldokumen < $2
--   [ AND d.idjenisdokumen = $3 ]
--   [ AND d.branchcode = $n ]
```

**Sumber**: tabel langsung `personalia.dokumenkeluar`, `dokumen`, `jenisdokumen`.

**Catatan review**
- Cabang = `dokumen.branchcode`.
- Filter tanggal memakai **`tanggaldokumen`**, bukan `tanggalkirim` (kolom tanggal kirim hanya ditampilkan) — ⚠ bisa berbeda dari ekspektasi pengguna "dokumen yang dikirim pada periode".
- `workunitid` keluar sebagai ID mentah (tidak di-join ke nama unit kerja).
- ⚠ Tanpa paginasi/CAP (lihat Dokumen Masuk).

---

<a id="assets"></a>
## Laporan Daftar Aset

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.asset-list` (`menu-keys.ts:119`) |
| Route FE | `/generalaffair/report/asset-list` (`routes.ts:125-128`, title "Laporan Daftar Aset") → `views/assets/AssetReportView.vue`; menu `menu.ts:69` |
| Endpoint BFF | `GET /api/generalaffair/report/assets` (`assets.py:369-395`), `…/export.xlsx` (`:398-425`); `require_menu("generalaffair.report.asset-list", action='view')` (`:28, :372, :401`) |
| Cabang | `_resolve_optional_branch` (`assets.py:55-65`): `all` ⇒ cabang klien (trim+UPPER) atau `None` bila kosong/`ALL`; `single` ⇒ `resolve_branch(request, None-or-bp)` ⇒ `primary_branch` (cabang lain 403; **`ALL` ⇒ diam-diam menjadi cabang sendiri**, bukan 403) |
| Endpoint report-api | `GET /api/generalaffair/report/assets` (`generalaffair/assets/router.py:25-51`), `…/export.xlsx` (`:54-89`) |
| Parameter → bind | `asset_type_id` (≥1) → `$n`; `category` (1 karakter, default `A`): hanya `T`/`K` yang memfilter → `$n`, selain itu semua; `register_date_from`/`register_date_to` (`date.fromisoformat`; awal>akhir ⇒ 422) → `$n`; `status` (hanya `'1'`/`'2'` yang berlaku) → `$n`; `branch` (strip+UPPER) → `$n` |
| Paginasi / urutan | `ORDER BY asset_type_name ASC, register_number ASC, deprasset_id ASC`; halaman `LIMIT $k OFFSET $k+1`; export `LIMIT 50000` (**tanpa** pemeriksaan `REPORT_TOO_LARGE` — terpotong diam-diam bila > CAP) |

```sql
-- AS.1 (generalaffair/assets/service.py:107-118) ringkasan total (halaman saja, :95)
SELECT
    COUNT(*) AS total_assets,
    CAST(COALESCE(SUM(init_value), 0) AS FLOAT8) AS total_init_value,
    CAST(COALESCE(SUM(depreciation_accum_value), 0) AS FLOAT8) AS total_accum_value,
    CAST(COALESCE(SUM(book_value), 0) AS FLOAT8) AS total_book_value
FROM dwh.v_ga_fixed_asset
{where};
-- {where} = _build_where (service.py:13-54): kosong, atau "WHERE " + AND dari fragmen (urutan):
--   [ asset_type_id = $n ]                -- bila asset_type_id
--   [ category = $n ]                     -- hanya bila category.upper() IN ('T','K')
--   [ register_date >= $n ]               -- bila register_date_from
--   [ register_date <= $n ]               -- bila register_date_to
--   [ status = $n ]                       -- hanya bila status IN ('1','2')
--   [ branch_code = $n ]                  -- bila branch

-- AS.2 (generalaffair/assets/service.py:125-131) halaman data
SELECT
    deprasset_id,
    register_number,
    asset_name,
    asset_type_id,
    asset_type_name,
    parent_type_code,
    parent_type_name,
    category,
    fund_entity,
    model,
    CAST(register_date AS VARCHAR) AS register_date,
    CAST(init_value AS FLOAT8) AS init_value,
    CAST(depreciation_accum_value AS FLOAT8) AS depreciation_accum_value,
    CAST(book_value AS FLOAT8) AS book_value,
    CAST(depreciation_value AS FLOAT8) AS depreciation_value,
    depreciation_sequence,
    depreciation_state,
    status,
    CAST(retire_date AS VARCHAR) AS retire_date,
    retire_reason,
    description,
    branch_code,
    branch_name
FROM dwh.v_ga_fixed_asset
{where}
ORDER BY asset_type_name ASC, register_number ASC, deprasset_id ASC
LIMIT $k OFFSET $k+1;                      -- $k = len(params)+1

-- AS.3 (generalaffair/assets/service.py:175-181) export — kolom (_SELECT_COLS) & {where} sama dengan AS.2
SELECT <_SELECT_COLS sama dengan AS.2>
FROM dwh.v_ga_fixed_asset
{where}
ORDER BY asset_type_name ASC, register_number ASC, deprasset_id ASC
LIMIT 50000;
```

**View**: `dwh.v_ga_fixed_asset` → [definisi](#v-ga-fixed-asset).
**Tabel sumber**: `personalia.depreciableasset` (`deprassettype='F'`) ⋈ `personalia.fixedasset` ⟕ `personalia.fixedassettype` (×2: tipe & induk) ⟕ `transaction.branchlocation`.

**Catatan review**
- Cabang = `depreciableasset.branchcode`.
- ⚠ **Export terpotong diam-diam** di 50.000 baris (`LIMIT {CAP}`), tidak ada cek `total > CAP` seperti laporan distribution/fundraising.
- ⚠ `INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid` — bila relasi 1:N, aset terduplikasi dan `SUM` ringkasan menggandakan; verifikasi kardinalitas ke DB.
- Nilai uang `NUMERIC(20,4)` di-cast `FLOAT8` (pembulatan floating point pada total).
- `category` & `status` yang tidak dikenal **tidak ditolak**, hanya diabaikan (tidak ada filter) ⇒ nilai salah menampilkan semua aset.
- Dua query terpisah (agregat + halaman) tanpa transaksi bersama.
- `branch_name` memakai LEFT JOIN `transaction.branchlocation` (satu baris per cabang diasumsikan).

---

<a id="stationery-receipt"></a>
## Lap. Penerimaan ATK

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.stationery-receipt` (`menu-keys.ts:169`) |
| Route FE | `/generalaffair/report/stationery-receipt` (`routes.ts:174-177`, title "Lap. Penerimaan ATK") → `views/stationery/StationeryReceiptReportView.vue`; menu `menu.ts:70` |
| Endpoint BFF | `GET /api/generalaffair/report/stationery-receipt` dan `…/export.xlsx` — didaftarkan oleh `_register_report('receipt', menu)` (`stationery.py:456-512`; loop `:518-519`); `require_menu(menu_key, action='view')` (`:56-62, :481, :499`) |
| Cabang | `_branch_filter` (`stationery.py:92-104`): `all` ⇒ cabang klien atau `None` (kosong/`ALL`); `single` ⇒ terkunci `primary_branch`, cabang lain **atau `ALL` ⇒ 403 `BRANCH_DENIED`** |
| Endpoint report-api | `GET /api/generalaffair/report/stationery-receipt` & `…/export.xlsx` — rute dibuat dinamis oleh `_register_tx('receipt')` (`stationery/router.py:44-86`, loop `:89-90`) |
| Parameter → bind | `date_from`,`date_to` (wajib, `YYYY-MM-DD`; awal>akhir ⇒ 422) → `$1`,`$2`; `inv_id` (≥1) → `$3`; `branch` → `$n`; BFF memvalidasi ISO & rentang (`stationery.py:126-130`) |
| Paginasi / urutan | `ORDER BY transaction_date ASC, transaction_id ASC, transaction_item_id ASC`; halaman `LIMIT/OFFSET` + `COUNT(*) OVER()`; export `LIMIT 50001` lalu cek |

Satu query generik untuk keempat laporan transaksi (receipt / return / usage / disposal); `{view}` dipilih dari whitelist `TX_REPORTS` (`stationery/service.py:17-22`): `receipt → dwh.v_ga_atk_receipt` (punya `po_number`, `receive_by`), `return → dwh.v_ga_atk_return`, `usage → dwh.v_ga_atk_usage`, `disposal → dwh.v_ga_atk_disposal`.

```sql
-- ST.1 (stationery/service.py:57-77, _tx_query) query dasar — dipakai halaman & export
SELECT {cols}, COUNT(*) OVER() AS _total
FROM {view}                                       -- dwh.v_ga_atk_receipt | _return | _usage | _disposal (whitelist)
WHERE transaction_date >= $1 AND transaction_date <= $2
      [ AND inv_id = $3 ]                         -- bila inv_id
      [ AND branch_code = $n ]                    -- bila branch (di-UPPER & trim, _norm_branch :48-50)
ORDER BY transaction_date ASC, transaction_id ASC, transaction_item_id ASC;
-- {cols} = _TX_COLS_BASE (service.py:24-39), {extra} hanya untuk receipt:
    transaction_id,
    transaction_item_id,
    transaction_no,
    CAST(transaction_date AS VARCHAR) AS transaction_date,
    branch_code,
    {extra}
    inv_id,
    inv_code,
    inv_name,
    unit_code,
    CAST(qty AS FLOAT8) AS qty,
    item_description,
    tx_description,
    input_user
--   {extra} (receipt) = "po_number,\n    receive_by,"  (service.py:75) ; return/usage/disposal: kosong

-- ST.2 (stationery/service.py:108-110) halaman: ST.1 + paginasi
<ST.1> LIMIT $n+1 OFFSET $n+2;                    -- $n+1 = page_size ; $n+2 = (page-1)*page_size
-- Bila halaman kosong dan page > 1 (service.py:112-115): query ulang halaman 1 (LIMIT 1 OFFSET 0) untuk mengambil `_total`

-- ST.3 (stationery/service.py:130) export
<ST.1> LIMIT 50001;                               -- CAP+1 ; > 50000 baris ⇒ ValueError ⇒ 422 "Data melebihi batas export 50.000 baris"
```

Keempat laporan transaksi memakai SQL & parameter yang sama (hanya `{view}` berbeda); entri [Retur](#stationery-return), [Pemakaian](#stationery-usage), [Hilang/Rusak](#stationery-disposal) merujuk ke sini.

**View**: `dwh.v_ga_atk_receipt` → [definisi](#v-ga-atk-receipt).
**Tabel sumber**: `personalia.transaction` ⋈ `inventorytransaction` ⋈ `transactionitem` ⋈ `inventorytransactionitem` ⋈ `inventory` ⟕ `inventoryunit`; diskriminator hardcoded di view: `t.transactiontype='I'`, `ti.transactionitemtype='I'`, `inv.invtype='N'`, `it.invtranstype='R'` (Receipt).

**Catatan review**
- Cabang = `personalia.transaction.branchcode`.
- ⚠ **Ekspor memuat `CAP+1` baris ke memori** sebelum cek (`LIMIT 50001`) — wajar, tetapi `COUNT(*) OVER()` dihitung untuk seluruh hasil pada tiap halaman (window atas seluruh baris terfilter).
- ⚠ `JOIN personalia.transactionitem ti ON ti.transactionid = t.transactionid` dan `JOIN inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid` tanpa `iti.invid` ↔ `ti` relasi lain; satu `transactionitem` tanpa item inventori tersaring (INNER JOIN) — wajar.
- Filter tanggal `transaction_date` view sudah `CAST(t.transactiondate AS DATE)`; batas akhir inklusif (`<= $2`) tepat.
- `receive_by` & `po_number` di-cast `VARCHAR(100)` di view — kolom sumber `inventorytransaction.ponumber/receiveby`.

---

<a id="stationery-return"></a>
## Lap. Retur ATK

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.stationery-return` (`menu-keys.ts:170`) |
| Route FE | `/generalaffair/report/stationery-return` (`routes.ts:180-183`) → `StationeryReturnReportView.vue`; menu `menu.ts:71` |
| Endpoint BFF / report-api | `…/stationery-return` (+ `/export.xlsx`) — `_register_report('return', …)` / `_register_tx('return')` (lihat [Penerimaan](#stationery-receipt)) |
| Cabang, parameter, paginasi | Identik dengan [Penerimaan ATK](#stationery-receipt) |
| SQL | `ST.1`–`ST.3` dengan `{view} = dwh.v_ga_atk_return` (tanpa kolom `po_number`/`receive_by`) |

**View**: `dwh.v_ga_atk_return` → [definisi](#v-ga-atk-return) (diskriminator `it.invtranstype='T'`).
**Catatan review**: sama dengan Penerimaan. ⚠ Kode jenis `'T'` = retur; dalam Rekap, `T` berarti pengurang stok (`signed = -qty`, `service.py:153-154`) — pastikan "retur" berarti retur ke pemasok (bukan pengembalian dari pemakai).

---

<a id="stationery-usage"></a>
## Lap. Pemakaian ATK

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.stationery-usage` (`menu-keys.ts:171`) |
| Route FE | `/generalaffair/report/stationery-usage` (`routes.ts:186-189`) → `StationeryUsageReportView.vue`; menu `menu.ts:72` |
| Endpoint BFF / report-api | `…/stationery-usage` (+ `/export.xlsx`) — `'usage'` |
| Cabang, parameter, paginasi | Identik dengan [Penerimaan ATK](#stationery-receipt) |
| SQL | `ST.1`–`ST.3` dengan `{view} = dwh.v_ga_atk_usage` |

**View**: `dwh.v_ga_atk_usage` → [definisi](#v-ga-atk-usage) (diskriminator `it.invtranstype='U'`).

---

<a id="stationery-disposal"></a>
## Lap. ATK Hilang/Rusak

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.stationery-disposal` (`menu-keys.ts:172`) |
| Route FE | `/generalaffair/report/stationery-disposal` (`routes.ts:192-195`, title "Lap. ATK Hilang/Rusak") → `StationeryDisposalReportView.vue`; menu `menu.ts:73` |
| Endpoint BFF / report-api | `…/stationery-disposal` (+ `/export.xlsx`) — `'disposal'` |
| Cabang, parameter, paginasi | Identik dengan [Penerimaan ATK](#stationery-receipt) |
| SQL | `ST.1`–`ST.3` dengan `{view} = dwh.v_ga_atk_disposal` |

**View**: `dwh.v_ga_atk_disposal` → [definisi](#v-ga-atk-disposal) (diskriminator `it.invtranstype='D'`).

---

<a id="stationery-recap"></a>
## Lap. Rekap ATK

| Item | Nilai |
|---|---|
| Menu key | `generalaffair.report.stationery-recap` (`menu-keys.ts:173`) |
| Route FE | `/generalaffair/report/stationery-recap` (`routes.ts:198-201`) → `StationeryRecapReportView.vue`; menu `menu.ts:74` |
| Endpoint BFF | `GET /api/generalaffair/report/stationery-recap` & `…/export.xlsx` (`_register_report('recap', …)`, `stationery.py:456-512`, `is_recap` ⇒ meneruskan `search`, bukan `inv_id`); `require_menu("generalaffair.report.stationery-recap", action='view')` |
| Cabang | `_branch_filter` (seperti Penerimaan) |
| Endpoint report-api | `GET /api/generalaffair/report/stationery-recap` (`stationery/router.py:93-111`), `…/export.xlsx` (`:114-133`) |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2`; `branch` → `$3` (bila ada); `search` (≤100 karakter) → `$n` sebagai `%escape(search)%` (escape `\`,`%`,`_`, `service.py:53-54`) pada `inv_code`/`inv_name` |
| Paginasi / urutan | `GROUP BY inv_id`, `ORDER BY MAX(inv_code) ASC, inv_id ASC`; halaman `LIMIT/OFFSET` + `COUNT(*) OVER()`; export `LIMIT 50001` |

```sql
-- RK.1 (stationery/service.py:212-227 _recap_query; 148-209 SQL) — _RECAP_BASE.format(filters=…) + _RECAP_SELECT
WITH base AS (
    SELECT inv_id, inv_code, inv_name, unit_code, branch_code, transaction_id,
           transaction_date, inv_trans_type, qty,
           CASE inv_trans_type WHEN 'R' THEN qty WHEN 'T' THEN -qty
                               WHEN 'U' THEN -qty WHEN 'D' THEN -qty ELSE 0 END AS signed
      FROM dwh.v_ga_atk_mutation
     WHERE transaction_date <= $2
       AND inv_trans_type IN ('R', 'T', 'U', 'D', 'S')
       {filters}
),
ob AS (
    SELECT DISTINCT ON (inv_id, branch_code)
           inv_id, branch_code, transaction_date AS od, transaction_id AS oid, qty AS oqty
      FROM base
     WHERE inv_trans_type = 'S' AND transaction_date < $1
     ORDER BY inv_id, branch_code, transaction_date DESC, transaction_id DESC
),
oc AS (
    SELECT DISTINCT ON (inv_id, branch_code)
           inv_id, branch_code, transaction_date AS od, transaction_id AS oid, qty AS oqty
      FROM base
     WHERE inv_trans_type = 'S'
     ORDER BY inv_id, branch_code, transaction_date DESC, transaction_id DESC
),
per_branch AS (
    SELECT b.inv_id, b.branch_code,
           MAX(b.inv_code) AS inv_code, MAX(b.inv_name) AS inv_name, MAX(b.unit_code) AS unit_code,
           COALESCE(MAX(ob.oqty), 0) + COALESCE(SUM(b.signed) FILTER (
               WHERE b.inv_trans_type <> 'S' AND b.transaction_date < $1
                 AND (ob.od IS NULL OR (b.transaction_date, b.transaction_id) > (ob.od, ob.oid))
           ), 0) AS opening_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'R' AND b.transaction_date >= $1), 0) AS receipt_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'T' AND b.transaction_date >= $1), 0) AS return_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'U' AND b.transaction_date >= $1), 0) AS usage_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'D' AND b.transaction_date >= $1), 0) AS disposal_qty,
           COALESCE(MAX(oc.oqty), 0) + COALESCE(SUM(b.signed) FILTER (
               WHERE b.inv_trans_type <> 'S'
                 AND (oc.od IS NULL OR (b.transaction_date, b.transaction_id) > (oc.od, oc.oid))
           ), 0) AS closing_qty
      FROM base b
      LEFT JOIN ob ON ob.inv_id = b.inv_id AND ob.branch_code = b.branch_code
      LEFT JOIN oc ON oc.inv_id = b.inv_id AND oc.branch_code = b.branch_code
     GROUP BY b.inv_id, b.branch_code
)
SELECT inv_id, MAX(inv_code) AS inv_code, MAX(inv_name) AS inv_name, MAX(unit_code) AS unit_code,
       CAST(SUM(opening_qty) AS FLOAT8) AS opening_qty,
       CAST(SUM(receipt_qty) AS FLOAT8) AS receipt_qty,
       CAST(SUM(return_qty) AS FLOAT8) AS return_qty,
       CAST(SUM(usage_qty) AS FLOAT8) AS usage_qty,
       CAST(SUM(disposal_qty) AS FLOAT8) AS disposal_qty,
       CAST(SUM(closing_qty) AS FLOAT8) AS closing_qty,
       CAST(SUM(closing_qty - opening_qty - receipt_qty + return_qty + usage_qty + disposal_qty) AS FLOAT8)
           AS opname_adjustment_qty,
       COUNT(*) OVER() AS _total
  FROM per_branch
 GROUP BY inv_id
 ORDER BY MAX(inv_code) ASC, inv_id ASC
-- {filters} (service.py:217-226), diletakkan di CTE `base` :
--   [ AND branch_code = $3 ]                                                   -- bila branch
--   [ AND (inv_code ILIKE $n ESCAPE '\' OR inv_name ILIKE $n ESCAPE '\') ]     -- bila search ($n = '%…%')
-- Halaman (service.py:283-284): ditambah  LIMIT $n+1 OFFSET $n+2 ; export (:312): LIMIT 50001

-- RK.2 (stationery/service.py:230-240 _recap_meta_sql) catatan opname — halaman (:292) dan export (:319)
SELECT
  CAST(MAX(transaction_date) FILTER (WHERE transaction_date < $1) AS VARCHAR) AS ref_before,
  COUNT(DISTINCT transaction_id) FILTER (WHERE transaction_date >= $1) AS in_period_count,
  CAST(MIN(transaction_date) FILTER (WHERE transaction_date >= $1) AS VARCHAR) AS in_period_first,
  CAST(MAX(transaction_date) FILTER (WHERE transaction_date >= $1) AS VARCHAR) AS in_period_last
FROM dwh.v_ga_atk_mutation
WHERE inv_trans_type = 'S' AND transaction_date <= $2 [ AND branch_code = $3 ];
-- Python (service.py:250-267 build_meta_note): menyusun kalimat meta_note + effective_from dari hasil RK.2
```

**Model perhitungan** (komentar `service.py:139-146`): `level(t)` = qty opname (`S`) terakhir sebelum `t` + Σ mutasi bertanda **setelah** opname itu; `opening` = level akhir `date_from − 1`; `closing` = level akhir `date_to`; R/T/U/D = Σ `qty` per jenis dalam periode; `opname_adjustment = closing − (opening + R − T − U − D)`. Mutasi pada hari opname dengan `transaction_id` ≤ id opname tidak dihitung lagi (tanpa double-count).

**View**: `dwh.v_ga_atk_mutation` → [definisi](#v-ga-atk-mutation).
**Tabel sumber**: sama dengan view ATK lain; `it.invtranstype IN ('R','T','U','D','S')` (S = Stock Opname; `signed_qty` view: `R:+qty`, `S:qty−qtybefore`, lainnya `−qty`).

**Catatan review**
- Cabang = `t.branchcode`; `all` tanpa cabang ⇒ dihitung per `(inv_id, branch_code)` lalu dijumlah per item (`per_branch` → `GROUP BY inv_id`).
- ⚠ **Berat**: CTE `base` membaca **seluruh riwayat mutasi ≤ `date_to`** (bukan hanya periode) untuk tiap item, berulang pada setiap halaman dan satu kali lagi untuk RK.2. `DISTINCT ON (inv_id, branch_code)` ×2 dan window `COUNT(*) OVER()`. Wajar untuk volume ATK, tetapi tumbuh sesuai total riwayat.
- ⚠ Model memakai `transaction_id` sebagai pemecah urutan hari yang sama (`(transaction_date, transaction_id)`): asumsi id monoton menurut waktu input.
- Kolom view `signed_qty` tidak dipakai rekap (rekap menghitung `signed` sendiri di CTE `base`), sehingga definisi tanda tersimpan di **dua tempat** ⚠.
- ⚠ `ESCAPE '\\'` pada f-string Python (`service.py:226`) menghasilkan literal `ESCAPE '\'` — benar bila `standard_conforming_strings=on` (default PG ≥ 9.1); verifikasi pada server.
- `search` dengan wildcard di-escape; hasil kosong bila tidak cocok.

---

# Bagian II — HR (Personalia)

BFF: `bff-api/app/modules/hr/{reports,attendance_report,payroll}.py` (prefix `/api/hr`). Router report-api: `report-api/app/modules/hr/{report,attendance_recap,payroll_recap,payroll_slip}/router.py`.
Desain: `docs/todos/2026-12-06-007-hr-attendance-leave/`, `docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md`.

<a id="employee-list"></a>
## Laporan Daftar Karyawan

| Item | Nilai |
|---|---|
| Menu key | `hr.report.employee-list` (`menu-keys.ts:188`) |
| Route FE | `/hr/reports/employee-list` (`hr/routes.ts:92-95`, title "Laporan Daftar Karyawan") → `modules/hr/views/reports/EmployeeReportView.vue`; mount tidak memuat data, menunggu "Tampilkan" (`:116`) |
| Endpoint BFF | `GET /api/hr/report/employee-list` (`hr/reports.py:38-51`), `…/export.xlsx` (`:54-67`); `require_menu("hr.report.employee-list")` |
| Cabang | `_report_branch` (`reports.py:19-23`) → `session_ctx.resolve_branch`: `all` ⇒ pilihan klien/primary/default; `single` ⇒ terkunci primary (403 bila lain) |
| Endpoint report-api | `GET /api/hr/report/employee-list` (`hr/report/router.py:27`), `…/export.xlsx` (`:48`) |
| Parameter → bind | `work_unit_id` → `$n`; `employment_status` ∈ `T,K,M,S` (di-UPPER; selain itu ValueError ⇒ 422) → `$n`; `is_active` ∈ `T,F` → `$n`; `branch` (strip+UPPER) → `$n`; `page`,`page_size` |
| Paginasi / urutan | `ORDER BY work_unit_name ASC NULLS LAST, full_name ASC, employee_id ASC`; export `LIMIT 50000` (**terpotong diam-diam**, tanpa `REPORT_TOO_LARGE`) |

```sql
-- EL.1 (hr/report/service.py:82) count (halaman saja)
SELECT COUNT(*) AS total FROM dwh.v_hr_employee_list {where};
-- {where} = _build_where (service.py:37-65), urutan:
--   [ work_unit_id = $n ] [ employment_status = $n ] [ is_active = $n ] [ branch_code = $n ]
--   digabung "WHERE a AND b …"; kosong bila tak ada filter

-- EL.2 (hr/report/service.py:85-89) halaman data  (_SELECT_COLS :17-32)
SELECT employee_id, full_name, gender, mobile_phone, rank, address_city,
       work_unit_id, work_unit_name, position_id, position_name,
       employment_status, is_active,
       CAST(entry_date AS VARCHAR) AS entry_date,
       branch_code
FROM dwh.v_hr_employee_list {where}
ORDER BY work_unit_name ASC NULLS LAST, full_name ASC, employee_id ASC
LIMIT $k OFFSET $k+1;

-- EL.3 (hr/report/service.py:113-116) export — kolom & {where} sama dengan EL.2
SELECT <_SELECT_COLS> FROM dwh.v_hr_employee_list {where}
ORDER BY work_unit_name ASC NULLS LAST, full_name ASC, employee_id ASC LIMIT 50000;
```

**View**: `dwh.v_hr_employee_list` → [definisi](#v-hr-employee-list).
**Catatan review**
- Cabang = `individu.branchcode`. View sengaja tanpa gaji/NIK/rekening/email/foto (header `v_hr_employee_list.sql:5`), tetapi `mobile_phone` dan `address_city` keluar ⚠ (PII ringan).
- ⚠ Export terpotong diam-diam di 50.000 baris.
- Nilai `branch`/`employment_status`/`is_active` tak valid di BFF ditolak oleh report-api (422) — pesan error bergantung `ValueError`.

---

<a id="attendance-recap"></a>
## Rekap Absensi

| Item | Nilai |
|---|---|
| Menu key | `hr.report.attendance-recap` (`menu-keys.ts:199`) |
| Route FE | `/hr/report/attendance-recap` (`hr/routes.ts:153-156`) → `modules/hr/views/report/AttendanceRecapReportView.vue` (data baru dimuat via "Tampilkan", `:110`); label menu "Rekap Absensi" |
| Endpoint BFF | `GET /api/hr/report/attendance-recap` (`hr/attendance_report.py:139-153`), `…/export.xlsx` (`:156-170`); lookup cabang `…/lookup/branches` (`:173-204`); `require_menu("hr.report.attendance-recap")` |
| Cabang | `_params` (`attendance_report.py:114-136`): `branch_scope(request)` ⇒ `scope_branch` (single = primary; all = kosong) **dan** `branch_code` dari klien; keduanya diteruskan |
| Endpoint report-api | `GET /api/hr/report/attendance-recap` (`attendance_recap/router.py:26`), `…/export.xlsx` (`:49`) |
| Parameter → bind | `date_from`,`date_to` (wajib, `YYYY-MM-DD`, ≤ 366 hari) → `$1`,`$2`; `scope_branch` → `$n`; `branch_code` → `$n` (keduanya di-AND); `work_unit_id` → `$n`; `employee_id` → `$n` |
| Paginasi / urutan | `GROUP BY employee_id`, `ORDER BY MAX(work_unit_name) ASC NULLS LAST, MAX(employee_name) ASC, employee_id ASC`; export `LIMIT 50000` (terpotong diam-diam) |

```sql
-- AR.1 (hr/attendance_recap/service.py:111-114) count karyawan (halaman)
SELECT COUNT(*) AS total FROM (SELECT 1 FROM dwh.v_hr_attendance_recap {where} GROUP BY employee_id) t;
-- {where} = _build_where (service.py:55-87), urutan:
--   attendance_date BETWEEN $1 AND $2                  -- $1,$2 bertipe date
--   [ AND branch_code = $n ]                           -- scope_branch (UPPER)
--   [ AND branch_code = $n ]                           -- branch_code klien (UPPER); bila beda dari scope ⇒ 0 baris (fail-closed)
--   [ AND work_unit_id = $n ] [ AND employee_id = $n ]

-- AR.2 (hr/attendance_recap/service.py:117-121) halaman data  (_AGG_COLS :23-38, _GROUP_ORDER :40-43)
SELECT
    employee_id,
    MAX(employee_name) AS full_name,
    MAX(work_unit_id) AS work_unit_id,
    MAX(work_unit_name) AS work_unit_name,
    MAX(position_name) AS position_name,
    MAX(branch_code) AS branch_code,
    SUM(CASE WHEN attendance_status = 'H' THEN 1 ELSE 0 END) AS present_count,
    SUM(CASE WHEN attendance_status = 'C' THEN 1 ELSE 0 END) AS leave_count,
    SUM(CASE WHEN attendance_status = 'I' THEN 1 ELSE 0 END) AS permit_count,
    SUM(CASE WHEN attendance_status = 'S' THEN 1 ELSE 0 END) AS sick_count,
    SUM(CASE WHEN attendance_status = 'T' THEN 1 ELSE 0 END) AS ineffective_count,
    SUM(CASE WHEN attendance_status = 'A' THEN 1 ELSE 0 END) AS absent_count,
    CAST(COALESCE(SUM(total_overtime), 0) AS FLOAT8) AS total_overtime_hours,
    COUNT(*) AS total_days
FROM dwh.v_hr_attendance_recap {where}
GROUP BY employee_id
ORDER BY MAX(work_unit_name) ASC NULLS LAST, MAX(employee_name) ASC, employee_id ASC
LIMIT $k OFFSET $k+1;

-- AR.3 (hr/attendance_recap/service.py:148-151) export — kolom & {where} sama dengan AR.2, tanpa OFFSET
SELECT <_AGG_COLS> FROM dwh.v_hr_attendance_recap {where} <_GROUP_ORDER> LIMIT 50000;
```

**View**: `dwh.v_hr_attendance_recap` → [definisi](#v-hr-attendance-recap).
**Catatan review**
- Cabang = cabang karyawan (kolom `branch_code` view). `scope_branch` dan `branch_code` dua-duanya di-AND ⇒ aman terhadap pilihan klien melebihi scope.
- Perbaikan bug legacy `Tanpa_Keterangan`: `absent_count` hanya status `'A'`, `ineffective_count` hanya `'T'` (docstring `service.py:9-11`).
- `total_days` = jumlah baris view (hari tercatat), bukan jumlah hari kalender rentang.
- `SUM(...)` bertipe bigint ⇒ aman; `total_overtime` di-cast `FLOAT8` (pembulatan float).
- ⚠ Export terpotong diam-diam di 50.000 karyawan (praktis tak tercapai).

---

<a id="payroll-recap"></a>
## Laporan Rekap Gaji Karyawan

| Item | Nilai |
|---|---|
| Menu key | `hr.report.payroll-recap` (`menu-keys.ts:206`; konstanta BFF `_M_RECAP`, `hr/payroll.py:33`) |
| Route FE | `/hr/reports/payroll-recap` (`hr/routes.ts:214-217`) → `modules/hr/views/reports/PayrollRecapReportView.vue` (data TIDAK dimuat otomatis, `:135`) |
| Endpoint BFF | `GET /api/hr/report/payroll-recap` (`hr/payroll.py:466-479`), `…/export.xlsx` (`:482-`); `require_menu(_M_RECAP)` |
| Cabang | `_recap_branch` (`payroll.py:447`) → `resolve_branch` (single terkunci primary) |
| Endpoint report-api | `GET /api/hr/report/payroll-recap` (`payroll_recap/router.py:26`), `…/export.xlsx` (`:46`) |
| Parameter → bind | `month` (1–12) → `$1` (`str(int(month))`); `year` (2000–2100) → `$2`; `branch` (UPPER) → `$n`; `work_unit` → `$n` |
| Paginasi / urutan | `ORDER BY work_unit_name ASC NULLS LAST, employee_name ASC, salary_history_id ASC`; export `LIMIT 50000` (terpotong diam-diam) |

```sql
-- PR.1 (hr/payroll_recap/service.py:61-63) count + ringkasan total semua nominal (halaman saja; seluruh hasil, bukan per halaman)
SELECT COUNT(*) AS total,
  COALESCE(SUM(basic_salary), 0) AS basic_salary, COALESCE(SUM(attendance_allowance), 0) AS attendance_allowance,
  COALESCE(SUM(dplk_allowance), 0) AS dplk_allowance, COALESCE(SUM(phone_allowance), 0) AS phone_allowance,
  COALESCE(SUM(overtime_pay), 0) AS overtime_pay, COALESCE(SUM(meal_allowance), 0) AS meal_allowance,
  COALESCE(SUM(jamsostek_allowance), 0) AS jamsostek_allowance, COALESCE(SUM(other_income), 0) AS other_income,
  COALESCE(SUM(gross_salary), 0) AS gross_salary, COALESCE(SUM(dplk_deduction), 0) AS dplk_deduction,
  COALESCE(SUM(jamsostek_deduction), 0) AS jamsostek_deduction,
  COALESCE(SUM(qardhul_hasan_deduction), 0) AS qardhul_hasan_deduction,
  COALESCE(SUM(tax_deduction), 0) AS tax_deduction, COALESCE(SUM(other_deduction), 0) AS other_deduction,
  COALESCE(SUM(total_deduction), 0) AS total_deduction, COALESCE(SUM(net_salary), 0) AS net_salary
FROM dwh.v_hr_payroll_recap {where};                    -- 16 kolom = AMOUNT_COLS (service.py:15-20, :26)
-- {where} = _build_where (service.py:30-46):
--   CAST(month_period AS VARCHAR) = $1 AND CAST(year_period AS VARCHAR) = $2
--   [ AND branch_code = $n ] [ AND work_unit_id = $n ]

-- PR.2 (hr/payroll_recap/service.py:67-71) halaman data  (_SELECT_COLS :25 = _TEXT_COLS + AMOUNT_COLS)
SELECT salary_history_id, employee_id, employee_name, position_name, work_unit_name,
       branch_code, branch_name, month_period, year_period,
       basic_salary, attendance_allowance, dplk_allowance, phone_allowance, overtime_pay,
       meal_allowance, jamsostek_allowance, other_income, gross_salary, dplk_deduction,
       jamsostek_deduction, qardhul_hasan_deduction, tax_deduction, other_deduction,
       total_deduction, net_salary
FROM dwh.v_hr_payroll_recap {where}
ORDER BY work_unit_name ASC NULLS LAST, employee_name ASC, salary_history_id ASC
LIMIT $k OFFSET $k+1;

-- PR.3 (hr/payroll_recap/service.py:88-90) export — kolom & {where} sama dengan PR.2
SELECT <_SELECT_COLS> FROM dwh.v_hr_payroll_recap {where}
ORDER BY work_unit_name ASC NULLS LAST, employee_name ASC, salary_history_id ASC LIMIT 50000;
-- Total xlsx: dihitung di Python (sum_rows, service.py:49-51) dari baris yang diekspor, bukan SQL.
```

**View**: `dwh.v_hr_payroll_recap` → [definisi](#v-hr-payroll-recap).
**Catatan review**
- Cabang = `individu.branchcode` via view. **Berisi nominal gaji** — satu-satunya penjaga adalah `require_menu('hr.report.payroll-recap')` + `branch_code`; tanpa tier PII `self/supervisor` (berbeda dengan slip) ⇒ siapa pun yang diberi menu melihat gaji seluruh cabang yang dapat diaksesnya ⚠ (kebijakan, bukan bug).
- Filter periode memakai `CAST(month_period AS VARCHAR) = $1`: `monthperiod` bertipe `integer` (`datadictionary/personalia.md`, tabel `salaryhistory`), sehingga `'1'` cocok untuk Januari (**tidak** ada risiko "01" vs "1"); tetapi `CAST(...)` pada kolom membuat predikat non-sargable.
- `year_period` pada view = `CASE WHEN yearperiod ~ '^[0-9]{4}$' THEN CAST(... AS INTEGER) END` ⇒ slip dengan `yearperiod` tak valid menjadi NULL dan **tak pernah muncul** ⚠.
- Tidak ada audit di BFF untuk akses rekap gaji.
- Export terpotong diam-diam di 50.000 baris; total ringkasan halaman = SQL, total export = Python (float).

---

<a id="payroll-slip"></a>
## Export Slip Gaji (dari Slip & Riwayat Penggajian)

| Item | Nilai |
|---|---|
| Menu key | `hr.payroll.slips`, aksi `detail` (`menu-keys.ts:205`; BFF `payroll.py:434-441`) |
| Route FE | `/hr/payroll/slips/:id` (`hr/routes.ts:208-211`) → `SlipDetailView.vue` (tombol unduh, `:41`); daftar di `/hr/payroll/slips` (`:196-199`) |
| Endpoint BFF | `GET /api/hr/payroll/slips/{id}/export.xlsx` (`payroll.py:434-441`); tier PII dari `read_scope` (`payroll.py:59-65`; `_FULL_ROLES` = ADM, ADMIN, GA, SPVGA, SPVKEU, SPVADM) |
| Cabang | `read_scope` ⇒ `scope_branch`, `pii_tier`, `viewer_user_id` diteruskan sebagai query ke report-api |
| Endpoint report-api | `GET /api/hr/payroll/slips/{slip_id}/export.xlsx` (`payroll_slip/router.py:21`); `slip_id` 1–2147483647 |
| Parameter → bind | `slip_id` → `$1`; `scope_branch` → `$2` bila ada |
| Paginasi | Satu slip; tanpa paginasi. Header `Cache-Control: private, no-store` |

```sql
-- SL.1 (hr/payroll_slip/service.py:59-71) header slip
SELECT sh.salaryhistoryid AS salary_history_id, sh.employeeid AS employee_id,
       i.individuname AS employee_name, sh.workunit AS work_unit, sh.position AS position,
       sh.monthperiod AS month_period, sh.yearperiod AS year_period,
       ss.salaryschemename AS scheme_name, sh.salaryvalue AS net_salary,
       CAST(sh.salaryreceiveddate AS VARCHAR) AS received_date, sh.description AS description,
       i.branchcode AS branch_code, i.accountno AS account_no
FROM personalia.salaryhistory sh
JOIN personalia.employee e ON e.employeeid = sh.employeeid
JOIN personalia.individu i ON i.individuid = e.individuid
LEFT JOIN personalia.salaryscheme ss ON ss.salaryschemeid = sh.salaryschemeid
WHERE sh.salaryhistoryid = $1 [ AND i.branchcode = $2 ];     -- $2 = scope_branch (service.py:73-75)
-- Bila pii_tier != 'full' (service.py:79-82): resolve viewer lewat SL.2; hanya slip milik viewer (employee_id sama), selain itu None ⇒ 404

-- SL.2 (hr/payroll_slip/service.py:30-34) pemetaan login → karyawan (tier selain full)
SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc
 WHERE upper(lc.login) = $1 LIMIT 1;                         -- $1 = viewer_user_id (UPPER)

-- SL.3 (hr/payroll_slip/service.py:83-91) rincian item
SELECT sih.salaryitemschemeid AS salary_item_scheme_id, sis.salaryitemschemename AS item_name,
       sih.description AS direction, sih.salaryitemvalue AS item_value
FROM personalia.salaryitemhistory sih
INNER JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = sih.salaryhistoryid
LEFT JOIN personalia.salaryitemscheme sis ON sis.salaryitemschemeid = sih.salaryitemschemeid
WHERE sih.salaryhistoryid = $1 ORDER BY sih.salaryitemid ASC;
-- Python (service.py:38-53, 92-100): pisah pendapatan (direction memuat 'M') / potongan ('P'); 'M;P' masuk keduanya;
--   baris bernama JUMLAH PENGHASILAN / TOTAL PENDAPATAN dibuang; rekening di-mask "****" + 4 digit terakhir.
```

**Sumber**: tabel langsung `personalia.salaryhistory`, `employee`, `individu`, `salaryscheme`, `salaryitemhistory`, `salaryitemscheme`, `logincorporate`.
**Catatan review**
- Cabang = `individu.branchcode`. IDOR dicegah di report-api oleh `WHERE … AND i.branchcode` dan tier `self` (slip sendiri). `pii_tier` dan `viewer_user_id` adalah **query param yang dipercaya report-api** — kontrol sebenarnya di BFF (report-api tidak terekspos ke browser).
- ⚠ **Dua definisi tier**: `read_scope` (`payroll.py:59-65`, full = ADM/ADMIN/GA/SPVGA/SPVKEU/SPVADM) berbeda dari `_common.pii_tier_for` yang dipakai laporan HR lain (full = ADM/ADMIN/GA/SPVGA; supervisor = MGR/GM/DIR). Peran SPVKEU/SPVADM: full untuk slip, bukan full untuk kartu pelatihan.
- Rincian item dihitung ulang di Python (`gross_total`, `deduction_total`) — `net_salary` berasal dari `salaryhistory.salaryvalue`, tidak diverifikasi terhadap penjumlahan item ⚠.
- Tanpa audit; nomor rekening ter-mask tetapi gaji penuh keluar.

---

<a id="training-card"></a>
## Export Kartu Pelatihan Karyawan (dari Data Karyawan / Pelatihan)

| Item | Nilai |
|---|---|
| Menu key | `hr.trainings` **atau** `hr.employees`, aksi `view` (BFF `reports.py:70-76`) |
| Route FE | Dipicu dari `EmployeeDetailView.vue:99` (route `/hr/employees/:id`, menu `hr.employees`); bukan halaman laporan tersendiri |
| Endpoint BFF | `GET /api/hr/report/training-card/{employee_id}/export.xlsx` (`hr/reports.py:70-76`) |
| Cabang | `scope_branch` + `pii_tier` + `viewer_user_id` diteruskan (`_common`) |
| Endpoint report-api | `GET /api/hr/report/training-card/{employee_id}/export.xlsx` (`hr/report/router.py:76`) |
| Parameter → bind | `employee_id` → `$1`; `scope_branch` → `$2` bila ada |
| Paginasi | Tanpa paginasi/CAP (riwayat satu karyawan) |

```sql
-- TC.1 (hr/report/service.py:139-152) identitas
SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id,
       i.individuname AS full_name, wu.description AS work_unit_name, p.description AS position_name
FROM personalia.employee e
JOIN personalia.individu i ON i.individuid = e.individuid
LEFT JOIN personalia.workunit wu ON wu.workunitid = e.workunitid
LEFT JOIN personalia.position p ON p.positionid = e.positionid
WHERE e.employeeid = $1 [ AND i.branchcode = $2 ];
-- Tier (service.py:155-163): full ⇒ semua; supervisor ⇒ diri + bawahan langsung (supervisor_id = viewer); self ⇒ diri sendiri;
--   viewer tak terpetakan di logincorporate ⇒ None ⇒ 404 (fail-closed). Resolve viewer = SL.2 (service.py:123-127).

-- TC.2 (hr/report/service.py:165-175) riwayat pelatihan
SELECT CAST(et.trainingdate AS VARCHAR) AS start_date, CAST(et.trainingdateend AS VARCHAR) AS end_date,
       et.traininglocation AS location, t.materi AS topic, t.institution AS institution,
       et.certificate AS certificate, et.trainingvalue AS cost_amount
FROM personalia.employeetraining et
LEFT JOIN personalia.training t ON t.trainingid = et.trainingid AND t.trainingtype = 'E'
WHERE et.employeeid = $1
ORDER BY et.trainingdate ASC NULLS LAST, et.trainingid ASC;
```

**Sumber**: tabel langsung `personalia.employee`, `individu`, `workunit`, `position`, `employeetraining`, `training`, `logincorporate`.
**Catatan review**
- Cabang = `individu.branchcode`. Karyawan di luar scope/visibilitas ⇒ 404 (tidak membocorkan keberadaan).
- Diskriminator hardcoded: `training.trainingtype = 'E'` (pelatihan karyawan) di kondisi `LEFT JOIN` — pelatihan non-`E` menghasilkan `topic`/`institution` NULL, bukan baris tersaring ⚠.
- `cost_amount` (biaya pelatihan) keluar untuk semua tier, termasuk `self`.

---

<a id="view-dwh"></a>
# View DWH

Disalin dari `infra/db/migrations/dwh/*.sql` (hanya portal Zakat; tiap file memuat header "JANGAN apply ke mziss_wakaf"). Baris yang dikutip = `CREATE OR REPLACE VIEW` sampai akhir statement.

<a id="v-ga-fixed-asset"></a>
### `dwh.v_ga_fixed_asset` — `v_ga_fixed_asset.sql:5-43`
Dipakai: [Laporan Daftar Aset](#assets).

```sql
-- infra/db/migrations/dwh/v_ga_fixed_asset.sql:5-43
CREATE OR REPLACE VIEW dwh.v_ga_fixed_asset AS
SELECT
  d.deprassetid                                      AS deprasset_id,
  d.deprassetregnumber                               AS register_number,
  d.deprassetname                                    AS asset_name,
  f.fatypeid                                         AS asset_type_id,
  ft.fatypename                                      AS asset_type_name,
  pt.fatypecode                                      AS parent_type_code,
  pt.fatypename                                      AS parent_type_name,
  f.fixedassetcategory                               AS category,
  f.fundentity                                       AS fund_entity,
  f.model                                            AS model,
  CAST(d.registerdate AS DATE)                       AS register_date,
  CAST(COALESCE(f.initvalue, 0) AS NUMERIC(20, 4))   AS init_value,
  CAST(COALESCE(d.depreciationaccumvalue, 0) AS NUMERIC(20, 4)) AS depreciation_accum_value,
  CAST(COALESCE(f.bookvalue, 0) AS NUMERIC(20, 4))   AS book_value,
  CAST(COALESCE(f.depreciationvalue, 0) AS NUMERIC(20, 4)) AS depreciation_value,
  COALESCE(d.depreciationsequence, 0)                AS depreciation_sequence,
  d.deprassetstate                                   AS depreciation_state,
  f.fixedassetstatus                                 AS status,
  CAST(f.retiredate AS DATE)                         AS retire_date,
  f.retirereason                                     AS retire_reason,
  f.retiredescription                                AS retire_description,
  f.isinsured                                        AS is_insured,
  CAST(f.insuranceduedate AS DATE)                   AS insurance_due_date,
  CAST(f.stnkduedate AS DATE)                        AS stnk_due_date,
  f.description                                      AS description,
  d.branchcode                                       AS branch_code,
  b.branchname                                       AS branch_name
FROM personalia.depreciableasset d
INNER JOIN personalia.fixedasset f
  ON f.deprassetid = d.deprassetid
LEFT JOIN personalia.fixedassettype ft
  ON ft.fatypeid = f.fatypeid
LEFT JOIN personalia.fixedassettype pt
  ON pt.fatypeid = ft.parenttypeid
LEFT JOIN transaction.branchlocation b
  ON b.branch_code = d.branchcode
WHERE d.deprassettype = 'F';
```

<a id="v-ga-atk-receipt"></a>
### `dwh.v_ga_atk_receipt` — `v_ga_atk_receipt.sql:6-33`
Dipakai: [Penerimaan ATK](#stationery-receipt).

```sql
-- infra/db/migrations/dwh/v_ga_atk_receipt.sql:6-33
CREATE OR REPLACE VIEW dwh.v_ga_atk_receipt AS
SELECT
  t.transactionid                              AS transaction_id,
  ti.transactionitemid                         AS transaction_item_id,
  t.transactionno                              AS transaction_no,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  t.branchcode                                 AS branch_code,
  CAST(it.ponumber AS VARCHAR(100))    AS po_number,
  CAST(it.receiveby AS VARCHAR(100))   AS receive_by,
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  ti.description                               AS item_description,
  t.description                                AS tx_description,
  t.inputuser                                  AS input_user
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype = 'R'
;
```

<a id="v-ga-atk-return"></a>
### `dwh.v_ga_atk_return` — `v_ga_atk_return.sql:6-31`
Dipakai: [Retur ATK](#stationery-return).

```sql
-- infra/db/migrations/dwh/v_ga_atk_return.sql:6-31
CREATE OR REPLACE VIEW dwh.v_ga_atk_return AS
SELECT
  t.transactionid                              AS transaction_id,
  ti.transactionitemid                         AS transaction_item_id,
  t.transactionno                              AS transaction_no,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  t.branchcode                                 AS branch_code,
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  ti.description                               AS item_description,
  t.description                                AS tx_description,
  t.inputuser                                  AS input_user
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype = 'T'
;
```

<a id="v-ga-atk-usage"></a>
### `dwh.v_ga_atk_usage` — `v_ga_atk_usage.sql:6-31`
Dipakai: [Pemakaian ATK](#stationery-usage).

```sql
-- infra/db/migrations/dwh/v_ga_atk_usage.sql:6-31
CREATE OR REPLACE VIEW dwh.v_ga_atk_usage AS
SELECT
  t.transactionid                              AS transaction_id,
  ti.transactionitemid                         AS transaction_item_id,
  t.transactionno                              AS transaction_no,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  t.branchcode                                 AS branch_code,
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  ti.description                               AS item_description,
  t.description                                AS tx_description,
  t.inputuser                                  AS input_user
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype = 'U'
;
```

<a id="v-ga-atk-disposal"></a>
### `dwh.v_ga_atk_disposal` — `v_ga_atk_disposal.sql:6-31`
Dipakai: [ATK Hilang/Rusak](#stationery-disposal).

```sql
-- infra/db/migrations/dwh/v_ga_atk_disposal.sql:6-31
CREATE OR REPLACE VIEW dwh.v_ga_atk_disposal AS
SELECT
  t.transactionid                              AS transaction_id,
  ti.transactionitemid                         AS transaction_item_id,
  t.transactionno                              AS transaction_no,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  t.branchcode                                 AS branch_code,
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  ti.description                               AS item_description,
  t.description                                AS tx_description,
  t.inputuser                                  AS input_user
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype = 'D'
;
```

<a id="v-ga-atk-mutation"></a>
### `dwh.v_ga_atk_mutation` — `v_ga_atk_mutation.sql:7-34`
Dipakai: [Rekap ATK](#stationery-recap).

```sql
-- infra/db/migrations/dwh/v_ga_atk_mutation.sql:7-34
CREATE OR REPLACE VIEW dwh.v_ga_atk_mutation AS
SELECT
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  t.branchcode                                 AS branch_code,
  t.transactionid                              AS transaction_id,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  it.invtranstype                              AS inv_trans_type,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  CAST(COALESCE(iti.qtybefore, 0) AS NUMERIC(18, 2)) AS qty_before,
  CAST(CASE it.invtranstype
         WHEN 'R' THEN iti.qty
         WHEN 'S' THEN iti.qty - COALESCE(iti.qtybefore, 0)
         ELSE -iti.qty
       END AS NUMERIC(18, 2))                  AS signed_qty
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype IN ('R', 'T', 'U', 'D', 'S')
;
```

<a id="v-hr-employee-list"></a>
### `dwh.v_hr_employee_list` — `v_hr_employee_list.sql:8-34`
Dipakai: [Daftar Karyawan](#employee-list).

```sql
-- infra/db/migrations/dwh/v_hr_employee_list.sql:8-34
CREATE OR REPLACE VIEW dwh.v_hr_employee_list AS
SELECT
  e.employeeid                          AS employee_id,
  i.individuname                        AS full_name,
  i.gender                              AS gender,
  i.mobilenumberpersonal                AS mobile_phone,
  e.rank                                AS rank,
  i.addressstreet                       AS address_street,
  i.addresskelurahan                    AS address_kelurahan,
  i.addresskecamatan                    AS address_kecamatan,
  i.addresscity                         AS address_city,
  e.workunitid                          AS work_unit_id,
  wu.description                        AS work_unit_name,
  e.positionid                          AS position_id,
  p.description                         AS position_name,
  e.employeestatus                      AS employment_status,
  e.isactive                            AS is_active,
  CAST(e.employeeentrydate AS DATE)     AS entry_date,
  i.individustatus                      AS individu_status,
  i.branchcode                          AS branch_code
FROM personalia.employee e
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = e.workunitid
LEFT JOIN personalia.position p
  ON p.positionid = e.positionid;
```

<a id="v-hr-attendance-recap"></a>
### `dwh.v_hr_attendance_recap` — `v_hr_attendance_recap.sql:11-41`
Dipakai: [Rekap Absensi](#attendance-recap).

```sql
-- infra/db/migrations/dwh/v_hr_attendance_recap.sql:11-41
CREATE OR REPLACE VIEW dwh.v_hr_attendance_recap AS
SELECT
  a.attendanceid                              AS attendance_id,
  CAST(a.attendancedate AS DATE)              AS attendance_date,
  e.employeeid                                AS employee_id,
  i.individuname                              AS employee_name,
  i.branchcode                                AS branch_code,
  bl.branchname                               AS branch_name,
  e.workunitid                                AS work_unit_id,
  wu.description                              AS work_unit_name,
  e.positionid                                AS position_id,
  p.description                               AS position_name,
  a.attendancestatus                          AS attendance_status,
  a.arrivalstatus                             AS arrival_status,
  a.attendancesymbol                          AS attendance_symbol,
  a.arrivetime                                AS arrive_time,
  a.returntime                                AS return_time,
  CAST(a.arriveovertime AS NUMERIC(10, 2))    AS late_hours,
  a.arriveovertimeminute                      AS late_minutes,
  CAST(a.totalovertime AS NUMERIC(10, 2))     AS total_overtime
FROM personalia.attendance a
INNER JOIN personalia.employee e
  ON e.employeeid = a.employeeid
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = e.workunitid
LEFT JOIN personalia."position" p
  ON p.positionid = e.positionid
LEFT JOIN transaction.branchlocation bl
  ON bl.branch_code = i.branchcode;
```

<a id="v-hr-payroll-recap"></a>
### `dwh.v_hr_payroll_recap` — `v_hr_payroll_recap.sql:29-122` (94 baris; disalin utuh)
Dipakai: [Rekap Gaji](#payroll-recap).

```sql
-- infra/db/migrations/dwh/v_hr_payroll_recap.sql:29-122
CREATE OR REPLACE VIEW dwh.v_hr_payroll_recap AS
SELECT
  h.salaryhistoryid                                  AS salary_history_id,
  h.employeeid                                       AS employee_id,
  i.individuname                                     AS employee_name,
  h.monthperiod                                      AS month_period,
  CASE WHEN h.yearperiod ~ '^[0-9]{4}$'
       THEN CAST(h.yearperiod AS INTEGER) END        AS year_period,
  CAST(h.salaryreceiveddate AS DATE)                 AS received_date,
  h.salaryschemeid                                   AS salary_scheme_id,
  ss.salaryschemename                                AS scheme_name,
  COALESCE(NULLIF(h.position, ''), e.positionid)     AS position_id,
  p.description                                      AS position_name,
  COALESCE(NULLIF(h.workunit, ''), e.workunitid)     AS work_unit_id,
  wu.description                                     AS work_unit_name,
  CAST(COALESCE(a.basic_salary, 0)            AS NUMERIC(20, 4)) AS basic_salary,
  CAST(COALESCE(a.attendance_allowance, 0)    AS NUMERIC(20, 4)) AS attendance_allowance,
  CAST(COALESCE(a.dplk_allowance, 0)          AS NUMERIC(20, 4)) AS dplk_allowance,
  CAST(COALESCE(a.phone_allowance, 0)         AS NUMERIC(20, 4)) AS phone_allowance,
  CAST(COALESCE(a.overtime_pay, 0)            AS NUMERIC(20, 4)) AS overtime_pay,
  CAST(COALESCE(a.meal_allowance, 0)          AS NUMERIC(20, 4)) AS meal_allowance,
  CAST(COALESCE(a.jamsostek_allowance, 0)     AS NUMERIC(20, 4)) AS jamsostek_allowance,
  CAST(COALESCE(a.income_total, 0)
     - COALESCE(a.basic_salary, 0)
     - COALESCE(a.attendance_allowance, 0)
     - COALESCE(a.dplk_allowance, 0)
     - COALESCE(a.phone_allowance, 0)
     - COALESCE(a.overtime_pay, 0)
     - COALESCE(a.meal_allowance, 0)
     - COALESCE(a.jamsostek_allowance, 0)     AS NUMERIC(20, 4)) AS other_income,
  CAST(COALESCE(a.income_total, 0)            AS NUMERIC(20, 4)) AS gross_salary,
  CAST(COALESCE(a.dplk_deduction, 0)          AS NUMERIC(20, 4)) AS dplk_deduction,
  CAST(COALESCE(a.jamsostek_deduction, 0)     AS NUMERIC(20, 4)) AS jamsostek_deduction,
  CAST(COALESCE(a.qh_deduction, 0)            AS NUMERIC(20, 4)) AS qardhul_hasan_deduction,
  CAST(COALESCE(a.tax_deduction, 0)           AS NUMERIC(20, 4)) AS tax_deduction,
  CAST(COALESCE(a.deduction_total, 0)
     - COALESCE(a.dplk_deduction, 0)
     - COALESCE(a.jamsostek_deduction, 0)
     - COALESCE(a.qh_deduction, 0)
     - COALESCE(a.tax_deduction, 0)           AS NUMERIC(20, 4)) AS other_deduction,
  CAST(COALESCE(a.deduction_total, 0)         AS NUMERIC(20, 4)) AS total_deduction,
  CAST(COALESCE(a.income_total, 0)
     - COALESCE(a.deduction_total, 0)         AS NUMERIC(20, 4)) AS net_salary,
  i.branchcode                                       AS branch_code,
  b.branchname                                       AS branch_name
FROM personalia.salaryhistory h
INNER JOIN personalia.employee e
  ON e.employeeid = h.employeeid
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.salaryscheme ss
  ON ss.salaryschemeid = h.salaryschemeid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = COALESCE(NULLIF(h.workunit, ''), e.workunitid)
LEFT JOIN personalia.position p
  ON p.positionid = COALESCE(NULLIF(h.position, ''), e.positionid)
LEFT JOIN transaction.branchlocation b
  ON b.branch_code = i.branchcode
LEFT JOIN (
  SELECT
    ih.salaryhistoryid AS salary_history_id,
    SUM(CASE WHEN x.is_income THEN x.amount ELSE 0 END)                                         AS income_total,
    SUM(CASE WHEN x.is_deduction THEN x.amount ELSE 0 END)                                      AS deduction_total,
    SUM(CASE WHEN x.is_income AND x.item_key = 'gaji pokok' THEN x.amount ELSE 0 END)           AS basic_salary,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE 'tunjangan kehadiran%' THEN x.amount ELSE 0 END) AS attendance_allowance,
    SUM(CASE WHEN x.is_income AND (x.item_key LIKE '%dana pensiun%' OR x.item_key LIKE '%dplk%')
             THEN x.amount ELSE 0 END)                                                          AS dplk_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%pulsa%' THEN x.amount ELSE 0 END)           AS phone_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%lembur%' THEN x.amount ELSE 0 END)          AS overtime_pay,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE 'uang makan%' THEN x.amount ELSE 0 END)       AS meal_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%jamsostek%' THEN x.amount ELSE 0 END)       AS jamsostek_allowance,
    SUM(CASE WHEN x.is_deduction AND (x.item_key LIKE '%dana pensiun%' OR x.item_key LIKE '%dplk%')
             THEN x.amount ELSE 0 END)                                                          AS dplk_deduction,
    SUM(CASE WHEN x.is_deduction AND x.item_key LIKE '%jamsostek%' THEN x.amount ELSE 0 END)    AS jamsostek_deduction,
    SUM(CASE WHEN x.is_deduction AND (x.item_key LIKE '%q hasan%' OR x.item_key LIKE '%qardh%'
                                      OR x.item_key LIKE '%potongan qh%')
             THEN x.amount ELSE 0 END)                                                          AS qh_deduction,
    SUM(CASE WHEN x.is_deduction AND (x.item_key = 'pajak' OR x.item_key LIKE '%pph%')
             THEN x.amount ELSE 0 END)                                                          AS tax_deduction
  FROM personalia.salaryitemhistory ih
  INNER JOIN personalia.salaryhistory hh
    ON hh.salaryhistoryid = ih.salaryhistoryid
  LEFT JOIN personalia.salaryitemscheme sis
    ON sis.salaryitemschemeid = ih.salaryitemschemeid
  CROSS JOIN LATERAL (
    SELECT
      LOWER(COALESCE(sis.salaryitemschemename, ''))                          AS item_key,
      CAST(COALESCE(ih.salaryitemvalue, 0) AS NUMERIC(20, 4))                AS amount,
      COALESCE(ih.description, sis.description, '') IN ('M', 'M;P')          AS is_income,
      COALESCE(ih.description, sis.description, '') IN ('P', 'M;P')          AS is_deduction
  ) x
  GROUP BY ih.salaryhistoryid
) a
  ON a.salary_history_id = h.salaryhistoryid;
```

---

<a id="temuan"></a>
# Ringkasan temuan review

✅ = terverifikasi dari kode/DDL yang dibaca; ⚠ = perlu verifikasi ke DB (tidak ada query DB dijalankan).

| # | Laporan | Temuan | Status |
|---|---|---|---|
| 1 | Daftar Aset, Daftar Karyawan, Rekap Absensi, Rekap Gaji | Export `LIMIT 50000` tanpa cek `> CAP` ⇒ terpotong diam-diam (berbeda dengan ATK yang menolak 422 dan distribution/fundraising `REPORT_TOO_LARGE`) | ✅ |
| 2 | Dokumen Masuk / Keluar | Tanpa paginasi & tanpa CAP; BFF meneruskan `page/page_size` yang diabaikan report-api; `_resolve_branch` BFF mengabaikan param klien (user `all` tidak bisa memilih cabang) | ✅ |
| 3 | Dokumen Keluar | Rentang tanggal memakai `tanggaldokumen`, bukan `tanggalkirim`; `workunitid` ditampilkan mentah | ✅ |
| 4 | Rekap Gaji | Satu-satunya kontrol: `require_menu` + `branch_code`; tanpa tier PII, tanpa audit. Agregat subquery `salaryitemhistory` dihitung untuk **seluruh** slip (bukan hanya periode) kecuali planner mendorong predikat — ⚠ perlu `EXPLAIN` | ⚠ |
| 5 | Rekap Gaji | Klasifikasi komponen gaji dengan `LIKE` nama item (`'%pulsa%'`, `'%lembur%'`, …) rapuh terhadap perubahan master `salaryitemscheme`; sisa jatuh ke `other_income`/`other_deduction` | ✅ (desain) |
| 6 | Rekap Gaji | Komentar view "1 baris per slip terotorisasi", tetapi view tidak memfilter status otorisasi apa pun ⚠; `yearperiod` tidak valid ⇒ `year_period` NULL ⇒ slip tak pernah tampil | ⚠ |
| 7 | Rekap Gaji | `CAST(month_period AS VARCHAR) = $1` benar (kolom `integer`), tetapi non-sargable | ✅ |
| 8 | Slip Gaji / Kartu Pelatihan | Dua definisi tier PII berbeda (`payroll.read_scope` vs `_common.pii_tier_for`) | ✅ |
| 9 | Slip Gaji / Kartu Pelatihan | `pii_tier`/`viewer_user_id`/`scope_branch` datang sebagai query param ke report-api; aman hanya selama report-api tak terekspos (benar pada topologi saat ini) | ✅ |
| 10 | Daftar Aset | Filter `category`/`status` tak dikenal diabaikan (bukan 422); `INNER JOIN fixedasset` bisa menggandakan baris bila relasi 1:N | ⚠ |
| 11 | Rekap ATK | Level stok memakai `transaction_id` sebagai pemecah urutan; aturan tanda `signed` ada di dua tempat (view `signed_qty` dan CTE rekap); CTE membaca seluruh riwayat ≤ `date_to` per request | ✅ / ⚠ (beban) |
| 12 | Laporan ATK transaksi | `single` + `branch=ALL` ⇒ 403, sedangkan Daftar Aset `single` + `ALL` ⇒ cabang sendiri (perilaku tak seragam antar BFF GA) | ✅ |
| 13 | Semua GA/HR | Tidak ada `audit_log` per tampil/ekspor (sensitif: gaji, slip, daftar karyawan) | ✅ |
| 14 | Dokumen Masuk/Keluar, Slip, Kartu Pelatihan | Memakai pool bisnis (`personalia.*`) langsung, bukan DWH; query transaksional dibatasi `command_timeout=30` | ✅ |
