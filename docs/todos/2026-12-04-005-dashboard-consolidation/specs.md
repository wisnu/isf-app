# Specs — Dashboard Konsolidasi + Scope Cabang Dashboard (Portal Zakat)

- **Slug**: `dashboard-consolidation`
- **Tipe**: Report (dashboard read-only; tanpa maker-checker, tanpa tulis DB bisnis)
- **Portal**: Zakat (wakaf → mirror, lihat § Wakaf di akhir dokumen)
- **Asal**: security audit `docs/todos/2026-12-04-002-security-audit-full/plan.md` item **L-g / L-k**
  (keputusan user 2026-12-04); checklist A11 (`.claude/skills/nuwis-skill-security-review.md`)
- **Branch**: `feat/dashboard-consolidation`
- **Status**: DISETUJUI 2026-12-04 (Q1–Q5 = usulan default; wakaf follow-up) — implementasi selesai, belum di-apply ke DB

---

## 1. Masalah

Dashboard zakat (`dashboard.overview` `/`, `dashboard.finance` `/dashboard/finance`,
`dashboard.distribution` `/dashboard/distribution`) menampilkan agregat **semua cabang**
ke setiap user yang punya menunya, termasuk user `branch_access='single'`:

| Widget | BFF route (`app/modules/finance/dashboard.py`) | report-api query (`service.py`) | Scope cabang sekarang |
|---|---|---|---|
| KPI penghimpunan / penyaluran | `/finance/kpis`, `/fund-distribution/kpis` | `dashboard.v_fund_monthyear_bycash`, `dashboard.v_dist_monthyear_byproduct` | ❌ semua cabang |
| KPI saldo | `/finance/kpis` | `transaction.cashaccountall` SUM | ❌ semua cabang |
| KPI otorisasi pending | `/finance/kpis`, `/fund-distribution/kpis` | `transaction.transaction authstatus='O'` | ❌ semua cabang |
| Tren 6 bulan | `/finance/trend` | 2 view di atas | ❌ |
| Asnaf / mustahiq | `/finance/asnaf`, `/fund-distribution/kpis` | `dashboard.v_ashnaf_bymonthyear` | ❌ |
| Anggaran per owner | `/finance/budget`, `/fund-distribution/budget`* | `dashboard.v_budget_bymonthyear` | ❌ |
| Memo realisasi terbaru | `/fund-distribution/memo` | `program.realizationmemo` | ❌ |
| Daftar rekening | `/finance/account` (+ alias `/rekening`) | `transaction.cashaccountall` | ✅ H5 (single → primary) |
| Bundle `/finance`, `/fund-distribution` | (tidak dipakai FE) | gabungan di atas | ⚠️ hanya rekening |
| `/summary` | data dummy per tenant | `_DUMMY` | n/a (bukan data bisnis) |

\* lihat bug pra-ada §8.

**Akar teknis**: keempat view `dashboard.*` (legacy, tidak ada di `infra/db/migrations/`, hanya di
`docs/reference/datadictionary/ddl_all_schema.sql`) JOIN `transaction.branch` tetapi **tidak**
mengekspos/meng-GROUP BY kode cabang → tidak bisa difilter per cabang. Perlu view baru.

## 2. Tujuan

1. **Dashboard yang ada → per cabang**, scope ditentukan BFF dari session:
   - `single` → selalu `primary_branch` (param `branch` dari client diabaikan bila sama, **403
     `BRANCH_DENIED`** bila berbeda — konsisten dengan `resolve_branch` di `services/session_ctx.py`).
   - `all` → boleh memilih cabang lewat param `branch`; **default = `primary_branch`** user (§3.2).
2. **Menu baru "Dashboard Konsolidasi"** (`dashboard.consolidated`) — agregat seluruh cabang +
   ringkasan per cabang; hanya untuk user pusat (`branch_access='all'`). BFF menolak user
   `single` dengan **403 `BRANCH_DENIED`** walaupun role-nya punya menu tersebut.

