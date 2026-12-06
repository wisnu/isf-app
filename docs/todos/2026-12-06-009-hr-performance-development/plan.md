# Plan: Penilaian Kinerja (PA), PPK & Sasaran Kerja (`hr`, Portal Zakat)

**Dibuat**: 2026-12-06
**Target Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Rujukan**: `MIGRATION_ANALYSIS.md`, `specs.md`, `SUMMARY.md` (folder ini)

---

## Layer 0 — Gate Keputusan & Persiapan (sebelum coding)

- [ ] Konfirmasi keputusan terbuka **O1–O8** di `specs.md §7` dengan user / arsitek (hierarki penilai PA, aktor approval karyawan, format dokumen, storage `HR_FILES_REPO_DIR`, cleanup anomali dev, role `STAFF/MGR/GM/DIR`, masking `last_salary`)
- [ ] Pastikan fondasi domain `hr` & `logincorporate` dari Grup 4 (`2026-12-06-005-hr-org-master-parameter`) dan Grup 5 (`2026-12-06-006-hr-employee-career`) siap atau disinkronkan
- [ ] Siapkan `HR_FILES_REPO_DIR` pada `infra/.env.example` & volume persisten di `infra/docker-compose.zakat.yml` (sesuai O4)

---

## Layer 1 — DB (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/personalia/004_hr_performance_development.sql` — non-destruktif:
  - Sequence baru / sinkronisasi `id_gen` (`PERFORMANCEAPPRAISAL`, `PERFORMANCEITEM`, `TARGETACHIEVEMENT`, `EMPLOYEEDEVELOPMENTPROGRAM`)
  - Index performa: `idx_perf_param_parent`, `idx_perf_wup_wu`, `idx_pa_emp_year`, `idx_pi_pa_id`, `idx_ta_emp_year`, `idx_edp_emp_year`
  - Kolom audit tambahan (`opinion_at`, `opinion_by`, `legal_uploaded_at`, `legal_uploaded_by`, `updated_at`, `updated_by`)
  - *(Jika O5 = Opsi B)* Cleanup 238 orphan `performanceitem` & 3 duplikat `targetachievement` di `mziss_laz_dev`, lalu tambah `UNIQUE (employeeid, yearperiod)` / `UNIQUE (employeeid, periodyear)`
- [ ] Apply (portal `zakat` saja, setelah persetujuan): `mziss_laz_dev` / `mziss_laz`

---

## Layer 2 — Python API (`nuwis-python-builder`)

Struktur modul pasca-refactor `apps_zakat/api-python/app/modules/hr/`:
- [ ] `apps_zakat/api-python/app/modules/hr/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/hr/performance/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/hr/performance/_shared.py` — helper `safe_repo_path()`, `resolve_actor_employee()`, hierarchy & supervisor check, scale calculator (`KR`/`CK`/`BA`/`BS`), dan tree aggregator PA
- [ ] `apps_zakat/api-python/app/modules/hr/performance/parameters/{__init__,schema,service,router}.py` — CRUD `performanceparameter`, `CountLevel` + circular parent guard, status toggle, referential delete guard (`performanceparameter`, `performanceworkunitparameter`, `performanceitem`)
- [ ] `apps_zakat/api-python/app/modules/hr/performance/unit_weights/{__init__,schema,service,router}.py` — CRUD `performanceworkunitparameter`, rekap bobot & sisa per level, guard total bobot `<= 100%` dalam `FOR UPDATE`
- [ ] `apps_zakat/api-python/app/modules/hr/performance/targets/{__init__,schema,service,router}.py` — `targetachievement` list (`ScopeBranch` via `individu.branchcode`), template generator (`openpyxl` + `safe_cell()`), upload target & achievement + file legal, download aman (`Path.resolve()`)
- [ ] `apps_zakat/api-python/app/modules/hr/performance/appraisals/{__init__,schema,service,router}.py` — list/detail PA (`ScopeBranch` + ownership/hierarki), `form-items` berdasar `workunitid`, submit PA (blokir self-appraisal + cek hierarki + hitung pohon Level 2→1→0 dalam 1 `conn.transaction()` + filter `workunitid` pada `CekAnak`), approval/tanggapan karyawan (`UPDATE ... WHERE employeeopinion IS NULL RETURNING`, eksklusif karyawan dinilai), export `.xlsx` (`safe_cell()`), upload/download PDF legal PA
- [ ] `apps_zakat/api-python/app/modules/hr/development/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/hr/development/plans/{__init__,schema,service,router}.py` — `employeedevelopmentprogram` list (`ScopeBranch`), template PPK `.xlsx`, upload PPK + legal PDF, download aman (`Path.resolve()`)
- [ ] `apps_zakat/api-python/app/shared/config.py` — tambah `hr_files_repo_dir`
- [ ] `apps_zakat/api-python/app/main.py` — daftarkan seluruh router `hr.performance.*` & `hr.development.plans` dengan `prefix="/api"`
- [ ] `apps_zakat/api-python/tests/hr/test_performance_development.py` — pytest:
  - Parameter hierarchy & circular check + delete guard
  - Unit weight `<= 100%` enforcement
  - PA calculation accuracy across workunits (verifikasi fix bug `CekAnak` missing `workunitid`)
  - Self-appraisal rejection (`403`), non-supervisor rejection (`403`), double-review rejection (`409`)
  - Path traversal rejection & branch scope isolation (`ScopeBranch`)

