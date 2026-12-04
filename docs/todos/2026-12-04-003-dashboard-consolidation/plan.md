# Plan — Dashboard Konsolidasi + Scope Cabang Dashboard (Zakat)

**Specs**: `specs.md` (folder ini) · **Branch**: `feat/dashboard-consolidation`
**Status**: menunggu konfirmasi user atas specs §11 (Q1–Q5) sebelum implementasi.

## Aturan kerja
- Commit per layer: `[DASHBOARD] feat(<scope>): ...` + `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Jangan push/merge; jangan sentuh `infra/.env`; **jangan** apply migrasi DWH / seed ke DB atau
  restart container tanpa konfirmasi user — tulis filenya saja.
- Query read-only ke `mziss_laz_dev` (untuk parity/EXPLAIN) membaca DSN runtime sesuai
  `.claude/rules/dev-environment.md`, tanpa echo DSN.

## Tahap 0 — Konfirmasi
- [ ] User menjawab Q1–Q5 di specs §11; specs diperbarui bila ada perubahan.

## Tahap 1 — DWH view (nuwis-db-migrator) · scope `dwh`
- [ ] `infra/db/migrations/dwh/v_dashboard_branch.sql`: `dwh.v_dashboard_fund_monthly`,
      `dwh.v_dashboard_dist_monthly`, `dwh.v_dashboard_ashnaf_monthly`, `dwh.v_dashboard_budget_yearly`
      (`CREATE OR REPLACE VIEW`, kolom `branch_code`, tahun/bulan `INTEGER`, `CAST` bukan `::`).
- [ ] Header file berisi query parity (Σ view baru = Σ view legacy `dashboard.*` per bulan) dan
      `EXPLAIN ANALYZE` contoh 1 cabang × 6 bulan.
- [ ] (Setelah konfirmasi user) apply ke `mziss_laz_dev`, jalankan parity → catat hasil di Log.
- Commit: `[DASHBOARD] feat(dwh): branch-aware dashboard views`

## Tahap 2 — report-api (nuwis-python-builder) · scope `report-api` — paralel dgn Tahap 1 (kontrak kolom §3.3)
- [ ] `service.py`: semua helper/fungsi publik menerima `branch: str | None`; pindah ke view `dwh.v_dashboard_*`;
      klausa cabang konstanta + param `$n`; `_balance_total`, `_authorization_pending`, `_recent_memo`,
      `_mustahiq_count` ikut di-scope.
- [ ] Fungsi baru `get_consolidated_by_branch(month, year)` (join nama cabang dari `transaction.branch`).
- [ ] `router.py`: param `branch` (pola validasi) di semua endpoint per-chart; endpoint
      `/finance/dashboard/consolidated/by-branch`; default `month/year=None` diisi runtime.
- [ ] Hapus fungsi bundle `get_finance` / `get_fund_distribution` + route bila Q4 = hapus.
- [ ] `tests/test_dashboard_branch.py`: SQL menerima `branch` sebagai argumen (bukan string interpolasi);
      branch None → tanpa klausa; default periode bukan nilai import-time.
- Verifikasi: `sudo -n docker exec isf-zakat-report-api python -m pytest tests/test_dashboard_branch.py -v`
  (nama container dicek dulu dengan `docker ps`).
- Commit: `[DASHBOARD] feat(report-api): branch filter + consolidated by-branch endpoint`

## Tahap 3 — BFF (nuwis-bff-builder) · scope `bff`
- [ ] `_dashboard_branch()` + `_require_all_access()` (specs §3.5), memakai `AppHTTPError` + `DEFAULT_BRANCH`.
- [ ] Semua route per-chart lewat `_dashboard_branch`; `/finance/account` pindah dari `_account_scope`.
- [ ] Tambah `/fund-distribution/budget` (fix 404 pra-ada); hapus `/finance/anggaran`,
      `/fund-distribution/anggaran`, bundle `/finance` & `/fund-distribution` (Q4).
- [ ] `/branches` (scope sesuai session) dan `/consolidated/{kpis,trend,asnaf,budget,by-branch}`
      (`require_menu('dashboard.consolidated', action='view')` + all-access; tidak meneruskan `branch`).
- [ ] `tests/test_dashboard_branch_scope.py` — matriks:
      | user | request | ekspektasi |
      |---|---|---|
      | single 001 | tanpa branch | report-api dipanggil `branch=001` |
      | single 001 | `branch=001` | `branch=001` |
      | single 001 | `branch=002` | 403 BRANCH_DENIED, report-api tidak dipanggil |
      | single tanpa primary | apa saja | 403 |
      | all (primary 001) | tanpa branch / `ALL` | `branch=001` |
      | all | `branch=002` | `branch=002` |
      | all | `branch=1;DROP` | 422 |
      | single + menu consolidated | `/consolidated/kpis` | 403 BRANCH_DENIED |
      | all tanpa menu consolidated | `/consolidated/kpis` | 403 MENU_DENIED |
      | all + menu | `/consolidated/kpis?branch=002` | report-api dipanggil **tanpa** branch |
      | single | `/branches` | `[primary]` saja |
- [ ] Sesuaikan `tests/test_dashboard.py` & test H5 rekening (all-access kini default primary).
- Verifikasi: `sudo -n docker exec isf-zakat-bff-api python -m pytest tests/test_dashboard*.py -v`
- Commit: `[DASHBOARD] feat(bff): branch-scoped dashboard + consolidated routes`

## Tahap 4 — Seed (nuwis-seed-gen) · scope `seed`
- [ ] `infra/db/migrations/seed/seed-menu-dashboard-consolidated.sql` (menu + role_menu + role_menu_permission `view`, idempoten).
- [ ] Tambahkan baris yang sama ke `infra/db/migrations/isf_auth/seed-menu-and-rolemenu.sql`.
- [ ] 3-way consistency: `menu-keys.ts` ↔ `routes.ts meta.menu_key` ↔ seed (dicek setelah Tahap 5).
- [ ] (Setelah konfirmasi user) apply ke `isf_auth_zakat`.
- Commit: `[DASHBOARD] feat(seed): dashboard.consolidated menu`

## Tahap 5 — Frontend (nuwis-ui-builder) · scope `web-vue`
- [ ] `MENU_KEYS` + `dashboard.consolidated`; route `/dashboard/consolidated` (`meta.branch_access:'all'`);
      `menu.ts` item Konsolidasi (disembunyikan untuk non all-access); `guards.ts` cek `meta.branch_access`.
- [ ] `DashboardBranchFilter.vue` (single: badge read-only; all: `SearchSelect` dari `/api/finance/dashboard/branches`).
- [ ] DashboardView / DashboardFinanceView / DashboardDistributionView: filter cabang + `&branch=` di semua fetcher,
      label cabang di subjudul, reload saat cabang berubah.
- [ ] `DashboardConsolidatedView.vue`: KPI, tren, asnaf, anggaran, tabel per cabang (widget independen).
- [ ] TypeScript strict, `<script setup lang="ts">`, Lucide, tanpa inline style, toast error per widget.
- Verifikasi: `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit`
- Commit: `[DASHBOARD] feat(web-vue): branch filter + Dashboard Konsolidasi page`

## Tahap 6 — E2E (nuwis-test-gen)
- [ ] `testing/e2e-dashboard-consolidation.sh` (curl, login RAIS single & HADI all; tanpa password hard-code →
      baca dari env `E2E_PASSWORD`): matriks Tahap 3 + konsistensi Σ by-branch = konsolidasi KPI.
- Commit: `[DASHBOARD] test(e2e): dashboard branch scope + consolidation`

## Tahap 7 — Security review (nuwis-security-reviewer)
- [ ] Review diff `main...feat/dashboard-consolidation` dengan checklist A–F (fokus A11, menu gate, B1).
- [ ] Temuan HIGH = blocker → kembalikan ke builder, review ulang.

## Tahap 8 — Apply & verify (setelah konfirmasi user)
1. Apply `dwh/v_dashboard_branch.sql` ke `mziss_laz_dev`; jalankan query parity.
2. Apply `seed-menu-dashboard-consolidated.sql` ke `isf_auth_zakat`.
3. Restart `isf-zakat-report-api` & `isf-zakat-bff-api` (source bind-mount; reload bila tidak hot-reload).
4. Logout + login (HADI, RAIS) → cek kriteria penerimaan specs §6 via browser (`/run-isf-app`) + e2e script.
5. Centang L-g/L-k di `docs/todos/2026-12-04-002-security-audit-full/plan.md`.
6. Prod: urutan deploy = DWH view → report-api → BFF → seed → web-vue (view baru harus ada sebelum report-api baru).

## Eksekusi sub-agent (herdr)
Tahap 1 & 2 bisa paralel (kontrak kolom view sudah di specs §3.3); 3 menunggu 2; 4 bebas; 5 menunggu 3+4; 6 menunggu 3.
Sesuai `.claude/rules/herdr-subagents.md`: satu worktree per sub-agent (`../isf-app-wt/dash-<layer>`, base
`feat/dashboard-consolidation`), brief di file, `hc run --bg`; orkestrator me-review + merge ke branch ini.
Alternatif (lebih sederhana, perubahan relatif kecil): dikerjakan berurutan langsung di worktree ini.

## Log progres
| Tanggal | Tahap | Commit | Catatan |
|---|---|---|---|
| 2026-12-04 | specs + plan | — | draft, menunggu konfirmasi |