## 3. Keputusan desain (usulan)

### 3.1 Menu key & role
| Item | Nilai |
|---|---|
| Menu key | `dashboard.consolidated` (registry `shared/constants/menu-keys.ts`) |
| Label / group | "Dashboard Konsolidasi" / `Dashboard`, sort_order `15` (setelah Overview) |
| Route | `/dashboard/consolidated`, name `dashboard-consolidated`, `meta.menu_key`, `meta.domain:'finance'`, `meta.branch_access:'all'` |
| Role (role_menu + role_menu_permission `view`) | `ADM`, `SPVADM`, `SPVKEU`, `SPVACC` |
| Role baru? | **Tidak** — gerbang sesungguhnya adalah `branch_access='all'` (data user di `enterprise.userapp.tipe_akses_cabang='S'`), bukan role. Role baru menambah administrasi tanpa menambah keamanan. |

Gerbang dua lapis (keduanya wajib): `require_menu('dashboard.consolidated', action='view')`
**DAN** `session.branch_access == 'all'`. Menu tanpa all-access → 403; all-access tanpa menu → 403.

### 3.2 Default cabang untuk user all-access di dashboard biasa
**Usulan: default `primary_branch`, tanpa opsi "Semua Cabang".** Dashboard biasa selalu
per-cabang; agregat lintas cabang hanya di Dashboard Konsolidasi.
- Alasan: (a) pemisahan jelas "cabang saya" vs "konsolidasi" → satu tempat yang perlu diaudit
  untuk agregat; (b) data yang tampil saat halaman dibuka selalu bisa dijelaskan oleh 1 label
  cabang; (c) query per cabang lebih ringan dari agregat penuh (lihat isu performa L-n).
- Param `branch=ALL`/kosong dari user all-access di dashboard biasa → diperlakukan sebagai default
  (`primary_branch`), bukan agregat. Jika all-access tanpa `primary_branch` → fallback `DEFAULT_BRANCH`
  (`session_ctx.DEFAULT_BRANCH`, sama dengan `resolve_branch`).
- Alternatif (bila user memilih): default "Semua Cabang" untuk all-access. Lihat §11 Q1.

### 3.3 Sumber data per cabang
View baru di schema **`dwh`** (portal-neutral, file di `infra/db/migrations/dwh/`), **tidak**
mengubah view legacy `dashboard.*` (mungkin dipakai pihak lain; dibiarkan, akan tidak dipakai lagi
oleh report-api).

| View baru | Asal | Kolom cabang | Grain |
|---|---|---|---|
| `dwh.v_dashboard_fund_monthly` | logika `dashboard.v_fund_monthyear_bycash` | `i.branchcode AS branch_code` | branch × tahun × bulan |
| `dwh.v_dashboard_dist_monthly` | logika `dashboard.v_dist_monthyear_byproduct` | `i.branchcode` | branch × tahun × bulan |
| `dwh.v_dashboard_ashnaf_monthly` | logika `dashboard.v_ashnaf_bymonthyear` | `i.branchcode` | branch × tahun × bulan × ashnaf |
| `dwh.v_dashboard_budget_yearly` | logika `dashboard.v_budget_bymonthyear` | `bd.branchcode` (`transaction.budget.branchcode`) | branch × tahun × owner |

- Kolom tahun/bulan dikeluarkan sebagai `INTEGER` (`CAST(date_part(...) AS INTEGER)`) → hilangkan
  CAST di WHERE report-api dan bisa memakai index ekspresi bila perlu.
- `CAST(x AS type)`, bukan `::` (aturan db-migrator).
- Sumber lain sudah punya kolom cabang langsung: `transaction.cashaccountall.branchcode`,
  `transaction.transaction.branchcode` (otorisasi pending), `program.realizationmemo.branchcode`.
