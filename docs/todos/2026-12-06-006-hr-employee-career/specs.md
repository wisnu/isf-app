# Specs: Data Karyawan, Karier, Pelatihan & Prestasi (`hr`)

- **Portal**: Zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
- **Domain**: `hr` (**Domain BARU** — terpisah dari `generalaffair`)
- **Tipe**: Master / CRUD + Otorisasi Maker-Checker (`HR001`/`HR002`) + Sub-history + Laporan & Export
- **Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/karyawan/*`, `dialogs/Laporan/fDaftarKaryawan.*`, `script_modules/Personal.py`, `scripts/{Pelatihan,KartuKaryawan}.py`, `personalia.mdt`)
- **Tanggal**: 2026-12-06

---

## 1. Konteks

Memigrasikan modul pengelolaan **Data Karyawan, Karier, Pelatihan & Prestasi** dari aplikasi desktop legacy Personalia ke domain baru `hr` pada portal Zakat (`apps_zakat/`):
1. **Master Karyawan & Profil Lengkap**: Peragaan daftar karyawan, tambah karyawan baru (otorisasi `HR001`), ubah data karyawan & child profile — keluarga, pendidikan formal/nonformal, pengalaman kerja/organisasi, seminar, serta foto profil/TTD/paraf (otorisasi `HR002`), aktivasi/non-aktivasi status kerja, dan detail profil karyawan.
2. **Riwayat Karier, Grade & Kontrak**: Penempatan/mutasi unit kerja & jabatan (`careerhistory`), perubahan grade (`rankhistory`), serta kontrak kerja (`contracthistory`).
3. **Pelatihan & Prestasi**: Pencatatan pelatihan karyawan (`employeetraining`) beserta cetak kartu pelatihan, serta prestasi/penghargaan (`achievement`).
4. **Laporan Daftar Karyawan**: Inquiry daftar karyawan berfilter Unit Kerja dan Status Karyawan dengan export `.xlsx` via `report-api`.

Implementasi baru wajib menutup celah keamanan kritis pada legacy (akses PII seluruh karyawan oleh role `STAFF`, OQL/SQL injection, menu `Aktifkan` tanpa `AllowedGroups`, validasi bisnis hanya di client, serta export tanpa sanitasi formula).

---

## 2. Batas Domain & Ketergantungan Lintas Modul

- **Domain baru `hr`**: Memerlukan penambahan `DomainId = 'hr'` di `apps_zakat/web-vue/src/shared/constants/domains.ts`, `hrMenu` di `modules/hr/menu.ts`, `hrRoutes` di `modules/hr/routes.ts`, serta registrasi router `hr` di `api-python`, `bff-api`, dan `report-api`.
- **Shared Table `personalia.individu`**:
  - Dipakai bersama oleh modul `generalaffair/external_relations` (Grup 2: `regionrepresentation`, `externalcontact`) dan `fundraising/account_manager` (`personalia.employee` JOIN `personalia.individu`).
  - Modul `hr` **wajib** memakai proyeksi kolom eksplisit pada `individu` (dilarang `SELECT *`) dan **dilarang** menghapus baris `individu` (atau menonaktifkan `individu` jika masih dipakai relasi aktif Grup 2, atau gunakan guard referensi silang).
- **Batas Grup Lain**: Tab Absensi, PA, PPK, Target Pencapaian, Gaji, dan Cuti pada dialog detail legacy (`fViewPersonalEmployee2`) dikelola grup lain. Pada Grup 5, endpoint detail karyawan hanya menyajikan data dalam cakupan Grup 5 (profil, keluarga, pendidikan, riwayat kerja/organisasi, seminar, karier, grade, kontrak, pelatihan, prestasi, aktivasi).

---

## 3. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/hr/views/*"] -->|GET/POST/PUT/DELETE<br/>shared/api/client.ts| BFF["bff-api (:7000)<br/>require_menu + resolve_branch<br/>PII policy + audit_log (no PII)"]
  BFF -->|internal_client + X-Internal-Token| API["api-python (:8000)<br/>modules/hr/*"]
  BFF -->|stream_report_export / get_report_api| RPT["report-api (:8010)<br/>modules/hr/report"]
  API --> DB[("mziss_laz<br/>personalia.employee & individu<br/>career/rank/contract/active history<br/>family/education/experience<br/>training/achievement<br/>otorisasi.submission")]
  RPT --> DWH[("mziss_laz<br/>dwh.v_hr_employee_list")]
  BFF --> AUTH[("isf_auth_zakat<br/>role_menu_permission<br/>audit_log")]
```

```mermaid
sequenceDiagram
  actor User as HR Staff / SPVGA / STAFF
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz

  User->>Vue: Buka Daftar / Detail Karyawan
  Vue->>BFF: GET /api/hr/employees
  BFF->>BFF: require_menu("hr.employees", "view") + resolve_branch + PII role tier
  BFF->>API: GET /api/hr/employees?scope_branch=...&viewer_emp_id=...&pii_tier=...
  API->>DB: SELECT kolom eksplisit FROM employee JOIN individu ...
  DB-->>API: rows (masked sesuai pii_tier)
  API-->>BFF: {rows, pagination}
  BFF-->>Vue: 200 OK

  User->>Vue: Tambah / Ubah Karyawan → Simpan
  Vue->>BFF: POST /api/hr/employees (atau PUT /api/hr/employees/{id})
  BFF->>BFF: require_menu("hr.employees", "tambah|edit") + resolve_branch + session_user_id
  BFF->>API: POST /api/finance/monitoring/authorization/save-and-submit/ (entity hr_employee)
  API->>DB: Hold guard + INSERT otorisasi.submission (PENDING)
  DB-->>API: submission_id
  BFF->>BFF: AuditWriter.log(metadata ID saja, tanpa PII)
  BFF-->>Vue: 200 {submission_id, status: "PENDING"}
```

---

## 4. Menu Key & Permission

Registry di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, route di `modules/hr/routes.ts`, dan seed di `infra/db/migrations/seed/seed-menu-hr-employee-career.sql` (**zakat-only**).

| `menu_key` | Label | `group_label` | `route_path` | `sort_order` | Roles & Aksi (lihat D2) |
|---|---|---|---|---|---|
| `hr.employees` | Data Karyawan | `Karyawan` | `/hr/employees` | 1101 | `ADM`/`ADMIN`/`GA`/`SPVGA`: `view,tambah,edit,hapus`; `MGR`/`GM`/`DIR`/`STAFF`: `view` (terbatas sesuai tier PII) |
| `hr.placements` | Penempatan Karyawan | `Karyawan` | `/hr/placements` | 1102 | `ADM`/`ADMIN`/`GA`/`SPVGA`: `view,tambah,edit,hapus` |
| `hr.trainings` | Pelatihan Karyawan | `Karyawan` | `/hr/trainings` | 1103 | `ADM`/`ADMIN`/`GA`/`SPVGA`: `view,tambah,edit,hapus` |
| `hr.achievements` | Prestasi Karyawan | `Karyawan` | `/hr/achievements` | 1104 | `ADM`/`ADMIN`/`GA`/`SPVGA`: `view,tambah,edit,hapus` |
| `hr.report.employee-list` | Laporan Daftar Karyawan | `Laporan HR` | `/hr/reports/employee-list` | 1105 | `ADM`/`ADMIN`/`GA`/`SPVGA`: `view` |
| `hr.approval.employee` | *(Izin approver, tanpa route)* | `Otorisasi` | `—` | 1106 | `SPVGA`, `ADM`/`ADMIN`: `view,edit` (jika D1 = Opsi A otorisasi) |

> **Catatan**: `MnuPersonalEmployee` pada legacy memberi `Aktifkan..` tanpa `AllowedGroups`; di `isf-app`, aktivasi/non-aktivasi dikunci eksplisit ke `require_menu("hr.employees", "edit")` (`ADM`/`ADMIN`/`GA`/`SPVGA`).

---

## 5. Endpoint Contract

Semua field JSON memakai **English snake_case** dengan envelope `{ "data": ..., "meta": { "request_id": "..." } }` atau `{ "error": { "code": "...", "message": "..." }, "meta": ... }`. Prefix BFF = `/api/hr`; prefix `api-python` = `/hr` (ditambah `/api` di `main.py`); prefix `report-api` = `/hr/report` (ditambah `/api` di `main.py`).

### 5.1 Karyawan & Profil (`hr.employees`)

| Method | Path | Auth BFF (`require_menu`) | Request Query / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/employees` | `view` | `search?`, `work_unit_id?`, `position_id?`, `employment_status?`, `is_active?` (`T`\|`F`), `branch?`, `page=1`, `page_size=25` (≤200) | `{rows: [{employee_id, full_name, initial_name, gender, work_unit_id, work_unit_name, position_id, position_name, rank, employment_status, entry_date, is_active, branch_code}], pagination}` — tanpa NIK/rekening/gaji di list! Dibatasi `scope_branch` & `pii_tier` (self/bawahan untuk non-HR). |
| GET | `/employees/{employee_id}` | `view` | — | Profil lengkap karyawan + child arrays (`families`, `formal_educations`, `nonformal_educations`, `work_experiences`, `organization_experiences`, `training_seminars`, `career_histories`, `rank_histories`, `contract_histories`, `active_histories`, `trainings`, `achievements`). Kolom sensitif (`identity_number`, `account_no`, `basic_salary`, `personal_phone`, `personal_email`, `address_*`, `families`) disaring/di-mask sesuai `pii_tier` & `scope_branch` (404 jika di luar scope). |
| POST | `/employees` | `tambah` | Payload lengkap data karyawan, individu & array child (`families`, `formal_educations`, `nonformal_educations`, `work_experiences`, `organization_experiences`, `training_seminars`) | Jika D1=Opsi A: submit ke `save-and-submit` (`entity_type='hr_employee'`, `action='create'`) → 200 `{submission_id, status:'PENDING'}`; jika D1=Opsi B: TX insert ke `individu`, `employee`, `careerhistory`, `rankhistory`, child → 201 `{employee_id}`. |
| PUT | `/employees/{employee_id}` | `edit` | Payload ubah data pribadi, kontak, kepegawaian non-karier, & child arrays | Jika D1=Opsi A: submit ke `save-and-submit` (`entity_type='hr_employee'`, `action='edit'`) dengan hold guard; tolak jika `is_active='F'` (409). |
| POST | `/employees/{employee_id}/photos` | `edit` | Multipart (`photo_type`: `profile`\|`signature`\|`initial_paraf`, `file` JPEG/PNG max 2 MB via `read_upload`) | Simpan file aman (UUID/hash atau `{employee_id}_{type}.jpg` tervalidasi magic bytes, tanpa path traversal) dan update `photo1`/`photo2`/`photo3`. |
| GET | `/employees/{employee_id}/photos/{photo_type}` | `view` | — | Stream gambar dengan cek `scope_branch` & `pii_tier` (hanya `ADM`/`GA`/`SPVGA` atau pemilik; untuk `signature`/`initial_paraf` hanya HR + pemilik). |
| POST | `/employees/{employee_id}/activate` | `edit` | `{effective_date, description?}` | TX: `employee.isactive='T'`, reset `nonactivedate`/`nonactivedescription`, update `individu.individustatus='A'`, insert `employeeactivehistory(activestatus='T')`; tolak 409 jika sudah aktif. |
| POST | `/employees/{employee_id}/deactivate` | `edit` | `{effective_date, description}` (`description` wajib) | TX: `employee.isactive='F'`, set `nonactivedate`/`nonactivedescription`, update `individu.individustatus='N'` (hanya jika tidak merusak relasi eksternal aktif, lihat §7), insert `employeeactivehistory(activestatus='F')`; tolak 409 jika sudah non-aktif. |
| GET | `/employees/check-availability` | `tambah` | `employee_id` (atau `attendance_id`) | `{available: bool}` — untuk validasi unik NIP/kode absensi saat form create. |

### 5.2 Penempatan / Karier, Grade & Kontrak (`hr.placements` & `hr.employees`)

| Method | Path | Auth BFF | Request / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/placements` | `hr.placements` (`view`) | `employee_id?`, `search?`, `page=1`, `page_size=25` | Daftar riwayat penempatan (`careerhistory` join `employee`, `individu`, `workunit`, `position`). |
| POST | `/employees/{employee_id}/placements` | `hr.placements` (`tambah`) | `{work_unit_id, position_id, effective_date}` | Validasi server: karyawan harus aktif, kombinasi `(work_unit_id, position_id)` ada di `workunitposition`, berubah dari penempatan aktif saat ini, dan `effective_date > last_effective_date`. TX: insert `careerhistory` + update `employee.{careerhistoryid, workunitid, positionid}`. |
| PUT | `/placements/{career_history_id}` | `hr.placements` (`edit`) | `{effective_date}` | Update `careerhistory.effectivedate` (validasi tetap lebih baru dari entri sebelumnya jika bukan entri pertama). |
| DELETE | `/placements/{career_history_id}` | `hr.placements` (`hapus`) | — | Tolak 409 `ACTIVE_PLACEMENT` di server bila `career_history_id == employee.careerhistoryid` aktif; else delete. |
| GET | `/employees/{employee_id}/grades` | `hr.employees` (`view`) | — | Riwayat grade (`rankhistory`) karyawan. |
| POST | `/employees/{employee_id}/grades` | `hr.employees` (`edit`) | `{rank, effective_date}` | Validasi karyawan aktif & `rank` berubah dari `employee.rank` saat ini. TX: insert `rankhistory` + update `employee.{rankhistoryid, rank}`. |
| PUT | `/grades/{rank_history_id}` | `hr.employees` (`edit`) | `{effective_date}` | Update `rankhistory.rankeffectivedate`. |
| DELETE | `/grades/{rank_history_id}` | `hr.employees` (`hapus`) | — | Tolak 409 `ACTIVE_GRADE` di server bila `rank_history_id == employee.rankhistoryid` aktif; else delete. |
| GET | `/employees/{employee_id}/contracts` | `hr.employees` (`view`) | — | Daftar `contracthistory` milik karyawan. |
| POST | `/employees/{employee_id}/contracts` | `hr.employees` (`edit`) | `{contract_no, start_date, end_date, description?}` | Validasi server: karyawan aktif, `employeestatus == 'K'` (Kontrak), `end_date >= start_date`, `contract_no` unik (409 jika duplikat). |

### 5.3 Pelatihan & Prestasi (`hr.trainings`, `hr.achievements`)

| Method | Path | Auth BFF | Request / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/trainings` | `hr.trainings` (`view`) | `employee_id?`, `search?`, `date_from?`, `date_to?`, `page=1`, `page_size=25` | Join `training` (`WHERE trainingtype = 'E'`) + `employeetraining` + `employee` + `individu`. |
| POST | `/trainings` | `hr.trainings` (`tambah`) | `{employee_id, start_date, end_date, location, topic, cost_amount, certificate?, institution}` | Validasi karyawan aktif & `end_date >= start_date`. TX: insert `training(trainingtype='E')` + `employeetraining`. |
| PUT | `/trainings/{training_id}` | `hr.trainings` (`edit`) | `{start_date, end_date, location, topic, cost_amount, certificate?, institution}` | Update `training` + `employeetraining` (`WHERE trainingtype='E'`). |
| DELETE | `/trainings/{training_id}` | `hr.trainings` (`hapus`) | — | TX: delete `employeetraining` + `training` (`WHERE trainingtype='E'`). |
| GET | `/achievements` | `hr.achievements` (`view`) | `employee_id?`, `search?`, `page=1`, `page_size=25` | Daftar `achievement` join `employee` + `individu`. |
| POST | `/achievements` | `hr.achievements` (`tambah`) | `{employee_id, achievement_name, achievement_date, institution}` | Validasi karyawan aktif; insert `achievement`. |
| PUT | `/achievements/{achievement_id}` | `hr.achievements` (`edit`) | `{achievement_name, achievement_date, institution}` | Update `achievement`. |
| DELETE | `/achievements/{achievement_id}` | `hr.achievements` (`hapus`) | — | Delete `achievement`. |

### 5.4 Lookup & Laporan (`hr.report.employee-list`)

| Method | Path | Auth BFF | Request / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/lookups/work-units` | Login + any HR menu (`view`) | `search?` | Daftar `personalia.workunit` (`status='A'` atau semua jika historis). |
| GET | `/lookups/work-unit-positions` | Login + any HR menu (`view`) | `work_unit_id?` | Kombinasi valid `workunitposition` join `workunit` & `position`. |
| GET | `/lookups/supervisors` | Login + `hr.employees` (`tambah`/`edit`) | `search?` | Karyawan aktif (`employee_id`, `full_name`, `work_unit_name`, `position_name`) — tanpa PII sensitif; ter-scope cabang. |
| GET | `/report/employee-list` | `hr.report.employee-list` (`view`) | `work_unit_id?`, `employment_status?`, `is_active?`, `branch?`, `page=1`, `page_size=25` | Proxy ke `report-api` baca `dwh.v_hr_employee_list` (dilarang auto-fetch saat mount di UI). |
| GET | `/report/employee-list/export.xlsx` | `hr.report.employee-list` (`view`) | `work_unit_id?`, `employment_status?`, `is_active?`, `branch?` | Stream `.xlsx` dari `report-api` memakai `safe_cell()` pada seluruh sel teks. |
| GET | `/employees/{employee_id}/training-card/export.xlsx` | `hr.trainings` (`view`) atau `hr.employees` (`view`) | — | Pengganti cetak RTF `kartupelatihan.doc` (lihat D6). |

---

## 6. Database & DWH View

### 6.1 Tabel Bisnis (`mziss_laz`)
Tidak ada pembuatan tabel transaksi baru bila D3/D4 memakai tabel `personalia.*` yang sudah ada. Semua query wajib memakai **`CAST(x AS type)`** (bukan `::`) dan parameter asyncpg `$1..$n`.

**Discriminators (hardcoded di `service.py` / `repo.py`, bukan dari input user)**:
- `personalia.education.educationtype = 'F'` (`formaleducation`) vs `'N'` (`nonformaleducation`)
- `personalia.training.trainingtype = 'E'` (`employeetraining`) vs `'S'` (`trainingseminar`)
- `personalia.employee.isactive IN ('T', 'F')`
- `personalia.employee.employeestatus IN ('T', 'K', 'M', 'S')`
- `personalia.individu.individustatus IN ('A', 'N')`
- `personalia.employeeactivehistory.activestatus IN ('T', 'F')`

**Anomali & Guard ID**:
- `personalia.id_gen` tertinggal di beberapa tabel (`INDIVIDU=48` vs `MAX=55`, `CAREERHISTORY=86` vs `MAX=204`, `RANKHISTORY=69` vs `MAX=123`, `ACHIEVEMENT=11` vs `MAX=14`, `FAMILY=147` vs `MAX=148`). Lihat **Keputusan D4**.
- Query `personalia.formaleducation` & `personalia.employeetraining` harus toleran terhadap 3 baris orphan `formaleducation` (tanpa parent di `education`) dan 5 baris orphan `employeetraining` (tanpa parent di `training`) saat membaca data legacy (atau dibersihkan pada tahap data hygiene — lihat D5).

### 6.2 DWH View (`infra/db/migrations/dwh/v_hr_employee_list.sql`)
View baru `dwh.v_hr_employee_list` memproyeksikan kolom non-rahasia untuk laporan daftar karyawan (parity `fDaftarKaryawan` tanpa `basic_salary`, `identity_number`, `account_no`):
- `employee_id`, `full_name` (`i.individuname`), `gender` (`i.gender`), `mobile_phone` (`i.mobilenumberpersonal`), `rank` (`e.rank`), `address_street`, `address_kelurahan`, `address_kecamatan`, `address_city`, `work_unit_id`, `work_unit_name`, `position_id`, `position_name`, `employment_status`, `is_active`, `entry_date` (`CAST(e.employeeentrydate AS DATE)`), `individu_status`, `branch_code` (`i.branchcode`).

---

## 7. Keamanan (Checklist A1–F11)

Rujukan: `.agents/skills/nuwis-skill-security-review/SKILL.md`.

| Checklist | Risiko / Skenario | Kontrol Wajib pada Implementasi `hr` |
|---|---|---|
| **A1, A2, A6** | Endpoint terbuka atau eskalasi aksi (terutama `Aktifkan..` legacy tanpa `AllowedGroups`) | Seluruh route di `apps_zakat/bff-api/app/modules/hr/*.py` wajib memakai `Depends(require_menu(menu_key, action))` (`GET`→`view`, `POST`→`tambah`, `PUT`→`edit`, `DELETE`→`hapus`). Route `activate`/`deactivate`/`photos` wajib `action="edit"`. |
| **A3, A4, A11, B3** | User cabang tertentu membaca/mengubah karyawan cabang lain (`IDOR` / `branch_bypass`) | Terapkan `resolve_branch(request, requested)` untuk tulis & `branch_scope(request)` untuk seluruh list, by-id, sub-resource (`placements`, `grades`, `contracts`, `trainings`, `achievements`), lookup supervisor, laporan, dan export. `api-python` menerima `scope_branch: ScopeBranch` dan menerapkan `add_branch_filter(..., "i.branchcode", scope_branch)` sehingga karyawan lintas cabang mengembalikan `404`. *(Lihat Keputusan D3).* |
| **A5, B5** | Pemalsuan maker/actor | `session_user_id(request)` / `session_json()` menimpa field pelaku (`inputer_id`, `user_id`); `api-python` memvalidasi dengan `require_actor(...)` (tidak fallback ke `'SYSTEM'`). |
| **A7, A8, A9, A10, A12** | Unsafe upload foto, SSRF, path traversal, CSRF | Upload foto profil/TTD/paraf wajib via `read_upload(file, allowed_ext={".jpg", ".jpeg", ".png"}, max_bytes=2*1024*1024)` + validasi magic bytes JPEG/PNG. Nama file disimpan di direktori repo terkontrol (tanpa karakter `..`/`/` dari client); `path param` string (`employee_id`) di-`quote(x, safe="")` saat diteruskan ke URL internal. |
| **B1, B2** | SQL/OQL Injection pada search & filter | Seluruh nilai input masuk lewat parameter asyncpg `$1..$n`; karakter `%` & `_` pada `ILIKE` di-escape; `ORDER BY` memakai whitelist dict konstan. |
| **B4, F7** | Kebocoran stacktrace/SQL/path file | Semua exception DB/IO di `router.py` melewati `safe_error(e)` / handler global. |
| **B6–B9, B13, B15, B17** | Bypass otorisasi `HR001`/`HR002` atau race condition mutasi status/penempatan | Jika **D1 = Opsi A**: `POST`/`PUT /employees` diarahkan ke `save-and-submit` dengan `_ENTITY_MENU` + `_ENTITY_APPROVER_MENU` (`hr.approval.employee`, `SPVGA`), hold guard (`PENDING`/`PROCESSING`), larangan maker=checker, dan re-validasi server di dispatcher. Mutasi multi-tabel (`individu` + `employee` + `careerhistory` + `rankhistory`, `training` + `employeetraining`, `activate`/`deactivate`) wajib dalam `async with conn.transaction()` + `FOR UPDATE`. |
| **B10, B16, F8** | Excel Formula Injection & kelebihan kolom PII di export | Seluruh sel teks di `report-api/app/modules/hr/export.py` (nama, alamat, unit kerja, materi pelatihan, sertifikat) wajib dibungkus `safe_cell()`. Export Daftar Karyawan **dilarang** menyertakan `identity_number` (KTP), `account_no` (rekening), atau `basic_salary` (gaji pokok). |
| **B14 / Shared `individu`** | Mutasi/non-aktivasi `individu` merusak data Grup 2 (`externalcontact`/`regionrepresentation`) | Modul `hr` tidak menyediakan endpoint hard-delete `individu`/`employee`. Pada `deactivate`, cek apakah `individuid` juga terhubung ke `regionrepresentation`/`externalcontact` sebelum mengubah `individu.individustatus='N'` (atau hanya ubah `employee.isactive='F'` bila masih punya peran eksternal aktif). |
| **D1–D4** | XSS / bypass BFF | Vue dilarang memakai `v-html` atau fetch langsung ke `:8000`/`:8010`; seluruh request melalui `shared/api/client.ts` ke BFF. |
| **E1–E6, F1–F6, F9–F11** | **Kontrol Akses PII Karyawan (`STAFF` vs atasan vs HR) & Sanitasi Log/Audit** | **1. Kontrol Akses PII per Role**: User non-HR (`STAFF`) hanya boleh mengakses profil dirinya sendiri (pemetaan `user_id` ↔ `employee_id`, bukan filter UI saja); `MGR`/`GM`/`DIR` hanya diri + bawahan langsung (`supervisor_id = viewer_emp_id`), serta **sembunyikan/mask** field sangat sensitif (`identity_number`, `account_no`, `basic_salary`, foto TTD/paraf, data keluarga) bila bukan pemilik/HR (`ADM`/`ADMIN`/`GA`/`SPVGA`). **2. Proyeksi Eksplisit**: Dilarang `SELECT *` pada `personalia.individu` & `employee`. **3. Audit & Log Bebas PII**: `AuditWriter.log` dan `logger.*` **hanya mencatat metadata** (`employee_id`, `training_id`, `achievement_id`, `menu_key`, `action`) — dilarang mencatat nama, NIK, no. HP, alamat, email, rekening, atau gaji ke `isf_auth.audit_log` maupun stdout. **4. URL/Client Storage**: Dilarang mengirim NIK/NIP/PII sensitif di query string URL yang tak perlu atau menyimpannya di `localStorage`/`sessionStorage`. |

---

## 8. Frontend (`web-vue`)

- Struktur di `apps_zakat/web-vue/src/modules/hr/`:
  - `views/EmployeeListView.vue` (tabel karyawan + filter pencarian + aksi tambah/detail/ubah/penempatan/grade/kontrak/aktivasi sesuai `auth.hasMenu`)
  - `views/EmployeeFormView.vue` (6 tab: Data Pribadi & Kepegawaian, Keluarga, Pendidikan Formal/Nonformal, Riwayat Kerja/Organisasi, Training & Seminar, Foto Profil/TTD/Paraf)
  - `views/EmployeeDetailView.vue` (profil read-only + tab Karier, Grade, Kontrak, Pelatihan, Prestasi, Riwayat Aktivasi + tombol sub-aksi)
  - `views/PlacementListView.vue`, `views/TrainingListView.vue`, `views/AchievementListView.vue`, `views/EmployeeReportView.vue` (report: fetch hanya saat klik **Tampilkan**!)
  - `components/`: `PlacementModal.vue`, `GradeModal.vue`, `ContractModal.vue`, `ActivationModal.vue`, `TrainingModal.vue`, `AchievementModal.vue`.
- Kepatuhan `nuwis-skill-vue-isf`: `<script setup lang="ts">`, `TablePagination` di atas tabel (default 25 baris), `DateField.vue` + `dmy()`, `shared/api/client.ts`, `v-if="auth.hasMenu(...)"`, konfirmasi aksi via `Modal`, tanpa `v-html`/`console.log`, patuh theme tokens (`node scripts/codemod-visual-tokens.mjs --check`).

---

## 9. Keputusan Terbuka (Butuh Konfirmasi Sebelum Fase B)

1. **D1 — Otorisasi Maker-Checker Tambah/Ubah Karyawan (`HR001`/`HR002`)**:
   - *Opsi A (Rekomendasi, parity legacy)*: Tambah & ubah data karyawan (`fAddPersonalEmployee`/`fEditPersonalEmlpoyee`) masuk alur `otorisasi` `save-and-submit` (`entity_type='hr_employee'`, approver `SPVGA` via `hr.approval.employee`), sedangkan penempatan, grade, kontrak, pelatihan, prestasi, dan aktivasi/non-aktivasi tetap tulis langsung (dengan audit metadata & role check).
   - *Opsi B*: Seluruh CRUD karyawan tulis langsung ke DB tanpa antrean `otorisasi`, dilindungi `require_menu('hr.employees', 'tambah'/'edit')`.
2. **D2 — Penambahan Role `MGR`, `GM`, `DIR`, `STAFF` & Granularitas Menu/PII**:
   - *Opsi A (Rekomendasi)*: Tambahkan role `STAFF`, `MGR`, `GM`, `DIR` ke `enterprise.peran` & `isf_auth` (atau tetapkan mekanisme pemetaan `user_id ↔ employee_id` pada `isf_auth` / `personalia.logincorporate`), dengan pembatasan keras di BFF/API: `STAFF` hanya baca profil sendiri (`self-service` view), `MGR`/`GM`/`DIR` baca diri + bawahan langsung (tanpa `basic_salary`, `identity_number`, `account_no` bawahan), sedangkan `ADM`/`ADMIN`/`GA`/`SPVGA` memiliki akses penuh sesuai izin menu.
   - *Opsi B*: Fase awal hanya buka modul HR untuk role yang sudah ada (`ADM`, `ADMIN`, `GA`, `SPVGA`) tanpa self-service `STAFF`/`MGR`/`GM`/`DIR` (menunda portal ESS karyawan ke fase terpisah).
3. **D3 — Scope Cabang Data Karyawan (`personalia.individu.branchcode`)**:
   - *Opsi A (Rekomendasi, aman multi-cabang)*: Terapkan `resolve_branch` & `branch_scope` menggunakan `personalia.individu.branchcode` untuk semua list, detail, sub-history, dan laporan (`branch_access='all'` seperti pusat SDM bisa lihat semua cabang; cabang `single` hanya lihat karyawan cabangnya).
   - *Opsi B*: Data HR bersifat terpusat/global lintas cabang (tanpa filter `branchcode`).
4. **D4 — Strategi ID Generation (`id_gen` vs `seq_*`)**:
   - *Opsi A (Rekomendasi, tanpa DDL)*: Gunakan `nextval('personalia.seq_*')` dengan sinkronisasi `GREATEST(..., COALESCE(MAX(pk),0))` atau `pg_advisory_xact_lock` + `COALESCE(MAX(pk), 0) + 1` pada transaksi (karena `personalia.id_gen` tertinggal pada `INDIVIDU`, `CAREERHISTORY`, `RANKHISTORY`, `ACHIEVEMENT`, `FAMILY` dan tidak mencatat `EMPLOYEEACTIVEHISTORY`).
   - *Opsi B*: Buat migration sinkronisasi `personalia.id_gen` dan `seq_*` sekaligus sebelum implementasi.
5. **D5 — Penanganan Anomali Data Legacy & Child Tabs**:
   - *Opsi A (Rekomendasi)*: Pertahankan toleransi baca untuk 3 baris orphan `formaleducation` & 5 baris orphan `employeetraining` di `mziss_laz_dev` (tampilkan dengan fallback label/NULL-safe), wajibkan `trainingvalue` disimpan sebagai numerik valid di validasi API meski kolom DB `varchar(20)`, dan izinkan hapus baris child (`family`, `education`, `experience`, `seminar`) pada form Edit (perbaikan atas keterbatasan legacy).
   - *Opsi B*: Buat script/migration pembersihan 8 baris orphan di dev & terapkan ketat `INNER JOIN`.
6. **D6 — Pengganti Fitur Cetak Kartu Karyawan & Kartu Pelatihan (`.doc` RTF Legacy)**:
   - *Opsi A (Rekomendasi)*: Sediakan export Excel (`.xlsx` via `report-api` + `safe_cell()`) untuk Kartu Pelatihan dan halaman/dialog print-ready HTML (browser print / PDF) di `web-vue` untuk Kartu Karyawan (menggantikan template RTF `.doc` legacy yang rentan injection & bergantung `win32com`).
   - *Opsi B*: Implementasikan generator PDF server-side di `report-api` atau tunda fitur cetak kartu ke iterasi berikutnya.
