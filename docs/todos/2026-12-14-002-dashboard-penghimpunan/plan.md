# Plan: Dashboard Penghimpunan
**Dibuat**: 2026-12-14
**Target Portal**: zakat saja
**Spec**: `specs.md` (folder ini) — kontrak endpoint & keputusan D1–D8 dibekukan di sana
**Worktree** (lingkungan herdr): `../isf-app-wt/dashboard-penghimpunan` (branch `feat/dashboard-penghimpunan`), sub-agent lewat `hc run --bg` (lihat `.claude/rules/herdr-subagents.md`)

Urutan `/nuwis-build`: (DWH — tidak ada) → report-api → BFF → seed (verifikasi) → UI → E2E → security.
report-api dan BFF boleh paralel (kontrak dibekukan di specs); UI menunggu **path BFF & menu key terkonfirmasi**.
**Larangan semua builder**: jangan sentuh `infra/.env`, jangan tulis secret/password/DSN ke file atau output, jangan push/merge, jangan migrasi/seed DB, jangan GRANT/CREATE INDEX, jangan restart container tanpa izin. Seed/eksperimen auth hanya ke `isf_auth_zakat_dev` (**bukan** `isf_auth_zakat` produksi). Hanya portal zakat — jangan cross-apply ke wakaf.

## Gerbang sebelum eksekusi
- [x] **User mengonfirmasi D1–D8 + K5** (2026-12-14, semua sesuai usulan). Terutama D2 (`dashboard.collection`), D5 (target bulanan = tahunan÷12), D7 (gate nama donatur), K5 (batch HC → `batchupload`).
- [x] Pastikan `HC_TERMINAL_ID` terisi → jalankan builder sebagai terminal `hc` di worktree, bukan Agent in-process.

## Layer 1 — DB / DWH
- [x] **Tidak ada** (tanpa migrasi, tanpa view baru). View existing: `dwh.v_collection`, `dwh.v_fund_donor`, `dwh.v_fund_collection_target`.
- [x] (read-only, dikerjakan builder report-api) `EXPLAIN (ANALYZE)` untuk query `kpis` & `trend` di `mziss_laz_dev`; target < 500 ms. Bila lebih lambat **laporkan** ke architect (opsi view ringkas / index `transaction.actualdate`) — jangan buat sendiri.
- [x] (read-only) cek `report-api` dapat `SELECT` ke `otorisasi.submission` & `transaction.batchupload`, dan nama kolom cabang `otorisasi.submission.branch_code`; laporkan bila `permission denied`.

## Layer 2 — report-api (nuwis-python-builder, haiku)
Path: `apps_zakat/report-api/app/modules/fundraising/dashboard/`
- [x] `__init__.py`
- [x] `schema.py` — model respons `KpisResponse`, `TrendResponse`, `CompositionResponse`, `TopDonorsResponse`, `QueueResponse` (field English snake_case sesuai specs).
- [x] `service.py` — fungsi murni + query terparameter (`CAST`, bukan `::`; kolom/tabel konstanta): `resolve_period`, `period_bounds`, `delta_pct`, `build_trend_buckets` (12 bucket di Python), `share_pct`, `classify_donor_trend` (`new/up/down/same`), `FUND_ENTITY_LABELS`, `get_kpis`, `get_trend`, `get_composition`, `get_top_donors`, `get_queue` (3 query via `asyncio.gather`; satu sumber gagal → `null`+`error:true`). Donatur default dikecualikan (D4); target `available` (D6); realisasi hanya `authstatus='T'` (D3).
- [x] `router.py` — `APIRouter(prefix="/fundraising/dashboard")`: `/kpis`, `/trend`, `/composition`, `/top-donors`, `/queue`; `Query` validasi (`month` 1–12, `year` 1900–2999, `branch` regex `^[A-Za-z0-9]{1,20}$`, `limit` 1–10); 503 `DB_UNAVAILABLE`, 422 `VALIDATION_ERROR`, 500 via `safe_error`.
- [x] Daftarkan di `apps_zakat/report-api/app/main.py` (dekat `fundraising_router`, `prefix="/api"`).
- [x] `apps_zakat/report-api/tests/test_fundraising_dashboard.py` — pytest tanpa Postgres (monkeypatch `fetch_all/fetch_one`, pola `tests/test_fundraising_reports.py` & `test_dashboard_branch.py`): `delta_pct` (prev 0 → None), `period_bounds` (Jan → prev Des tahun lalu; Des → batas 1 Jan), 12 bucket melintasi tahun & bulan kosong = 0, `target.available` (cabang terisi / target 0 / normal), `classify_donor_trend` (4 kasus + prev 0 bukan baru → up), klausa cabang ikut terparameter (argumen `branch` ada di args SQL, bukan di string), `queue` null per sumber & isolasi error, validasi param 422, `limit>10` 422, SQL tidak berisi `::` dan tidak ada f-string berisi input user.