- **Parity wajib**: `SUM` view baru tanpa filter cabang = `SUM` view legacy untuk bulan yang sama
  (query verifikasi di plan Tahap 1).
- Catatan budget: branch diambil dari baris `transaction.budget` (bukan `budgetowner`, yang tidak
  punya kolom cabang). Owner pusat yang anggarannya di cabang pusat hanya tampil di cabang pusat.

### 3.4 report-api
Semua fungsi dashboard di `app/modules/finance/dashboard/service.py` menerima
`branch: str | None`:
- `branch` terisi → `WHERE branch_code = $n` (parameter asyncpg; **bukan** f-string nilai).
- `branch=None` → agregat semua cabang (dipakai **hanya** oleh endpoint konsolidasi BFF).
- Endpoint baru `GET /finance/dashboard/consolidated/by-branch?month&year` → list per cabang:
  `branch_code, branch_name, collection, distribution, balance, authorization_pending`.
- Router: tiap endpoint per-chart menambah `branch: str | None = Query(None, pattern=r"^[A-Za-z0-9]{1,20}$")`
  (`transaction.branch.branchcode` = varchar(20)); `month` 1–12, `year` 1900–2999.
- Ganti default `month/year = _date.today()` yang dievaluasi saat import (bug: nilai beku sejak
  startup) → `None` lalu isi di dalam fungsi.

### 3.5 BFF (`app/modules/finance/dashboard.py`)
Helper baru `_dashboard_branch(request, branch) -> str` (raise `AppHTTPError`):
```
single : primary wajib (else 403 BRANCH_DENIED); branch kosong/sama → primary; beda → 403
all    : branch kosong/"ALL" → primary_branch or DEFAULT_BRANCH; else branch (validasi pola)
```
Helper `_require_all_access(request)` → 403 `BRANCH_DENIED` "Dashboard konsolidasi hanya untuk
user dengan akses seluruh cabang" bila `branch_access != 'all'`.

| Route BFF | Gate menu | Branch → report-api |
|---|---|---|
| `/finance/kpis` `/finance/trend` `/finance/asnaf` `/finance/budget` | `_FINANCE` | `_dashboard_branch` (**selalu** terisi) |
| `/finance/account` (+`/rekening`) | `_FINANCE` | `_dashboard_branch` (menggantikan `_account_scope`; all-access kini default primary, bukan semua) |
| `/fund-distribution/kpis` `/budget` `/memo` | `_DISTRIBUTION` | `_dashboard_branch` |
| `/finance`, `/fund-distribution` (bundle, tidak dipakai FE) | sama | **dihapus** (kurangi permukaan; §11 Q4) |
| `/finance/anggaran`, `/fund-distribution/anggaran` | — | **dihapus** (proxy ke path report-api yang tidak ada) |
| `/summary` | `_OVERVIEW` | tetap (dummy tenant) |
| **baru** `/branches` | `require_any_menu(overview, finance, distribution, consolidated)` | single → `[primary]`; all → daftar cabang aktif (upstream api-python `/api/finance/master/bank/lookup/branches`, sudah ada) |
| **baru** `/consolidated/kpis` `/trend` `/asnaf` `/budget` `/by-branch` | `require_menu('dashboard.consolidated','view')` + `_require_all_access` | `branch` **tidak** dikirim (None = semua); param `branch` dari client **tidak diterima** |

Response tetap shape `{data, meta}` yang diteruskan dari report-api; BFF menambah
`data.branch` (kode cabang efektif) pada endpoint per-cabang agar FE bisa menampilkan label
tanpa mempercayai input sendiri. (Alternatif: FE membaca dari `/branches`; dipilih saat implementasi.)

### 3.6 Frontend (`apps_zakat/web-vue`)
- `MENU_KEYS` + `'dashboard.consolidated'`; `modules/finance/menu.ts` item "Konsolidasi"
  (`to: '/dashboard/consolidated'`) dengan `v-if`/filter `auth.user?.branch_access === 'all'`.
