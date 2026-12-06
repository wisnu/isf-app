# Plan: Data Karyawan, Karier, Pelatihan & Prestasi (`hr`)

- **Dibuat**: 2026-12-06
- **Target Portal**: Zakat (`mziss_laz_dev` / `isf_auth_zakat_dev` untuk dev; `mziss_laz` / `isf_auth_zakat` untuk prod — **jangan sentuh portal wakaf**)
- **Domain**: `hr` (Domain baru) · **Kompleksitas**: TINGGI
- **Urutan Eksekusi**: Konfirmasi D1–D6 → Layer 1 (DB/DWH) → Layer 2 (`api-python` & `report-api`) → Layer 3 (`bff-api`) → Layer 4 (`seed`) → Layer 5 (`web-vue`) → Layer 6 (`e2e`, `verify`, `security`)

---

## 0. Keputusan Awal (Blokir Fase B sebelum dikonfirmasi — lihat `SUMMARY.md` / `specs.md`)

- [ ] **D1**: Mekanisme Tambah/Ubah Karyawan (`save-and-submit` otorisasi `HR001`/`HR002` approver `SPVGA` vs CRUD langsung)
- [ ] **D2**: Penambahan Role `MGR`, `GM`, `DIR`, `STAFF` & kontrol akses PII (`self-service` vs HR-only di fase awal)
- [ ] **D3**: Scope cabang karyawan (`personalia.individu.branchcode` via `resolve_branch`/`branch_scope` vs global HR pusat)
- [ ] **D4**: Strategi ID generation (`seq_*` / `pg_advisory_xact_lock` tanpa DDL vs migration sinkronisasi `personalia.id_gen`)
- [ ] **D5**: Penanganan data orphan legacy (`formaleducation` 3 baris, `employeetraining` 5 baris) & hapus baris child saat Edit
- [ ] **D6**: Pengganti cetak kartu karyawan & kartu pelatihan RTF `.doc` (`.xlsx` + print view HTML vs PDF server-side vs tunda)

---

## 1. Layer DB / DWH (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/dwh/v_hr_employee_list.sql` — Buat view `dwh.v_hr_employee_list` (join `personalia.employee`, `personalia.individu`, `personalia.workunit`, `personalia.position`, tanpa `basicsalary`, `identitynumber`, `accountno`; wajib `CAST(x AS type)`, bukan `::`).
- [ ] *(Kondisional sesuai D2/D4/D5)* `infra/db/migrations/V{NNN}__hr_employee_career_setup.sql` — Sinkronisasi `id_gen` / `seq_*` atau pemetaan `user_id ↔ employee_id` bila diperlukan (portal Zakat saja).
- [ ] Apply ke `mziss_laz_dev` (baca DSN runtime dari `infra/.env`, tanpa echo/log).

---

## 2. Layer Python API (`nuwis-python-builder`) — `apps_zakat/api-python`

- [ ] Struktur modul baru `apps_zakat/api-python/app/modules/hr/`:
  - [ ] `apps_zakat/api-python/app/modules/hr/__init__.py`
  - [ ] `apps_zakat/api-python/app/modules/hr/employees/{__init__,router,service,schema,authorization}.py` — CRUD karyawan + child profile (`family`, `formaleducation`, `nonformaleducation`, `workexperience`, `organizationexperience`, `trainingseminar` `trainingtype='S'`), upload/stream foto aman, aktivasi/non-aktivasi (`employeeactivehistory` + guard relasi `individu` Grup 2), dispatcher & hold guard `hr_employee` (jika D1=Opsi A), proyeksi kolom eksplisit `individu` & masking PII berdasarkan `pii_tier`/`viewer_emp_id`, `ScopeBranch` + `add_branch_filter`, `require_actor`, `safe_error()`.
  - [ ] `apps_zakat/api-python/app/modules/hr/career/{__init__,router,service,schema}.py` — Penempatan (`careerhistory`), perubahan grade (`rankhistory`), dan kontrak kerja (`contracthistory`; validasi server `employeestatus='K'` & guard hapus entri aktif).
  - [ ] `apps_zakat/api-python/app/modules/hr/training/{__init__,router,service,schema}.py` — Pelatihan karyawan (`training` `trainingtype='E'` + `employeetraining`, toleran orphan/validasi biaya numerik).
  - [ ] `apps_zakat/api-python/app/modules/hr/achievement/{__init__,router,service,schema}.py` — Prestasi karyawan (`achievement`).
  - [ ] `apps_zakat/api-python/app/modules/hr/lookups/{__init__,router,service,schema}.py` — Lookup `workunit`, `workunitposition`, `supervisors` (ter-scope cabang, tanpa PII sensitif).
