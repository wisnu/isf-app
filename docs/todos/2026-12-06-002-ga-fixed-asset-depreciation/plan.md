# Plan: Aset Tetap & Depresiasi (`generalaffair`, Portal Zakat)

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Rujukan**: `MIGRATION_ANALYSIS.md`, `specs.md`, `SUMMARY.md` (folder ini)

---

## Layer 0 — Gate Keputusan & Persiapan (sebelum coding)

- [ ] Konfirmasi keputusan terbuka **O1–O8** di `specs.md §7` dengan user / arsitek
- [ ] Verifikasi di DB dev & produksi bahwa tidak ada duplikat historis `(deprassetid, CAST(deprperiode AS DATE))` di `personalia.assettransactionitem WHERE assettransitemtype = 'D'`
- [ ] Verifikasi kelengkapan `personalia.glinterfacemember` (`COST_K_WA` yang bernilai `'NA'`) & `transaction.accountinstance` untuk semua cabang aktif (`001`–`005`)
- [ ] Jika O1/O2 memakai `otorisasi`: siapkan `docs/adr/0003-otorisasi-generalaffair-asset.md`

---

## Layer 1 — DB & DWH (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/dwh/v_ga_fixed_asset.sql` — DWH view `dwh.v_ga_fixed_asset` (join `depreciableasset`, `fixedasset`, `fixedassettype`, `transaction.branchlocation`)
- [ ] `infra/db/migrations/personalia/001_asset_depreciation_guards.sql` — partial unique index anti double-depreciation `uq_asset_tx_item_depr_period` (hanya apply setelah cek duplikat nol)
- [ ] Apply (portal `zakat` saja, setelah persetujuan): `mziss_laz_dev` / `mziss_laz`

---

## Layer 2 — Python API (`nuwis-python-builder`)

Struktur pasca-refactor `apps_zakat/api-python/app/modules/generalaffair/`:
- [ ] `apps_zakat/api-python/app/modules/generalaffair/assets/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/generalaffair/assets/schema.py` — Pydantic models (`AssetType*`, `GLInterfaceItem`, `FixedAsset*`, `DepreciationPreview*`, `DepreciationSubmit*`, `DepreciationLog*`) + validator `Decimal`, panjang teks, kategori `'T'|'K'`, `fund_entity`, `retire_reason`
- [ ] `apps_zakat/api-python/app/modules/generalaffair/assets/repo.py` — query parameterized (`$n`, `CAST()`, `add_branch_filter`), sequence `personalia.seq_*`, helper lookup `accountinstance_id` & `accountingday`
- [ ] `apps_zakat/api-python/app/modules/generalaffair/assets/service.py` — CRUD Jenis Asset (+9 `GLInterfaceMember`), CRUD Asset Tetap (+ `SetInitialValue` yang diperbaiki, validasi duplikat reg number), kalkulasi preview depresiasi server-side, hold-guard, dan posting depresiasi + jurnal `GT` (`transaction.*`)
- [ ] `apps_zakat/api-python/app/modules/generalaffair/assets/router.py` — prefix `/generalaffair` (`/asset-types*`, `/assets*`), `ScopeBranch`, `require_actor`, `safe_error`, lookup routes sebelum `/{id}`
- [ ] `apps_zakat/api-python/app/modules/distribution/scope_guard.py` — tambah entity `FIXED_ASSET` (`personalia.depreciableasset.branchcode`)
- [ ] `apps_zakat/api-python/app/main.py` — daftarkan router `ga_assets_router` dengan `prefix="/api"`
- [ ] *(Jika O1/O2 via otorisasi)* `apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py` — daftarkan dispatcher `ga_asset_depreciation` (+ `ga_asset_mutation`), hold guard `_HOLD_GUARD_PROVIDERS`, dan `ENTITY_AMOUNT_EXTRACTOR`
- [ ] `apps_zakat/api-python/tests/generalaffair/test_assets.py` — unit/integration tests (CRUD jenis aset, CRUD aset, bug `d > 15` & `LifeTime=0`, scope cabang 404 lintas cabang, kalkulasi depresiasi bulan akhir, cek `accountingday`, anti double-posting / `FOR UPDATE`, SQLi `search`, maker != checker & per-entity gate bila pakai otorisasi)

---

## Layer 3 — Report API (`nuwis-python-builder`)

- [ ] `apps_zakat/report-api/app/modules/generalaffair/assets/__init__.py`
- [ ] `apps_zakat/report-api/app/modules/generalaffair/assets/service.py` — query `dwh.v_ga_fixed_asset` parameterized dengan filter `branch`, `asset_type_id`, `category`, `status`, `register_date_from`, `register_date_to`, paging
- [ ] `apps_zakat/report-api/app/modules/generalaffair/assets/export.py` — generator Excel `openpyxl` memakai `safe_cell()` untuk semua sel teks (cegah formula injection B16)
- [ ] `apps_zakat/report-api/app/modules/generalaffair/assets/router.py` — `GET /generalaffair/report/assets` & `GET /generalaffair/report/assets/export.xlsx`
- [ ] `apps_zakat/report-api/app/main.py` — daftarkan `ga_assets_report_router` dengan `prefix="/api"`