- `routes.ts` route baru; `guards.ts`: bila `to.meta.branch_access === 'all'` dan user bukan
  all-access → redirect ke `dashboard` + toast "Akses ditolak" (FE hanya kosmetik; BFF tetap gerbang).
- Komponen baru `modules/finance/components/widgets/DashboardBranchFilter.vue`:
  - single → badge read-only "Cabang {primary}" (tanpa select).
  - all → `SearchSelect` dari `/api/finance/dashboard/branches`, default `primary_branch`.
  - v-model string kode cabang; dipasang di header DashboardView, DashboardFinanceView,
    DashboardDistributionView di samping `PeriodFilter`; perubahan → `loadAll()`.
  - Semua fetcher dashboard menambah `&branch=${branch}`.
- View baru `modules/finance/views/dashboard/DashboardConsolidatedView.vue`:
  - Header "Dashboard Konsolidasi · Seluruh Cabang" + `PeriodFilter`.
  - Widget (masing-masing `useFetch` independen): KPI (penghimpunan, penyaluran, saldo, otorisasi
    pending), Tren 6 bulan, Asnaf, Anggaran top-8, **Tabel Ringkasan per Cabang** (DataTable,
    sort client-side). *Revisi*: widget dashboard (bukan halaman list) → tabel HTML ringan di
    `BranchSummaryWidget.vue` dengan scroll `max-h` + baris total, tanpa paginator (dev: 5 cabang).
  - Reuse `KpiCardWidget`, `TrendChartWidget`, `BudgetProgressWidget`, widget asnaf yang ada.
  - Dashboard = auto-load on mount (seperti dashboard lain); aturan #7 "no auto-load" berlaku untuk
    halaman laporan, bukan dashboard.
- `DashboardCollectionView.vue` (data simulasi, tanpa API) — **di luar cakupan**; cukup tidak diubah.

### 3.7 Seed (`isf_auth_zakat`)
File baru `infra/db/migrations/seed/seed-menu-dashboard-consolidated.sql`:
`isf_auth.menu` (ON CONFLICT DO UPDATE) + `isf_auth.role_menu_permission` (`view`) untuk role §3.1
+ bump `isf_auth.menu_cache_version`. **Tidak dijalankan** tanpa konfirmasi user. Efektif setelah logout + login.
- *Revisi saat implementasi*: `isf_auth.role_menu` sudah di-drop di `isf_auth_zakat` (hanya
  `role_menu_permission`), dan `isf_auth/seed-menu-and-rolemenu.sql` diterapkan ke zakat **dan** wakaf →
  file sentral **tidak** diubah (wakaf belum punya route ini); seed khusus zakat saja.

## 4. Alur

```mermaid
sequenceDiagram
  participant FE as web-vue
  participant BFF as bff-api :7000
  participant RA as report-api :8010
  participant DB as mziss_laz_dev (dwh.v_dashboard_*)
  FE->>BFF: GET /api/finance/dashboard/finance/kpis?month&year&branch=X
  BFF->>BFF: require_any_menu(overview, finance)
  BFF->>BFF: _dashboard_branch(session, X) → single: primary / 403 ; all: X|primary
  BFF->>RA: /finance/dashboard/finance/kpis?branch=<efektif>
  RA->>DB: SELECT ... WHERE branch_code = $1
  FE->>BFF: GET /api/finance/dashboard/consolidated/kpis
  BFF->>BFF: require_menu(consolidated) + branch_access=='all' (else 403)
  BFF->>RA: /finance/dashboard/finance/kpis (tanpa branch)
```

## 5. Ketentuan keamanan (checklist yang relevan)

