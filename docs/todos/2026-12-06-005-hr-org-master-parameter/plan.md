# Plan: Parameter Organisasi & Master HR (`hr`, Portal Zakat)

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Rujukan**: `MIGRATION_ANALYSIS.md`, `specs.md`, `SUMMARY.md` (folder ini)

---

## Layer 0 — Gate Keputusan & Persiapan (sebelum coding)

- [x] Konfirmasi keputusan terbuka **O1–O7** — disetujui user 2026-12-06 (lihat README grup `001` §4 "Keputusan Detail Gelombang 2")
- [x] 2 baris yatim `logincorporate` (ROBI/YASIN) diperiksa: `employeeid` berbeda → unique index aman (cleanup tidak diperlukan)
- [x] Konfigurasi `JOBDESK_REPO_DIR` di `infra/.env.example` & `docker-compose.zakat.yml` (named volume `isf-zakat-hr-files` → `/data/hr-files`); container belum di-recreate

---

## Layer 1 — DB (`nuwis-db-migrator`)

- [x] `infra/db/migrations/personalia/003_hr_org_master_indexes.sql` — index non-destruktif (`idx_workunit_parent_status`, `idx_wup_position`, `idx_attendance_symbol`), seed fallback `BEGINTIME`/`ENDTIME` (`ON CONFLICT DO NOTHING`), serta `uq_logincorporate_employeeid` (setelah cleanup data yatim sesuai persetujuan)
- [ ] **(MENUNGGU persetujuan user — belum di-apply)** Apply (portal `zakat` saja, setelah persetujuan): `mziss_laz_dev` / `mziss_laz`

---

## Layer 2 — Python API (`nuwis-python-builder`)

Struktur pasca-refactor `apps_zakat/api-python/app/modules/hr/`:
- [x] `apps_zakat/api-python/app/modules/hr/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/master/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/master/work_units/{__init__,schema,service,router}.py` — CRUD `personalia.workunit`, deteksi circular parent, activate/deactivate + guard child/employee aktif, detail + posisi terkait
- [x] `apps_zakat/api-python/app/modules/hr/master/positions/{__init__,schema,service,router}.py` — CRUD `personalia.position`, activate/deactivate, upload/download file Job Desk aman (`Path.resolve()` guard `JOBDESK_REPO_DIR`)
- [x] `apps_zakat/api-python/app/modules/hr/master/work_unit_positions/{__init__,schema,service,router}.py` — CRUD `personalia.workunitposition`, upload/download Job Desk khusus, guard hapus bila dipakai di `employee` / `careerhistory`
- [x] *(Sesuai O1)* `apps_zakat/api-python/app/modules/hr/master/login_mappings/{__init__,schema,service,router}.py` (atau integrasi field `employee_id` di `apps_zakat/api-python/app/modules/appadmin/user/{schema,service,router}.py`) — sinkronisasi `personalia.logincorporate`, validasi `employee.isactive='T'` & `enterprise.userapp` aktif, unik 1:1
- [x] `apps_zakat/api-python/app/modules/hr/parameter/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/parameter/work_hours/{__init__,schema,service,router}.py` — `GET`/`PUT` `BEGINTIME` & `ENDTIME` di `personalia.parameterglobal` + validasi format & `end_time > start_time`
- [x] `apps_zakat/api-python/app/modules/hr/parameter/attendance_codes/{__init__,schema,service,router}.py` — CRUD `personalia.attendancesymbols` + cek referensial `personalia.attendance` sebelum hapus
- [x] `apps_zakat/api-python/app/shared/config.py` — tambah `jobdesk_repo_dir` (default aman di volume app)
- [x] `apps_zakat/api-python/app/main.py` — daftarkan router HR (`hr_work_units_router`, `hr_positions_router`, `hr_work_unit_positions_router`, `hr_login_mappings_router`, `hr_work_hours_router`, `hr_attendance_codes_router`) dengan `prefix="/api"`
- [x] `apps_zakat/api-python/tests/hr/test_org_master_parameter.py` — pytest (hierarchy circular check, activate/deactivate guard, jobdesk path traversal & ext guard, attendance code delete guard, work hours validation, login mapping 1:1 & C3/C7 actor validation)

---

## Layer 3 — BFF API (`nuwis-bff-builder`)

