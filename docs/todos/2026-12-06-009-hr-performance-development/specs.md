# Specs: Penilaian Kinerja (PA), PPK & Sasaran Kerja (`hr`)

**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Domain**: `hr` (domain baru bersama Grup 4–7 HR; sub-modul `/api/hr/performance/*` & `/api/hr/development/*`)
**Tipe**: Master/CRUD + Upload/Download Dokumen + Penilaian Kinerja Multi-Level + Approval/Tanggapan Karyawan + Export/Cetak
**Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/master/{QryPerformanceParameter,fPerformanceParameter*,QParamUnitKerja,fParameterUnitKerjaAssign}`, `dialogs/karyawan/{fDownloadTarget,fTargetAchivment,fDownloadAchievement,fWorkAchievemen2,fPPK,fPerformanceAppraisalNew,fPerformanceAppraisalApproval,fPerformanceAppraisalView,fUploadFilePA}`, `scripts/{DownloadTarget,CetakPA}.py`, `script_modules/{Performance,ClassHelper}.py`)
**Rujukan**: `MIGRATION_ANALYSIS.md` (folder ini) · checklist keamanan A1–F11 (`.agents/skills/nuwis-skill-security-review/SKILL.md`)
**Tanggal**: 2026-12-06

---

## 1. Konteks & Aset yang Dipakai Ulang

Fitur Penilaian Kinerja (PA), Program Pengembangan Karyawan (PPK / EDP), serta Sasaran & Pencapaian Kerja mengelola siklus evaluasi kinerja tahunan karyawan pada Portal Zakat: mulai dari definisi pohon parameter kinerja & bobot per bidang kerja, penyusunan/upload sasaran kerja awal tahun & pencapaian akhir tahun, penyusunan PPK, input penilaian kinerja oleh atasan/HR dengan agregasi skor 3-level otomatis, tanggapan/persetujuan karyawan, hingga arsip file legal bertanda tangan.

| Aset Eksisting / Sibling HR | Lokasi | Status Penggunaan |
|---|---|---|
| Fondasi domain `hr` & mapping login | `docs/todos/2026-12-06-005-hr-org-master-parameter/` | Referensi `workunit`, `position`, `logincorporate` (`employee_id ↔ user_id`) |
| Master & lookup `employee` | `docs/todos/2026-12-06-006-hr-employee-career/` & `apps_zakat/api-python/app/modules/fundraising/account_manager/service.py` | Lookup karyawan aktif ber-`ScopeBranch` tanpa membocorkan PII sensitif (`last_salary`/KTP) |
| Guard upload `read_upload` | `apps_zakat/bff-api/app/services/upload.py` | Dipakai ulang + diperluas `OFFICE_DOC_EXT` (`.doc/.docx/.xls/.xlsx`) & `PDF_EXT` (`.pdf`) dengan magic-bytes & batas ukuran |
| Guard session, branch & actor | `bff-api/app/services/session_ctx.py` (`resolve_branch`, `branch_scope`, `session_user_id`), `api-python/app/shared/{actor,scope,errors,xlsx}.py` | Wajib dipakai seluruh endpoint (`require_actor`, `ScopeBranch`, `add_branch_filter`, `safe_error`, `safe_cell`) |
| Audit log writer | `apps_zakat/bff-api/app/services/audit.py` (`AuditWriter`) | Mencatat event PA/PPK/Target & upload/download file legal dengan metadata saja (tanpa skor/gaji/PII) |
| Komponen UI `shared/*` | `TablePagination`, `Input`, `Select`, `SearchSelect`, `DateField`, `Modal`, `Alert`, `Button`, `useToast` | Wajib dipakai seluruh halaman; pagination di atas tabel (default 25 baris) |

---

## 2. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/hr/views/{performance,development}/*"] -->|REST + Cookie + CSRF| BFF["bff-api (:7000)<br/>modules/hr/{performance,development}.py<br/>require_menu + resolve_branch/branch_scope + read_upload + audit_log"]
  BFF -->|X-Internal-Token| API["api-python (:8000)<br/>modules/hr/{performance,development}/*"]
  BFF --> AUTHDB[("isf_auth_zakat<br/>menu, role_menu_permission, audit_log")]
  API --> PDB[("mziss_laz<br/>personalia.{performanceparameter,performanceworkunitparameter,<br/>performanceappraisal,performanceitem,targetachievement,<br/>employeedevelopmentprogram,employee,individu,workunit,logincorporate}")]
  API -->|Path terkanonik| FS[("HR Repo Dir<br/>HR_FILES_REPO_DIR/{targets,achievements,ppk,pa-legal}")]
```

### 2.1 Alur Input PA oleh Penilai & Persetujuan/Tanggapan oleh Karyawan

```mermaid
sequenceDiagram
  actor Evaluator as Atasan / HR (ADM/GA/SPVGA/MGR)
  actor Emp as Karyawan Dinilai (STAFF/...)
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz

  Evaluator->>Vue: Pilih karyawan + periode, isi skor indikator (0.0-5.0)
  Vue->>BFF: POST /api/hr/performance/appraisals
  Note over BFF: require_menu("hr.performance.appraisals", "tambah")<br/>resolve_branch + inject actor_user_id dari session
  BFF->>API: proxy POST + X-Internal-Token
  Note over API: 1. Resolve actor_employee_id dari logincorporate<br/>2. Tolak self-appraisal (actor_emp == target_emp → 403)<br/>3. Cek hierarki: HR admin atau supervisor langsung (O1)<br/>4. Cek unik (employee_id, year_period) → 409 jika sudah ada<br/>5. Hitung pohon Level 2→1→0 dalam 1 conn.transaction() (filter workunitid!)
  API->>DB: INSERT performanceappraisal + performanceitem + UPDATE employee
  DB-->>API: 201 {appraisal_id, total_value, general_value_scale}
  BFF->>BFF: audit.log("hr_pa_created", metadata_only)
  BFF-->>Vue: 201 Created

  Emp->>Vue: Buka Tinjauan PA, pilih ST/SC/TS (+ catatan)
  Vue->>BFF: POST /api/hr/performance/appraisals/{id}/review
  Note over BFF: require_menu("hr.performance.appraisal-reviews", "edit")<br/>branch_scope + actor_user_id
  BFF->>API: proxy POST + X-Internal-Token
  Note over API: 1. Verifikasi actor_employee_id == target employee_id (bukan atasan!)<br/>2. Atomic UPDATE ... WHERE employeeopinion IS NULL RETURNING (cegah timpa/race)
  API->>DB: UPDATE performanceappraisal SET employeeopinion, opinionannotation
  DB-->>API: 200 OK
  BFF->>BFF: audit.log("hr_pa_reviewed", metadata_only)
  BFF-->>Vue: Toast "Tanggapan PA tersimpan"
```

### 2.2 Alur Upload & Download Dokumen Target / Pencapaian / PPK / Legal PA

```mermaid
sequenceDiagram
  actor User as Karyawan / HR
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant Disk as HR_FILES_REPO_DIR
  participant DB as mziss_laz

  User->>Vue: Upload file dokumen (Target/Pencapaian/PPK) + file PDF legal
  Vue->>BFF: POST /api/hr/performance/targets (multipart)
  Note over BFF: require_menu + resolve_branch + read_upload(allowed_ext, max_bytes)<br/>Validasi magic bytes (PDF=%PDF-, XLS=OLE2, XLSX/DOCX=PK, DOC=OLE2)
  BFF->>API: forward bytes + filename + actor_user_id + branch_scope
  Note over API: Cek ownership (non-HR hanya employee_id milik sendiri)<br/>Simpan ke subdir terkanonik + nama file safe {uuid}_{slot}.{ext}<br/>Path.resolve().is_relative_to(BASE_DIR)
  API->>Disk: Tulis file ke path tervalidasi
  API->>DB: UPSERT targetachievement / employeedevelopmentprogram / UPDATE filelegalpa
  BFF->>BFF: audit.log("hr_doc_uploaded", metadata_only)
  BFF-->>Vue: 200 OK
```

---

## 3. Endpoint Contract

Semua endpoint frontend **hanya** memanggil `bff-api` (`/api/hr/...`). Respons memakai envelope standar `{"data": ..., "meta": {"request_id": "..."}}` atau `{"error": {"code", "message"}, "meta": ...}`. Field JSON menggunakan English `snake_case`.

### 3.1 Master Parameter Ukuran Kinerja (`/api/hr/performance/parameters`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/performance/parameters` | `hr.performance.parameters` (`view`) | Filter `search?`, `is_active?` (`T\|F`), `parent_id?`, `is_detail_level?` (`T\|F`), paging `page=1`, `page_size=25` (max 500). Scope global (tabel master). |
| `GET` | `/api/hr/performance/parameters/lookup` | `hr.performance.parameters` (`view`) | Daftar parameter aktif non-detail (`isactive='T' AND isdetaillevel='F'`) untuk dropdown parent & assignment unit kerja. |
| `GET` | `/api/hr/performance/parameters/{parameter_id}` | `hr.performance.parameters` (`detail`) | Detail parameter + `parent_name` + jumlah child & jumlah unit kerja terkait. |
| `POST` | `/api/hr/performance/parameters` | `hr.performance.parameters` (`tambah`) | Body `{ parameter_id, parameter_name, description?, parent_id?, is_active, is_detail_level }`. Uppercase `parameter_id` (unik), hitung `level` otomatis di server (tolak circular parent). |
| `PUT` | `/api/hr/performance/parameters/{parameter_id}` | `hr.performance.parameters` (`edit`) | Update `parameter_name`, `description`, `parent_id`, `is_active`, `is_detail_level`; hitung ulang `level`; tolak circular parent (`A→B→A`). |
| `PATCH` | `/api/hr/performance/parameters/{parameter_id}/status` | `hr.performance.parameters` (`edit`) | Body `{ is_active: "T"\|"F" }`. Aktifkan / nonaktifkan parameter. |
| `DELETE` | `/api/hr/performance/parameters/{parameter_id}` | `hr.performance.parameters` (`hapus`) | **Perbaikan bug legacy**: cek referensial pada `performanceparameter.parentid`, `performanceworkunitparameter`, dan `performanceitem` (tolak `409` jika masih dipakai). |

### 3.2 Bobot Parameter Kinerja per Bidang Kerja (`/api/hr/performance/unit-weights`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/performance/unit-weights` | `hr.performance.unit-weights` (`view`) | Query wajib/opsional `work_unit_id`, paging `page=1`, `page_size=25`. Mengembalikan `rows` (`parameter_id`, `parameter_name`, `parent_id`, `parent_name`, `level`, `weight_percentage`) **plus** `weight_summary` per Level 0 dan per parent Level 0 (`used_weight`, `remaining_weight = 100 - used_weight`). |
| `POST` | `/api/hr/performance/unit-weights` | `hr.performance.unit-weights` (`tambah`) | Body `{ work_unit_id, parameter_id, weight_percentage }`. Validasi `work_unit` ada & aktif (`'A'`), `parameter` aktif & `isdetaillevel='F'`, tidak duplikat (`409`), dan `sum(weight_percentage) + new <= 100` pada grup level/parent terkait (`422`). |
| `PUT` | `/api/hr/performance/unit-weights/{work_unit_id}/{parameter_id}` | `hr.performance.unit-weights` (`edit`) | Update `weight_percentage` dengan validasi batas 100% dalam transaksi `FOR UPDATE`. |
| `DELETE` | `/api/hr/performance/unit-weights/{work_unit_id}/{parameter_id}` | `hr.performance.unit-weights` (`hapus`) | Unassign parameter dari unit kerja (guard bila dipakai penilaian aktif jika diperlukan). |

### 3.3 Sasaran Kerja & Pencapaian (`/api/hr/performance/targets`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/performance/targets` | `hr.performance.targets` (`view`) | List `targetachievement` ter-scope `branch_scope` (`individu.branchcode`). Filter `period_year?`, `employee_id?` (non-HR dikunci ke `employee_id` milik sendiri), `work_unit_id?`, paging `page=1`, `page_size=25`. **Tanpa** kolom `last_salary` untuk non-HR (F6). |
| `GET` | `/api/hr/performance/targets/template` | `hr.performance.targets` (`view`) | Query `employee_id`, `period_year`. Generate & stream template Sasaran Kerja (`.docx`/`.xlsx` sesuai O4, memakai `safe_cell()` jika Excel) untuk karyawan di cabang terotorisasi; non-HR hanya diri sendiri. |
| `POST` | `/api/hr/performance/targets` | `hr.performance.targets` (`tambah`) | Multipart form: `employee_id`, `period_year`, `target_date`, `target_file` (`.doc/.docx/.xls/.xlsx`), `target_legal_file` (`.pdf`). Validasi via `read_upload()`, cek ownership/branch, simpan file ke path terkanonik, upsert `(employee_id, period_year)`. |
| `POST` | `/api/hr/performance/targets/{target_id}/achievement` | `hr.performance.targets` (`edit`) | Multipart form: `achievement_date`, `achievement_file` (`.doc/.docx/.xls/.xlsx`), `achievement_legal_file` (`.pdf`). Wajib sudah punya record target tahun tersebut; cek ownership/branch (`ScopeBranch`). |
| `GET` | `/api/hr/performance/targets/{target_id}/files/{slot}` | `hr.performance.targets` (`detail`) | Download aman (`slot` ∈ `target \| target_legal \| achievement \| achievement_legal`). Resolve filename dari DB (bukan input client!), cek `ScopeBranch` + ownership, `Path.resolve().is_relative_to(...)`, `Content-Disposition: attachment`. |

### 3.4 Program Pengembangan Karyawan / PPK (`/api/hr/development/plans`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/development/plans` | `hr.development.plans` (`view`) | List `employeedevelopmentprogram` ter-scope `branch_scope` + ownership (non-HR hanya milik sendiri atau bawahan langsung). Filter `period_year?`, `employee_id?`, paging `page=1`, `page_size=25`. |
| `GET` | `/api/hr/development/plans/template` | `hr.development.plans` (`view`) | Query `employee_id`, `period_year`. Stream template Excel PPK (`.xlsx`) dengan header nama/NIK/tahun ter-sanitasi `safe_cell()`. |
| `POST` | `/api/hr/development/plans` | `hr.development.plans` (`tambah`) | Multipart form: `employee_id`, `period_year`, `edp_date`, `edp_file` (`.xls/.xlsx`), `edp_legal_file` (`.pdf`). Cek duplicate `(employee_id, period_year)` (opsi `overwrite=true` untuk update eksplisit), update `employee.edpid`. |
| `GET` | `/api/hr/development/plans/{edp_id}/files/{slot}` | `hr.development.plans` (`detail`) | Download aman (`slot` ∈ `edp \| edp_legal`) dengan validasi kepemilikan, `ScopeBranch`, dan path kanonik. |

### 3.5 Penilaian Kinerja / PA (`/api/hr/performance/appraisals`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/performance/appraisals` | `hr.performance.appraisals` atau `hr.performance.appraisal-reviews` (`view`) | List PA ter-scope `branch_scope` + hierarki: HR Admin (`ADM/GA/SPVGA`) melihat seluruh cabang terotorisasi; `MGR/GM/DIR` melihat diri sendiri + bawahan langsung (`evaluatoremployee` / `supervisorid`); `STAFF` hanya melihat PA milik sendiri. Masking `last_salary` untuk non-HR/non-self. |
| `GET` | `/api/hr/performance/appraisals/form-items` | `hr.performance.appraisals` (`tambah`) | Query `employee_id`. Mengembalikan snapshot profil karyawan (tanpa PII sensitif) + daftar indikator aktif (`isdetaillevel='T'`) berdasarkan `work_unit_id` karyawan. |
| `POST` | `/api/hr/performance/appraisals` | `hr.performance.appraisals` (`tambah`) | Body `{ employee_id, initial_period, ending_period, appraisal_date, appraisal_annotation?, items: [{ parameter_id, value }] }`. Validasi: periode tahun sama, `0.0 <= value <= 5.0`, **tolak self-appraisal (`403`)**, **cek hierarki penilai (O1)**, tolak duplikat `(employee_id, year_period)` (`409`). Hitung ulang Level 2→1→0 di server dalam 1 transaksi (wajib filter `workunitid` pada `performanceworkunitparameter`), simpan `totalvalue` & `generalvaluescale`. |
| `GET` | `/api/hr/performance/appraisals/{appraisal_id}` | `hr.performance.appraisals` atau `hr.performance.appraisal-reviews` (`detail`) | Detail header PA + pohon `performanceitem` (Level 0, 1, 2) + tanggapan karyawan (`employee_opinion`, `opinion_annotation`) + status file legal. Cek `ScopeBranch` + ownership (self / evaluator / HR). |
| `POST` | `/api/hr/performance/appraisals/{appraisal_id}/review` | `hr.performance.appraisal-reviews` (`edit`) | Body `{ employee_opinion: "ST"\|"SC"\|"TS", opinion_annotation? }`. **Wajib** `actor_employee_id == target.employee_id` (atau kebijakan O2). Atomic `UPDATE ... WHERE performanceappraisalid=$1 AND employeeopinion IS NULL RETURNING` — cegah overwrite setelah ditanggapi. Wajibkan `opinion_annotation` jika `SC` atau `TS`. |
| `GET` | `/api/hr/performance/appraisals/{appraisal_id}/export` | `hr.performance.appraisals` atau `hr.performance.appraisal-reviews` (`detail`) | Query `format=xlsx` (atau `pdf`/`html` print view). Export Excel via `openpyxl` dengan `safe_cell()` pada seluruh sel teks. |
| `POST` | `/api/hr/performance/appraisals/{appraisal_id}/legal-file` | `hr.performance.legal-files` (`edit`) | Multipart `legal_file` (`.pdf` saja via `read_upload`), cek `ScopeBranch` + ownership/HR, simpan `{uuid}_pa_legal.pdf` dan update `filelegalpa`. |
| `GET` | `/api/hr/performance/appraisals/{appraisal_id}/legal-file` | `hr.performance.legal-files` atau `hr.performance.appraisal-reviews` (`detail`) | Stream PDF legal PA dengan validasi `ScopeBranch`, ownership, dan `Path.resolve()`. |

---

## 4. Database & Discriminators

**Tabel eksisting di `mziss_laz` (schema `personalia`)**:
1. `personalia.performanceparameter` (44 baris)
2. `personalia.performanceworkunitparameter` (464 baris)
3. `personalia.performanceappraisal` (0 baris)
4. `personalia.performanceitem` (238 baris — seluruhnya orphan di dev)
5. `personalia.targetachievement` (8 baris — ada duplikat `(employeeid, periodyear)`)
6. `personalia.employeedevelopmentprogram` (3 baris)

**Migrasi Non-Destruktif yang Direncanakan** (setelah konfirmasi gate O5 & O6):
- Pembuatan sequence atau sinkronisasi `id_gen` untuk `PERFORMANCEAPPRAISAL`, `PERFORMANCEITEM`, `TARGETACHIEVEMENT`, `EMPLOYEEDEVELOPMENTPROGRAM` (hindari bentrok dengan `MAX(pk)` saat ini).
- Index performa: `idx_perf_param_parent`, `idx_perf_wup_wu`, `idx_pa_emp_year`, `idx_pi_pa_id`, `idx_ta_emp_year`, `idx_edp_emp_year`.
- Kolom audit persetujuan tambahan (opsional/disarankan): `opinion_at TIMESTAMP`, `opinion_by VARCHAR(20)`, `legal_uploaded_at TIMESTAMP`, `legal_uploaded_by VARCHAR(20)` pada `performanceappraisal` (serta `updated_at`, `updated_by` pada `targetachievement` & `employeedevelopmentprogram`).
- **Discriminators** (wajib dijaga di query & service):
  - `isactive`: `'T'` / `'F'`
  - `isdetaillevel`: `'T'` / `'F'`
  - `performancevaluescale` / `generalvaluescale`: `'KR'` (`< 2.50`), `'CK'` (`2.50–3.49`), `'BA'` (`3.50–4.49`), `'BS'` (`>= 4.50`)
  - `employeeopinion`: `'ST'` (Setuju), `'SC'` (Setuju dengan catatan), `'TS'` (Tidak setuju)

---

## 5. Menu Key & Role Permission (`isf_auth_zakat`)

Konsistensi 3-arah wajib dijaga antara `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, `apps_zakat/web-vue/src/modules/hr/routes.ts`, dan `infra/db/migrations/seed/seed-menu-hr-performance-development.sql`.

| Menu Key | Label UI | Aksi Didukung | Role Kandidat |
|---|---|---|---|
| `hr.performance.parameters` | Ukuran Kinerja | `view`, `detail`, `tambah`, `edit`, `hapus` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `SPVADM` (`tambah` default `ADM`/`ADMIN`) |
| `hr.performance.unit-weights` | Bobot Kinerja Unit Kerja | `view`, `tambah`, `edit`, `hapus` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `SPVADM` |
| `hr.performance.targets` | Sasaran & Pencapaian Kerja | `view`, `detail`, `tambah`, `edit` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `STAFF`* (`+ MGR/GM/DIR`) |
| `hr.development.plans` | Program Pengembangan Karyawan | `view`, `detail`, `tambah`, `edit` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `STAFF`* (`+ MGR/GM/DIR`) |
| `hr.performance.appraisals` | Penilaian Kinerja (PA) | `view`, `detail`, `tambah` | `ADM`, `ADMIN`, `GA`, `SPVGA` (`+ MGR/GM/DIR` sesuai O7) |
| `hr.performance.appraisal-reviews` | Tinjauan & Persetujuan PA | `view`, `detail`, `edit` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `STAFF`* (`+ MGR/GM/DIR`) |
| `hr.performance.legal-files` | Arsip File Legal PA | `view`, `detail`, `edit` | `ADM`, `ADMIN`, `GA`, `SPVGA`, `STAFF`* (`+ MGR/GM/DIR`) |

*\*Catatan: role `STAFF`, `MGR`, `GM`, `DIR` belum ada di `isf_auth` / `enterprise.peran` (keputusan O7).*

---

## 6. Keamanan (Checklist A1–F11)

Seluruh temuan dari audit legacy wajib dimitigasi di implementasi baru sesuai `.agents/skills/nuwis-skill-security-review/SKILL.md`:

1. **Otorisasi BFF & Pemisahan Aksi (A1, A2, A6)**:
   - Setiap route di `apps_zakat/bff-api/app/modules/hr/{performance,development}.py` **wajib** memasang `Depends(require_menu(menu_key, action))`.
   - Tidak boleh ada operasi tulis/upload di endpoint `GET`; export/download hanya `view`/`detail`, mutasi hanya `tambah`/`edit`/`hapus`.
2. **Scope Cabang & Anti-IDOR (A3, A4, A11, B3)**:
   - Semua endpoint list, form-items, download template, by-id, upload, review, dan export **wajib** membawa `resolve_branch` / `branch_scope(request)` dari BFF → `ScopeBranch` + `add_branch_filter` pada `individu.branchcode` di `api-python`.
   - User non-HR (`STAFF` / atasan non-HR) tidak bisa mengakses PA/PPK/Target karyawan di luar kepemilikan/bawahan langsungnya meskipun menebak `appraisal_id`/`target_id`/`edp_id` integer berurutan (`403`/`404`).
3. **Identitas Pelaku dari Session (A5, B5)**:
   - `inputer_id`, `actor_user_id`, dan pemetaan ke `actor_employee_id` (`personalia.logincorporate`) **selalu** berasal dari `session_user_id(request)` di BFF → `require_actor` di `api-python`. Nilai `EvaluatorEmployee` dihitung dari `employee.supervisorid` atau penilai terotorisasi di server, bukan dari payload client.
4. **Keamanan Upload Dokumen & Excel/PDF (A8, B10, B16)**:
   - Seluruh upload (`target_file`, `target_legal_file`, `achievement_file`, `achievement_legal_file`, `edp_file`, `edp_legal_file`, `file_legal_pa`) wajib melewati `read_upload(file, allowed_ext=..., max_bytes=...)` di `bff-api/app/services/upload.py` dengan pengecekan **ekstensi + MIME + magic bytes** (`%PDF-` untuk `.pdf`, `PK\x03\x04` untuk `.xlsx`/`.docx`, `\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1` untuk `.xls`/`.doc`) dan batas ukuran (mis. 10 MB).
   - Export/template Excel (`.xlsx`) wajib menulis seluruh cell string dari DB/input user melalui `safe_cell()` (`apps_zakat/api-python/app/shared/xlsx.py`) untuk mencegah formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`). Cetak HTML/PDF tidak boleh merender raw HTML tanpa escaping (hindari `v-html` di Vue, D1).
5. **Proteksi Path Traversal & Serving File Aman (A9, A12)**:
   - Nama file di disk digenerate di server menggunakan format terkanonik (`{safe_emp_id}_{year}_{uuid8}_{slot}.{ext}` setelah regex sanitasi alfanumerik `^[A-Za-z0-9_-]+$`), **bukan** dari `file.filename` atau input client (`DLFile` legacy dibuang).
   - Path parameter string (`work_unit_id`, `parameter_id`, `slot`) di-URL-encode dengan `quote(val, safe="")` saat proxy ke `api-python`.
   - Saat membaca/menulis file di disk, wajib memverifikasi `target_path.resolve().is_relative_to(base_dir.resolve())`. Response download wajib mengirim `Content-Disposition: attachment; filename="..."` dan `X-Content-Type-Options: nosniff`.
6. **Maker ≠ Approver, Kontrol Hierarki Penilai & Atomisitas PA (B6, B7, B13, B15)**:
   - **Larangan Self-Appraisal**: pada `POST /api/hr/performance/appraisals`, `api-python` wajib memblokir jika `actor_employee_id == target_employee_id` (`403 SELF_APPRAISAL_FORBIDDEN`).
   - **Kontrol Hierarki Penilai**: hanya atasan langsung (`target.supervisorid == actor_employee_id`), atasan berjenjang (sesuai O1), atau admin HR berwenang (`ADM`/`GA`/`SPVGA`) yang dapat menginput PA karyawan tersebut.
   - **Otorisasi & Atomisitas Persetujuan/Tanggapan PA**: pada `POST /api/hr/performance/appraisals/{id}/review`, hanya karyawan yang dinilai (`actor_employee_id == target.employeeid`) yang boleh mengisi `employeeopinion` (`ST`/`SC`/`TS`) — **bukan** atasan penilai maupun user lain! Perubahan status dijalankan atomik `UPDATE ... WHERE performanceappraisalid = $1 AND employeeopinion IS NULL RETURNING ...` (menutup celah overwrite dan double-submit).
   - Seluruh penulisan PA (header + leaf items + parent tree Level 1 & 0 + `employee.performanceappraisalid`) dieksekusi dalam **satu** `conn.transaction()`, dengan query `performanceworkunitparameter` wajib memfilter `workunitid = $wuid` (menutup bug `CekAnak` legacy).
7. **SQL Parameterization, Error Handling & Perlindungan PII/Skor PA (B1, B2, B4, D1–D4, E1, F1–F11)**:
   - Semua query SQL memakai asyncpg `$1, $2, ...` + `CAST(x AS type)`; `ORDER BY` hanya melalui whitelist dict.
   - Error dikembalikan melalui `safe_error(e)` (tanpa traceback/SQL/DSN).
   - **Sanitasi PII & Skor PA di Log/Audit/Response (F3, F4, F6)**:
     - `AuditWriter.log(...)` hanya menyimpan metadata (`appraisal_id`, `target_id`, `edp_id`, `employee_id`, `period_year`, `action`, `slot`) — **dilarang** mencatat skor PA (`total_value`, `general_value_scale`), catatan penilaian/opini, `last_salary`, NIK/KTP, atau isi file ke `audit_log` maupun `logger.*`.
     - Field `last_salary` disembunyikan (`null`/di-omit) dari response list & download non-HR/non-self, atau hanya tampil pada role HR (`ADM/GA/SPVGA`) sesuai O8.
   - Dokumen, script E2E, dan kode tidak boleh memuat secret, DSN, password, atau PII nyata (E1/E3/F10).

---

## 7. Keputusan Terbuka (Butuh Konfirmasi Sebelum Fase B)

| ID | Topik | Opsi | Rekomendasi |
|---|---|---|---|
| **O1** | **Hierarki Penilai PA (`POST /appraisals`)** | **A)** Hanya **atasan langsung** (`employee.supervisorid == actor_employee_id`) atau HR Admin (`ADM`/`GA`/`SPVGA`), dengan syarat `actor_employee_id != target_employee_id`<br>**B)** Atasan langsung + atasan berjenjang (`supervisor` chain hingga `DIR`) atau HR Admin<br>**C)** Semua pemegang menu `hr.performance.appraisals` dalam cabang yang sama (kecuali diri sendiri) | **Opsi B** (atasan langsung/berjenjang + HR Admin, dengan larangan keras self-appraisal), karena selaras struktur `MGR`/`GM`/`DIR` di organisasi tanpa membuka akses penilaian antar-divisi yang tidak relevan. |
| **O2** | **Aktor Persetujuan / Tanggapan PA (`POST /appraisals/{id}/review`)** | **A)** **Eksklusif karyawan yang dinilai** (`actor_employee_id == pa.employeeid`), bersifat final 1x (tidak bisa ditimpa setelah diisi)<br>**B)** Karyawan yang dinilai **atau** HR Admin (`GA`/`SPVGA`) sebagai fallback bila karyawan belum punya akun login (catat `opinion_by`) | **Opsi A** (eksklusif karyawan yang dinilai via `logincorporate` yang disiapkan di Grup 4), karena makna `EmployeeOpinion` (`ST`/`SC`/`TS`) adalah persetujuan personal karyawan. Jika ada kasus khusus tanpa login, gunakan alur upload PDF legal bertanda tangan basah. |
| **O3** | **Format & Konversi Dokumen Sasaran Kerja & PPK** | **A)** Terima `.doc`, `.docx`, `.xls`, `.xlsx` (plus `.pdf` untuk file legal) via `read_upload()` dengan magic bytes; template download digenerate dalam format `.docx` / `.xlsx` (`openpyxl` + `safe_cell()`)<br>**B)** Hanya `.xls`/`.xlsx` + `.pdf` (migrasikan template Sasaran Kerja dari `.rtf` ke `.xlsx`) | **Opsi A** untuk upload (mendukung arsip `.doc`/`.xls` dan Office modern `.docx`/`.xlsx`), dan `.xlsx` (`openpyxl` + `safe_cell()`) untuk seluruh generate template download agar tidak bergantung pada Microsoft Word / `win32com` di container Linux. |
| **O4** | **Storage File Upload (Target, Pencapaian, PPK, Legal PA)** | **A)** Simpan di filesystem container ter-mount volume (`HR_FILES_REPO_DIR` pada `docker-compose.zakat.yml`) dengan nama terkanonik & `Path.resolve()` guard<br>**B)** Simpan di objek storage / S3-compatible bucket atau tabel `BYTEA` | **Opsi A** (`HR_FILES_REPO_DIR` volume persisten, konsisten dengan `JOBDESK_REPO_DIR` di Grup 4). |
| **O5** | **Anomali Data DB Dev (`performanceitem` 238 orphan, duplikat `targetachievement`, `id_gen` tertinggal, 384 `wup` orphan)** | **A)** Gunakan sequence PostgreSQL baru / `pg_advisory_xact_lock` di `api-python` tanpa menghapus data dev; tambahkan `UNIQUE (employeeid, periodyear)` hanya pada migration setelah cleanup duplikat<br>**B)** Bersihkan 238 orphan `performanceitem` & 3 baris duplikat `targetachievement` di `mziss_laz_dev` lewat migration SQL sebelum Fase B | **Opsi B** untuk DB dev (bersihkan duplikat & sinkronkan `id_gen` / buat sequence `seq_*` agar constraint `UNIQUE (employeeid, periodyear)` untuk Target/PPK/PA bisa ditegakkan di DB). |
| **O6** | **Cetak PA (`CetakPA`)** | **A)** Export `.xlsx` (via `openpyxl` + `safe_cell()`) + tampilan cetak HTML Vue (`window.print()`) yang aman tanpa `v-html`<br>**B)** Generate PDF server-side (WeasyPrint / ReportLab) | **Opsi A** (cepat, konsisten dengan seluruh report `isf-app`, dan bebas kerentanan HTML-to-DOC legacy). |
| **O7** | **Role Legacy `STAFF`, `MGR`, `GM`, `DIR`** | **A)** Tambahkan role `STAFF`, `MGR`, `GM`, `DIR` ke `enterprise.peran` & `isf_auth` agar self-service karyawan dan penilaian berjenjang berjalan sesuai `.mnu`<br>**B)** Gunakan role eksisting (`ADM`/`GA`/`SPVGA`) saja pada rilis awal (tunda ESS `STAFF`/`MGR`) | **Opsi A** (konsisten dengan rekomendasi Grup 5 & Grup 6 agar tidak duplikasi kerja di domain `hr`). |
| **O8** | **Penampilan Field `last_salary` (Gaji Terakhir) di PA & Sasaran Kerja** | **A)** Tampilkan hanya untuk role HR (`ADM`/`GA`/`SPVGA`) & karyawan pemilik data; sembunyikan (`null`) dari daftar umum/atasan penilai non-HR<br>**B)** Hilangkan `last_salary` seluruhnya dari form Target/PA (karena sudah ada di modul Penggajian) | **Opsi A** atau **B** — **rekomendasi Opsi B** (hapus dari tampilan Target/PA agar meminimalkan paparan PII kompensasi, kecuali masih diwajibkan sebagai snapshot historis HR). |
