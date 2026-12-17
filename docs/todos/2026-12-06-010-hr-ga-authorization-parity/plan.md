# Plan: Grup 9 — Otorisasi HR/GA, Fondasi Domain `hr` & Role Parity

**Dibuat:** 2026-12-06  
**Target Portal:** `zakat` (`mziss_laz`, `isf_auth_zakat`)  
**Status:** Fase A (DOCS ONLY) — **TUNGGU KONFIRMASI** keputusan O1–O8 di `specs.md` sebelum mulai Fase B.

---

## Prasyarat Gate (Sebelum Fase B)

- [ ] Konfirmasi keputusan terbuka **O1–O8** di `specs.md §6`.
- [ ] (Jika O8 = A) Tulis `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`.
- [ ] Selesaikan/tolak 1 baris pending legacy `HR002` di `enterprise.otorentri` (`id_otorisasi=1576620`) sebelum cut-over produksi.

---

## Layer 1 — DB & Seed (`nuwis-db-migrator` & `nuwis-seed-gen`)

> **Urutan Deploy Kritis (ADR-0002):** Deploy kode `api-python` + `bff-api` + `web-vue` **lebih dulu**, baru apply seed `otorisasi.entity_config`, lalu seed `isf_auth` + logout/login.

### 1A. Business DB (`mziss_laz_dev` → `mziss_laz`)
- [ ] `infra/db/migrations/seed/seed-roles-hr-parity.sql` — idempoten `INSERT INTO enterprise.peran (id_peran, nama_peran, deskripsi, status_peran, ...)` untuk `MGR`, `GM`, `DIR`, `STAFF` (`ON CONFLICT (id_peran) DO NOTHING`).
- [ ] `infra/db/migrations/seed/seed-entity-config-hr.sql` — insert `otorisasi.entity_config` **hanya untuk entitas yang dispatcher-nya sudah terdaftar** (tahap awal: `hr_employee` dengan `module='hr'`, `level_required=1`, `menu_key='finance.monitoring.authorization'`; entitas payroll `HR005`–`HR011` & GA ditambahkan saat modulnya dibangun).

### 1B. Auth DB (`isf_auth_zakat_dev` → `isf_auth_zakat`)
- [ ] `infra/db/migrations/seed/seed-menu-hr-otorisasi.sql`:
  - Insert `isf_auth.menu` untuk `hr.approval.employee` (label `'Otorisasi Data Karyawan'`, `route_path=NULL`, `status='A'`), serta `hr.approval.payroll_param` / `generalaffair.approval.asset` bila O1/O5 aktif.
  - Beri `SPVGA` izin `(view, edit, detail)` pada `hr.approval.employee` (dan menu approval HR/GA terpilih), serta `(view, detail)` pada `finance.monitoring.history`.
  - Pastikan `SPVGA` punya `finance.monitoring.authorization:view`, lalu **`DELETE` `edit`, `tambah`, `hapus`, `detail` pada `finance.monitoring.authorization` untuk `SPVGA`**.
  - Bump `isf_auth.menu_cache_version`.
- [ ] `infra/db/migrations/seed/seed-dev-users-hr-roles.sql` *(opsional, khusus dev & terpisah dari prod)* — akun uji `MGR`, `GM`, `DIR`, `STAFF`, `SPVGA` dengan password dev terkelola untuk uji E2E.

---

## Layer 2 — Python API (`nuwis-python-builder`)

- [ ] **Fondasi Domain `hr`**:
  - Buat package `apps_zakat/api-python/app/modules/hr/__init__.py` (+ kerangka submodul sesuai urutan eksekusi Grup 4–6).
  - Siapkan registrasi router domain `hr` di `apps_zakat/api-python/app/main.py` (`prefix="/api"`).
- [ ] **Integrasi Otorisasi HR/GA (`finance/monitoring/authorization/service.py`)**:
  - Daftarkan dispatcher entitas aktif ke `_register_defaults()` (mulai `hr_employee` dari modul Grup 5).
  - Daftarkan guard ke `_HOLD_GUARD_PROVIDERS` (otomatis masuk `HOLD_GUARDED_ENTITIES` → tanpa bypass limit) dengan **kanonisasi ID** target (`employee_id` trimmed uppercase atau `int` > 0 untuk PK numerik), pre-validasi 422, dan lock `FOR UPDATE` + cek `PENDING`/`PROCESSING` (409).
  - Pastikan **tidak** menambahkan entitas HR/GA ke `ENTITY_TRANSACTION_CODE`.
- [ ] **Perbaikan Visibilitas Role Baru di `appadmin`** *(jika O4 = A)*:
  - `apps_zakat/api-python/app/modules/appadmin/service.py` — perbaiki filter `list_role_menu()` dan `list_role_menu_permission()` agar role aktif di `enterprise.peran` tetap muncul di UI *Mapping Role-Menu* meski `user_count = 0`.
- [ ] **Fondasi `report-api`**:
  - Buat `apps_zakat/report-api/app/modules/hr/__init__.py` dan siapkan registrasi di `apps_zakat/report-api/app/main.py` (`prefix="/api"`) dengan helper `safe_cell()`.

---

## Layer 3 — BFF (`nuwis-bff-builder`)

