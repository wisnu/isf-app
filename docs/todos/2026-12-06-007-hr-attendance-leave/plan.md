# Plan: Kehadiran (Absensi) & Cuti Kerja (`hr`, Portal Zakat)

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`) — **JANGAN** terapkan ke `wakaf`
**Rujukan**: `MIGRATION_ANALYSIS.md`, `specs.md`, `SUMMARY.md` (folder ini)

---

## Layer 0 — Gate Keputusan & Persiapan (sebelum coding)

- [x] Konfirmasi keputusan terbuka **O1–O10** di `specs.md §8` dengan user / arsitek
- [x] Verifikasi di DB dev & produksi: nol duplikat `(employeeid, CAST(attendancedate AS DATE))` di `personalia.attendance` (di `mziss_laz_dev` terverifikasi `0`) dan sinkronisasi `personalia.seq_attendance` & `personalia.seq_offwork`
- [x] Putuskan mekanisme mapping `isf_auth.users` ↔ `personalia.employee` (**O2**) dan role `STAFF`/`MGR` (**O1**) sebelum seed & testing self-service

---

## Layer 1 — DB & DWH (`nuwis-db-migrator`)

- [x] `infra/db/migrations/personalia/002_hr_attendance_leave_guards.sql` (atau nomor urut berikutnya di folder migrasi zakat) —
  - Unique index `uq_personalia_attendance_emp_date` pada `personalia.attendance (employeeid, CAST(attendancedate AS DATE))`
  - Tambah kolom `rejection_reason VARCHAR(300)` dan `updated_at TIMESTAMPTZ` pada `personalia.offwork` (`IF NOT EXISTS`)
  - Tambah tabel staging `personalia.attendance_import_preview` (TTL token UUID untuk preview→commit server-side)
  - Sinkronisasi `setval('personalia.seq_attendance', ...)` dan `setval('personalia.seq_offwork', ...)`
- [x] `infra/db/migrations/dwh/v_hr_attendance_recap.sql` — DWH view `dwh.v_hr_attendance_recap` (`CAST(a.attendancedate AS DATE)`, join `employee`, `individu`, `workunit`, `position`, `transaction.branchlocation`; tanpa `::`)
- [x] Apply (portal `zakat` saja, setelah persetujuan): `mziss_laz_dev` / `mziss_laz`

---

## Layer 2 — Python API (`nuwis-python-builder`)

Struktur domain baru `apps_zakat/api-python/app/modules/hr/`:
- [x] `apps_zakat/api-python/app/modules/hr/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/attendance/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/attendance/schema.py` — Pydantic models (`ClockInOutBody`, `ManualAttendanceBody`, `UpdateAttendanceBody`, `ImportPreviewResponse`, `ImportCommitBody`, `AttendanceRow`, `AttendanceSummaryRow`, `EmployeeLookup`, `SymbolLookup`)
- [x] `apps_zakat/api-python/app/modules/hr/attendance/repo.py` — query parameterized (`$n`, `CAST()`, `add_branch_filter` via `personalia.individu.branchcode`), `ORDER BY` whitelist, helper sequence `personalia.seq_attendance`, lookup `AttendanceSymbols` & `ParameterGlobal` (`BEGINTIME`, `ENDTIME`, `KEHADIRAN`, `LEMBUR`, `Lembur1`)
- [x] `apps_zakat/api-python/app/modules/hr/attendance/service.py` — logika `clock` (server time `NOW()`), `manual` create/update, kalkulasi telat & lembur yang diperbaiki, parser Excel `.xls`/`.xlsx` via `BytesIO` + staging `preview_token`, `commit` atomik `ON CONFLICT DO NOTHING`
- [x] `apps_zakat/api-python/app/modules/hr/attendance/router.py` — prefix `/hr/attendance`, `ScopeBranch`, `require_actor`, `safe_error`, lookup routes sebelum `/{attendance_id}`
- [x] `apps_zakat/api-python/app/modules/hr/leave/__init__.py`
- [x] `apps_zakat/api-python/app/modules/hr/leave/schema.py` — Pydantic models plafond (`QuotaCreateBody`, `QuotaUpdateBody`, `YearRolloverBody`), pengajuan 3 subtype (`LeaveRequestCreateBody` untuk `'R'|'M'|'P'`), `LeaveReviewBody` (`'S'|'T'`), `LeaveActivateBody`
- [x] `apps_zakat/api-python/app/modules/hr/leave/repo.py` — query `offwork` + `offworkregular`/`offworkmaternity`/`offworkpermit` + `offworkplafond`, `add_branch_filter` via `i.branchcode`, `SELECT ... FOR UPDATE` helpers, `nextval('personalia.seq_offwork')`
- [x] `apps_zakat/api-python/app/modules/hr/leave/service.py` —
  - CRUD plafond, `sync_missing`, `reset_previous`, `year_rollover` (per karyawan dengan `WHERE employeeid = $1`, perbaiki bug legacy!)
  - Pengajuan cuti: validasi overlap tanggal, cek saldo, discriminator `'R'|'M'|'P'`, status awal `'B'/'B'`
  - Review cuti: **larangan `maker == approver`** (`actor_user_id != userinput` & `actor_emp_id != employeeid`), klaim atomik `WHERE applicationstatus='B' AND offworkstatus='B' RETURNING`, soft-reject `'T'`
  - Aktivasi cuti: **larangan `maker == activator`**, `FOR UPDATE` pada `offwork` + `offworkplafond`, klaim `WHERE applicationstatus='S' AND offworkstatus='B'`, potong plafond (kecuali `'M'` & Permit `7`), auto-insert `personalia.attendance` hari kerja (`'C'`/`'I'`)
- [x] `apps_zakat/api-python/app/modules/hr/leave/router.py` — prefix `/hr/leave`, `ScopeBranch`, `require_actor`, `safe_error`
- [x] `apps_zakat/api-python/app/main.py` — daftarkan `hr_attendance_router` & `hr_leave_router` dengan `prefix="/api"`
- [x] `apps_zakat/api-python/tests/hr/test_attendance.py` & `apps_zakat/api-python/tests/hr/test_leave.py` — unit/integration tests (clock-in/out, scope cabang 404 lintas cabang, upload validation & preview_token, larangan self-approve/self-activate 403, race condition aktivasi ganda 409, rollover cuti per karyawan, potongan saldo `R`/`M`/`P=7`, SQLi `search`)

---

## Layer 3 — Report API (`nuwis-python-builder`)

- [x] `apps_zakat/report-api/app/modules/hr/__init__.py`
- [x] `apps_zakat/report-api/app/modules/hr/attendance_recap/__init__.py`
- [x] `apps_zakat/report-api/app/modules/hr/attendance_recap/service.py` — query `dwh.v_hr_attendance_recap` parameterized dengan filter `date_from`, `date_to`, `branch_code`, `work_unit_id`, `employee_id`, paging (perbaiki bug duplicate alias `Tanpa_Keterangan`)
- [x] `apps_zakat/report-api/app/modules/hr/attendance_recap/export.py` — generator Excel `openpyxl` memakai `safe_cell()` untuk semua sel teks (cegah formula injection B16)
- [x] `apps_zakat/report-api/app/modules/hr/attendance_recap/router.py` — `GET /hr/report/attendance-recap` & `GET /hr/report/attendance-recap/export.xlsx`
- [x] `apps_zakat/report-api/app/main.py` — daftarkan `hr_attendance_recap_router` dengan `prefix="/api"`

---

## Layer 4 — BFF API (`nuwis-bff-builder`)

- [x] `apps_zakat/bff-api/app/modules/hr/__init__.py`
- [x] `apps_zakat/bff-api/app/modules/hr/attendance.py` — proxy route `/api/hr/attendance*` & `/api/hr/report/attendance-recap*`:
  - `Depends(require_menu(...))` & `action=` eksplisit (`view` untuk `/import/preview` & laporan, `tambah` untuk `/clock`, `/manual`, `/import/commit`)
  - `read_upload(file, allowed_ext=EXCEL_EXT)` di `/import/preview`
  - `resolve_branch` / `branch_scope(request)` & resolusi `session_employee_id` untuk self-service `STAFF`
  - `session_json(request, identity=..., branch_field=...)`
  - `stream_report_export(...)` untuk `/api/hr/report/attendance-recap/export.xlsx`
  - `audit.log(...)` metadata saja (tanpa PII / isi file)
- [x] `apps_zakat/bff-api/app/modules/hr/leave.py` — proxy route `/api/hr/leave*`:
  - `Depends(require_menu(...))` untuk `quotas`, `requests`, `review`, `activate`
  - `resolve_branch` / `branch_scope(request)` + `scoped_path` (`quote`) untuk `{employee_id}` / `{offwork_id}`
  - Self-service guard: non-HR `STAFF` terkunci ke `session_employee_id` saat submit & lihat list/detail
  - `audit.log(...)` metadata saja (`offwork_id`, `decision`, tanpa `offwork_address` / PII)
- [x] `apps_zakat/bff-api/app/main.py` — daftarkan `hr_attendance_router` & `hr_leave_router`

---

## Layer 5 — Seed Auth (`nuwis-seed-gen`)

- [x] `infra/db/migrations/seed/seed-menu-hr-attendance-leave.sql` —
  - *(Jika O1 disetujui)* tambah role `STAFF` / `MGR` ke `enterprise.peran` (di `mziss_laz[_dev]`) & `isf_auth.role_menu_permission`
  - Insert 10 menu `hr.*` ke `isf_auth.menu` + izin `view/tambah/edit/detail` di `isf_auth.role_menu_permission` (`isf_auth_zakat_dev` / `isf_auth_zakat`)
  - Verifikasi 3-way consistency antara `seed-menu-hr-attendance-leave.sql`, `menu-keys.ts`, dan `modules/hr/routes.ts`

---

## Layer 6 — Frontend Vue 3 (`nuwis-ui-builder`)

- [x] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah 10 menu key `hr.*`
- [x] `apps_zakat/web-vue/src/shared/constants/domains.ts` — tambah `'hr'` ke `DomainId`, `DOMAIN_MAP`, `DOMAIN_ORDER`
- [x] `apps_zakat/web-vue/src/router/index.ts` — daftarkan `...hrRoutes`
- [x] `apps_zakat/web-vue/src/modules/hr/menu.ts` — definisikan `hrMenu` (grup `Kehadiran`, `Cuti Kerja`, `Laporan`)
- [x] `apps_zakat/web-vue/src/modules/hr/routes.ts` — daftarkan route English kebab-case dengan `meta: { menu_key: ... }` (tanpa `as MenuKey`)
- [x] Halaman Vue (`apps_zakat/web-vue/src/modules/hr/views/`), patuhi `nuwis-skill-vue-isf` (pagination di atas, `DateField`, `dmy()`/`dmyShort()`, `shared/api/client.ts`, theme tokens, no `v-html`):
  - `attendance/AttendanceClockView.vue` — absensi datang/pulang hari ini & status kehadiran
  - `attendance/AttendanceListView.vue` — filter periode/karyawan/cabang, tab Detail & Rekap, `TablePagination` di atas, modal Absensi Manual/Edit HRD
  - `attendance/AttendanceImportView.vue` — upload `.xls`/`.xlsx`, tabel preview, commit & tab hasil sukses/gagal
  - `leave/LeaveQuotaView.vue` — daftar plafond cuti, `TablePagination` di atas, modal Tambah/Ubah, tombol Sync Karyawan Baru, Reset Tahun Sebelumnya, modal Konfirmasi Ganti Tahun Cuti
  - `leave/LeaveRequestView.vue` — panel saldo cuti + 3 tab form pengajuan (`Cuti Tahunan/Besar`, `Cuti Bersalin`, `Izin`)
  - `leave/LeaveReviewView.vue` — daftar menunggu tinjauan (`B/B`) + modal detail Setujui / Tolak (dengan alasan penolakan)
  - `leave/LeaveActivationView.vue` — daftar disetujui menunggu aktivasi (`S/B`) + modal detail Aktivasi (input tanggal tunjangan bila diambil)
  - `leave/LeaveHistoryView.vue` — riwayat cuti (`S/A|K` & `T`) + modal detail read-only
  - `report/AttendanceRecapReportView.vue` — filter periode/cabang/unit kerja (**no fetch on mount**), tombol "Tampilkan" & "Export Excel", `TablePagination` di atas

---

## Layer 7 — Testing, Verifikasi & Security Review

- [x] `testing/api-e2e/e2e-hr-attendance-leave.sh` — E2E curl via BFF (login cookie session tanpa mencetak DSN/password):
  - Absensi `clock-in` & `clock-out`, manual create/edit HRD, import `.xlsx` preview & commit
  - Isolasi cabang 403/404 & self-service `STAFF` 403 saat akses pegawai lain
  - Plafond CRUD, `year-rollover` (cek hanya per karyawan, tidak menimpa), `reset-previous`
  - Cuti 3 subtype (`R`, `M`, `P=7`), tolak self-approve 403, soft-reject `'T'`, aktivasi atomik (cek plafond terpotong & baris `attendance` tercipta, double-activate 409)
  - Laporan rekap & export `.xlsx` (termasuk cek anti-formula-injection)
- [x] Jalankan pytest `apps_zakat/api-python/tests/hr/`
- [x] Jalankan `npx vue-tsc --noEmit` & `node scripts/codemod-visual-tokens.mjs --check`
- [x] Jalankan parity check (`/nuwis-verify hr-attendance-leave`) terhadap `MIGRATION_ANALYSIS.md`
- [x] Jalankan security review (`/nuwis-security hr-attendance-leave`) — **wajib lulus tanpa temuan HIGH** sebelum fitur ditandai selesai
