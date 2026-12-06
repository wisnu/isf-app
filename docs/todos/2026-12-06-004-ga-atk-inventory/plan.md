# Plan: Inventaris Alat Tulis Kantor (ATK) & 5 Laporan ATK

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz` / `isf_auth_zakat`) — *JANGAN diterapkan ke wakaf*
**Prasyarat**: Konfirmasi Keputusan Terbuka #1–#8 di `specs.md` / `SUMMARY.md` sebelum mulai implementasi.

---

## Urutan Eksekusi

Layer 1 (`DB/DWH`) harus selesai lebih dulu untuk view & constraint. Layer 2 (`api-python`) dan Layer 3 (`report-api`) dapat berjalan paralel setelah Layer 1. Layer 4 (`bff-api`) dan Layer 5 (`seed`) menyusul sebelum Layer 6 (`web-vue`), lalu ditutup Layer 7 (`test & security`).

---

## Layer 1 — DB & DWH (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/personalia/V001__ga_atk_stock_constraints.sql` — backfill `inventoryunit.status = 'A'` untuk baris `NULL`, bersihkan 78 baris yatim `inventorystock` (`branchcode IS NULL AND qty = 0`), tambah `UNIQUE` (`invunitcode`, `invcode` di scope `invtype='N'`, `inventorystock(invid, branchcode)` + `NOT NULL` `branchcode`), dan index transaksi ATK.
- [ ] `infra/db/migrations/dwh/v_ga_atk_receipt.sql` — `CREATE OR REPLACE VIEW dwh.v_ga_atk_receipt` (`CAST`, `transactiontype='I'`, `invtranstype='R'`, `invtype='N'`).
- [ ] `infra/db/migrations/dwh/v_ga_atk_return.sql` — `CREATE OR REPLACE VIEW dwh.v_ga_atk_return` (`invtranstype='T'`).
- [ ] `infra/db/migrations/dwh/v_ga_atk_usage.sql` — `CREATE OR REPLACE VIEW dwh.v_ga_atk_usage` (`invtranstype='U'`).
- [ ] `infra/db/migrations/dwh/v_ga_atk_disposal.sql` — `CREATE OR REPLACE VIEW dwh.v_ga_atk_disposal` (`invtranstype='D'`).
- [ ] `infra/db/migrations/dwh/v_ga_atk_mutation.sql` — `CREATE OR REPLACE VIEW dwh.v_ga_atk_mutation` (mutasi terpadu `R/T/U/D/S` sebagai sumber rekap periodik & `dwh.v_ga_atk_recap`).
- [ ] Verifikasi di `mziss_laz_dev`: pastikan tidak ada kode duplikat sebelum `ALTER`, jalankan migration & 5 DWH views, cek `EXPLAIN ANALYZE` query rekap & laporan.

---

## Layer 2 — Python API (`apps_zakat/api-python/`, `nuwis-python-builder`)

