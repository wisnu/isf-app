# Plan: Monitoring Uang Muka (Cash Advance Monitor)

Portal: zakat · Spesifikasi: `specs.md` (sama folder) · Urutan: db → report-api → bff → seed → ui → test → security.
Semua builder: jangan sentuh `infra/.env`, jangan tulis secret/DSN, jangan push/merge, jangan migrasi DB tanpa izin.
Jangan cross-apply ke wakaf. Dev DB = `mziss_laz_dev` + `isf_auth_zakat_dev` (jangan `isf_auth_zakat`).

## Layer 1 — DB (nuwis-db-migrator, haiku)
- [ ] `infra/db/migrations/dwh/v_program_reports.sql` — di `dwh.v_cashadvance_trx` tambah kolom **di akhir** SELECT: `f.employeeid AS employee_id` (setelah `a.transactionitemid AS transactionitemid`). Jangan ubah/urut ulang kolom lain. Pakai `CAST`, bukan `::` untuk kode baru.
- [ ] Verifikasi (izin apply ke **dev saja**): `CREATE OR REPLACE VIEW` jalan; `SELECT count(*), count(employee_id) FROM dwh.v_cashadvance_trx` = 170 / 170; laporan `cashadvance-list` tetap 200.
- Tidak ada view/tabel baru.

## Layer 2 — report-api (nuwis-python-builder, haiku) — paralel dengan Layer 1 (kode), uji setelah L1 ter-apply
- [ ] `apps_zakat/report-api/app/modules/finance/reports/service.py` (setelah blok `cashadvance_rows`, ~baris 1925)
  - `_MONITOR_CAP = 5000`, `_MONITOR_BUCKETS` (`d0_30` 0–30, `d31_60` 31–60, `d60_plus` ≥61; label `0–30 hari`/`31–60 hari`/`> 60 hari`).
  - `def build_monitor(rows, as_of, branch, truncated) -> dict` — **fungsi murni** (tanpa DB): hitung `summary` (outstanding_count/amount, employee_count distinct `accountno`, `follow_up` = bucket >30), `buckets` (+`percent` bulat 1 desimal, 0 jika total 0), `items` (field sesuai specs; **tanpa `inputer`**), `truncated`.
  - `async def cash_advance_monitor(branch) -> dict | None` — `ping_dwh()` (None → 503), query pada specs "DB / DWH" (bind `$1` untuk cabang, `LIMIT 5001`, potong ke 5000 → `truncated`), panggil `build_monitor`. `as_of` = `date.today()` ISO hanya untuk label (umur tetap dari SQL).
- [ ] `apps_zakat/report-api/app/modules/finance/reports/router.py`
  - `GET /cash-advance-monitor` (`branch: str | None = Query(default=None)`) → `cash_advance_monitor(_tb_branch(branch))`; 503 `_DB_UNAVAILABLE` bila None; `ok(data)`. Import dari `service.py`.
- [ ] `apps_zakat/report-api/app/modules/finance/reports/schema.py` — Pydantic model response (opsional, ikuti pola file bila modul lain memakainya).
- [ ] `apps_zakat/report-api/tests/test_cash_advance_monitor.py` — unit test `build_monitor` (lihat Layer 6).
- Field JSON English snake_case; error message boleh Indonesia.

## Layer 3 — BFF (nuwis-bff-builder, haiku)
- [ ] `apps_zakat/bff-api/app/modules/finance/inquiry.py` — router baru `cam_router = APIRouter(prefix='/api/finance/inquiry/cash-advance-monitor', tags=['cash-advance-monitor'])`, `_CAM_MENU = 'finance.inquiry.cash_advance_monitor'`:
  - `GET ''` → `require_menu(_CAM_MENU)`; `_resolve_branch(request, branch)` (reuse helper yang sudah ada di `reports.py` / `session_ctx` — impor, jangan salin); error → return; `get_report_api('/api/finance/report/cash-advance-monitor', params={'branch': resolved} bila ada)`; teruskan status+JSON.
  - `GET '/branches'` → `require_menu(_CAM_MENU)`; reuse `_branches_for_session`.