**Kriteria selesai**: pytest hijau; K4 (status `'A'` jalur HC-ZIS) diverifikasi & dilaporkan; angka dev (month=10&year=2026) cocok §Angka Verifikasi di specs (lewat curl internal / `docker run`).
```bash
cd /home/ubuntu/workshop/isf-app-wt/dashboard-penghimpunan
sudo -n docker run --rm -v "$PWD/apps_zakat/report-api":/app -w /app isf-zakat-report-api:dev \
  python -m pytest tests/test_fundraising_dashboard.py -v
sudo -n docker run --rm -v "$PWD/apps_zakat/report-api":/app -w /app isf-zakat-report-api:dev \
  python -m pytest tests/test_fundraising_reports.py tests/test_dashboard_branch.py -q   # regresi
```
(Memori: `docker exec` pytest ke container berjalan memberi 401 palsu — pakai `docker run` di worktree.)

## Layer 3 — BFF (nuwis-bff-builder, haiku)
Path: `apps_zakat/bff-api/app/modules/fundraising/dashboard.py`
- [x] 5 route `GET /api/fundraising/dashboard/{kpis,trend,composition,top-donors,queue}`; `require_menu('dashboard.collection', action='view')`; `top-donors` tambah `require_menu('fundraising.report.top-donor', action='view')` (D7); `queue` menurunkan `include_*` dari `has_menu` per sumber (D8, flag klien diabaikan).
- [x] Resolusi cabang: single → `primary_branch` dipaksa, param lain → 403 `BRANCH_DENIED`; all → kosong/`ALL` = semua, selain itu regex (422). Allowlist param `month`,`year`,`branch`,`limit` (lainnya dibuang). Echo `branch` efektif di respons.
- [x] Proxy ke report-api (`get_report_api`) dengan penanganan timeout 504 / `UPSTREAM_ERROR` 502 / non-JSON (pola `finance/dashboard.py:_proxy_report`). Tidak ada audit tulis; **tidak** log nama donatur.
- [x] Daftarkan di `apps_zakat/bff-api/app/main.py` (impor + `include_router`, dekat modul fundraising lain).
- [x] `apps_zakat/bff-api/tests/test_fundraising_dashboard_bff.py` (pola `test_fundraising_reports_bff.py` / `test_dashboard_branch_scope.py`): 401 tanpa login; 403 tanpa `dashboard.collection`; `top-donors` 403 tanpa `fundraising.report.top-donor`; single-branch memaksa cabang & 403 untuk cabang lain; all-access meneruskan `branch`; `queue` flag per sumber sesuai menu (sumber tanpa hak tak diminta ke report-api); param klien liar dibuang; 422 cabang tidak valid.

**Kriteria selesai**: path BFF terkonfirmasi (login dev → 200 + payload); user tanpa menu → 403 `MENU_DENIED`; single-branch dengan `branch=<lain>` → 403 (tidak bocor).
```bash
cd /home/ubuntu/workshop/isf-app-wt/dashboard-penghimpunan
sudo -n docker run --rm -v "$PWD/apps_zakat/bff-api":/app -w /app isf-zakat-bff-api:dev python -m pytest tests/test_fundraising_dashboard_bff.py -v
sudo -n docker run --rm -v "$PWD/apps_zakat/bff-api":/app -w /app isf-zakat-bff-api:dev python -m pytest -q   # regresi penuh
```

## Layer 4 — Seed (nuwis-seed-gen, haiku) — **VERIFIKASI SAJA, no-op**
- [x] Konfirmasi 3-way `dashboard.collection`: `shared/constants/menu-keys.ts:6` ↔ `modules/finance/routes.ts:36-39` ↔ `isf_auth.menu` + `isf_auth.role_menu_permission` (SELECT read-only di `isf_auth_zakat_dev`).
- [x] Catat role pemegang `view` (dev: ADM, PHP, QAC, SPVACC, SPVADM, SPVKEU, SPVPHP) & role pemegang `fundraising.report.top-donor`, `finance.monitoring.authorization`, `finance.upload.collection.approve`, `fundraising.donation.confirm` → dipakai memilih user E2E (mis. all-branch dengan semua menu, single-branch, PHP tanpa otorisasi/batch, role tanpa `dashboard.collection`).
- [x] **Tidak** membuat file `seed/*.sql` baru (kecuali user menolak D2 → baru tulis seed `isf_auth_zakat_dev` saja).