- [ ] `apps_zakat/api-python/app/modules/generalaffair/stationery/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/generalaffair/stationery/schema.py` — Pydantic models (`UnitBody`, `UnitStatusBody`, `ItemBody`, `ReceiptBody`, `StockTxBody`, `StockOpnameBody`, pagination/detail responses; validasi `qty > 0` atau `qty >= 0` untuk opname, tolak `NaN`/`Inf`, tolak `items` kosong).
- [ ] `apps_zakat/api-python/app/modules/generalaffair/stationery/service.py`:
  - Master Satuan (`list_units`, `lookup_active_units`, `create_unit`, `update_unit`, `set_unit_status` dengan cek ketergantungan `inventory`).
  - Master ATK (`list_items` + stok per cabang scope, `lookup_items` + stok cabang, `get_item_detail`, `create_item` + init `inventorystock(invid, branchcode, 0)`, `update_item` dengan filter `invtype='N'`).
  - Transaksi ATK (`list_transactions`, `get_transaction_detail`, `create_transaction`, `update_transaction` sesuai Keputusan #1): 1 `conn.transaction()`, auto-number `custom_idgen` (`TRANSACTION`), lock `inventorystock` terurut `inv_id ASC` (`FOR UPDATE`), validasi stok cukup pada keluar (`T`/`U`/`D`), simpan semua level discriminator (`transactiontype='I'`, `transactionitemtype='I'`, `invtranstype`, `invtransitemtype`, `invintransitemtype`/`invouttransitemtype`), pakai `require_actor()`.
- [ ] `apps_zakat/api-python/app/modules/generalaffair/stationery/router.py` — endpoint `/generalaffair/stationery/...` + guard `in_scope` (`STATIONERY_TX` di `scope_guard.py` / helper lokal) + `ScopeBranch` + `safe_error`.
- [ ] Daftarkan router di `apps_zakat/api-python/app/main.py` (`prefix="/api"`).

---

## Layer 3 — Report API (`apps_zakat/report-api/`, `nuwis-python-builder`)

- [ ] `apps_zakat/report-api/app/modules/generalaffair/stationery/__init__.py`
- [ ] `apps_zakat/report-api/app/modules/generalaffair/stationery/service.py` — 4 query paged dari `dwh.v_ga_atk_{receipt,return,usage,disposal}` + 1 query agregasi rekap dari `dwh.v_ga_atk_mutation` (1 query SQL, perbaikan bug swap `R`/`T` & anti double-count opname), filter wajib `branch_code`, bind params `$1..$n`, batas `CAP = 50_000` untuk export.
- [ ] `apps_zakat/report-api/app/modules/generalaffair/stationery/export.py` — builder `.xlsx` openpyxl untuk 5 laporan (header & kolom akurat per jenis laporan; semua teks melewati `app.shared.xlsx.safe_cell()`).
- [ ] `apps_zakat/report-api/app/modules/generalaffair/stationery/router.py` — 5 endpoint JSON + 5 endpoint `/export.xlsx` di bawah prefix `/generalaffair/report`.
- [ ] Daftarkan router di `apps_zakat/report-api/app/main.py` (`prefix="/api"`).

---

## Layer 4 — BFF API (`apps_zakat/bff-api/`, `nuwis-bff-builder`)

- [ ] `apps_zakat/bff-api/app/modules/generalaffair/stationery.py`:
  - Master Satuan (`/stationery/units*`) & Master ATK (`/stationery/items*`): `require_menu(..., action=...)`, lookup `current_user_id_or_401`, `resolve_branch` untuk `items` & stok.
  - 5 Transaksi ATK (`/stationery/{receipts,returns,usages,disposals,stock-opnames}*`): `require_menu(..., action=...)`, `session_json(..., identity=..., force_branch=True)` pada POST, `scoped_path` / `branch_scope` pada GET/PUT `/{id}`.
  - 5 Laporan & Export (`/report/stationery-*`): `require_menu("generalaffair.report.stationery-*", action="view")`, `_resolve_branch(request, branch)` (403 `BRANCH_DENIED` jika `single` minta cabang lain/ALL), `get_report_api` & `stream_report_export`.
- [ ] Daftarkan router di `apps_zakat/bff-api/app/main.py`.

---

## Layer 5 — Seed Auth (`infra/db/migrations/seed/`, `nuwis-seed-gen`)

- [ ] `infra/db/migrations/seed/seed-menu-ga-stationery.sql` (portal `isf_auth_zakat` saja):
  - `isf_auth.menu`: 12 menu key (`generalaffair.parameter.stationery-{unit,item}`, `generalaffair.stationery.{receipt,return,usage,disposal,stock-opname}`, `generalaffair.report.stationery-{receipt,return,usage,disposal,recap}`).
  - `isf_auth.role_menu_permission`: `ADM`, `GA`, `SPVGA`, `SPVADM` untuk parameter; `ADM`, `GA`, `SPVGA` untuk 5 transaksi; `ADM`, `GA`, `SPVGA`, `QAC` (`view`) untuk 5 laporan.
- [ ] Verifikasi 3-way consistency: `menu-keys.ts` ↔ `routes.ts` (`meta.menu_key`) ↔ `seed-menu-ga-stationery.sql`.

---

## Layer 6 — Frontend Vue 3 (`apps_zakat/web-vue/`, `nuwis-ui-builder`)

- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambahkan 12 menu key baru.
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/routes.ts` — route English kebab-case untuk 2 master, 5 list/form/detail transaksi, dan 5 laporan (`meta: { menu_key }`, tanpa `as MenuKey`).
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/menu.ts` — grup `Parameter` (+Satuan Unit ATK, Master ATK), `Alat Tulis Kantor` (5 submenu transaksi + Daftar ATK), dan `Laporan` (+5 laporan ATK).
- [ ] Views & Components di `apps_zakat/web-vue/src/modules/generalaffair/views/stationery/` & `components/stationery/`:
  - `StationeryUnitListView.vue` (list + modal tambah/ubah + toggle aktif/nonaktif via `v-if` permission)
  - `StationeryItemListView.vue` (list + stok cabang + modal tambah/ubah)
  - `StationeryTxListView.vue` / per-tipe list views + `StationeryTxFormView.vue` (atau 5 view terpisah yang memakai shared form/table composable untuk Penerimaan, Retur, Pemakaian, Hilang/Rusak, Stock Opname; `SearchSelect` item ATK menampilkan sisa stok, validasi `qty > 0` / `>= 0`)
  - 5 view laporan (`StationeryReceiptReportView.vue`, `StationeryReturnReportView.vue`, `StationeryUsageReportView.vue`, `StationeryDisposalReportView.vue`, `StationeryRecapReportView.vue`) — no auto-load pada mount, fetch hanya saat klik "Tampilkan", `DateField` + `dmy()`, `TablePagination` di atas tabel (default 25 baris), tombol export xlsx, `shared/api/client.ts`, theme tokens (`bg-surface`, `text-foreground`, `border-border`).
- [ ] Cek tipe & visual tokens:
  - `npx vue-tsc --noEmit`
  - `node scripts/codemod-visual-tokens.mjs --check`

---

## Layer 7 — Test & Security (`nuwis-test-gen` & `nuwis-security-reviewer`)

- [ ] `apps_zakat/api-python/tests/generalaffair/test_stationery.py` — pytest unit/integration:
  - Create & edit Penerimaan/Retur/Pemakaian/Hilang-Rusak memutasi `inventorystock` sesuai discriminator.
  - Penolakan `qty <= 0`, penolakan stok tidak cukup (`422`), penolakan `inv_id` non-ATK (`invtype != 'N'`), penolakan cross-branch & cross-type ID (`404`).
  - Stock Opname mencatat `qty_before`, meng-set `qty` baru, dan menolak edit jika immutable.
  - Nonaktifkan satuan yang masih dipakai → `409`.
- [ ] `apps_zakat/report-api/tests/test_ga_stationery_reports.py` — pytest:
  - 5 laporan memfilter `branch_code` & discriminator benar; Rekap ATK menghitung `StokAwal` tanpa bug swap `R`/`T` dan tidak double-count hari opname.
  - Export `.xlsx` me-escape payload `=CMD|...` lewat `safe_cell()`.
- [ ] `testing/e2e-ga-atk.sh` — E2E curl-based (tanpa echo DSN/password):
  - Login `GA`/`ADM` → CRUD satuan & item → Penerimaan (+stok) → Pemakaian (-stok) → Retur (-stok) → Hilang/Rusak (-stok) → Stock Opname → verifikasi 5 laporan JSON & `.xlsx` → login `QAC` boleh akses 5 laporan (`200`), ditolak (`403`) pada POST/PUT transaksi/master → user `single` minta cabang lain (`403 BRANCH_DENIED`).
- [ ] Security review (`/nuwis-security ga-atk-inventory --portal=zakat`) **lulus tanpa temuan HIGH**.
- [ ] User guide (`/nuwis-userguide`) untuk modul ATK & 5 laporan.
