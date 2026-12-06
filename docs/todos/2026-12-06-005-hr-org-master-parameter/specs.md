# Specs: Parameter Organisasi & Master HR (`hr`)

**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Domain**: `hr` (domain baru di `web-vue`, `bff-api`, dan `api-python`)
**Tipe**: Master + CRUD + Parameter Config + File Upload/Download
**Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/master/{QryUnitKerja,fUnitKerja*,QryPosition,fPosition*,QryPosUnitKerja,fPosUnitKerja*,fPeragaanLogin,fLoginCorpAssign*,fNonaktifkan*}`, `dialogs/parameter/{fWaktuKehadiran2,QKodeAbsensi,fKodeAbsensi}`, `script_modules/{Organization,Parameter,Personal,ClassHelper,Corporate}.py`)
**Rujukan**: `MIGRATION_ANALYSIS.md` (folder ini) · checklist keamanan A1–F11 (`.agents/skills/nuwis-skill-security-review/SKILL.md`)
**Tanggal**: 2026-12-06

---

## 1. Konteks & Aset yang Dipakai Ulang

Fitur Parameter Organisasi & Master HR menyediakan fondasi data organisasi, jabatan, parameter absensi/jam kerja, dan pemetaan akun login ke data karyawan (`personalia.logincorporate` ↔ `personalia.employee` ↔ `isf_auth.users` / `enterprise.userapp`) untuk Portal Zakat. Pemisahan ke domain baru `hr` menjaga `generalaffair` tetap fokus pada dokumen, aset tetap, dan ATK, sekaligus menyiapkan fondasi bagi modul HR lanjutan (karyawan, kehadiran, cuti, penilaian kinerja, penggajian).

| Aset Eksisting | Lokasi | Status Penggunaan |
|---|---|---|
| Lookup `personalia.workunit` | `apps_zakat/api-python/app/modules/generalaffair/document/service.py` (`lookup_work_units`) | Tetap dipertahankan untuk `generalaffair`; domain `hr` mengelola CRUD master `personalia.workunit` |
| Lookup `employee` | `apps_zakat/api-python/app/modules/fundraising/account_manager/service.py` | Pola query aman `personalia.employee JOIN personalia.individu` dengan `CAST` & `ILIKE` |
| Guard upload `read_upload` | `apps_zakat/bff-api/app/services/upload.py` | Dipakai ulang / diperluas `JOBDESK_EXT` (`.doc`, `.docx`, `.pdf`) + validasi ukuran & magic bytes |
| Guard admin user `appadmin` | `apps_zakat/bff-api/app/modules/appadmin/admin.py` | Pola `_guard_target`, `_is_self`, `_actor_is_admin`, `_audit_admin` untuk guard C3/C7 pada pemetaan login |
| Session & actor helpers | `bff-api/app/services/{auth,session_ctx}.py`, `api-python/app/shared/{actor,errors,db,scope}.py` | Wajib dipakai semua endpoint (`require_menu`, `session_user_id`, `require_actor`, `safe_error`) |
| Komponen UI `shared/*` | `TablePagination`, `Input`, `Select`, `SearchSelect`, `DateField`, `Modal`, `Alert`, `Button`, `useToast` | Wajib dipakai semua halaman; pagination di atas tabel (default 25 baris) |

---

## 2. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/hr/views/{master,parameter}/*"] -->|REST + Cookie Session + CSRF| BFF["bff-api (:7000)<br/>modules/hr/{master,parameter}.py<br/>require_menu + C3/C7 guard + read_upload + audit_log"]
  BFF -->|X-Internal-Token| API["api-python (:8000)<br/>modules/hr/{master,parameter}/*"]
  BFF --> AUTHDB[("isf_auth_zakat<br/>menu, role_menu_permission, users, audit_log")]
  API --> PDB[("mziss_laz<br/>personalia.{workunit,position,workunitposition,parameterglobal,attendancesymbols,logincorporate,employee,individu}<br/>enterprise.userapp")]
  API -->|Path terkanonik| FS[("JobDesk Repo<br/>JOBDESK_REPO_DIR")]
```

### 2.1 Alur CRUD Master & Upload Job Desk

```mermaid
sequenceDiagram
  actor Admin as ADM / GA
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz
  participant Disk as JOBDESK_REPO_DIR

  Admin->>Vue: Buka Master Jabatan / Tambah atau Ubah
  Vue->>BFF: POST /api/hr/master/positions (atau POST /{id}/jobdesk multipart)
  Note over BFF: require_menu("hr.master.position", "tambah"/"edit")<br/>read_upload(file, allowed_ext=JOBDESK_EXT)<br/>inject actor dari session_user_id
  BFF->>API: proxy + X-Internal-Token
  Note over API: Validasi Pydantic + require_actor<br/>Sanitasi path (os.path.basename + canonical ID)
  API->>Disk: Tulis file ke path tervalidasi
  API->>DB: INSERT/UPDATE personalia.position (parameterized $n)
  DB-->>API: Row tersimpan
  API-->>BFF: 200/201 {data}
  BFF->>BFF: audit.log("hr_position_updated", user_id, metadata)
  BFF-->>Vue: Toast "Data berhasil disimpan"
```

### 2.2 Alur Pemetaan Login Karyawan (dengan Guard C3/C7)

```mermaid
sequenceDiagram
  actor Actor as ADM (atau user berwenang sesuai O2)
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant Auth as isf_auth_zakat
  participant DB as mziss_laz

  Actor->>Vue: Pilih user_id + employee_id, klik Simpan
  Vue->>BFF: PUT /api/hr/master/login-mappings/{user_id} {employee_id}
  Note over BFF: 1. require_menu("hr.master.login-mapping", "edit")<br/>2. Cek C7: tolak jika user_id == actor session (FORBIDDEN_SELF_CHANGE)<br/>3. Cek target roles: tolak non-ADM mengubah user ber-role ADM<br/>4. Verifikasi user_id ada & active di isf_auth.users / enterprise.userapp
  BFF->>API: PUT /api/hr/master/login-mappings/{user_id} {employee_id, actor_id}
  API->>DB: Cek employeeid valid & isactive='T' + cek 1:1 uniqueness
  API->>DB: UPSERT personalia.logincorporate (login, employeeid)
  DB-->>API: OK
  BFF->>Auth: audit.log("hr_login_mapping_updated", actor, {target_user_id, employee_id})
  BFF-->>Vue: 200 OK
```

---

## 3. Endpoint Contract

Semua endpoint frontend **hanya** memanggil `bff-api` (`/api/hr/...`). Respons memakai envelope standar `{"data": ..., "meta": {"request_id": "..."}}` atau `{"error": {"code", "message"}, "meta": ...}`. Field JSON menggunakan English `snake_case`.

> **Catatan Scope Cabang (A3/A11)**: Keenam sub-modul pada Grup 4 adalah data **organisasi/parameter global** (tabel `personalia.workunit`, `position`, `workunitposition`, `parameterglobal`, `attendancesymbols`, `logincorporate` tidak memiliki kolom `branchcode` pada schema legacy maupun DB aktual). Oleh karena itu endpoint CRUD-nya ber-scope global, sedangkan pemilihan `employee` pada `login-mappings` memvalidasi `employee.isactive = 'T'` (serta mencegah lookup mengekspose PII sensitif seperti NIK/alamat/gaji).

### 3.1 Bidang Kerja (`/api/hr/master/work-units`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/master/work-units` | `hr.master.work-unit` (`view`) | Filter `search?` (by `work_unit_id`/`description`/`parent_id`), `status?` (`A\|N`), `parent_id?`, paging `page=1`, `page_size=25` (max 500). |
| `GET` | `/api/hr/master/work-units/lookup` | `hr.master.work-unit` (`view`) | Daftar unit kerja aktif (`status='A'`) untuk dropdown `parent_id` & assignment. |
| `GET` | `/api/hr/master/work-units/{work_unit_id}` | `hr.master.work-unit` (`detail`) | Detail `WorkUnit` + `parent_description` + daftar `positions` dari `workunitposition JOIN position`. |
| `POST` | `/api/hr/master/work-units` | `hr.master.work-unit` (`tambah`) | Validasi `work_unit_id` (uppercase alfanumerik/kode, max 50, unik case-insensitive), `description` (max 200), `parent_id?` (harus ada & aktif; tolak self-parent). Set `status='A'`. |
| `PUT` | `/api/hr/master/work-units/{work_unit_id}` | `hr.master.work-unit` (`edit`) | Update `description` & `parent_id`. Tolak circular parent (A → B → A) dan self-parent (`parent_id == work_unit_id`). |
| `PATCH` | `/api/hr/master/work-units/{work_unit_id}/deactivate` | `hr.master.work-unit` (`edit`) | Body `{ "nonactive_date": "YYYY-MM-DD" }` (wajib). Tolak jika sudah `'N'`; beri guard bila masih memiliki child unit aktif atau employee aktif (lihat O4). |
| `PATCH` | `/api/hr/master/work-units/{work_unit_id}/activate` | `hr.master.work-unit` (`edit`) | Set `status='A'`, `nonactivedate=NULL`. |

### 3.2 Level Jabatan (`/api/hr/master/positions`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/master/positions` | `hr.master.position` (`view`) | Filter `search?`, `status?` (`A\|N`), paging `page=1`, `page_size=25`. |
| `GET` | `/api/hr/master/positions/lookup` | `hr.master.position` (`view`) | Daftar jabatan aktif (`status='A'`) untuk dropdown assignment. |
| `GET` | `/api/hr/master/positions/{position_id}` | `hr.master.position` (`detail`) | Detail `Position` + daftar `work_units` dari `workunitposition JOIN workunit`. |
| `POST` | `/api/hr/master/positions` | `hr.master.position` (`tambah`) | JSON `{ position_id, description }` (unik, uppercase, set `status='A'`). |
| `PUT` | `/api/hr/master/positions/{position_id}` | `hr.master.position` (`edit`) | Update `description`. |
| `POST` | `/api/hr/master/positions/{position_id}/jobdesk` | `hr.master.position` (`edit`) | Multipart upload via `read_upload(..., allowed_ext=JOBDESK_EXT)`. Simpan nama file terkanonik `{safe_id}_jobdesk.{ext}` di `JOBDESK_REPO_DIR` dan update `jobdescription`. |
| `GET` | `/api/hr/master/positions/{position_id}/jobdesk` | `hr.master.position` (`detail`) | Download stream file Job Desk dengan resolusi path aman (`Path.resolve()` harus di dalam `JOBDESK_REPO_DIR`, 404 jika file tidak ada). |
| `PATCH` | `/api/hr/master/positions/{position_id}/deactivate` | `hr.master.position` (`edit`) | Body `{ "nonactive_date": "YYYY-MM-DD" }`. Cek relasi aktif (O4). |
| `PATCH` | `/api/hr/master/positions/{position_id}/activate` | `hr.master.position` (`edit`) | Set `status='A'`, `nonactivedate=NULL`. |

### 3.3 Jabatan Bidang Kerja (`/api/hr/master/work-unit-positions`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/master/work-unit-positions` | `hr.master.work-unit-position` (`view`) | Filter `search?`, `work_unit_id?`, `position_id?`, paging `page=1`, `page_size=25`. |
| `GET` | `/api/hr/master/work-unit-positions/{work_unit_id}/{position_id}` | `hr.master.work-unit-position` (`detail`) | Detail pasangan `(work_unit_id, position_id)` beserta nama unit & jabatan. |
| `POST` | `/api/hr/master/work-unit-positions` | `hr.master.work-unit-position` (`tambah`) | Body `{ work_unit_id, position_id }`. Cek keduanya ada & aktif `'A'`, tolak duplikat (409). |
| `POST` | `/api/hr/master/work-unit-positions/{work_unit_id}/{position_id}/jobdesk` | `hr.master.work-unit-position` (`edit`) | Upload file Job Desk khusus via `read_upload`, simpan `{safe_pos}_{safe_wu}_jobdesk.{ext}`, update `jobdeskfile`. |
| `GET` | `/api/hr/master/work-unit-positions/{work_unit_id}/{position_id}/jobdesk` | `hr.master.work-unit-position` (`detail`) | Download file Job Desk khusus dengan proteksi path traversal (A9/A12). |
| `DELETE` | `/api/hr/master/work-unit-positions/{work_unit_id}/{position_id}` | `hr.master.work-unit-position` (`hapus`) | Tolak 409 jika dipakai di `personalia.employee` atau `personalia.careerhistory`. |

### 3.4 Pemetaan Login Karyawan (`/api/hr/master/login-mappings` — lihat O1)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/master/login-mappings` | `hr.master.login-mapping` (`view`) | List `logincorporate` LEFT JOIN `employee` + `individu` (`employee_id`, `employee_name`, `work_unit_name`, `position_name`, `is_employee_active`) + status user di `enterprise.userapp` (`is_user_active`). **Tanpa** mengembalikan field PII sensitif (NIK, alamat, tanggal lahir, gaji, no. HP/email pribadi). |
| `GET` | `/api/hr/master/login-mappings/lookup/users` | `hr.master.login-mapping` (`view`) | Daftar user aktif dari `enterprise.userapp` / `isf_auth.users` (`user_id`, `display_name`, `is_mapped`). Non-`ADM` tidak melihat/memilih akun `ADM` bila O2 mengizinkan non-`ADM`. |
| `GET` | `/api/hr/master/login-mappings/lookup/employees` | `hr.master.login-mapping` (`view`) | Daftar karyawan aktif (`employee.isactive = 'T'`) dengan `employee_id`, `employee_name`, `work_unit_name`, `position_name`, `mapped_login`. |
| `PUT` | `/api/hr/master/login-mappings/{user_id}` | `hr.master.login-mapping` (`edit`) | Body `{ "employee_id": "..." }`. Guard BFF C3/C7 (`user_id != actor`, non-`ADM` tidak boleh ubah `ADM`). Validasi user aktif di auth DB, karyawan `isactive='T'`, dan 1 `employee_id` hanya boleh terpetakan ke 1 `login` (409 jika sudah dipakai login lain). |
| `DELETE` | `/api/hr/master/login-mappings/{user_id}` | `hr.master.login-mapping` (`hapus`) | Guard BFF C3/C7 sama dengan `PUT`. Hapus mapping di `personalia.logincorporate` dalam transaksi + catat `audit.log` metadata. |

### 3.5 Parameter Jam Kerja (`/api/hr/parameter/work-hours`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/parameter/work-hours` | `hr.parameter.work-hours` (`view`) | Baca `BEGINTIME` & `ENDTIME` dari `personalia.parameterglobal` (`tipe_parameter = 'H'`). Return `{ start_time, end_time }` (`"08:00"` / `"08.00"` sesuai O6). |
| `PUT` | `/api/hr/parameter/work-hours` | `hr.parameter.work-hours` (`edit`) | Body `{ start_time, end_time }`. Validasi jam `00`–`23` & menit `00`–`59`, serta `end_time > start_time`. Update 2 row `BEGINTIME` & `ENDTIME` dalam `conn.transaction()`. |

### 3.6 Parameter Kode Absensi (`/api/hr/parameter/attendance-codes`)

| Method | Path | Auth (`require_menu`) | Ringkasan Logika & Validasi |
|---|---|---|---|
| `GET` | `/api/hr/parameter/attendance-codes` | `hr.parameter.attendance-codes` (`view`) | Filter `search?` (by `attendancesymbol` / `symboldescription`), `attendance_status?` (`H\|I\|A\|C\|T\|S`), paging `page=1`, `page_size=25`. |
| `GET` | `/api/hr/parameter/attendance-codes/{symbol}` | `hr.parameter.attendance-codes` (`detail`) | Detail kode absensi + `usage_count` di `personalia.attendance`. |
| `POST` | `/api/hr/parameter/attendance-codes` | `hr.parameter.attendance-codes` (`tambah`) | Validasi `symbol` (uppercase, max 10, unik), `description` (max 100), `attendance_status in ('H','I','A','C','T','S')`. |
| `PUT` | `/api/hr/parameter/attendance-codes/{symbol}` | `hr.parameter.attendance-codes` (`edit`) | Update `symboldescription` & `attendancestatus`. |
| `DELETE` | `/api/hr/parameter/attendance-codes/{symbol}` | `hr.parameter.attendance-codes` (`hapus`) | Cek `EXISTS (SELECT 1 FROM personalia.attendance WHERE attendancesymbol = $1)` — tolak 409 jika sudah pernah dipakai. |

---

## 4. Database Schema

Seluruh tabel utama sudah ada di schema `personalia` pada `mziss_laz` (tidak perlu membuat tabel bisnis baru). Tidak ada DWH view karena Grup 4 tidak memiliki laporan.

| Tabel (`personalia.*`) | PK | Kolom Kunci & Tipe | Discriminators | Catatan Migrasi (`V...`) |
|---|---|---|---|---|
| `personalia.workunit` | `workunitid` (`VARCHAR(50)`) | `description` (`VARCHAR(200)`), `parentid` (`VARCHAR(50)`), `status` (`VARCHAR(1)`), `nonactivedate` (`TIMESTAMP`) | `status IN ('A','N')` | Tambah index `idx_workunit_parent_status` & opsional kolom audit `updated_by`, `updated_at` |
| `personalia.position` | `positionid` (`VARCHAR(50)`) | `description` (`VARCHAR(200)`), `jobdescription` (`VARCHAR(500)`), `status` (`VARCHAR(1)`), `nonactivedate` (`TIMESTAMP`) | `status IN ('A','N')` | Opsional kolom audit `updated_by`, `updated_at` |
| `personalia.workunitposition` | `(workunitid, positionid)` | `jobdeskfile` (`VARCHAR(100)`) | — | Tambah index `idx_wup_position` & opsional `updated_by`, `updated_at` |
| `personalia.parameterglobal` | `kode_parameter` (`VARCHAR(10)`) | `tipe_parameter` (`VARCHAR(1)`), `nilai_parameter_string` (`VARCHAR(30)`), `deskripsi` (`VARCHAR(60)`) | `tipe_parameter = 'H'`, `kode_parameter IN ('BEGINTIME','ENDTIME')` | Tidak perlu DDL baru; pastikan seed row `BEGINTIME`/`ENDTIME` ada (`ON CONFLICT DO NOTHING`) |
| `personalia.attendancesymbols` | `attendancesymbol` (`VARCHAR(10)`) | `symboldescription` (`VARCHAR(100)`), `attendancestatus` (`VARCHAR(1)`) | `attendancestatus IN ('H','I','A','C','T','S')` | Index `idx_attendance_symbol` di `personalia.attendance(attendancesymbol)` untuk cek hapus cepat |
| `personalia.logincorporate` | `login` (`VARCHAR(20)`) | `employeeid` (`VARCHAR(20)`) | `employee.isactive = 'T'` (saat lookup) | Tambah `UNIQUE INDEX uq_logincorporate_employeeid ON personalia.logincorporate(employeeid) WHERE employeeid IS NOT NULL` (setelah bersihkan 2 data yatim dev) |

---

## 5. Menu Keys, Role Permissions & Registrasi Domain `hr`

### 5.1 Menu Keys (`isf_auth.menu` & `role_menu_permission`)

| Menu Key | Label | `group_label` | Route Path (`web-vue`) | `sort_order` | Roles (`view`/`detail`) | Roles (`tambah`/`edit`/`hapus`) |
|---|---|---|---|---|---|---|
| `hr.master.work-unit` | Bidang Kerja | `HR / Master` | `/hr/master/work-units` | 1101 | `ADM, GA, SPVGA, SPVADM` | `ADM` (ubah/nonaktif/aktif: `ADM`) |
| `hr.master.position` | Level Jabatan | `HR / Master` | `/hr/master/positions` | 1102 | `ADM, GA, SPVGA, SPVADM` | `ADM` |
| `hr.master.work-unit-position` | Jabatan Bidang Kerja | `HR / Master` | `/hr/master/work-unit-positions` | 1103 | `ADM, GA, SPVGA, SPVADM` | `ADM` (lihat O2/parity) |
| `hr.master.login-mapping` | Pemetaan Login Karyawan | `HR / Master` | `/hr/master/login-mappings` | 1104 | `ADM` (+ `SPVADM` jika O2) | `ADM` (atau dipindah ke `appadmin.users` per O1) |
| `hr.parameter.work-hours` | Jam Kerja | `HR / Parameter` | `/hr/parameter/work-hours` | 1111 | `ADM, GA, SPVGA, SPVADM` | `ADM, GA, SPVGA, SPVADM` (`edit`) |
| `hr.parameter.attendance-codes` | Kode Absensi | `HR / Parameter` | `/hr/parameter/attendance-codes` | 1112 | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |

> **Integrasi Domain Rail `web-vue`**: Tambahkan `'hr'` ke `DomainId`, `DOMAIN_MAP`, dan `DOMAIN_ORDER` di `apps_zakat/web-vue/src/shared/constants/domains.ts`, buat `apps_zakat/web-vue/src/modules/hr/{menu.ts,routes.ts}`, daftarkan `hrRoutes` di `apps_zakat/web-vue/src/router/index.ts`, dan tambahkan `'hr': 'HR / Kepegawaian'` di `apps_zakat/web-vue/src/modules/appadmin/views/role-menu/RoleMenuView.vue`.

---

## 6. Keamanan (Checklist A1–F11)

| Kode | Kontrol Wajib pada Implementasi Baru |
|---|---|
| **A1 & A2** | Setiap route BFF di `apps_zakat/bff-api/app/modules/hr/{master,parameter}.py` wajib memakai `Depends(require_menu(menu_key, action))` dengan `action` akurat (`view`, `detail`, `tambah`, `edit`, `hapus`). Tidak ada route tanpa `require_menu`. |
| **A3, A4, A11** | Master HR bersifat global (tanpa `branchcode`), namun setiap lookup karyawan/user hanya menampilkan field minimal (tanpa PII sensitif) dan tetap di balik `require_menu`. |
| **A5 & B5** | Identitas aktor (`created_by`/`updated_by`/audit) **selalu** diambil BFF via `session_user_id(request)` / `session_json(..., branch_field=None)` dan divalidasi di `api-python` dengan `require_actor(...)` (tanpa fallback `'SYSTEM'`). |
| **A7 & B11** | BFF hanya menghubungi `api-python` via `get_api_python` / `post_api_python` / `internal_client()` (`X-Internal-Token`). Middleware `internal_auth` di `api-python` tetap aktif untuk seluruh `/api/hr/*`. |
| **A8, A9, A12** | **Upload & Download Job Desk**: (1) BFF wajib memakai `read_upload(file, allowed_ext=JOBDESK_EXT)` dengan batas ukuran `UPLOAD_MAX_BYTES`, validasi ekstensi `.doc`/`.docx`/`.pdf`, MIME, dan magic bytes (`\xd0\xcf\x11\xe0`, `PK\x03\x04`, `%PDF-`); (2) Path parameter `{work_unit_id}`/`{position_id}` di-encode dengan `seg()` (`quote(..., safe="")`) dan divalidasi regex `^[A-Za-z0-9_-]{1,50}$`; (3) Di `api-python`, nama file di-generate server-side (bukan dari `file.filename` client) dan hasil `Path.resolve()` dicek `is_relative_to(JOBDESK_REPO_DIR.resolve())` sebelum baca/tulis untuk menutup celah *path traversal*; (4) Header download memakai `Content-Disposition: attachment` dan `X-Content-Type-Options: nosniff`. |
| **B1 & B2** | Seluruh query asyncpg wajib memakai placeholder `$1`, `$2`, ... dan `CAST(...)` (tanpa `::` dan tanpa interpolasi string). `ORDER BY` hanya memakai kolom konstan/whitelist. |
| **B4 & F7** | Error SQL/filesystem ditangani lewat `safe_error(e)` — dilarang mengembalikan `str(e)`, traceback, atau path disk server ke client. |
| **B6** | Master/parameter HR tidak melakukan mutasi saldo/jurnal GL, sehingga tidak memakai jalur `otorisasi` finansial; mutasi tetap atomik dalam `conn.transaction()` (B15). |
| **C3 & C7** | **Guard Pemetaan Login Karyawan (`fLoginCorpAssign`)**: (1) Tolak `403 FORBIDDEN_SELF_CHANGE` bila actor mencoba membuat/mengubah/menghapus pemetaan untuk `user_id` dirinya sendiri (`_is_self`); (2) Bila O2 mengizinkan role non-`ADM`, non-`ADM` **dilarang** mengubah/menghapus pemetaan milik user yang memiliki role `ADM`; (3) Validasi di server bahwa target `user_id` ada dan aktif di `isf_auth.users` / `enterprise.userapp`, serta `employee_id` ada dan aktif (`isactive = 'T'`) di `personalia.employee`; (4) Semua mutasi dicatat ke `isf_auth.audit_log`. |
| **D1–D4** | Frontend tidak memakai `v-html` pada nama unit/jabatan/file, tidak menyimpan PII di `localStorage`, dan hanya memanggil BFF melalui `shared/api/client.ts`. |
| **E1–E3, F1–F11** | Tidak ada password/DSN/token yang dicatat di log, script `testing/*.sh`, maupun dokumen. `audit.log` hanya mencatat metadata (`target_user_id`, `employee_id`, `work_unit_id`, `position_id`, `symbol`, `menu_key`, `action`) — **dilarang** mencatat PII (`individu.*`, password, atau isi file). |

---

## 7. Keputusan Terbuka (Menunggu Konfirmasi User)

| # | Topik | Opsi | Rekomendasi & Alasan |
|---|---|---|---|
| **O1** | Penempatan & model **Pemetaan Login Karyawan** (`fLoginCorpAssign`) | **A)** Pertahankan halaman khusus di domain `hr` (`/hr/master/login-mappings`) membaca/menulis `personalia.logincorporate` yang divalidasi ke `isf_auth.users` & `personalia.employee` (+ guard C3/C7)<br>**B)** Gabungkan ke menu **Manajemen User** (`appadmin/users`: tambah field opsional `employee_id` di form User, tetap sinkron ke `personalia.logincorporate`)<br>**C)** Hybrid: kelola di `appadmin/users` (oleh `ADM`) + halaman read-only di `hr` (untuk `GA`/`SPVGA`) | **Opsi B (atau C jika HR butuh melihat status pemetaan)**. Alasan: identitas `login` di `isf_auth.users` adalah wewenang admin user (`appadmin`), dan di dev `logincorporate` hanya berisi 2 row yatim. Menaruhnya di `appadmin/users` mencegah duplikasi UI admin akun sambil tetap menjaga tabel `personalia.logincorporate` siap dipakai saat modul cuti/absensi/PA dimigrasi. |
| **O2** | Pembatasan **Role** untuk Pemetaan Login Karyawan & Assignment Jabatan | **A)** Pemetaan Login hanya `ADM` penuh (+ `SPVADM` view-only jika terpisah di `hr`); Assignment Jabatan (`work-unit-position`) `ADM` penuh, `GA;SPVGA;SPVADM` view-only (sesuai `personalia.mnu`)<br>**B)** Buka juga edit pemetaan login & assignment jabatan untuk `GA`/`SPVGA` | **Opsi A**. Di legacy, kosongnya `AllowedGroups` di `fPeragaanLogin`/`fLoginCorpAssign` & `pMnuQPosUnitKerja.mnu` adalah celah keamanan. Membatasi mutasi ke `ADM` (konsisten dengan `Bidang Kerja` & `Level Jabatan` di `personalia.mnu`) mencegah eskalasi identitas karyawan oleh staf non-admin. |
| **O3** | Penyimpanan & format **File Job Desk** (`Position` & `WorkUnitPosition`) | **A)** File disk di direktori terkonfigurasi `JOBDESK_REPO_DIR` (bind volume container), izinkan `.doc`, `.docx`, `.pdf` (max 10 MB via `read_upload`), simpan nama file di kolom eksisting<br>**B)** Simpan sebagai `BYTEA` di tabel baru DB / object storage S3 | **Opsi A**. Konsisten dengan kolom `jobdescription`/`jobdeskfile` eksisting (tidak perlu ubah tipe kolom legacy) dan mendukung `.docx`/`.pdf` modern di samping `.doc` legacy. |
| **O4** | Mekanisme **Nonaktif vs Hapus** pada `WorkUnit` & `Position` | **A)** Tetap pakai **Aktifkan / Nonaktifkan** (`Status = 'A'/'N'` + `NonactiveDate`), dan blokir (409) nonaktif jika masih ada child unit aktif atau employee aktif (`isactive='T'`)<br>**B)** Nonaktifkan langsung tanpa cek employee aktif (sesuai legacy) | **Opsi A**. Mencegah unit kerja atau jabatan yang masih menaungi karyawan aktif atau sub-unit aktif tiba-tiba nonaktif sehingga lookup penempatan rusak. |
| **O5** | Eksposur **Domain `hr`** di Domain Rail (`web-vue`) | **A)** Daftarkan domain baru `hr` (`HR & Kepegawaian`) langsung di `AppDomainRail` (`domains.ts`, tampil bagi role yang punya minimal 1 menu `hr.*`)<br>**B)** Sementara titipkan di `generalaffair` sebelum pindah ke `hr` | **Opsi A** (sesuai arahan arsitektur domain `hr`). Karena `AppDomainRail` memfilter `visibleDomains` berdasar `auth.hasMenu()`, user tanpa izin `hr.*` tidak akan melihat domain kosong. |
| **O6** | Format **Jam Kerja** (`BEGINTIME`/`ENDTIME`) | **A)** UI input `<input type="time">` (`HH:MM`), validasi ketat, konversi/simpan sebagai `HH.MM` di `parameterglobal` agar kompatibel 100% dengan parser legacy `.split('.')`<br>**B)** Simpan langsung format standar `HH:MM` (update 2 row existing `'08.00'`/`'17.00'` saat migrasi) | **Opsi A** selama ada kemungkinan coexist atau referensi format legacy, atau **Opsi B** jika seluruh modul Kehadiran baru nanti hanya membaca `HH:MM`. (Mudah di-support di service dengan normalisasi `:` ↔ `.`). |
| **O7** | Kebijakan **`SyncWorkUnitPosition`** (cartesian matrix `Organization.py`) | **A)** **Tidak** dipakai (assignment manual eksplisit per pasangan `WorkUnit × Position`, sesuai kondisi kode legacy yang di-comment out)<br>**B)** Sediakan tombol "Sinkronisasi Semua Kombinasi" | **Opsi A**. Di DB dev hanya ada 9 pasangan `workunitposition` valid dari 28×2=56 kemungkinan; auto-cartesian akan membanjiri tabel dengan pasangan yang tidak relevan secara struktur organisasi. |
