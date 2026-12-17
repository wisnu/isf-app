# Plan: Penggajian (Payroll) & Kesehatan/Reimburse (`hr`, Portal Zakat)

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`) — **JANGAN** terapkan ke `wakaf`
**Rujukan**: `MIGRATION_ANALYSIS.md`, `specs.md`, `SUMMARY.md` (folder ini)

---

> **STATUS FASE B (2026-12-06):** Layer 1–6 + E2E script **SELESAI** di branch `feat/hr-payroll`; perubahan dari rencana awal ada di [contract.md](./contract.md)
> (otorisasi `save-and-submit` menggantikan `auth_status` internal; menu `hr.payroll.approval` & seluruh Kesehatan/Reimburse **dibatalkan** — K1=K6; migrasi bernama
> `personalia/006_hr_payroll_guards.sql`; seed `seed-menu-hr-payroll.sql` + `seed-entity-config-hr-payroll.sql`; sort_order 1141–1146 & 512). Belum: apply SQL ke dev,
> eksekusi E2E live, `/nuwis-verify`, merge ke `dev`. Checklist asli di bawah dipertahankan sebagai catatan historis.


## Layer 0 — Gate Keputusan & Persiapan (sebelum coding)

- [ ] Konfirmasi keputusan terbuka **K1–K6** di `specs.md §8` dengan user / arsitek (terutama **K1**: apakah Kesehatan/Reimburse ditunda atau diaktifkan kembali, dan **K2**: maker-checker slip gaji & parameter)
- [ ] Verifikasi di DB dev & produksi: nol duplikat `(employeeid, monthperiod, yearperiod)` di `personalia.salaryhistory` (di `mziss_laz_dev` terverifikasi `0`), serta status data orphan (`12` baris `salaryitemhistory`, `3` baris `healthplafond`, `1` baris `reimbursementrealization`)
- [ ] Pastikan `sort_order` menu di `isf_auth.menu` (`1201–1211`) tidak berbenturan dengan Grup 4–6 (`hr`) saat penyusunan seed

---

## Layer 1 — DB & DWH (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/personalia/003_hr_payroll_reimbursement_guards.sql` *(portal `zakat` saja)* —
  - Unique index `uq_personalia_salaryhistory_emp_period` pada `personalia.salaryhistory (employeeid, monthperiod, yearperiod)`
  - Index `idx_personalia_salaryitemhistory_hist` pada `personalia.salaryitemhistory (salaryhistoryid)` & `idx_personalia_salaryitemscheme_scheme` pada `personalia.salaryitemscheme (salaryschemeid)`
  - Kolom audit & maker-checker pada `personalia.salaryhistory` (`auth_status VARCHAR(15) DEFAULT 'AUTHORIZED'`, `created_by VARCHAR(50)`, `approved_by VARCHAR(50)`, `approved_at TIMESTAMPTZ`, `rejection_reason VARCHAR(300)`) — data historis otomatis `'AUTHORIZED'`, slip baru `'PENDING'`
  - *(Jika K1 diaktifkan)* Kolom audit & soft-reject pada `personalia.reimbursementrealization` (`raw_nominal DOUBLE PRECISION`, `created_by`, `approved_by`, `approved_at`, `rejection_reason`) + `CHECK (finalbalance >= 0)` pada `personalia.healthplafond` (setelah penanganan data orphan 2013)
  - Verifikasi sinkronisasi `setval('personalia.seq_salaryhistory', ...)`, `seq_salaryitemhistory`, `seq_salaryitemparameter`, `seq_salaryscheme`, `seq_salaryitemscheme`, `seq_reimbursementrealization`
- [ ] `infra/db/migrations/dwh/v_hr_payroll_recap.sql` — DWH view `dwh.v_hr_payroll_recap` (menggunakan `CAST(x AS type)`, **tanpa `::`**; agregasi bersih komponen pendapatan/potongan, join `salaryhistory`, `employee`, `individu`, `workunit`, `position`, `transaction.branchlocation`; tanpa PII sensitif seperti `identitynumber` & `accountno`)
- [ ] *(Kondisional K1)* `infra/db/migrations/dwh/v_hr_health_reimbursement.sql` — DWH view untuk laporan plafond & realisasi kesehatan
- [ ] Apply ke `mziss_laz_dev` (baca DSN runtime dari `infra/.env`, tanpa mencetak secret/DSN)