| # | Penerapan |
|---|---|
| A11 | Semua route dashboard per-chart men-scope cabang di BFF dari session; nilai `branch` client hanya dipakai untuk all-access; daftar cabang (`/branches`) ikut di-scope. |
| A-menu | Setiap route punya `Depends(require_menu/require_any_menu)`; konsolidasi butuh menu **dan** all-access. |
| B1 | `branch` → parameter asyncpg `$n`; klausa `AND branch_code = $n` adalah konstanta kode. |
| B-validasi | `branch` divalidasi pola `^[A-Za-z0-9]{1,20}$` di BFF & report-api (422 bila tidak cocok). |
| Fail-closed | Single tanpa `primary_branch` → 403; error upstream tidak membocorkan detail (pola `_proxy_report` tetap). |
| Tidak ada | Tulis DB, PII baru, v-html, secret. |

## 6. Kriteria penerimaan

1. User single (RAIS, cabang 001): semua widget dashboard = data cabang 001; `?branch=002` → 403
   `BRANCH_DENIED`; menu Konsolidasi tidak tampil; akses langsung `/api/finance/dashboard/consolidated/*`
   → 403 (baik punya menu maupun tidak).
2. User all-access (HADI): dashboard default cabang `primary_branch`; ganti cabang lewat filter →
   semua widget berubah; Dashboard Konsolidasi menampilkan total = Σ tabel per cabang.
3. Total konsolidasi = total view legacy `dashboard.*` untuk periode yang sama (parity).
4. Daftar rekening single tetap per cabang (regresi H5 tidak terjadi).
5. pytest report-api + BFF lulus; `vue-tsc --noEmit` lulus; `testing/api-e2e/e2e-dashboard-consolidation.sh` lulus.
6. Waktu respons widget per cabang ≤ waktu sebelumnya (diukur `EXPLAIN ANALYZE`/curl di dev).

## 7. File yang disentuh

| Layer | File |
|---|---|
| DWH | `infra/db/migrations/dwh/v_dashboard_branch.sql` (4 view, baru) |
| report-api | `apps_zakat/report-api/app/modules/finance/dashboard/{service,router,schema}.py`; `tests/test_dashboard_branch.py` (baru) |
| BFF | `apps_zakat/bff-api/app/modules/finance/dashboard.py`; `tests/test_dashboard_branch_scope.py` (baru), `tests/test_dashboard.py` (sesuaikan) |
| Seed | `infra/db/migrations/seed/seed-menu-dashboard-consolidated.sql` (baru) |
| FE | `shared/constants/{menu-keys,domains}.ts`, `modules/finance/{routes,menu}.ts`, `app/router/guards.ts`, `layouts/AppSidebar.vue`, `modules/finance/composables/useDashboardBranch.ts` (baru), `modules/finance/components/widgets/{DashboardBranchFilter,BranchSummaryWidget}.vue` (baru), `modules/finance/views/dashboard/{DashboardView,DashboardFinanceView,DashboardDistributionView,DashboardConsolidatedView}.vue`; `/branches` memakai `shared/components/BranchSelect.vue` (respons `{data:{data:[...]}}`) |
| Test | `testing/api-e2e/e2e-dashboard-consolidation.sh` |
| Docs | todo ini; `docs/todos/2026-12-04-002-security-audit-full/plan.md` (centang L-g/L-k) |

## 8. Bug pra-ada yang ikut diperbaiki

- FE `DashboardDistributionView` memanggil `GET /api/finance/dashboard/fund-distribution/budget`,
  tetapi BFF hanya punya `/fund-distribution/anggaran` → **404**; widget anggaran penyaluran selalu error.
- BFF `/finance/anggaran` dan `/fund-distribution/anggaran` mem-proxy ke path report-api yang
  tidak ada (`.../anggaran`; report-api memakai `.../budget`) → 404 dari upstream.
- report-api default `month/year` dievaluasi sekali saat import modul (beku sejak startup).
- **Anggaran 12×**: `dashboard.v_budget_bymonthyear` mengulang nilai anggaran tahunan di tiap baris
  bulan → `SUM` di dashboard = 12× (2026: 972 M vs 81 M sebenarnya) dan realisasi hanya cocok bila bulan
  transaksi = `periodvalue` anak (2026: NULL). `dwh.v_dashboard_budget_yearly` ber-grain tahun → angka
  anggaran & % realisasi di dashboard akan **berubah** (benar) setelah rilis.