- [ ] **Fondasi Domain `hr`**:
  - Buat `apps_zakat/bff-api/app/modules/hr/__init__.py` dan siapkan registrasi router `/api/hr/*` di `apps_zakat/bff-api/app/main.py`.
- [ ] **Gate Otorisasi Per-Entity (`apps_zakat/bff-api/app/modules/finance/monitoring.py`)**:
  - Tambahkan konstanta `_APPROVER_MENU_HR_EMPLOYEE = 'hr.approval.employee'` (dan `_APPROVER_MENU_HR_PAYROLL` / `_APPROVER_MENU_GA_ASSET` sesuai O1/O5).
  - Daftarkan entitas ke `_ENTITY_MENU` dan `_ENTITY_APPROVER_MENU`.
  - Pastikan rute `save-and-submit` / domain HR membuang field reserved (`before`, `inputer_id`, `branch_code` body) dan menyuntikkan identitas & cabang dari session/DB.
  - *(Jika O3 = A)* Perluas `my_submissions()` agar pemegang menu `_ENTITY_MENU` (seperti `GA`) dapat melihat submission miliknya sendiri yang difilter ke entity haknya.

---

## Layer 4 — Web Vue (`nuwis-ui-builder`)

- [ ] **Fondasi Domain `hr` (`apps_zakat/web-vue/src/`)**:
  - `shared/constants/domains.ts` — tambah `'hr'` ke `DomainId`, daftarkan `hrMenu` di `DOMAIN_MAP`, dan masukkan `'hr'` ke `DOMAIN_ORDER`.
  - `shared/constants/menu-keys.ts` — tambah blok `hr` (`hr.approval.employee`, dst., sinkron 3-way dengan `routes.ts` & seed).
  - `modules/hr/menu.ts` — definisi `hrMenu: DomainConfig` dengan ikon Lucide distingtif (`UsersRound` / `BriefcaseBusiness`).
  - `modules/hr/routes.ts` & `router/index.ts` — definisi `hrRoutes` (`meta: { domain: 'hr', menu_key }`, tanpa `as MenuKey`) + spread di `router/index.ts`.
  - `modules/appadmin/views/role-menu/RoleMenuView.vue` — tambahkan `hr: 'HR & Kepegawaian'` ke `DOMAIN_LABELS` dan `'hr'` ke `DOMAIN_ORDER`.
- [ ] **Integrasi UI Otorisasi**:
  - `types/authorization.ts` — tambahkan entity HR/GA ke `ENTITY_APPROVER_MENU` agar `canDecideEntity()` memblokir tombol aksi untuk non-approver.
  - `modules/finance/components/authorization/payload/index.ts` — registrasi renderer payload khusus (`HrEmployeePayload.vue`, membandingkan payload vs data DB saat ini dari server, bukan snapshot `before`).
  - `modules/finance/views/monitoring/AuthorizationView.vue` & `SubmissionHistoryView.vue` — tambah filter `entityTypes` & `summaryFor()` tanpa field PII sensitif.
- [ ] Jalankan check token visual & type-check:
  - `node scripts/codemod-visual-tokens.mjs --check`
  - `vue-tsc --noEmit`

---

## Layer 5 — Test Regresi, E2E & Security Review (`nuwis-test-gen` & `nuwis-security-reviewer`)

- [ ] **Regresi Gate Entity (`apps_zakat/api-python/tests/finance/test_authorization_entity_gate.py`)**:
  - Tambahkan entity HR/GA baru ke skenario regresi:
    - `SPVACC` / `SPVKEU` (membawa `deny_entity_type`) **ditolak 403** saat `approve`/`reject`/`bulk_approve`/`bulk_reject` entity HR/GA, tanpa jejak log/transisi, sementara entity finance tetap berjalan.
    - `SPVGA` (membawa `allow_entity_type` hanya entity HR/GA) **ditolak 403** (fail-closed) untuk seluruh entity finance (`penghimpunan`, `penyaluran`, `bank`, `budget_update`) dan entity tak dikenal, serta **lolos** untuk entity HR/GA (kecuali `maker == checker`).
- [ ] **Test BFF (`apps_zakat/bff-api/tests/test_hr_authorization_gate.py`)**:
  - Verifikasi `SPVGA` tidak mendapat `edit` finance, `SPVACC`/`SPVKEU` tidak melihat payload HR/GA di `list_pending` & `get_submission` (403/hidden), dan `GA`/`ADM` tetap sesuai cakupan.
- [ ] **Test Hold & Kanonisasi ID (`apps_zakat/api-python/tests/test_hr_authorization_guard.py`)**:
  - Verifikasi 422 payload invalid, 409 hold dengan variasi spasi/huruf (`"emp01"` vs `"EMP01"`), dan `HOLD_GUARDED_ENTITIES` tidak pernah bypass limit.
- [ ] **E2E Script (`testing/api-e2e/e2e-hr-ga-authorization.sh`)**:
  - Uji alur submit (`ADM`) → hidden dari `SPVACC` → approve oleh `SPVGA` → tampil di histori, serta cek 403 saat `SPVGA` mencoba approve submission keuangan dan saat `SPVACC` mencoba approve submission HR.
  - Pastikan tidak mencetak DSN/password/token (`E3`/`F10`).
- [ ] **Security Review (`/nuwis-security hr-ga-authorization-parity`)**:
  - Wajib lulus **tanpa temuan HIGH** (cek A1–F11, B17).