- [ ] Daftarkan router modul `hr` di `apps_zakat/api-python/app/main.py` (`prefix="/api"`), serta daftarkan dispatcher & `_HOLD_GUARD_PROVIDERS` di `apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py` (jika D1=Opsi A).
- [ ] Unit/integration tests:
  - [ ] `apps_zakat/api-python/tests/hr/test_employees.py` (CRUD, masking PII non-HR, branch scope 404, discriminator `S`/`E` & `F`/`N`, guard `individu` Grup 2)
  - [ ] `apps_zakat/api-python/tests/hr/test_career_training_achievement.py` (placement, grade, contract status `'K'`, delete guard 409, training/achievement CRUD).

---

## 3. Layer Report API (`nuwis-python-builder`) — `apps_zakat/report-api`

- [ ] `apps_zakat/report-api/app/modules/hr/__init__.py`
- [ ] `apps_zakat/report-api/app/modules/hr/report/{__init__,router,service,schema,export}.py`:
  - Query `dwh.v_hr_employee_list` berparameter `$1..$n` (filter `work_unit_id`, `employment_status`, `is_active`, `branch`).
  - Export `.xlsx` Daftar Karyawan & Kartu Pelatihan (`export.py`) menggunakan `app.shared.xlsx.safe_cell()` pada seluruh nilai teks dan tanpa kolom `identity_number`/`account_no`/`basic_salary`.
- [ ] Daftarkan router `hr` di `apps_zakat/report-api/app/main.py` (`prefix="/api"`).
- [ ] Test unit export `apps_zakat/report-api/tests/hr/test_hr_report_export.py` (verifikasi `safe_cell()` formula prefix `'=` / `'+'` / `'-'` / `'@'` & ketiadaan kolom PII sensitif).

---

## 4. Layer BFF (`nuwis-bff-builder`) — `apps_zakat/bff-api`

- [ ] `apps_zakat/bff-api/app/modules/hr/__init__.py`
- [ ] `apps_zakat/bff-api/app/modules/hr/employees.py` — Proxy CRUD, upload foto (`read_upload`), activate/deactivate, `require_menu` per aksi, `resolve_branch` / `branch_scope`, penentuan `pii_tier` & `viewer_emp_id` dari session, `AuditWriter.log(...)` hanya mencatat metadata ID (tanpa PII).
- [ ] `apps_zakat/bff-api/app/modules/hr/career.py` — Proxy placements, grades, contracts (`hr.placements` / `hr.employees`).
- [ ] `apps_zakat/bff-api/app/modules/hr/training.py` — Proxy trainings & export kartu pelatihan (`hr.trainings`).
- [ ] `apps_zakat/bff-api/app/modules/hr/achievement.py` — Proxy achievements (`hr.achievements`).
- [ ] `apps_zakat/bff-api/app/modules/hr/reports.py` — Proxy `get_report_api` & `stream_report_export` (`/api/hr/report/employee-list`, `hr.report.employee-list`).
- [ ] Daftarkan router `hr` di `apps_zakat/bff-api/app/main.py`; jika D1=Opsi A, daftarkan `hr_employee` pada `_ENTITY_MENU` dan `_ENTITY_APPROVER_MENU` di `apps_zakat/bff-api/app/modules/finance/monitoring.py`.
- [ ] Test BFF `apps_zakat/bff-api/tests/hr/test_hr_bff.py` (401 tanpa session, 403 `MENU_DENIED` untuk role tidak berhak, `BRANCH_DENIED` lintas cabang, verifikasi `audit_log` bebas PII, verifikasi pembatasan PII role `STAFF`).