## 9. Di luar cakupan

- Dashboard Penghimpunan (`dashboard.collection`) — masih data simulasi.
- `/summary` dummy tenant.
- Materialized view / index untuk performa (dicatat bila pengukuran §6.6 gagal → follow-up).

## 10. Wakaf

Wakaf (`apps_wakaf/bff-api/app/modules/finance/dashboard.py`, route `/keuangan/*`, `/penyaluran`)
punya pola yang sama: hanya `/keuangan/rekening` yang di-scope (H5), KPI/tren/anggaran masih agregat
semua cabang → **temuan A11 yang sama, perlu mirror**. Usulan: todo terpisah
`2026-12-xx-dashboard-consolidation-wakaf` setelah zakat stabil, memakai ulang file DWH portal-neutral
`dwh/v_dashboard_branch.sql` (diterapkan ke `mziss_wakaf`) dan pola BFF/FE yang sama; path wakaf masih
Indonesia (`/keuangan`) → sekalian rename ke English sesuai aturan #11.

## 11. Keputusan (dikonfirmasi user 2026-12-04: semua usulan default)

| # | Pertanyaan | Usulan default |
|---|---|---|
| Q1 | Default cabang user all-access di dashboard biasa | `primary_branch`, tanpa opsi "Semua" (§3.2) |
| Q2 | Role yang mendapat `dashboard.consolidated` | `ADM, SPVADM, SPVKEU, SPVACC` (tanpa role baru) |
| Q3 | Widget Konsolidasi: perlu daftar rekening semua cabang? | Tidak — diganti kolom saldo di tabel per cabang |
| Q4 | Hapus bundle `/finance` & `/fund-distribution` (tidak dipakai FE) | Hapus |
| Q5 | Wakaf mirror sekarang atau follow-up | Follow-up (todo terpisah) |

---

## § Wakaf — addendum mirror (2026-12-04)

- **Branch**: `feat/wakaf-dashboard-consolidation` · **Status**: kode + test selesai, belum di-apply ke DB.
- Keputusan Q1–Q4 (§11) berlaku sama; Q5 dieksekusi sekarang. Tidak ada keputusan bisnis baru.

### W1. Kondisi wakaf sebelum mirror (temuan)
| Aspek | Wakaf sebelum | Dampak |
|---|---|---|
| BFF gate | `require_menu("dashboard.keuangan"/"penyaluran"/"penghimpunan")` | Key Indonesia sudah di-rename di `isf_auth_wakaf` (`migrate-menu-keys-to-english.sql`) → **semua widget 403** |
| FE fetch | `/api/dashboard/keuangan/*`, `/api/dashboard/penyaluran/*` (tanpa `/finance`) | **404** — hanya rekening & memo memakai `/api/finance/dashboard/...` |
| Scope cabang | hanya `/keuangan/rekening` (H5); KPI/tren/asnaf/anggaran/memo agregat semua cabang | temuan A11 yang sama dengan zakat |
| report-api | path & JSON Indonesia (`/keuangan/*`, `penerimaan`, `anggaran`), default periode import-time, endpoint `penghimpunan/*` stub | — |
| api-python | **tidak** punya `/api/finance/master/bank/lookup/branches` | `/branches` perlu sumber lain |

