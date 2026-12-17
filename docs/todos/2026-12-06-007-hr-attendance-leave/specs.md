# Specs: Kehadiran (Absensi) & Cuti Kerja (`hr`, Portal Zakat)

- **Portal**: Zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
- **Domain Baru**: `hr` (Sumber Daya Manusia / Kepegawaian)
- **Tipe**: Hybrid (Self-Service & HR CRUD + Import Excel + Workflow Approval/Aktivasi Cuti + Laporan Rekap)
- **Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/karyawan/{fAddAttendance,fEditAttendance,fImportAttendance,fPeragaanAttendance,fOffWorkNew,QryUnApprovedOffWork,fViewOffWork,QryApprovedOffWork,fAktifOffWork,QryHistoryOffWork,fLihatOffWork}`, `dialogs/parameter/{QryPlafondCuti,fAddPlafondCuti,fEditPlafondCuti,fGantiTahunCuti}`, `dialogs/Laporan/fLapRekapAbsensi`, `scripts/Kehadiran.py`, `script_modules/Cuti.py`, `personalia.mdt`)
- **Tanggal**: 2026-12-06

---

## 1. Konteks

Memigrasikan modul **Kehadiran (Absensi)** dan **Cuti Kerja** dari aplikasi desktop legacy Personalia ke domain **baru** `hr` di `apps_zakat` (`web-vue`, `bff-api`, `api-python`, `report-api`). Modul ini mencakup:
1. **Kehadiran**: absensi harian self-service karyawan (`clock-in` / `clock-out`), input/koreksi manual HRD, import file Excel dari mesin absensi, peragaan detail & rekap kehadiran (plus tunjangan kehadiran/lembur), serta laporan rekapitulasi absensi + export `.xlsx`.
2. **Cuti Kerja**: manajemen plafond cuti (tahunan 12 hari & cuti besar 25 hari per 5 tahun, sync karyawan baru, reset sisa tahun lalu, proses ganti tahun), pengajuan cuti 3 subtype (`OffWorkRegular`, `OffWorkMaternity`, `OffWorkPermit`), review/persetujuan atasan/HR, aktivasi cuti (pemotongan plafond atomik + auto-generate baris `personalia.attendance`), dan riwayat cuti.

Implementasi ini memperbaiki beberapa celah & bug kritis legacy: ketiadaan `AllowedGroups` pada absensi karyawan, absennya kontrol `maker != approver` pada cuti, tidak adanya filter cabang (`branchcode`), upload Excel tidak aman & tanpa validasi ukuran/signature, bug `UPDATE offworkplafond` tanpa `WHERE` di `fGantiTahunCuti`, bug duplicate alias `Tanpa_Keterangan` di `fLapRekapAbsensi`, hard-delete pengajuan cuti yang ditolak, serta tidak adanya `FOR UPDATE` saat memotong saldo cuti.

---

## 2. Batas Domain & Ketergantungan

- **Domain baru `hr`**: terpisah dari `generalaffair` (`apps_zakat/*/app/modules/generalaffair/`). Di `web-vue`, `hr` ditambahkan ke `DomainId` (`shared/constants/domains.ts`), `router/index.ts`, dan `shared/constants/menu-keys.ts` (`hr.*`).
- **Relasi user ↔ karyawan**: legacy memakai `personalia.logincorporate` (saat ini hanya **2 baris** di `mziss_laz_dev`). Untuk self-service (`STAFF` / atasan), BFF/API perlu resolusi `user_id` / `username` ke `personalia.employee.employeeid` (lihat Keputusan **O2**).
- **Parameter eksternal (dibaca read-only)**:
  - `personalia.parameterglobal`: `BEGINTIME`, `ENDTIME`, `KEHADIRAN`, `LEMBUR`, `Lembur1` (makan malam >20:00).
  - `personalia.attendancesymbols` (49 kode status absensi).
- **Isolasi portal**: seluruh migrasi SQL, DWH view, dan seed menu **hanya** untuk portal `zakat` (`mziss_laz[_dev]` dan `isf_auth_zakat[_dev]`), tidak diterapkan ke `wakaf`.

---

## 3. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/hr/views/*"] -->|GET/POST/PUT<br/>shared/api/client.ts| BFF["bff-api (:7000)<br/>require_menu + resolve_branch<br/>+ read_upload + actor/employee_ctx"]
  BFF -->|internal_client + X-Internal-Token| API["api-python (:8000)<br/>modules/hr/{attendance,leave}"]
  BFF -->|internal_client + stream_report_export| RPT["report-api (:8010)<br/>modules/hr/attendance_recap"]
  API --> DB[("mziss_laz<br/>personalia.{attendance,offwork*,<br/>offworkplafond,employee,individu}")]
  RPT --> DWH[("mziss_laz (dwh)<br/>dwh.v_hr_attendance_recap")]
  BFF --> AUTH[("isf_auth_zakat<br/>role_menu_permission, audit_log")]
```

### 3.1 Alur Import Absensi Excel

```mermaid
sequenceDiagram
  actor HR as HR / GA (ADM, GA, SPVGA)
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz

  HR->>Vue: Pilih file .xls/.xlsx, klik Preview
  Vue->>BFF: POST /api/hr/attendance/import/preview (multipart)
  Note over BFF: require_menu("hr.attendance.import", "view")<br/>read_upload(file, allowed_ext=EXCEL_EXT)<br/>resolve_branch(request)
  BFF->>API: POST /api/hr/attendance/import/preview (file bytes + scope_branch + actor)
  API->>DB: Lookup Employee by attendanceid + individu.branchcode + AttendanceSymbols
  API-->>BFF: {preview_token, employee, summary, rows[], invalid_rows[]}
  BFF-->>Vue: 200 OK (tampilkan tabel preview)

  HR->>Vue: Klik Proses Import
  Vue->>BFF: POST /api/hr/attendance/import/commit {preview_token}
  Note over BFF: require_menu("hr.attendance.import", "tambah")<br/>session_json(identity="user_id", branch_field="branch_code")
  BFF->>API: POST /api/hr/attendance/import/commit
  API->>DB: TX: validasi ulang token/cabang, INSERT personalia.attendance ON CONFLICT DO NOTHING
  DB-->>API: {succeeded[], failed[]}
  API-->>BFF: 200 OK
  BFF-->>Vue: Toast ringkasan berhasil & gagal
```

### 3.2 Alur Pengajuan → Persetujuan → Aktivasi Cuti Kerja

```mermaid
sequenceDiagram
  actor Emp as Pemohon (STAFF / GA)
  actor Sup as Atasan / SPVGA
  actor HR as Aktivator HR (GA / SPVGA)
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz

  Emp->>BFF: POST /api/hr/leave/requests (draft/submit)
  Note over BFF: require_menu("hr.leave.request", "tambah")<br/>inject actor_user_id & resolved_employee_id (jika self-service)
  BFF->>API: POST /api/hr/leave/requests
  API->>DB: TX: cek overlap tanggal & saldo plafond, INSERT offwork ('B'/'B') + subtype (R/M/P)
  API-->>BFF: 201 {offwork_id, status: "B/B"}

  Sup->>BFF: POST /api/hr/leave/requests/{id}/review {decision: "S"|"T", rejection_reason?}
  Note over BFF: require_menu("hr.leave.review", "edit") + branch_scope + actor_user_id
  BFF->>API: POST /api/hr/leave/requests/{id}/review
  API->>DB: TX: SELECT ... FOR UPDATE; cek actor != userinput & employeeid != actor_emp_id;<br/>UPDATE offwork SET applicationstatus=$decision WHERE offworkid=$1 AND applicationstatus='B' AND offworkstatus='B'
  API-->>BFF: 200 OK

  HR->>BFF: POST /api/hr/leave/requests/{id}/activate {allowance_taken_date?}
  Note over BFF: require_menu("hr.leave.activation", "edit") + branch_scope + actor_user_id
  BFF->>API: POST /api/hr/leave/requests/{id}/activate
  API->>DB: TX: FOR UPDATE offwork + FOR UPDATE offworkplafond;<br/>cek actor != userinput & applicationstatus='S' & offworkstatus='B';<br/>kurangi plafond (kecuali M & Permit=7);<br/>INSERT personalia.attendance hari kerja ('C'/'I') ON CONFLICT DO NOTHING;<br/>UPDATE offwork SET offworkstatus='A', userproceed=$actor
  API-->>BFF: 200 OK {activated: true, attendance_days_created}
```

---

## 4. Menu Key & Permission (`isf_auth_zakat`)

Registry di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, route di `apps_zakat/web-vue/src/modules/hr/routes.ts`, sidebar grup di `apps_zakat/web-vue/src/modules/hr/menu.ts`, dan seed di `infra/db/migrations/seed/seed-menu-hr-attendance-leave.sql`.

| `menu_key` | Label | Grup Sidebar | `route_path` | Aksi `role_menu_permission` | Roles Awal (`isf_auth`) |
|---|---|---|---|---|---|
| `hr.attendance.clock` | Absensi Harian | `Kehadiran` | `/hr/attendance/clock` | `view, tambah` | `ADM, GA, SPVGA` (+ `STAFF` via **O1**) |
| `hr.attendance.list` | Daftar & Rekap Kehadiran | `Kehadiran` | `/hr/attendance/list` | `view, detail, edit` | `ADM, GA, SPVGA` (+ `STAFF` own-only via **O1**) |
| `hr.attendance.manual` | Absensi Manual HRD | `Kehadiran` | `/hr/attendance/manual` | `view, tambah, edit` | `ADM, GA, SPVGA` (+ `MGR` via **O1**) |
| `hr.attendance.import` | Import Absensi Excel | `Kehadiran` | `/hr/attendance/import` | `view, tambah` | `ADM, GA, SPVGA` |
| `hr.leave.quota` | Plafond & Tutup Tahun Cuti | `Cuti Kerja` | `/hr/leave/quotas` | `view, tambah, edit` | `ADM, GA, SPVGA` |
| `hr.leave.request` | Pengajuan Cuti Kerja | `Cuti Kerja` | `/hr/leave/requests/new` | `view, tambah` | `ADM, GA, SPVGA` (+ `STAFF/MGR/GM/DIR` via **O1**) |
| `hr.leave.review` | Tinjauan Pengajuan Cuti | `Cuti Kerja` | `/hr/leave/review` | `view, detail, edit` | `ADM, GA, SPVGA` (+ `MGR/GM/DIR` via **O1**) |
| `hr.leave.activation` | Aktivasi Cuti Kerja | `Cuti Kerja` | `/hr/leave/activation` | `view, detail, edit` | `ADM, GA, SPVGA` |
| `hr.leave.history` | Riwayat Cuti Kerja | `Cuti Kerja` | `/hr/leave/history` | `view, detail` | `ADM, GA, SPVGA` (+ `STAFF/MGR/GM/DIR` via **O1**) |
| `hr.report.attendance-recap` | Laporan Rekapitulasi Absensi | `Laporan` | `/hr/report/attendance-recap` | `view` | `ADM, GA, SPVGA, QAC` |

> **Catatan**: `role_code` `STAFF`, `MGR`, `GM`, `DIR` ada di `personalia.mnu` namun **belum** ada di `enterprise.peran` / `isf_auth.role_menu_permission` (lihat Keputusan **O1**). Menu key yang membedakan self-service vs HR admin ditegakkan di BFF dengan mengecek apakah actor memiliki menu HR (`hr.attendance.manual` / `hr.leave.quota`) atau hanya akses self-service (`STAFF`).

---

## 5. Endpoint Contract

Seluruh endpoint frontend memanggil **BFF** (`/api/hr/...`), menggunakan envelope standar `{"data": ..., "meta": {"request_id": "..."}}` dan JSON **English snake_case**.

### 5.1 Kehadiran (`/api/hr/attendance`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/attendance` | `hr.attendance.list` (`view`) | `resolve_branch`; jika non-HR admin (`!has_menu("hr.attendance.manual")`), paksa filter `employee_id = session_employee_id` | Query: `date_from`, `date_to`, `employee_id?`, `status?`, `branch_code?`, `page=1`, `page_size=25` (≤200). Resp: `{rows, summary_by_employee, pagination}` |
| GET | `/api/hr/attendance/today` | `hr.attendance.clock` (`view`) | Terkunci ke `session_employee_id` | Status absen hari ini (`arrive_time`, `return_time`, `attendance_status`, `work_hours`) |
| POST | `/api/hr/attendance/clock` | `hr.attendance.clock` (`tambah`) | `session_json` + terkunci ke `session_employee_id` (jam selalu dari server `NOW()`, bukan payload!) | Body: `{clock_type: "IN"\|"OUT", notes?}`. Resp: 201/200 `{attendance_id, attendance_date, arrival_status, arrive_time, return_time}` |
| POST | `/api/hr/attendance/manual` | `hr.attendance.manual` (`tambah`) | `resolve_branch` (verifikasi `employee_id` milik cabang tsb) + `session_json` | Body: `{employee_id, attendance_date, attendance_status, arrival_status?, arrive_time?, return_time?, attendance_symbol?, notes?}`. Resp: 201 |
| GET | `/api/hr/attendance/{attendance_id}` | `hr.attendance.list` (`detail`) | `branch_scope` + ownership check jika non-HR | Detail 1 baris absensi; 404 jika lintas cabang/bukan miliknya |
| PUT | `/api/hr/attendance/{attendance_id}` | `hr.attendance.manual` (`edit`) | `branch_scope` + `session_json` (tidak ubah `employee_id` & `attendance_date`) | Body: `{attendance_status, arrival_status?, arrive_time?, return_time?, attendance_symbol?, notes?}`. Hitung ulang telat & lembur di server |
| POST | `/api/hr/attendance/import/preview` | `hr.attendance.import` (`view` — eksplisit!) | `read_upload(file, allowed_ext=EXCEL_EXT)` + `resolve_branch` | Multipart `file`. Parse Excel di server, validasi `attendanceid` milik cabang, validasi `AttendanceSymbols`. Resp: `{preview_token, employee, summary, rows[], invalid_rows[]}` |
| POST | `/api/hr/attendance/import/commit` | `hr.attendance.import` (`tambah`) | `session_json` + `resolve_branch`; klaim `preview_token` sekali pakai | Body: `{preview_token}`. TX insert `attendance` skip duplikat. Resp: `{succeeded_count, failed_count, succeeded[], failed[]}` |
| GET | `/api/hr/attendance/lookups/employees` | `require_any_menu(["hr.attendance.list","hr.attendance.manual","hr.leave.request"])` (`view`) | `resolve_branch` (atau self-only jika `STAFF`) | Daftar ringkas `{employee_id, full_name, position_name, work_unit_name, branch_code}` (tanpa PII sensitif) |
| GET | `/api/hr/attendance/lookups/symbols` | idem (`view`) | Global master | Daftar 49 simbol absensi `{symbol, description, attendance_status}` |

### 5.2 Cuti Kerja & Plafond (`/api/hr/leave`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/leave/quotas` | `hr.leave.quota` (`view`) | `resolve_branch` | Query: `search?`, `year?`, `allowance_taken?`, `page=1`, `page_size=25`. Resp: `{rows, pagination}` |
| POST | `/api/hr/leave/quotas` | `hr.leave.quota` (`tambah`) | `resolve_branch` + `session_json` | Body: `{employee_id, current_year, current_year_plafond}` (409 jika sudah ada) |
| PUT | `/api/hr/leave/quotas/{employee_id}` | `hr.leave.quota` (`edit`) | `branch_scope` + `session_json` | Body: `{previous_year_plafond, current_year_plafond, is_previous_allowance_taken, previous_allowance_date?, is_current_allowance_taken, current_allowance_date?}` |
| POST | `/api/hr/leave/quotas/sync-missing` | `hr.leave.quota` (`tambah`) | `resolve_branch` + `session_json` | Tambah plafond prorata untuk karyawan aktif (masa kerja ≥1 tahun) yang belum punya record |
| POST | `/api/hr/leave/quotas/reset-previous` | `hr.leave.quota` (`edit`) | `resolve_branch` + `session_json` (dibatasi per cabang jika `single`) | Reset `previousyearplafond = 0`, `ispreviousallowancetaken = 'T'` |
| POST | `/api/hr/leave/quotas/year-rollover` | `hr.leave.quota` (`edit`) | `resolve_branch` + `session_json` + guard tahun tidak ganda | Rollover per karyawan (`WHERE employeeid = $1`, perbaiki bug legacy tanpa `WHERE`): pindahkan sisa ke `previousyearplafond`, reset `currentyearplafond = 12` (atau `25` & `iscutibesar='B'` tiap kelipatan 5 tahun) |
| GET | `/api/hr/leave/quotas/my` | `hr.leave.request` (`view`) | Terkunci ke `session_employee_id` | Saldo cuti milik user login (untuk panel saldo form pengajuan) |
| GET | `/api/hr/leave/requests` | `require_any_menu(["hr.leave.review","hr.leave.activation","hr.leave.history","hr.leave.request"])` (`view`) | `resolve_branch`; `scope` filter sesuai tab/menu (`pending_review`: `B/B`, `pending_activation`: `S/B`, `history`: `S/A|K` & `T`); non-HR `STAFF` hanya milik sendiri; `MGR` hanya bawahan (`supervisorid = actor_emp_id`) | Query: `stage` (`pending_review` \| `pending_activation` \| `history` \| `mine`), `search?`, `leave_type?`, `page=1`, `page_size=25` |
| GET | `/api/hr/leave/requests/{offwork_id}` | `require_any_menu(...)` (`detail`) | `branch_scope` + ownership/supervisor check untuk non-HR | Detail header + subtype (`regular` / `maternity` / `permit`) + saldo pemohon |
| POST | `/api/hr/leave/requests` | `hr.leave.request` (`tambah`) | `session_json` + `resolve_branch`; jika bukan HR admin (`!has_menu("hr.leave.quota")`), `employee_id` dipaksa `session_employee_id` | Body: `{employee_id?, application_date, offwork_address, leave_type: "R"\|"M"\|"P", regular?: {...}, maternity?: {...}, permit?: {...}}`. Validasi server: tanggal valid, tidak overlap dengan cuti `B/B`, `S/B`, `S/A`, cukup saldo (untuk `R` dan `P!=7`) |
| POST | `/api/hr/leave/requests/{offwork_id}/review` | `hr.leave.review` (`edit`) | `branch_scope` + `session_json` + **larangan `maker == approver`** | Body: `{decision: "S"\|"T", rejection_reason?, overrides?}`. Atomic `WHERE applicationstatus='B' AND offworkstatus='B'`. Jika `'T'`, update status `'T'` + simpan alasan (TIDAK hard-delete) |
| POST | `/api/hr/leave/requests/{offwork_id}/activate` | `hr.leave.activation` (`edit`) | `branch_scope` + `session_json` + **larangan `maker == activator`** | Body: `{allowance_taken_date?}`. Atomic TX (`FOR UPDATE` `offwork` + `offworkplafond`): potong plafond (`R` / `P!=7`), tandai tunjangan, generate `attendance` hari kerja (`'C'`/`'I'`), set `offworkstatus='A'` |

### 5.3 Laporan Rekapitulasi Absensi (`/api/hr/report/attendance-recap`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/report/attendance-recap` | `hr.report.attendance-recap` (`view`) | `resolve_branch`; **no fetch on mount** di UI | Query: `date_from` (wajib), `date_to` (wajib), `branch_code?`, `work_unit_id?`, `employee_id?`, `page=1`, `page_size=25`. Resp: `{rows: [{employee_id, full_name, work_unit_name, position_name, branch_code, present_count, leave_count, permit_count, sick_count, ineffective_count, absent_count, total_overtime_hours, total_days}], pagination}` |
| GET | `/api/hr/report/attendance-recap/export.xlsx` | `hr.report.attendance-recap` (`view`) | `resolve_branch` + `stream_report_export` | Query sama (tanpa pagination). Return stream `.xlsx` via `openpyxl` + `safe_cell()` |

---

## 6. Database & DWH View

### 6.1 Tabel Eksisting (`mziss_laz`, schema `personalia`)

Tidak membuat tabel domain baru yang menggandakan data legacy; memanfaatkan 6 tabel eksisting + migrasi pengaman:

| Tabel | PK & Sequence | Kolom Baru / Guard Migrasi (Zakat Only) |
|---|---|---|
| `personalia.attendance` | `attendanceid` (`seq_attendance`) | **Partial/functional unique index** `(employeeid, CAST(attendancedate AS DATE))` (0 duplikat di dev → aman dibuat) |
| `personalia.offwork` | `offworkid` (`seq_offwork`) | Tambah kolom opsional `rejection_reason VARCHAR(300)` & `updated_at TIMESTAMPTZ` agar penolakan terekam tanpa hard-delete |
| `personalia.offworkregular` | `offworkid` (1:1 `offwork`) | Tambah `allowance_taken_date DATE` bila ingin mencatat tanggal tunjangan di level transaksi selain di `offworkplafond` |
| `personalia.offworkpermit` | `offworkid` (1:1 `offwork`) | Eksisting (`permitdescription` `0..8`, `description`) |
| `personalia.offworkmaternity` | `offworkid` (1:1 `offwork`) | Eksisting (`maternitytype` `'M'|'K'`, `children`, `maternityestimatedate`) |
| `personalia.offworkplafond` | `employeeid` (varchar) | Sinkronkan kolom `empid = employeeid`; tambah check `currentyearplafond >= 0` (opsional setelah audit data dev) |
| `personalia.attendance_import_preview` *(opsional)* | `preview_token UUID` | Tabel staging sementara (atau cache TTL di DB) untuk `preview_token` import Excel agar `commit` 100% tervalidasi server-side (tidak percaya rows kiriman client) |

> **Aturan SQL wajib**: gunakan `CAST(x AS type)` (bukan `::`), seluruh parameter `$1..$n`, dan seluruh pengambilan ID baru memakai `nextval('personalia.seq_attendance')` / `nextval('personalia.seq_offwork')` (bukan `id_gen` legacy) setelah memastikan sequence sinkron.

### 6.2 DWH View: `dwh.v_hr_attendance_recap`

File: `infra/db/migrations/dwh/v_hr_attendance_recap.sql` (menggunakan `CAST(... AS DATE)`, portal `zakat` only):
- Sumber: `personalia.attendance a` JOIN `personalia.employee e ON e.employeeid = a.employeeid` JOIN `personalia.individu i ON i.individuid = e.individuid` LEFT JOIN `personalia.workunit wu ON wu.workunitid = e.workunitid` LEFT JOIN `personalia.position p ON p.positionid = e.positionid` LEFT JOIN `transaction.branchlocation bl ON bl.branch_code = i.branchcode`.
- Kolom output: `attendance_id`, `attendance_date` (`CAST(a.attendancedate AS DATE)`), `employee_id`, `employee_name` (`i.individuname`), `branch_code` (`i.branchcode`), `branch_name` (`bl.branchname`), `work_unit_id`, `work_unit_name`, `position_id`, `position_name`, `attendance_status`, `arrival_status`, `attendance_symbol`, `arrive_time`, `return_time`, `late_hours` (`a.arriveovertime`), `late_minutes` (`a.arriveovertimeminute`), `total_overtime` (`a.totalovertime`).
- `report-api` melakukan agregasi `SUM(CASE WHEN attendance_status = 'H' THEN 1 ELSE 0 END)` dst. pada rentang `attendance_date BETWEEN $1 AND $2` dengan perbaikan bug legacy (`Tanpa_Keterangan` hanya menghitung `attendance_status = 'A'`, tidak ditimpa total baris).

---

## 7. Keamanan (Checklist A1–F11)

Mengacu `.agents/skills/nuwis-skill-security-review/SKILL.md`:

- **A1 / A2 / A6 (Menu & Action)**: setiap route di `bff-api/app/modules/hr/` wajib memakai `Depends(require_menu("hr.<sub.fitur>", action=...))` (atau `require_any_menu`). Route `POST /attendance/import/preview` yang hanya mem-parsing file tanpa menulis DB wajib memakai `action="view"` eksplisit. Route mutasi (`clock`, `manual`, `import/commit`, `quotas/*`, `requests`, `review`, `activate`) wajib memakai `action="tambah"` atau `"edit"`.
- **A3 / A4 / A11 / B3 (Branch Scope & IDOR)**:
  - `personalia.attendance` dan `personalia.offwork` tidak punya kolom `branch_code`; scoping cabang di `api-python` & `report-api` wajib melakukan join ke `personalia.employee` → `personalia.individu.branchcode` dan memanggil `add_branch_filter(..., "i.branchcode", scope_branch)`.
  - Seluruh endpoint list, lookup karyawan, detail by-id (`/{attendance_id}`, `/{offwork_id}`, `/{employee_id}`), mutasi (`PUT`, `review`, `activate`), laporan, dan export wajib menerima `resolve_branch` / `branch_scope(request)`.
  - Untuk self-service (`STAFF` tanpa hak admin HR), BFF/API wajib memaksa filter `employee_id == session_employee_id` sehingga pegawai tidak bisa melihat atau mengajukan cuti/absen atas nama pegawai lain (anti-IDOR horizontal).
- **A5 / B5 (Identitas Pelaku)**: `session_json(request, identity=..., branch_field=...)` menimpa `user_id` / `inputer_id` / `approver_id` / `activator_id` dari session. `api-python` memakai `require_actor(...)`, tidak pernah fallback ke `'SYSTEM'`.
- **A7 / A9 / A12 (Proxy & Path Safety)**: hanya melalui `internal_client()` (`get_api_python`, `post_api_python`, `put_api_python`, `get_report_api`, `stream_report_export`). Path param string (seperti `employee_id`) di-`quote(val, safe="")` (`scoped_path`).
- **A8 (Upload Aman)**: `POST /api/hr/attendance/import/preview` wajib membaca file via `read_upload(file, allowed_ext=EXCEL_EXT)` di BFF sebelum mengirim ke `api-python` (batas ukuran `UPLOAD_MAX_BYTES`, cek ekstensi `.xls`/`.xlsx`, cek MIME, cek magic bytes OLE2/ZIP). Dilarang menulis file ke path statis bersama (`absensi.xls`); parse Excel dari `BytesIO` di memori (`openpyxl` / `xlrd` tanpa eksekusi macro/formula). Commit import menggunakan `preview_token` server-side — tidak mempercayai baris JSON mentah dari client.
- **B1 / B2 (SQL Injection)**: seluruh query `asyncpg` 100% parameterized (`$1..$n`), gunakan `CAST()`, dan `ORDER BY` wajib lewat whitelist dict.
- **B4 / F2 / F7 (Error Disclosure)**: tidak ada `str(e)` / traceback / DSN dalam response API maupun pesan UI; gunakan `safe_error(e)` dan log `type(exc).__name__`.
- **B7 / B13 / B15 (Maker-Checker & Anti Race Condition Cuti)**:
  - **Larangan Self-Approve & Self-Activate**: di `api-python` (`review` dan `activate`), cek di dalam transaksi bahwa `actor_user_id != offwork.userinput` **DAN** `actor_employee_id != offwork.employeeid`. Tolak dengan `403 FORBIDDEN` (`SELF_APPROVAL_NOT_ALLOWED`) bila sama.
  - **Atomic State Transition & Row Locking**: `review` memakai `SELECT ... FROM personalia.offwork WHERE offworkid = $1 FOR UPDATE` lalu `UPDATE ... WHERE applicationstatus = 'B' AND offworkstatus = 'B' RETURNING ...` (409 jika sudah diproses). `activate` memakai `FOR UPDATE` pada `personalia.offwork` **dan** `personalia.offworkplafond`, lalu `UPDATE ... WHERE applicationstatus = 'S' AND offworkstatus = 'B' RETURNING ...` sehingga double-click tidak pernah memotong saldo dua kali atau menghasilkan saldo negatif.
  - **Hapus shortcut legacy**: jalur `Aktif` tanpa pemotongan saldo & tanpa generate absensi (`QryApprovedOffWork_data.py:Aktif`) **tidak** dimigrasi.
- **B16 (Excel Export Safety)**: `report-api` export `.xlsx` wajib melewatkan seluruh sel teks (nama karyawan, unit kerja, jabatan, cabang, keterangan) ke `safe_cell()` untuk mencegah formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **F1 / F3 / F4 / F6 / F8 / F9 / F11 (PII & Audit Log)**:
  - Endpoint absensi/cuti **dilarang** mengembalikan PII sensitif yang tidak diperlukan (`individu.identitynumber`, `individu.accountno`, `individu.birthdate`, `individu.emailpersonal`, `individu.mobilenumberpersonal`). `offworkaddress` hanya tampil pada detail cuti untuk pihak berwenang (`STAFF` pemilik, atasan langsung, HR/GA) — tidak ditampilkan di log/audit_log/daftar publik.
  - `audit.log(...)` di BFF hanya mencatat metadata (`menu_key`, `action`, `offwork_id` / `attendance_id` / `employee_id`, `decision`), tanpa payload Excel maupun alamat/PII karyawan.
  - Script `testing/api-e2e/e2e-hr-attendance-leave.sh` dan dokumentasi tidak boleh mencetak DSN/password (`E1/E3/F10`).

---

## 8. Keputusan Terbuka (Menunggu Konfirmasi User)

1. **O1 — Role baru di `isf_auth` & `enterprise.peran` (`STAFF`, `MGR`, `GM`, `DIR`) vs pemetaan ke role eksisting**:
   - *Konteks*: `personalia.mnu` menyebut `STAFF;MGR;GM;DIR`, sedangkan DB `mziss_laz_dev` saat ini hanya punya 15 role (`ADM`, `GA`, `SPVGA`, `KEU`, `SPVKEU`, `DIST`, `SPVDIST`, `PHP`, `SPVPHP`, `ACC`, `SPVACC`, `QAC`, `SPVADM`, `ADMIN`, `MIGRASI`).
   - *Opsi A (**Rekomendasi**)*: Tambahkan role `STAFF` (untuk seluruh pegawai non-HR agar bisa self-service absensi & pengajuan cuti) dan `MGR` (atasan peninjau cuti bawahan sesuai `employee.supervisorid`), atau berikan izin menu self-service `hr.attendance.clock`, `hr.leave.request`, `hr.leave.history` kepada seluruh role pegawai eksisting (`GA`, `KEU`, `DIST`, `PHP`, `ACC`, `QAC`, dst.) + tambah `STAFF` untuk user umum.
   - *Opsi B*: Hanya `ADM`, `GA`, `SPVGA` (+ `QAC` untuk laporan) yang mengakses di fase awal; self-service `STAFF` ditunda sampai onboarding seluruh pegawai ke `isf_auth.users`.
2. **O2 — Strategi mapping `isf_auth.users` ↔ `personalia.employee.employeeid`**:
   - *Konteks*: `personalia.logincorporate` saat ini hanya punya **2 baris** dari 27 karyawan aktif, sementara `isf_auth.users` memakai `id` / `username`.
   - *Opsi A (**Rekomendasi**)*: Buat endpoint/fitur mapping atau kolom `employee_id` (di `personalia.logincorporate` yang disinkronkan dengan `isf_auth.users.username` atau tabel mapping di `mziss_laz`) yang dikelola oleh `ADM`/`GA` sebelum user non-HR memakai self-service; jika user belum ter-mapping, endpoint self-service mengembalikan `403 EMPLOYEE_NOT_LINKED` yang jelas (bukan 500).
   - *Opsi B*: Tetap memakai `personalia.logincorporate WHERE upper(login) = upper($username)` saja dengan menu manajemen mapping terpisah.
3. **O3 — Kebijakan persetujuan & aktivasi cuti: 2 tahap terpisah (`Review` → `Aktivasi`) atau 1 tahap (`Review = Setuju langsung Aktivasi`), dan apakah lewat `otorisasi` terpusat**:
   - *Konteks*: Legacy memisahkan **Tinjauan** (`fViewOffWork`: Atasan/HR setujui `ApplicationStatus='S'`) dan **Aktivasi** (`fAktifOffWork`: HR/GA potong plafond + isi tgl tunjangan + generate `attendance`, `OffWorkStatus='A'`).
   - *Opsi A (**Rekomendasi**)*: Pertahankan alur 2 tahap (`Review` oleh Atasan/`SPVGA` → `Aktivasi` oleh HR `GA`/`SPVGA`) di halaman khusus `hr` karena memiliki logika spesifik (edit tgl tunjangan cuti & generasi jadwal `attendance`), dengan **larangan `maker == approver` dan `maker == activator`**.
   - *Opsi B*: Gabungkan Setujui + Aktivasi menjadi 1 langkah (hanya cocok jika tanggal cuti/tunjangan tidak perlu konfirmasi HR pasca-persetujuan atasan).
   - *Opsi C*: Integrasikan ke drawer terpusat `finance.monitoring.authorization` (`otorisasi.submission`).
4. **O4 — Pengajuan yang ditolak (`decision = 'T'`): simpan status `'T'` (soft-reject) vs hard-delete**:
   - *Konteks*: Legacy `fViewOffWork_data.py:70-81` melakukan `oPeran.Delete()` saat ditolak, menghilangkan jejak audit.
   - *Opsi A (**Rekomendasi**)*: Simpan `applicationstatus = 'T'` + `rejection_reason` + `userapprover` + `dateapprover` sehingga tampil di Riwayat Cuti sebagai "Ditolak" dan tidak menghapus jejak audit.
   - *Opsi B*: Ikuti legacy hard-delete.
5. **O5 — Penanganan `fAddAttendance` (self-service absen jam kerja)**:
   - *Opsi A (**Rekomendasi**)*: Karyawan (`STAFF`) hanya boleh absen datang/pulang untuk **hari ini** dan **jam server `NOW()`**, dengan `employee_id` terkunci ke session; HR (`hr.attendance.manual`) memakai form Koreksi/Manual HRD untuk tanggal lampau atau input status `I/S/A/C/T`.
   - *Opsi B*: Izinkan `STAFF` memilih tanggal/status selain `'H'` sendiri. (Tidak direkomendasikan karena rawan penyalahgunaan absensi.)
6. **O6 — Format file Import Absensi (`fImportAttendance`)**:
   - *Konteks*: `fImportAttendance_data.py` membaca 1 file `.xls` per 1 karyawan (NIP mesin absensi di sel `B7`, data mulai baris `12`), sedangkan `scripts/Kehadiran.py` punya format lain yang sudah tidak dipanggil (dead code).
   - *Opsi A (**Rekomendasi**)*: Dukung format aktual `fImportAttendance_data.py` (`.xls` via `xlrd` dan `.xlsx` via `openpyxl`) dengan `preview_token` server-side, dan perbaiki semantik penyimpanan `arriveovertime` (telat) vs `totalovertime` (lembur).
   - *Opsi B*: Sekaligus dukung upload batch multi-karyawan dalam 1 file `.xlsx` dengan template standar baru.
7. **O7 — Perhitungan lembur & tunjangan kehadiran pada `fPeragaanAttendance` (`uipAbsen`)**:
   - *Konteks*: Legacy `fPeragaanAttendance` memiliki tab tersembunyi `Rekap Absensi` yang menghitung `TunjHadir`, `UpahLembur`, dan `MakanMalam` (pulang > 20:00) berdasarkan `parameterglobal`, namun rumus lembur di `fAddAttendance_data.py` & `fEditAttendance_data.py` tidak konsisten/ber-bug (`totallembur = 1`, pengurangan jam terbalik).
   - *Opsi A (**Rekomendasi**)*: Tampilkan rekap kehadiran + jam lembur & jumlah hari pulang >20:00 di `hr.attendance.list` dan `hr.report.attendance-recap`; hitung nominal rupiah tunjangan kehadiran/lembur secara **terpisah** hanya jika role punya izin penggajian atau tampilkan sebagai metrik jam/hari saja di modul absensi agar tidak membocorkan data kompensasi ke staf non-payroll.
   - *Opsi B*: Tampilkan penuh kolom nominal tunjangan kehadiran/lembur untuk `ADM, GA, SPVGA`.
8. **O8 — Cakupan cabang untuk `fGantiTahunCuti` & `Reset Cuti Tahun Sebelumnya`**:
   - *Opsi A (**Rekomendasi**)*: Perbaiki bug missing `WHERE employeeid = $1` di `fGantiTahunCuti` dan batasi eksekusi massal per `scope_branch` (jika user `single` cabang, hanya memproses karyawan di cabangnya; `all` memproses cabang terpilih/semua), dengan guard idempotensi per `currentyear` agar tidak bisa rollover dua kali di tahun yang sama.
   - *Opsi B*: Operasi rollover & reset hanya boleh dijalankan oleh user `branch_access = 'all'` (`SPVGA` pusat / `ADM`).
9. **O9 — Hak akses `QAC` pada `hr.report.attendance-recap`**:
   - *Konteks*: `personalia.mnu:583` memberi `QAC` akses `Laporan Rekapitulasi Absensi Karyawan`.
   - *Opsi A (**Rekomendasi**)*: Pertahankan akses `QAC` hanya pada `hr.report.attendance-recap` (`view` + export `.xlsx`, tanpa nominal gaji/rekening).
   - *Opsi B*: Batasi hanya `ADM, GA, SPVGA`.
10. **O10 — Integrasi otomatis `OffWork` ↔ `Attendance` saat aktivasi ketika tanggal tsb sudah ada absen**:
    - *Opsi A (**Rekomendasi**)*: Saat aktivasi cuti men-generate baris `personalia.attendance`, gunakan `ON CONFLICT (employeeid, CAST(attendancedate AS DATE)) DO NOTHING` (dan laporkan tanggal bentrok dalam ringkasan respons) atau tolak aktivasi jika di rentang cuti sudah ada absen `'H'` yang bukan hari libur, agar data absensi tidak crash oleh unique index baru.
    - *Opsi B*: Timpa (`UPSERT`) baris absensi pada tanggal tersebut menjadi `'C'`/`'I'` dengan audit log.