- [ ] Daftarkan `cam_router` di tempat `ca_router` didaftarkan (cek `apps_zakat/bff-api/app/modules/finance/__init__.py` / `main.py`).
- [ ] **Konfirmasi path ke arsitek sebelum handoff UI**: `/api/finance/inquiry/cash-advance-monitor` dan `.../branches` (cek via `curl` terautentikasi / OpenAPI).

## Layer 4 — Seed (nuwis-seed-gen, haiku)
- [ ] `infra/db/migrations/seed/seed-menu-cash-advance-monitor.sql` — ikuti `seed-menu-uang-muka-inquiry.sql`: `isf_auth.menu` (`finance.inquiry.cash_advance_monitor`, label `Monitoring Uang Muka`, group_label `Keuangan`, route `/finance/inquiry/cash-advance-monitor`, sort_order 176) + `role_menu` untuk ADM, SPVKEU, KEU, ACC. Idempotent (`ON CONFLICT`). Header 3-way consistency.
- [ ] Apply **hanya** ke dev (`ISF_AUTH_DATABASE_URL_ZAKAT` → `isf_auth_zakat_dev`, baca dari `infra/.env` tanpa echo). Konfirmasi baris ada → baru handoff UI. User uji harus logout+login.

## Layer 5 — UI (nuwis-ui-builder, haiku) — setelah L3+L4 terkonfirmasi
Skill acuan: `vue-primevue-zakat-ui`. Brief handoff:
```
PORTAL: zakat
PAGE: apps_zakat/web-vue/src/modules/finance/views/inquiry/cash-advance-monitor/CashAdvanceMonitorView.vue
MENU_KEY: finance.inquiry.cash_advance_monitor (terkonfirmasi di seed)
API_ENDPOINT: GET /api/finance/inquiry/cash-advance-monitor?branch= ; GET .../branches (terkonfirmasi di BFF)
FIELDS: response specs.md §Response
UI_FLOW: auto-load onMounted; tab filter klien; grup per employee; paginasi grup 25/halaman di atas; deep-link query
```
- [ ] `.../views/inquiry/cash-advance-monitor/CashAdvanceMonitorView.vue` — kartu ringkasan gelap, panel bar komposisi, tab (Semua/>30/0–30/31–60/>60 + hitungan), `TablePagination` di atas, grid kartu per grup karyawan, empty/error/loading state, filter cabang hanya untuk `branch_access==='all'`, tombol aksi `v-if` menurut `auth.menus`. Komentar header: pengecualian auto-load aturan #7.
- [ ] (opsional) komponen kecil di `.../cash-advance-monitor/components/` bila view >300 baris (`AgeBadge.vue`, `AgeCompositionBar.vue`); pakai `shared/components` dulu.
- [ ] `apps_zakat/web-vue/src/modules/finance/routes.ts` — route `/finance/inquiry/cash-advance-monitor`, name `finance-inquiry-cash-advance-monitor`, `meta: { title: 'Monitoring Uang Muka', menu_key: 'finance.inquiry.cash_advance_monitor', domain: 'finance' }` (tanpa `as MenuKey`).
- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah `'finance.inquiry.cash_advance_monitor'` (dekat `finance.inquiry.cash_advance`).
- [ ] `apps_zakat/web-vue/src/modules/finance/menu.ts` — item di grup `inquiry` setelah "Uang Muka Kegiatan": `{ label: 'Monitoring Uang Muka', to: '/finance/inquiry/cash-advance-monitor', menu_key: 'finance.inquiry.cash_advance_monitor' }` (grup sudah ada, tidak perlu grup baru).
- [ ] **Perubahan minimal halaman existing** (lihat specs "Deep-link aksi"):
  - [ ] `.../views/transaction/cash-advance-lpj/CashAdvanceLPJCreateView.vue` — baca `route.query.{employee_id,employee_name,ref_transaction_no}`; prefill karyawan (cocok `employee_id`) + pilih UM (`transaction_no`) via argumen opsional pada `loadOpenCA`. Tanpa perubahan perilaku bila query kosong.
  - [ ] `.../views/inquiry/cash-advance/CashAdvanceInquiryView.vue` — baca `route.query.account_no`; bila ada di `accounts` → set `selectedAccount` + `load()`.
