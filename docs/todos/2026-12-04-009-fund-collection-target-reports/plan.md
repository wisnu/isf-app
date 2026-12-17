# Plan — Target Penghimpunan + 8 Laporan Penghimpunan (zakat)

Urutan: DB → api-python → report-api → BFF → seed → web-vue → e2e. Workflow: A = Approval, B = Laporan.
Prasyarat: jawab Keputusan #1–#8 di `SUMMARY.md` sebelum implementasi (khususnya #1, #2, #4).

## Layer 0 — DB migration (`infra/db/migrations/fund/`, `dwh/`) — nuwis-db-migrator
- [ ] `fund/NNN_colltarget_sequence_unique.sql`: sequence `fund.colltarget_targetid_seq` (setval MAX(targetid)+1 = 18 di dev) + default; `UNIQUE (periodid, productid)` pada `fund.colltarget`. Verifikasi dulu tidak ada duplikat (dev: 16 baris, 1 periode).
- [ ] (kondisional, Keputusan #1) seed periode tahun berjalan di `fund.colltargetperiod` (periodid dari sequence/MAX+1) + baris `colltarget` 0 per produk, atau jalur "Tambah Periode" di API.
- [ ] DWH: `v_fund_donor.sql`, `v_fund_donor_transaction.sql`, `v_fund_collection_by_product.sql`, `v_fund_collection_target.sql`, `v_hc_batch_item.sql`, `v_hc_passed_report.sql` (+ `v_fund_marketer_target.sql` setelah 008). `CREATE OR REPLACE VIEW`, `CAST()`.
- [ ] Apply ke `mziss_laz_dev` lalu cek `EXPLAIN ANALYZE` (B1 73 rb baris; `v_hc_passed_report` 350 rb; B3 rentang 1 bulan); tambah index bila perlu.
- [ ] Wakaf: TIDAK diterapkan (portal zakat saja).

## Layer 1 — api-python (`apps_zakat/api-python/app/modules/fundraising/collection_target/`) — nuwis-python-builder
- [ ] `schema.py`, `service.py` (`list_periods`, `get_period_detail`, validator, `create_from_payload` dispatcher upsert + SUM), `router.py` (`GET /fundraising/collection-targets/periods`, `/periods/{id}`), daftar di `app/main.py`.
- [ ] Registrasi: `register_dispatcher('collection_target', …)` di `finance/monitoring/authorization/service.py:_register_defaults()`; validator + submit guard (duplikat PENDING per `period_id`) bila registry mendukung.
- [ ] pytest `tests/fundraising/test_collection_target.py`: upsert idempoten (jalankan 2×, total sama), amount negatif ditolak, produk bukan C/Z ditolak, periode tak ada 404/422, SUM → `periodamount`, LEFT JOIN per periode (2 periode tak saling bocor).
- [ ] `docker exec isf-zakat-api-python python -m pytest tests/fundraising/test_collection_target.py -v`

## Layer 2 — report-api (`apps_zakat/report-api/app/modules/fundraising/`) — nuwis-python-builder
- [ ] `service.py` (count/page/rows per laporan dari `dwh.v_*` via `fetch_all_dwh`, bind param, `CAP`), `router.py` (8 laporan + 2 lookup, JSON + `export.xlsx`), `export.py` (openpyxl, `safe_cell`, sheet sesuai specs §4.2), `include_router(..., prefix="/api")` di `main.py`.
- [ ] Batas ekspor: B1/B3 > 50 rb baris → keputusan #4 (naikkan CAP khusus + `write_only` workbook, atau 422).
- [ ] pytest: validasi param (tanggal terbalik 422), scope `branch`, total/ summary B3 (Rutin/Non Rutin), B4 realisasi per tahun, B5 4 daftar, B6 batas akhir inklusif, formula-injection di `donor_name`.

## Layer 3 — BFF (`apps_zakat/bff-api/app/modules/fundraising/`) — nuwis-bff-builder
- [ ] `reports.py`: 8 laporan + lookup; `require_menu('fundraising.report.<key>')`, `_resolve_branch`, `get_report_api` / `stream_report_export`; daftar router di BFF main.
- [ ] `collection_target.py`: GET periods/detail (`require_menu('fundraising.target.collection')`); submit via `save-and-submit` (inject `inputer_id` dari session, abaikan dari body).
- [ ] `_ENTITY_MENU['collection_target']='fundraising.target.collection'` di `finance/monitoring.py` (+ `_PAYLOAD_ACTION` bila perlu).
- [ ] pytest BFF: 401 tanpa login, 403 `MENU_DENIED`, 403 `BRANCH_DENIED` (user single minta cabang lain), proxy xlsx header.

## Layer 4 — Seed (`infra/db/migrations/seed/menu-fundraising-target-reports.sql`) — nuwis-seed-gen
- [ ] `isf_auth.menu`: 9 key (specs §3), `group_label` 'Penghimpunan / Kegiatan' | 'Penghimpunan / Laporan', `sort_order` kegiatan 405+, laporan 503–510 (setelah 501–502).
- [ ] `isf_auth.role_menu_permission`: view ADM/PHP/SPVPHP(+SPVADM untuk target); edit ADM untuk target; SPVADM `finance.monitoring.authorization` edit (cek sudah ada).
- [ ] `otorisasi.entity_config` (mziss_laz_dev): `collection_target`.
- [ ] Marketer (B7, B8): sertakan tetapi aktifkan setelah grup 008 siap (atau seed menu `status='A'` dengan halaman menampilkan 0 baris — keputusan koordinasi).
- [ ] 3-way check: MENU_KEYS ↔ `meta.menu_key` ↔ seed. Berlaku setelah **logout + login**.

## Layer 5 — web-vue (`modules/fundraising/`) — nuwis-ui-builder
- [ ] `menu-keys.ts` (9 key), `routes.ts` (named routes + `meta.menu_key`), `menu.ts` (item grup Kegiatan & Laporan).
- [ ] `views/target/CollectionTargetListPage.vue`, `CollectionTargetDetailPage.vue`; renderer payload `collection_target`.
- [ ] 8 halaman `views/reports/*Page.vue` + `useFundraisingReport` composable; no auto-load, empty-state, export disabled, toast sukses/gagal, `finally` loading, `dmy()`, `DateField`, `SearchSelect`, `TablePagination` di atas tabel, TS `<script setup>`.
- [ ] `docker exec isf-zakat-web-vue npx vue-tsc --noEmit`; vitest untuk validasi filter & komposabel.

## Layer 6 — E2E / verifikasi
- [ ] `testing/api-e2e/e2e-fundraising-collection-target.sh`: login ADM → GET periods → submit edit → login SPVADM approve → GET detail (nilai berubah, `periodamount` = SUM) → login PHP: submit 403.
- [ ] `testing/api-e2e/e2e-fundraising-reports.sh`: tiap laporan 200 + xlsx valid; user single-branch minta cabang lain → 403; role tanpa menu → 403.
- [ ] Parity vs legacy (nuwis-validator): B2 top donatur, B3 total Rutin/Non Rutin, B5 4 sheet, B6 total per donor — bandingkan dengan keluaran Excel legacy pada data yang sama bila tersedia.
- [ ] `/nuwis-security fundraising-collection-target-reports` (authz, branch, PII, SQLi, xlsx injection).
- [ ] `/nuwis-userguide` untuk 9 halaman.

## Risiko & catatan
- Data dev tidak representatif: marketer 0 baris, `transaction.marketerid` NULL semua, periode target hanya 2013 → B7/B8/B4 perlu data uji (seed uji di dev, bukan prod).
- Realisasi B4 (all-time vs per tahun) mengubah angka dibanding legacy — beri catatan di panduan operator.
- Volume: B1 73 rb baris; B3 tahunan ≈ jutaan baris → wajib batas rentang/ CAP.
- Commit: `[FUNDRAISING-TARGET]` / `[FUNDRAISING-REPORT]` `feat(...)` — tag baru, ikuti format `[TAG] type(scope): subject`.