**Kriteria selesai**: laporan 1 paragraf "key terkonfirmasi, role X/Y punya view, tidak ada seed baru".

## Layer 5 — UI (nuwis-ui-builder, haiku) — mulai setelah Layer 3 terkonfirmasi
Skill wajib: `vue-primevue-zakat-ui` (menang atas lainnya), `vue-best-practices`.
- [x] `apps_zakat/web-vue/src/shared/components/collection-dashboard/types.ts`
- [x] `.../collection-dashboard/useCollectionDashboard.ts` — filter (bulan/tahun default berjalan, cabang), 5 `useFetch` independen, reload saat filter berubah, `403 MENU_DENIED` pada top-donors → flag sembunyikan.
- [x] `.../CollectionKpiCards.vue`, `CollectionTrendChart.vue` (Chart.js bar+line), `CollectionFundDonut.vue`, `CollectionTopDonors.vue`, `CollectionQueueCards.vue`, `CollectionDashboard.vue` (reuse `KpiCardWidget`/`TrendChartWidget`/`PeriodFilter`/`SearchSelect`/`Card*`/`formatIdr` bila cocok).
- [x] `modules/fundraising/views/DashboardView.vue` — tambahkan `<CollectionDashboard v-if="auth.hasMenu(MENU_KEYS['dashboard.collection'])">` di bawah `<ModuleDashboard>` (KPI lama tidak diubah).
- [x] `modules/finance/views/dashboard/DashboardCollectionView.vue` — hapus data hardcoded, pasang `<CollectionDashboard />`.
- [x] Tidak ada perubahan `routes.ts` / `menu.ts` / `menu-keys.ts` (kunci sudah ada). Konfirmasi nama route tujuan antrean (`finance-monitoring-authorization`, `finance-upload-collection-list`, `fundraising-donation-confirm`, route ZIS multi-bank) dari `routes.ts`.
- [x] Aturan: pagination-on-top tidak berlaku (tabel 10 baris, tanpa paginator); tanpa inline `style`, tanpa `console.log/alert`, Lucide, `dmy()` bila ada tanggal, loading/error/empty state per widget.

**Kriteria selesai**: `vue-tsc` bersih; tampilan terverifikasi di browser dev (skill `run-isf-app`, user all-branch): 5 widget, angka cocok specs (Okt-2026), single-branch menyembunyikan selector cabang & kartu target, error state per widget, responsif 800px & 1600px; `/dashboard/collection` bebas mock.
```bash
sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit    # dev bind-mount; di worktree pakai docker run seperti Layer 2
cd /home/ubuntu/workshop/isf-app-wt/dashboard-penghimpunan/apps_zakat/web-vue && npx vitest run src/shared/components/collection-dashboard   # bila ada test composable
```

## Layer 6 — Test (nuwis-test-gen, haiku)
- [x] `testing/api-e2e/e2e-dashboard-penghimpunan.sh` — pola `testing/api-e2e/e2e-dashboard-program-kanban.sh` & `e2e-branch-scoping-distribution.sh` (`source _internal-token.sh`; user/password dari env **tanpa hardcode**; `BASE_URL` default `http://localhost:7000`; `jq`). Cek:
  - 401 tanpa login; 403 tanpa `dashboard.collection`; 403 `top-donors` tanpa `fundraising.report.top-donor`.
  - `kpis` (`month=10&year=2026`): angka dev di specs (`E2E_EXPECT_DEV=1`), `target.available=false`; Σ `composition.items.amount` = `kpis.realized.amount` (±0,01).
  - `trend`: tepat 12 titik, urut naik, titik terakhir `2026-10`.
  - `top-donors`: ≤ 10, urut `amount DESC`, tidak ada donor_id 1 (default), `trend` ∈ {new,up,down,same}.
  - `queue`: sumber tanpa hak = `null` (user PHP: `submissions` & `batches` null); user dengan hak: angka ≥ 0.
  - 422: `month=13`, `year=abc`, `branch=bad!`, `limit=11`.
  - single-branch: `branch=<lain>` → 403 `BRANCH_DENIED`; tanpa `branch` → data cabang sendiri; `target.available=false`.
  - Periode kosong (`month=12&year=2026`): 200, `realized.amount=0`, `delta_pct` null/bernilai, tren 12 titik.
- [x] `chmod +x`.