### W2. Struktur dashboard wakaf (sesudah) — widget per halaman
| Halaman (menu key) | Widget | Endpoint BFF (`/api/finance/dashboard`) |
|---|---|---|
| Overview `/` (`dashboard.overview`) | KPI ×4, tren 6 bln, asnaf, anggaran | `finance/{kpis,trend,asnaf,budget}` + filter cabang |
| Keuangan (`dashboard.finance`) | KPI ×4, tren, anggaran, daftar rekening | `finance/{kpis,trend,budget,account}` + filter cabang |
| Penyaluran (`dashboard.distribution`) | KPI ×3 (penyaluran, mustahiq, otorisasi), anggaran, memo | `fund-distribution/{kpis,budget,memo}` + filter cabang |
| Penghimpunan (`dashboard.collection`) | data simulasi (tanpa API) — di luar cakupan, hanya ganti import widget | — |
| **Konsolidasi** (`dashboard.consolidated`, baru) | KPI ×4, ringkasan per cabang, tren, asnaf, anggaran (tanpa daftar rekening — Q3) | `consolidated/{kpis,trend,asnaf,budget,by-branch}` |

Asnaf tetap ditampilkan di wakaf: data penyaluran `accounttitype='Z'` + `eAshnaf` ada di `mziss_wakaf`
(10 rb baris); teks widget dibuat portal-neutral ("Penyaluran per kategori asnaf").

### W3. Perbedaan implementasi vs zakat
1. **DWH**: tidak ada file wakaf terpisah. `pg_get_viewdef` keempat view `dashboard.*` di `mziss_wakaf`
   identik dengan zakat; parity read-only (badan view dijalankan sebagai SELECT dalam `BEGIN READ ONLY`):
   fund/dist/ashnaf **0 selisih**; budget = `SUM(transaction.budget.amount)` per periode (realisasi 0 —
   `budgettransaction` wakaf kosong). `transaction.branch` wakaf: 001, 002 (pola `^[A-Za-z0-9]{1,20}$` OK).
   Data dev: seluruh transaksi/rekening/memo di cabang 001.
2. **report-api wakaf**: kontrak English sama dengan zakat (`/finance/*`, `/fund-distribution/*`,
   `/consolidated/by-branch`) + **`GET /finance/dashboard/branches`** (cabang `isactive='T'`) sebagai
   sumber `/branches` BFF (api-python wakaf belum punya lookup cabang). Endpoint `/keuangan*`, `/penyaluran*`,
   `/penghimpunan*` (stub, tanpa scope cabang, tidak dipakai FE) **dihapus** (perluasan Q4 — kurangi permukaan).
   `/summary` dummy tetap (skema Indonesia lama, di luar cakupan).
3. **BFF wakaf**: salinan `dashboard.py` zakat; `/branches` → report-api. Tambah `require_any_menu` di
   `services/auth.py` (mirror zakat). Path lama dihapus (Q4) — sebelumnya pun 403/404.
4. **FE wakaf**: widget lama (`KpiCard.vue`, `TrendChart.vue`, …; prop Indonesia) diganti versi zakat
   `*Widget.vue` (kontrak English, empty-state); `BranchSelect.vue`, `useDashboardBranch.ts`,
   `DashboardBranchFilter.vue`, `BranchSummaryWidget.vue`, `DashboardConsolidatedView.vue` disalin.
   Blok "Akses belum dikonfigurasi" (user tanpa menu) di Overview wakaf dipertahankan.
5. **Seed**: `infra/db/migrations/seed/seed-menu-dashboard-consolidated-wakaf.sql` → `isf_auth_wakaf`
   (skema dicek read-only: `role_menu` sudah tidak ada, `role_menu_permission` + `menu_cache_version` ada).
6. **E2E**: `testing/api-e2e/e2e-dashboard-consolidation-wakaf.sh` (BFF :7001; RAIS = single 001, HADI = all —
   `enterprise.userapp` wakaf).

### W4. Urutan apply wakaf (butuh konfirmasi user)
`dwh/v_dashboard_branch.sql` → `mziss_wakaf` · restart report-api + bff-api wakaf · seed wakaf →
`isf_auth_wakaf` · web-vue wakaf · logout+login · `E2E_PASSWORD=... testing/api-e2e/e2e-dashboard-consolidation-wakaf.sh`.