- [x] `apps_zakat/bff-api/app/services/upload.py` — tambah `JOBDESK_EXT` (`.doc`, `.docx`, `.pdf`) + magic bytes & MIME mapping
- [x] `apps_zakat/bff-api/app/modules/hr/__init__.py`
- [x] `apps_zakat/bff-api/app/modules/hr/master.py` — proxy `/api/hr/master/{work-units,positions,work-unit-positions,login-mappings}*`:
  - `Depends(require_menu(..., action))` pada seluruh endpoint
  - `seg()` (`quote(..., safe="")`) untuk semua path parameter string (`work_unit_id`, `position_id`, `user_id`)
  - `read_upload(..., allowed_ext=JOBDESK_EXT)` untuk upload Job Desk & streaming download aman (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`)
  - Guard C3/C7 untuk `login-mappings` (`_is_self` → 403, non-`ADM` tolak target `ADM`, cek user aktif di `isf_auth.users`)
  - `audit.log(...)` metadata saja (tanpa PII/secret)
- [x] `apps_zakat/bff-api/app/modules/hr/parameter.py` — proxy `/api/hr/parameter/{work-hours,attendance-codes}*` dengan `Depends(require_menu(...))`, `session_user_id`, dan `audit.log(...)`
- [x] `apps_zakat/bff-api/app/main.py` — daftarkan `hr_master_router` & `hr_parameter_router`

---

## Layer 4 — Seed Auth (`nuwis-seed-gen`)

- [x] `infra/db/migrations/seed/seed-menu-hr-org-master.sql` — insert `isf_auth.menu` (`hr.master.work-unit`, `hr.master.position`, `hr.master.work-unit-position`, `hr.master.login-mapping` [sesuai O1], `hr.parameter.work-hours`, `hr.parameter.attendance-codes`) + `isf_auth.role_menu_permission` (verifikasi 3-way consistency dengan `menu-keys.ts` & `routes.ts`)
- [ ] **(MENUNGGU persetujuan user — belum di-apply)** Apply ke `isf_auth_zakat_dev` / `isf_auth_zakat` (portal `zakat` saja, setelah konfirmasi)

---

## Layer 5 — Frontend Vue 3 (`nuwis-ui-builder`)

- [x] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah key `hr.master.*` & `hr.parameter.*`
- [x] `apps_zakat/web-vue/src/shared/constants/domains.ts` — tambah `'hr'` ke `DomainId`, `DOMAIN_MAP`, dan `DOMAIN_ORDER`
- [x] `apps_zakat/web-vue/src/modules/appadmin/views/role-menu/RoleMenuView.vue` — tambah `'hr': 'HR / Kepegawaian'` di `DOMAIN_LABELS` & `DOMAIN_ORDER`
- [x] `apps_zakat/web-vue/src/modules/hr/menu.ts` — definisi `hrMenu` (grup `Master Organisasi` & `Parameter HR`)
- [x] `apps_zakat/web-vue/src/modules/hr/routes.ts` — route English kebab-case dengan `meta: { menu_key: '...', domain: 'hr' }` (tanpa `as MenuKey`)
- [x] `apps_zakat/web-vue/src/router/index.ts` — daftarkan `...hrRoutes`
- [x] Halaman Vue (`apps_zakat/web-vue/src/modules/hr/views/`):
  - `master/WorkUnitListView.vue` — filter + `TablePagination` di atas (default 25) + Modal Tambah/Edit/Nonaktifkan (`DateField`) + Drawer/Modal Detail (daftar posisi terkait)
  - `master/PositionListView.vue` — filter + `TablePagination` di atas + Modal Tambah/Edit (upload Job Desk `.doc/.docx/.pdf`) + Nonaktifkan (`DateField`) + Detail (unit terkait & tombol download Job Desk)
  - `master/WorkUnitPositionListView.vue` — filter + `TablePagination` di atas + Modal Assign (`SearchSelect` unit & jabatan aktif) + Edit/Upload/Download Job Desk + Hapus
  - `master/LoginMappingView.vue` *(atau integrasi di `appadmin/views/users/UsersView.vue` sesuai O1)* — list mapping + `TablePagination` di atas + Modal Assign (`SearchSelect` user & karyawan aktif) + Hapus
  - `parameter/WorkHoursView.vue` — form edit `Jam Masuk` & `Jam Pulang` dengan format waktu tervalidasi
  - `parameter/AttendanceCodeListView.vue` — filter keyword + status + `TablePagination` di atas + Modal Tambah/Edit/Detail/Hapus

---

## Layer 6 — Testing, Verifikasi & Security Review

- [x] `testing/api-e2e/e2e-hr-org-master.sh` — E2E curl via BFF (`_internal-token.sh` / login cookie session, tanpa mencetak DSN/password): CRUD WorkUnit + circular check + deactivate/activate, CRUD Position + upload/download Job Desk + path traversal guard, CRUD WorkUnitPosition, WorkHours GET/PUT, AttendanceCodes CRUD + delete guard, LoginMapping CRUD + C3/C7 self-change 403
- [x] Jalankan pytest `apps_zakat/api-python/tests/hr/test_org_master_parameter.py`
- [x] Jalankan `npx vue-tsc --noEmit` & `node scripts/codemod-visual-tokens.mjs --check`
- [ ] Jalankan parity check (`/nuwis-verify hr-org-master`) — belum dijalankan (butuh DB seed ter-apply)
- [x] Self security review ringan (checklist A–F) — hasil di `AGENT-REPORT.md`; `/nuwis-security` penuh masih disarankan sebelum rilis


---

## Catatan Implementasi (2026-12-06, branch `feat/hr-org-master`)

- **Deviasi dari rencana awal**: `hr.master.login-mapping` & halaman `/hr/master/login-mappings` **dihapus** (K7/O1) — pemetaan ada di `appadmin/users`
  (`PUT/DELETE /api/appadmin/users/{id}/employee`, `GET /users/lookup/employees`, modal `UserEmployeeModal.vue`), ADM-only, blokir self-change.
- **Menu**: 5 key, `sort_order` 1101–1105 (`seed-menu-hr-org-master.sql`). Aksi `detail` ikut di-seed.
- **Helper upload**: `api-python/app/core/uploads.py` (reusable Grup 6/8); BFF `services/upload.py` diperluas `JOBDESK_EXT`.
- **Pemetaan lintas DB**: validasi baca → tulis `personalia.logincorporate` (tx + advisory lock) → audit `isf_auth.audit_log` wajib; audit gagal ⇒ kompensasi (`503 AUDIT_UNAVAILABLE`), kompensasi gagal ⇒ `500 MAPPING_SYNC_FAILED` + log kritis.
- **Belum dilakukan (butuh izin)**: apply `personalia/002` ke `mziss_laz_dev`, apply seed ke `isf_auth_zakat_dev`, recreate container api-python (volume baru), E2E live.