---

## Layer 2 — Python API (`nuwis-python-builder`)

Struktur pasca-refactor di `apps_zakat/api-python/app/modules/hr/`:
- [ ] `apps_zakat/api-python/app/modules/hr/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/formula.py` — **Safe AST Formula Evaluator** (tanpa `eval()`!): `ast.parse(..., mode="eval")` whitelist operator aritmatika/perbandingan (`=`, `<`, `>`), normalisasi aman sufiks `Rb` → `*1000`, whitelist variabel (`GP`, `HE`, `HTE`, `mk`, `bk`, `tk`, `OT1..5`, `OTT`, `UML`, `Rk`, `SPK`, `KS`, `JBT`), validasi sintaks saat simpan parameter/skema
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/schema.py` — Pydantic models (`ParamGroupIn`, `SalaryParamIn`, `SalarySchemeIn`, `SalaryVariableIn`, `SlipPreviewIn`, `SlipCreateIn`, `SlipUpdateIn`, `SlipDecisionIn`) dengan validasi non-negatif/NaN/Inf
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/repo.py` — query parameterized `$1..$n` + `CAST()`, `add_branch_filter(..., "i.branchcode", scope_branch)`, `ORDER BY` whitelist, `nextval('personalia.seq_*')`, query metrik absensi & employee, `INNER JOIN salaryhistory` untuk `salaryitemhistory`
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/service.py` —
  - CRUD parameter group, item parameter, salary scheme (+ detail items), dan variabel `parameterglobal` (`tipe_parameter='G'`)
  - `calculate_slip_preview()`: hitung pendapatan & potongan dari scheme + `formula.py` (`M`, `P`, `M;P`)
  - `create_slip()` & `update_slip()`: recompute `net_salary` di server, cek duplikat periode, tolak edit bila sudah `AUTHORIZED`, status awal `'PENDING'` (sesuai K2)
  - `approve_slip()` & `reject_slip()`: TX `FOR UPDATE`, cek **`created_by != actor`** (403 jika self-approve), klaim atomik `WHERE auth_status='PENDING' RETURNING`, update `employee.salaryhistoryid` saat approve
- [ ] `apps_zakat/api-python/app/modules/hr/payroll/router.py` — prefix `/hr/payroll`, `ScopeBranch`, `require_actor`, `safe_error`, lookup & `/calculate-preview` didaftarkan sebelum `/{salary_history_id}`
- [ ] *(Kondisional K1)* `apps_zakat/api-python/app/modules/hr/health_reimbursement/{__init__,schema,repo,service,router}.py` —
  - CRUD `healthreimbursement`, CRUD & `sync_missing` & `year_rollover` `healthplafond`
  - `create_claim()` / `update_claim()`: hitung faktor **90%** di server, lock `healthplafond FOR UPDATE`, cek saldo & tanggal
  - `decide_claim()`: TX `FOR UPDATE` pada `reimbursementrealization` + `healthplafond`, cek **`created_by != actor`**, klaim atomik `WHERE isauthorized='F' RETURNING`, potong saldo atau soft-reject `'R'`
- [ ] `apps_zakat/api-python/app/main.py` — daftarkan `hr_payroll_router` *(+ `hr_health_reimbursement_router` jika K1)* dengan `prefix="/api"`
- [ ] `apps_zakat/api-python/tests/hr/test_payroll.py` *(+ `test_health_reimbursement.py` jika K1)* — uji AST evaluator (tolak `__import__`/atribut/call berbahaya), kalkulasi slip (`M;P`), larangan self-approve 403, race condition approve ganda 409, isolasi cabang 404, anti-negatif/NaN, dan `FOR UPDATE` plafond kesehatan

---

## Layer 3 — Report API (`nuwis-python-builder`)

- [ ] `apps_zakat/report-api/app/modules/hr/__init__.py`
- [ ] `apps_zakat/report-api/app/modules/hr/payroll_recap/__init__.py`
- [ ] `apps_zakat/report-api/app/modules/hr/payroll_recap/service.py` — query `dwh.v_hr_payroll_recap` berparameter `$1..$n` + `add_branch_filter` (`month`, `year`, `branch_code`, `work_unit_id`, `status`) dengan perbaikan bug kalkulasi legacy
- [ ] `apps_zakat/report-api/app/modules/hr/payroll_recap/export.py` — export `.xlsx` memakai `openpyxl` + `app.shared.xlsx.safe_cell()` pada seluruh sel teks (cegah formula injection B16) & tanpa kolom PII terlarang
- [ ] `apps_zakat/report-api/app/modules/hr/payroll_recap/router.py` — `GET /hr/report/payroll-recap` & `GET /hr/report/payroll-recap/export.xlsx`
- [ ] *(Kondisional K1)* `apps_zakat/report-api/app/modules/hr/health_reimbursement/{__init__,service,export,router}.py` — export realisasi & plafond kesehatan dengan `safe_cell()`
- [ ] `apps_zakat/report-api/app/main.py` — daftarkan `hr_payroll_recap_router` dengan `prefix="/api"`
- [ ] `apps_zakat/report-api/tests/hr/test_payroll_recap_export.py` — verifikasi `safe_cell()` & kalkulasi total rekap

---

## Layer 4 — BFF API (`nuwis-bff-builder`)

- [ ] `apps_zakat/bff-api/app/modules/hr/__init__.py`
- [ ] `apps_zakat/bff-api/app/modules/hr/payroll.py` — proxy route `/api/hr/payroll/*` & `/api/hr/report/payroll-recap*`:
  - `Depends(require_menu(..., action=...))` pada setiap route (`view`, `detail`, `tambah`, `edit`, `hapus`)
  - `resolve_branch(request, requested)` & `branch_scope(request)` untuk semua list, lookup karyawan, by-id, approval, laporan, & export
  - `session_json(request, identity=..., branch_field=...)` untuk route mutasi; `quote(val, safe="")` untuk path param string (`group_id`, `code`)
  - Masking/pembatasan PII & nominal gaji (blokir slip karyawan lain untuk non-admin jika K3 aktif; tidak log payload gaji)
  - `stream_report_export(...)` untuk `/api/hr/report/payroll-recap/export.xlsx`
  - `AuditWriter.log(...)` hanya mencatat **metadata ID & periode** (`salary_history_id`, `month_period`, `year_period`, `decision`) — **tanpa nominal gaji / `account_no` / PII**
- [ ] *(Kondisional K1)* `apps_zakat/bff-api/app/modules/hr/health_reimbursement.py` — proxy route `/api/hr/health-reimbursement/*` dengan `require_menu`, `resolve_branch`/`branch_scope`, `session_json`, dan `AuditWriter.log(...)` metadata saja
- [ ] `apps_zakat/bff-api/app/main.py` — daftarkan `hr_payroll_router` *(+ `hr_health_router` jika K1)*
- [ ] `apps_zakat/bff-api/tests/hr/test_payroll_bff.py` — verifikasi 401/403 `MENU_DENIED`, `BRANCH_DENIED` lintas cabang, dan `audit_log` bebas nominal gaji/PII

---

## Layer 5 — Seed Auth (`nuwis-seed-gen`)

- [ ] `infra/db/migrations/seed/seed-menu-hr-payroll-reimbursement.sql` *(Zakat ONLY — jangan ke `isf_auth_wakaf`)*:
  - Insert `isf_auth.menu` (`hr.payroll.parameter-groups`, `hr.payroll.parameters`, `hr.payroll.schemes`, `hr.payroll.variables`, `hr.payroll.slips`, `hr.payroll.approval`, `hr.report.payroll-recap`, serta `hr.health-reimbursement.*` bila K1 diaktifkan)
  - Insert `isf_auth.role_menu_permission` untuk `ADM`/`ADMIN`, `SPVKEU`, `SPVGA`, `GA`, `SPVADM` (+ `KEU` & `STAFF` sesuai K1/K3)
  - Verifikasi **3-way consistency**: `menu-keys.ts` ↔ `modules/hr/routes.ts` ↔ `seed-menu-hr-payroll-reimbursement.sql`
- [ ] Apply ke `isf_auth_zakat_dev` (baca DSN dari `infra/.env`, tanpa mencetak secret)

---

## Layer 6 — Frontend Vue 3 (`nuwis-ui-builder`)

Patuhi `nuwis-skill-vue-isf` (`<script setup lang="ts">`, `TablePagination` di atas tabel default 25, `DateField.vue` + `dmy()`, `shared/api/client.ts`, `v-if="auth.hasMenu(...)"`, theme tokens tanpa raw `zinc/slate/bg-white`, **tanpa `v-html` & `console.log`**):
- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah key `hr.payroll.*`, `hr.report.payroll-recap` *(+ `hr.health-reimbursement.*` jika K1)*
- [ ] `apps_zakat/web-vue/src/shared/constants/domains.ts` & `apps_zakat/web-vue/src/router/index.ts` — pastikan domain `hr` dan `...hrRoutes` terdaftar
- [ ] `apps_zakat/web-vue/src/modules/hr/menu.ts` & `apps_zakat/web-vue/src/modules/hr/routes.ts` — route English kebab-case + `meta: { menu_key: ... }` (tanpa `as MenuKey`)
- [ ] Halaman Vue di `apps_zakat/web-vue/src/modules/hr/views/`:
  - `payroll/PayrollParamGroupView.vue` — CRUD Grup Parameter (`TablePagination` di atas + modal)
  - `payroll/PayrollParamItemView.vue` — CRUD Item Komponen Gaji + panduan variabel `Rb`/`GP`/`HE`/`OTT`/`UML`/`SPK`/`KS` + toggle aktif/nonaktif
  - `payroll/PayrollSchemeListView.vue` & `payroll/PayrollSchemeFormView.vue` — daftar & form Rencana Gaji per Jabatan (grid item pendapatan/potongan & formula)
  - `payroll/PayrollVariableView.vue` — CRUD Variabel Penggajian (`parameterglobal` `'G'`)
  - `payroll/PayrollSlipListView.vue` — daftar riwayat slip + filter periode/cabang + tombol Buat/Ubah/Lihat/Cetak
  - `payroll/PayrollSlipFormView.vue` — form Buat/Ubah/Detail Slip Gaji (pilih karyawan & rencana gaji, preview hitung server, tab Pendapatan & Potongan, print slip HTML ter-escape aman)
  - `payroll/PayrollApprovalView.vue` — daftar slip `PENDING` + modal Setujui / Tolak
  - `report/PayrollRecapReportView.vue` — filter bulan/tahun/cabang/unit kerja (**no fetch on mount**), tombol **Tampilkan** & **Export Excel**, `TablePagination` di atas
  - *(Kondisional K1)* `health/{HealthAllowanceView,HealthPlafondView,HealthClaimListView,HealthAuthorizationView}.vue`

---

## Layer 7 — Testing, Verifikasi & Security Review

- [ ] `testing/api-e2e/e2e-hr-payroll.sh` — E2E curl via BFF (`:7000`, baca credential runtime tanpa mencetak DSN/password/nominal gaji):
  - CRUD Parameter Group, Item Parameter, Salary Scheme, Salary Variables + tolak formula berbahaya (`__import__`)
  - Calculate preview slip (`M`, `P`, `M;P`), create slip (`PENDING`), tolak duplikat periode 409, tolak self-approve 403, approve oleh supervisor berbeda (`AUTHORIZED`), blokir edit slip terotorisasi 409
  - Isolasi cabang 403/404 lintas cabang
  - Laporan Rekap Gaji & export `.xlsx` (cek `safe_cell()`)
  - *(Jika K1)* CRUD tarif, sync plafond, klaim 90% server-side, tolak self-approve 403, atomic `FOR UPDATE` saat approve & soft-reject
- [ ] Jalankan pytest `apps_zakat/api-python/tests/hr/` dan `apps_zakat/report-api/tests/hr/`
- [ ] Jalankan `npx vue-tsc --noEmit` & `node scripts/codemod-visual-tokens.mjs --check`
- [ ] Jalankan parity & 3-way check (`/nuwis-verify hr-payroll-reimbursement`)
- [ ] Jalankan security review (`/nuwis-security hr-payroll-reimbursement`, checklist A1–F11) — **wajib lulus tanpa temuan HIGH** sebelum fitur ditandai selesai