---

## Layer 3 — BFF API (`nuwis-bff-builder`)

- [ ] `apps_zakat/bff-api/app/services/upload.py` — tambah konstanta `HR_DOC_EXT` (`.doc`, `.docx`, `.xls`, `.xlsx`) & `PDF_EXT` (`.pdf`) lengkap dengan MIME & magic-bytes check (`%PDF-`, `PK\x03\x04`, `\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1`)
- [ ] `apps_zakat/bff-api/app/modules/hr/__init__.py`
- [ ] `apps_zakat/bff-api/app/modules/hr/performance.py` — proxy `/api/hr/performance/{parameters,unit-weights,targets,appraisals}*`:
  - `Depends(require_menu(..., action))` pada seluruh endpoint
  - `resolve_branch` / `branch_scope` pada list, template, upload, by-id, review, export, dan legal-file
  - `quote(..., safe="")` untuk semua path parameter string
  - `read_upload(..., allowed_ext=...)` pada seluruh endpoint multipart upload
  - Download headers aman: `Content-Disposition: attachment` + `X-Content-Type-Options: nosniff`
  - `AuditWriter.log(...)` metadata saja (tanpa skor PA, `last_salary`, atau PII)
- [ ] `apps_zakat/bff-api/app/modules/hr/development.py` — proxy `/api/hr/development/plans*` dengan guard identik
- [ ] `apps_zakat/bff-api/app/main.py` — daftarkan `hr_performance_router` & `hr_development_router`

---

## Layer 4 — Seed Auth (`nuwis-seed-gen`)

- [ ] `infra/db/migrations/seed/seed-menu-hr-performance-development.sql`:
  - *(Sesuai O7)* Insert role `STAFF`, `MGR`, `GM`, `DIR` bila belum di-seed oleh Grup 5/6
  - Insert `isf_auth.menu` (`hr.performance.parameters`, `hr.performance.unit-weights`, `hr.performance.targets`, `hr.performance.appraisals`, `hr.performance.appraisal-reviews`, `hr.performance.legal-files`, `hr.development.plans`) + `isf_auth.role_menu_permission`
  - Verifikasi 3-way consistency dengan `menu-keys.ts` & `routes.ts`
- [ ] Apply ke `isf_auth_zakat_dev` / `isf_auth_zakat` (portal `zakat` saja, setelah konfirmasi)

---

## Layer 5 — Frontend Vue 3 (`nuwis-ui-builder`)

- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah key `hr.performance.*` & `hr.development.*`
- [ ] `apps_zakat/web-vue/src/shared/constants/domains.ts` — pastikan `'hr'` terdaftar di `DomainId`, `DOMAIN_MAP`, `DOMAIN_ORDER`
- [ ] `apps_zakat/web-vue/src/modules/hr/menu.ts` — tambah grup `Kinerja & Pengembangan` (Ukuran Kinerja, Bobot Kinerja Unit, Sasaran & Pencapaian, PPK, Penilaian Kinerja, Tinjauan PA, File Legal PA)
- [ ] `apps_zakat/web-vue/src/modules/hr/routes.ts` — tambah route English kebab-case dengan `meta: { menu_key: '...', domain: 'hr' }` (tanpa `as MenuKey`)
- [ ] Halaman Vue (`apps_zakat/web-vue/src/modules/hr/views/`):
  - `performance/PerformanceParameterListView.vue` — `TablePagination` di atas (default 25), filter status/parent, modal Tambah/Edit/Detail/Aktif-Nonaktif/Hapus
  - `performance/UnitPerformanceWeightView.vue` — `SearchSelect` Unit Kerja + tabel rekap bobot per Level (terpakai vs sisa) + `TablePagination` daftar parameter unit + modal Assign/Edit Bobot
  - `performance/TargetAchievementListView.vue` — `TablePagination` di atas, filter tahun/karyawan, tombol Download Template Target, Modal Upload Sasaran Kerja (`.doc/.docx/.xls/.xlsx` + `.pdf`), Modal Upload Pencapaian (`.doc/.docx/.xls/.xlsx` + `.pdf`), tombol download aman per slot file
  - `development/DevelopmentPlanListView.vue` — `TablePagination` di atas, tombol Download Template PPK `.xlsx`, Modal Upload PPK (`.xls/.xlsx` + `.pdf`) + konfirmasi overwrite
  - `performance/AppraisalListView.vue` — `TablePagination` di atas, filter tahun/unit/status opini, tombol Input PA, Detail, Cetak/Export `.xlsx`, Upload/Download File Legal PA (`.pdf`)
  - `performance/AppraisalFormView.vue` — pilih karyawan aktif (`SearchSelect`), auto-load indikator unit kerja, input nilai `0.0–5.0` dengan live preview skala (`KR/CK/BA/BS`) & `DateField`
  - `performance/AppraisalReviewView.vue` — detail pohon skor PA (Level 0, 1, 2) + panel Tanggapan Karyawan (`ST`/`SC`/`TS` + catatan wajib bila `SC`/`TS`) dengan `v-if` kepemilikan & tombol Cetak (`window.print()`) / Export `.xlsx`
  - Integrasi tab PA, PPK, dan Sasaran Pencapaian pada halaman Detail Karyawan (Grup 5) agar menggantikan popup `MnuPA`, `MnuPPK`, `MnuGS`

---

## Layer 6 — Testing, Verifikasi & Security Review

- [ ] `testing/e2e-hr-performance.sh` — E2E curl via BFF (login cookie session, tanpa mencetak DSN/password):
  - CRUD Parameter Kinerja + circular parent 422 + delete guard 409
  - Assign & validasi bobot unit kerja `> 100%` ditolak 422
  - Upload/download Target, Pencapaian, PPK, dan File Legal PA + uji tolak ekstensi/magic-bytes invalid (`415`) & path traversal
  - Input PA: uji blokir self-appraisal (`403`), hitung total nilai akurat, blokir non-owner saat review (`403`), atomic review 1x (`409` saat resubmit), export `.xlsx`
- [ ] Jalankan `pytest apps_zakat/api-python/tests/hr/test_performance_development.py`
- [ ] Jalankan `npx vue-tsc --noEmit` & `node scripts/codemod-visual-tokens.mjs --check`
- [ ] Jalankan parity check (`/nuwis-verify hr-performance-development`) terhadap `MIGRATION_ANALYSIS.md`
- [ ] Jalankan security review (`/nuwis-security hr-performance-development`) — **wajib lulus tanpa temuan HIGH** sebelum fitur ditandai selesai