---

## 5. Layer Seed (`nuwis-seed-gen`) — `infra/db/migrations/seed/`

- [ ] `infra/db/migrations/seed/seed-menu-hr-employee-career.sql`:
  - `isf_auth.menu` untuk `hr.employees`, `hr.placements`, `hr.trainings`, `hr.achievements`, `hr.report.employee-list` (+ `hr.approval.employee` bila D1=Opsi A), `sort_order` 1101–1106, `status='A'`.
  - `isf_auth.role_menu_permission` sesuai Keputusan D2 (`ON CONFLICT (role_id, menu_key, action) DO NOTHING`).
- [ ] Apply **hanya** ke `isf_auth_zakat_dev` (baca DSN runtime dari `infra/.env`, tanpa echo/log).
- [ ] Verifikasi 3-way consistency: `menu-keys.ts` ↔ `modules/hr/routes.ts` ↔ `seed-menu-hr-employee-career.sql`.

---

## 6. Layer UI (`nuwis-ui-builder`) — `apps_zakat/web-vue`

- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — Tambah `hr.*` menu keys.
- [ ] `apps_zakat/web-vue/src/shared/constants/domains.ts` — Tambah `DomainId` `'hr'`, import `hrMenu`, masukkan ke `DOMAIN_MAP` & `DOMAIN_ORDER`.
- [ ] `apps_zakat/web-vue/src/router/index.ts` — Spread `hrRoutes`.
- [ ] `apps_zakat/web-vue/src/modules/hr/menu.ts` & `apps_zakat/web-vue/src/modules/hr/routes.ts` (semua route memiliki `meta: { menu_key }`).
- [ ] Views & Components di `apps_zakat/web-vue/src/modules/hr/`:
  - [ ] `views/EmployeeListView.vue`
  - [ ] `views/EmployeeFormView.vue` (6 tab: pribadi, keluarga, pendidikan, riwayat, seminar, foto)
  - [ ] `views/EmployeeDetailView.vue` (profil + riwayat karier/grade/kontrak/pelatihan/prestasi/aktivasi)
  - [ ] `views/PlacementListView.vue`, `views/TrainingListView.vue`, `views/AchievementListView.vue`
  - [ ] `views/EmployeeReportView.vue` (fetch hanya saat klik **Tampilkan**, tombol Export Excel)
  - [ ] `components/{PlacementModal,GradeModal,ContractModal,ActivationModal,TrainingModal,AchievementModal}.vue`
- [ ] Kepatuhan UI: `<script setup lang="ts">`, `TablePagination` di atas tabel (default 25), `DateField.vue` + `dmy()`, `shared/api/client.ts`, `v-if="auth.hasMenu(...)"`, konfirmasi aksi via `Modal`, tanpa `v-html`/`console.log`, jalankan `node scripts/codemod-visual-tokens.mjs --check` & `npx vue-tsc --noEmit`.

---

## 7. Layer Test & Security (`nuwis-test-gen` & `nuwis-security-reviewer`)

- [ ] `testing/e2e-hr-employee-career.sh` (curl via BFF `:7000`, baca credential runtime tanpa mencetak password/DSN, uji authz, CRUD karyawan/karier/grade/kontrak/pelatihan/prestasi, laporan, export xlsx, dan cleanup data uji).
- [ ] Jalankan `/nuwis-verify hr-employee-career` (parity legacy + 3-way consistency).
- [ ] Jalankan security review (`/nuwis-security hr-employee-career`, checklist A1–F11) — **wajib lulus tanpa temuan HIGH**.

---

## 8. Verifikasi Akhir

- [ ] Restart container dev Zakat (`api-python`, `report-api`, `bff-api`, `web-vue`) & jalankan `bash testing/e2e-hr-employee-career.sh`.
- [ ] Smoke test manual di browser (login HR & non-HR, cek masking PII, pagination di atas, dark mode/theme tokens, export `.xlsx`).