- [ ] Gate: `docker exec isf-zakat-web-vue npx vue-tsc --noEmit` bersih; `grep` tidak ada `fetch(`/`alert(`/`console.log`/`style="`.

## Layer 6 — Test (nuwis-test-gen, haiku)
- [ ] `apps_zakat/report-api/tests/test_cash_advance_monitor.py` — pytest `build_monitor` (batas 30/31/60/61, umur 0, umur negatif→0 di SQL/guard, total 0, follow_up, karyawan distinct, truncated, tanpa field `inputer`).
- [ ] `testing/api-e2e/e2e-cash-advance-monitor.sh` — pola `_internal-token.sh` + `record()` seperti `e2e-fundraising-reports.sh`:
  - kontrak: login RAIS (single 001) → `GET /api/finance/inquiry/cash-advance-monitor` 200 + kunci `summary/buckets/items/truncated`; bucket 3 elemen; jumlah item = `summary.outstanding_count`; tak ada `inputer`.
  - RBAC: tanpa sesi → 401; user tanpa key (`E2E_NOMENU_USER`, SKIP bila kosong) → 403 `MENU_DENIED`; single `branch=<cabang lain>` → 403 `BRANCH_DENIED`; `ADMALLTEST` `branch=ALL` 200 & `branch=001` 200 (item semua cabang 001).
  - `/branches` 200 & ter-scope.
  - `E2E_SEED_CA=1`: buat 3 UM via jalur resmi (back-date −10/−45/−90), approve sebagai supervisor, tunggu `AUTHORIZED`; assert bucket `d0_30/d31_60/d60_plus` & `follow_up.count`; buat LPJ satu UM → hilang dari monitor; paritas dengan `lookup/open-cash-advance`. `E2E_CLEANUP=1`: LPJ-kan sisa UM uji. Hanya dev; **abort** bila `BFF_URL` bukan localhost.
  - Env: `BFF_URL` (http://localhost:7000), `E2E_USER/E2E_PASSWORD`, `E2E_ALL_USER` (ADMALLTEST), `E2E_SEED_CA`, `E2E_CLEANUP`.
- [ ] `testing/ui-e2e/scenarios/finance-menus.mjs` — tambahkan entri menu bila skenario mengenumerasi menu (cek dulu; tanpa flag/katalog baru).

## Layer 7 — Verifikasi (nuwis-architect)
- [ ] Apply DWH view + seed ke dev (izin eksplisit user bila belum), restart `api-python bff-api web-vue report-api` portal zakat (docker compose sesuai `dev-environment.md`), jalankan `bash testing/api-e2e/e2e-cash-advance-monitor.sh` (kontrak) dan sekali dengan `E2E_SEED_CA=1`.
- [ ] `docker run` pytest di worktree (lihat memory `worktree-test-commands`); `vue-tsc`.
- [ ] Cek browser dev: empty state, lalu kartu setelah seed; klik **Buat LPJ** (form terisi), **Lihat riwayat** (riwayat termuat); user single vs all.
- [ ] `nuwis-validator`: tidak berlaku (bukan migrasi). Parity yang dicek = paritas monitor ⇔ form LPJ (Layer 6).

## Layer 8 — Security (nuwis-security-reviewer, sonnet)
- [ ] Review diff branch: scope cabang BFF (monitor + branches), `require_menu`, tidak ada `inputer`/PII berlebih, SQL param-bound, deep-link param tidak dipakai di HTML mentah, tidak ada secret. HIGH → perbaiki sebelum selesai.
- [ ] Catat gap: portal wakaf belum; prod deploy order (DWH view → report-api/BFF → seed → web-vue).

## Kriteria selesai
Halaman tampil kosong di dev tanpa seed data uji dan benar dengan `E2E_SEED_CA=1`; E2E+pytest+vue-tsc hijau; security tanpa HIGH; laporan `cash-advance-list` & halaman inquiry lama tidak regresi.