**Kriteria selesai**: script exit 0 di dev dengan user all-branch, single-branch, dan role tanpa menu.
```bash
BASE_URL=https://isf-zakat.ekyqmp.easypanel.host E2E_EXPECT_DEV=1 bash testing/api-e2e/e2e-dashboard-penghimpunan.sh   # kredensial dari env, jangan dicetak
```

## Layer 7 — Security (nuwis-security-reviewer, sonnet)
- [x] Review diff `base=dev` (`/nuwis-security dashboard-penghimpunan`): scope cabang semua endpoint (termasuk `queue`), gate menu berlapis (D7/D8), target tidak bocor ke single-branch, SQL terparameter/CAST, PII (nama donatur: tidak di log/audit), DoS (rentang/limit), error leakage, `v-html` tidak dipakai.
- [x] Simpan `SECURITY-REVIEW.md` di folder ini; HIGH wajib diperbaiki sebelum dinyatakan selesai.

## Verifikasi akhir (architect — Langkah 6; butuh izin restart terpisah)
1. Seed: **tidak ada** yang di-apply (D2 → no-op).
2. Restart service dev setelah user setuju: `cd infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml restart api-python report-api bff-api web-vue` (**jangan** menyentuh container `isf-app_zakat-*` produksi).
3. `bash testing/api-e2e/e2e-dashboard-penghimpunan.sh`.
4. Tanpa `nuwis-validator` (bukan migrasi legacy).
5. Commit per layer, tag `[DASHBOARD-PENGHIMPUNAN]` (tag baru — format `[TAG] type(scope): subject`); push/merge oleh user. Integrasi worktree → branch kerja oleh orkestrator sesi utama, bukan sub-agent.

## Hasil (2026-12-14)
- Layer 2–3: report-api 5 endpoint (pytest suite 345 passed), BFF 5 route (46 test baru passed). Angka dev Okt-2026 cocok specs.
- Layer 4: no-op (dashboard.collection 3-way konsisten).
- Layer 5: widget di /fundraising + /dashboard/collection (mock dihapus); vue-tsc bersih; useFetch latest-wins (d3c837e4). Browser: tampil benar (MIGRASI, Okt-2026).
- Layer 6: testing/api-e2e/e2e-dashboard-penghimpunan.sh — 64 PASS / 0 FAIL (ALL=MIGRASI, NOTOP=QACTEST, SINGLE=PHPTEST, NOMENU=HADI).
- Layer 7: 1 MEDIUM (target global bocor ke single-branch) → diperbaiki e34cbd8b.
- Kinerja (Addendum A, 2026-12-16): `dwh.agg_collection_daily` + refresh api-python tiap 600 s + query hybrid report-api. Browser: kpis 15 s → 0,6 s, trend 8 s → 0,3 s; angka identik; E2E 64/64; report-api 359 passed, api-python 1868 passed.
- **Deploy prod (urutan wajib)**: (1) apply `infra/db/migrations/dwh/agg_collection_daily.sql` ke `mziss_laz` saja (initial load ±2 s, idempotent); (2) pastikan izin: role api-python INSERT/DELETE/SELECT tabel agg + INSERT/UPDATE meta + EXECUTE fungsi, role report-api USAGE dwh + SELECT kedua tabel; (3) deploy api-python (env opsional `COLLECTION_DAILY_REFRESH_SECONDS`, default 600, 0 = nonaktif), cek log `collection daily refresh: rows=`; (4) deploy report-api + bff-api + web-vue. Tanpa tabel/izin report-api otomatis fallback ke v_collection (benar, lambat).
- Widget Status Upload HC (Addendum B, 2026-12-17): endpoint `hc-status` + `CollectionHcStatus.vue`; dev 2026: Jul & Nov terlewat, Des belum upload; report-api 377 passed, BFF dashboard 55 passed, E2E 82/82. Bug upload HC-ZIS → issue #1.
- Security review ulang Addendum A+B (2026-12-17): PASS, 0 HIGH / 0 MEDIUM — lihat `SECURITY-REVIEW.md`.
- **K4 selesai (2026-12-17)**: upload HC-ZIS (SD002) & ZIS multi-bank (SDMULTI) kini diposting `authstatus='T'` (9d4af942 & merge fix/hc-zis-k4); issue #1 (skema `humancapitalbatch`) diperbaiki lewat migrasi `018_hc_zis_schema_compat.sql` (ter-apply di dev). **Terbuka**: uji upload HC di dev oleh user; backfill `branchcode` 165 batch lama (butuh keputusan); prod: backup → apply 018 → deploy → `seed/backfill-hc-zis-authstatus-T.sql` bila ada data 'A'.