---

## Layer 4 — BFF API (`nuwis-bff-builder`)

- [ ] `apps_zakat/bff-api/app/modules/generalaffair/assets.py` — proxy ke `api-python` & `report-api`:
  - `Depends(require_menu(...))` per endpoint & aksi (`view`/`detail`/`tambah`/`edit`)
  - `resolve_branch(request, ...)` untuk list/create/preview/process/report/export dan `branch_scope(request)` untuk `/{asset_id}`
  - `session_json(request, identity=..., branch_field=...)` (timpa `user_id` & `branch_code` dari session)
  - `stream_report_export(...)` untuk `/api/generalaffair/report/assets/export.xlsx`
  - `audit.log(...)` metadata saja (tanpa payload sensitif/PII)
- [ ] `apps_zakat/bff-api/app/main.py` — daftarkan `ga_assets_router`
- [ ] *(Jika O1/O2 via otorisasi)* `apps_zakat/bff-api/app/modules/finance/monitoring.py` — tambah `_ENTITY_MENU` & `_ENTITY_APPROVER_MENU` → `generalaffair.approval.asset`

---

## Layer 5 — Seed Auth & Entity Config (`nuwis-seed-gen`)

- [ ] `infra/db/migrations/seed/seed-menu-ga-fixed-asset.sql` — insert `isf_auth.menu` (`generalaffair.parameter.asset-type`, `generalaffair.asset.list`, `generalaffair.asset.depreciation`, `generalaffair.report.asset-list`, + `generalaffair.approval.asset` bila O1 via otorisasi) + `isf_auth.role_menu_permission` (verifikasi 3-way consistency dengan `menu-keys.ts` & `routes.ts`)
- [ ] *(Jika O1/O2 via otorisasi)* `infra/db/migrations/seed/seed-entity-config-ga-asset.sql` — insert `otorisasi.entity_config` di `mziss_laz[_dev]` (`level_required = 1`, `module = 'generalaffair'` atau `'keuangan'` sesuai filter `AuthorizationView`)

---

## Layer 6 — Frontend Vue 3 (`nuwis-ui-builder`)

- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah 4 menu key (+1 `generalaffair.approval.asset` jika pakai otorisasi)
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/menu.ts` — tambah item di grup `Parameter`, grup baru `Aset Tetap`, dan item di grup `Laporan`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/routes.ts` — daftarkan route English kebab-case dengan `meta: { menu_key: ... }` (tanpa `as MenuKey`)
- [ ] Halaman Vue (`apps_zakat/web-vue/src/modules/generalaffair/views/assets/`):
  - `AssetTypeView.vue` — list + `TablePagination` di atas + Modal tambah/ubah/detail dengan tabel 9 `GLInterfaceMember` & `SearchSelect` COA
  - `FixedAssetListView.vue` — list + filter + `BranchSelect` (jika `branch_access='all'`) + `TablePagination` di atas
  - `FixedAssetFormView.vue` — form tambah/ubah aset (`DateField`, `AmountInput`, `SearchSelect` Jenis Asset, conditional `FundEntity` untuk `'K'`, conditional `InsuranceDueDate`, conditional tab Kendaraan `STNKDueDate` saat parent `'03'`, section Penghapusan saat edit)
  - `FixedAssetDetailView.vue` — view detail + tab `Info Penyusutan` (header akumulasi + tabel riwayat penyusutan)
  - `AssetDepreciationView.vue` — filter Tahun Proses + tombol "Tampilkan Kalkulasi" (no fetch on mount) + summary cards + tabel preview + submit proses depresiasi + tab/panel Riwayat Log
  - `AssetReportView.vue` — filter laporan (no fetch on mount) + tombol "Tampilkan" + tombol "Export Excel" + `TablePagination` di atas
- [ ] *(Jika O1/O2 via otorisasi)* `apps_zakat/web-vue/src/modules/finance/components/authorization/payload/` — tambah `AssetDepreciationPayload.vue` & daftarkan di `payload/index.ts`

---

## Layer 7 — Testing, Verifikasi & Security Review

- [ ] `testing/api-e2e/e2e-ga-fixed-asset.sh` — E2E curl via BFF (`_internal-token.sh` / login cookie session, tanpa mencetak DSN/password): CRUD jenis aset, CRUD aset, validasi `d>15` & kategori `'K'`, branch isolation 403/404, preview depresiasi, submit & approve maker!=checker, cek `transaction.journal` terposting, cek double-submit 409, report & export `.xlsx`
- [ ] Jalankan pytest `apps_zakat/api-python/tests/generalaffair/test_assets.py`
- [ ] Jalankan `npx vue-tsc --noEmit` & `node scripts/codemod-visual-tokens.mjs --check`
- [ ] Jalankan parity check (`/nuwis-verify ga-fixed-asset`) terhadap `MIGRATION_ANALYSIS.md`
- [ ] Jalankan security review (`/nuwis-security ga-fixed-asset`) — **wajib lulus tanpa temuan HIGH** sebelum fitur ditandai selesai
