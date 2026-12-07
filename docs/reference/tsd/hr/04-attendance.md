# TSD HR / Kepegawaian — Kehadiran (tulis langsung · tabel `personalia.attendance`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian (`hr`) · review DB & alur proses |
| Fungsi | Absen mandiri (clock-in/out), absensi manual & koreksi oleh HRD, import absensi Excel (preview → commit), daftar & rekap kehadiran |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.attendance.clock` (view, tambah) · `hr.attendance.list` (view, detail, edit) · `hr.attendance.manual` (view, tambah, edit) · `hr.attendance.import` (view, tambah) · `hr.report.attendance-recap` (view; read-only, lihat [A5](#cell-a5)) |
| entity_type | **– (tidak lewat `otorisasi.submission`)** — tulis langsung, satu transaksi DB per aksi. Pengendalian = RBAC menu + self-only + guard status (bukan maker-checker) |
| Kode transaksi | – (bukan transaksi keuangan; tidak ada jurnal `transaction.*`) |
| File acuan FE | `web-vue/src/modules/hr/views/attendance/{AttendanceClockView,AttendanceListView,AttendanceImportView}.vue`, `composables/useAttendanceLookups.ts`, `types/attendance.ts`, `routes.ts:90-114` |
| File acuan BFF | `bff-api/app/modules/hr/attendance.py`, `hr/_common.py` (relay/audit), `hr/attendance_report.py` (laporan, read-only) |
| File acuan api-python | `api-python/app/modules/hr/attendance/{router,schema,rules,service,repo,import_parser}.py`; helper bersama `hr/{access,common,errors}.py` |
| DDL / seed | `infra/db/migrations/personalia/005_hr_attendance_leave.sql`, `infra/db/migrations/seed/seed-menu-hr-attendance-leave.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Fondasi domain HR (PII tier, scope cabang, helper bersama)
> ada di [ADR-0003](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md). Dokumen ini hanya bagian yang spesifik **Kehadiran**; aktivasi cuti yang
> ikut menulis baris absensi dibahas di [05-leave.md](05-leave.md#cell-b5-6).

Ringkasan:

1. **Absen mandiri** (`POST /api/hr/attendance/clock`): karyawan (dipetakan dari `viewer_user_id` → `personalia.logincorporate`) hanya mengirim `clock_type` (`IN`/`OUT`) + `notes`;
   **tanggal, jam, dan status ditentukan server** (jam DB `LOCALTIMESTAMP`, status `H`). IN → `INSERT personalia.attendance`; OUT → `UPDATE ... returntime`.
2. **Absensi manual & koreksi HRD** (`POST /manual`, `PUT /{id}`): hanya `is_hr_admin=true` (BFF: session memegang menu `hr.attendance.manual`). Kolom turunan (telat, lembur, status datang) **dihitung server**
   dari parameter global `BEGINTIME`/`ENDTIME` — nilai dari klien tidak dipercaya.
3. **Import Excel** (`POST /import/preview` → `POST /import/commit`): file satu karyawan (format legacy) di-parse & divalidasi di server, hasil valid disimpan di staging
   `personalia.attendance_import_preview` dengan `preview_token` (sekali pakai, TTL 30 menit); commit hanya memakai token — payload tidak dikirim ulang oleh klien.
4. **Tidak ada penghapusan absensi** lewat modul ini (tidak ada endpoint DELETE). Duplikat dicegah oleh unique index `uq_attendance_employee_date (employeeid, CAST(attendancedate AS DATE))`
   + `ON CONFLICT DO NOTHING` + kunci baris karyawan (`FOR UPDATE`).
5. Sub-fitur lain di domain yang sama tetapi **dokumen terpisah**: Kode Absensi (`hr.parameter.attendance-codes`, master `personalia.attendancesymbols`) dan Jam Kerja (`hr.parameter.work-hours`) — hanya **dibaca** di sini (lookup simbol, parameter `BEGINTIME`/`ENDTIME`/`Lembur1`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /hr/attendance/{clock,list,manual,import}<br/>guard meta.menu_key · isHrAdmin = auth.hasMenu('hr.attendance.manual')"]
        A2["A2 Layar: Clock · List(+modal manual/koreksi) · Import"]
        A3["A3 Lookup: today · karyawan · simbol"]
        A4["A4 Simpan: clock · manual · koreksi · import preview/commit"]
        A5["A5 Daftar · detail · rekap · laporan"]
    end
    subgraph BFF["BFF · bff-api (hr/attendance.py)"]
        B1["B1 require_menu(key, action)<br/>_body whitelist · _ctx: viewer_user_id, is_hr_admin, scope_branch dari session<br/>read_upload (xls/xlsx ≤ 2 MB)"]
    end
    subgraph API["api-python (hr/attendance)"]
        B2["B2 Pydantic extra=forbid"]
        B3["B3 Validasi: karyawan terhubung · scope cabang · tanggal ≤ hari ini · simbol terdaftar · parser Excel"]
        B4["B4 transaction(): lock_employee → cek duplikat → hitung kolom turunan"]
        B5["B5 INSERT/UPDATE personalia.attendance · staging import"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        T1[("attendance")]
        T2[("attendance_import_preview")]
        T3[("parameterglobal · attendancesymbols · employee · individu · logincorporate (baca)")]
    end
    A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> B5
    B5 --> T1
    B5 -. "import preview/commit" .-> T2
    B3 -. baca .-> T3
    A5 -. "GET list / detail / today" .-> T1
```

> Tidak ada fase ①/② otorisasi: setiap aksi tulis langsung final (`COMMIT` di akhir `transaction()`), tanpa supervisor.

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan: clock, manual, koreksi, import | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, detail, rekap, laporan | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Posting ke tabel (B5.1–B5.6) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Query baca (list, rekap, detail, lookup) | Referensi | A3, A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/hr/attendance/clock` | `hr-attendance-clock` | `AttendanceClockView.vue` | `hr.attendance.clock` |
| `/hr/attendance/list` | `hr-attendance-list` | `AttendanceListView.vue` | `hr.attendance.list` |
| `/hr/attendance/manual` | `hr-attendance-manual` | `AttendanceListView.vue` (komponen sama; modal manual dibuka otomatis) | `hr.attendance.manual` |
| `/hr/attendance/import` | `hr-attendance-import` | `AttendanceImportView.vue` | `hr.attendance.import` |
| `/hr/report/attendance-recap` | `hr-report-attendance-recap` | `views/report/AttendanceRecapReportView.vue` (read-only, [A5](#cell-a5)) | `hr.report.attendance-recap` |

Rujukan: `web-vue/src/modules/hr/routes.ts:90-149`; semua key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:177-187`.

```python
# app/router/guards.ts (beforeEach) — kosmetik; BFF tetap 403 MENU_DENIED
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})
```

- Gating UI memakai `usePermission(MENU_KEY)` (`canAdd`, `canDetail`) dan `auth.hasMenu('hr.attendance.manual')`:
  - `AttendanceClockView.vue:22-31` — blok catatan + tombol Absen hanya bila `canAdd` (`hr.attendance.clock:tambah`).
  - `AttendanceListView.vue:44` — `isHrAdmin = auth.hasMenu('hr.attendance.manual')`; tombol "Absensi Manual", modal manual & koreksi memakai `v-if="isHrAdmin"` (bukan CSS).
  - `AttendanceImportView.vue:22-30` — input file `:disabled="!canAdd"` (`hr.attendance.import:tambah`).
- Hak per endpoint di BFF (lihat [B1](#cell-b1)): `view` (list/today/lookup), `detail` (GET by id), `tambah` (clock/manual/import commit), `edit` (PUT koreksi).
- Peran → menu (komentar seed `seed-menu-hr-attendance-leave.sql:30-40`): STAFF = `clock` (view, tambah) + `list` (view, detail; own-only dipaksa BFF/API); ADM/ADMIN/GA/SPVGA memegang `list` dan `manual` (menu `import` mengikuti seed per role); QAC hanya laporan rekap.
  ⚠ `menus[]` adalah snapshot login — perubahan `role_menu` baru berlaku setelah logout + login.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**(a) Absensi Harian — `AttendanceClockView.vue`** (komponen: `Alert`, `Button`, `Input`).

| Label | v-model (state) | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Catatan (opsional) | `notes` | string | tidak | – (⚠ tanpa `maxlength`; DB `description` = varchar(100), lihat [Catatan](#catatan-review) #1) | `Input` | `notes` (`'' → null`) |
| Absen Masuk / Absen Pulang | – (tombol) | – | – | `disabled` bila `!today.can_clock_in` / `!today.can_clock_out` atau `submitting` | `Button` | `clock_type` = `'IN'` / `'OUT'` |

Status hari ini (Status, Masuk, Pulang, Jam Kerja) hanya tampilan dari `GET /today`.

**(b) Daftar & Rekap — `AttendanceListView.vue`** (filter + 2 tab Detail/Rekap; `DateField`, `Select`, `SearchSelect remote`, `Modal`, `TablePagination`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Param request |
|---|---|---|---|---|---|---|
| Tanggal Awal | `dateFrom` (default tgl 1 bulan ini) | ISO `YYYY-MM-DD` | ya | `loadList()`: kosong → toast.warning | `DateField` | `date_from` |
| Tanggal Akhir | `dateTo` (default hari ini) | ISO | ya | idem | `DateField` | `date_to` |
| Status | `statusFilter` | `''|H|I|S|A|C|T` | tidak | – | `Select` | `status` |
| Karyawan | `employeeId` | string \| null | tidak | – | `SearchSelect` (`remote`, `@search=searchEmployees`) | `employee_id` |

**Modal "Absensi Manual HRD"** (`:498-550`, hanya `isHrAdmin`) dan **"Koreksi Absensi"** (`:554-595`):

| Label | v-model (`form.*`) | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Karyawan (manual) | `employee_id` | string \| null | ya | `submitManual()` :197 → "Pilih karyawan terlebih dahulu" | `SearchSelect remote` | `employee_id` (hanya POST manual) |
| Tanggal (manual) | `attendance_date` (default `todayIso()`) | ISO | ya | `> todayIso()` → "Tanggal absensi tidak boleh melewati hari ini" (:201); `DateField :max=todayIso()` | `DateField` | `attendance_date` (hanya POST manual) |
| Status | `attendance_status` (default `'H'`) | `H|I|S|A|C|T` | ya | – | `Select` (`ATTENDANCE_STATUS_OPTIONS`) | `attendance_status` |
| Jam Masuk (HH:MM) | `arrive_time` | string | tidak | regex `^([01]\d|2[0-3]):[0-5]\d$` (:36, `validateTimes` :180) | `Input` | `arrive_time` (`'' → null`) |
| Jam Pulang (HH:MM) | `return_time` | string | tidak | idem | `Input` | `return_time` |
| Simbol Absensi | `attendance_symbol` | string \| null | tidak | – | `SearchSelect` (opsi `symbolOptions`, label "SIMBOL — deskripsi") | `attendance_symbol` (`'' → null`) |
| Catatan | `notes` | string | tidak | – (⚠ tanpa `maxlength`) | `Input` | `notes` |

Modal **Detail Absensi** (`:481-495`) read-only; "Catatan HRD" tampil hanya bila `isHrAdmin`.

**(c) Import Absensi Excel — `AttendanceImportView.vue`** (3 langkah: unggah → preview → simpan).

| Elemen | State | Validasi FE | Keterangan |
|---|---|---|---|
| Input file | `selectedFile`, `accept=".xls,.xlsx"` | `onFileChange` :50 — ekstensi `.xls`/`.xlsx`, selain itu toast.error | satu file |
| Tombol "Preview" | `previewing` | file wajib | `runPreview()` :69 → `api.upload` |
| Tabel preview / baris tidak valid | `preview.rows`, `preview.invalid_rows` | `REASON_LABEL` memetakan kode alasan server (:34-43) | – |
| Tombol "Simpan" | `committing`; `canCommit` = `preview_token && valid_rows > 0` | – | `runCommit()` :88 — setelah sukses `preview = null` agar token tidak dipakai ulang |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| GET (BFF) | Kapan | Dipakai untuk | Gerbang BFF |
|---|---|---|---|
| `/api/hr/attendance/today` | `onMounted` Clock View (`loadToday`, :33) + setelah tiap clock sukses | Status hari ini, `can_clock_in`, `can_clock_out` | `hr.attendance.clock:view` |
| `/api/hr/attendance` | `onMounted` List View (`loadList`, :70) + tiap Tampilkan / ganti halaman / ukuran halaman | Daftar + rekap per karyawan | `hr.attendance.list:view` |
| `/api/hr/attendance/lookups/employees?search=` | `openManual()` (`searchEmployees('')`), setiap ketikan SearchSelect remote | Opsi karyawan (non-HR hanya dirinya sendiri) | salah satu: `hr.attendance.list:view`, `hr.attendance.manual:view`, `hr.leave.request:view` |
| `/api/hr/attendance/lookups/symbols` | `openManual()` / `openEdit()` (`loadSymbols`) | Opsi simbol absensi | idem |
| `/api/hr/attendance/{id}` | klik "Detail" / "Koreksi" | Detail 1 baris (isi form koreksi) | `hr.attendance.list:detail` |

> Halaman daftar **memuat data saat mount** (bukan halaman laporan "Tampilkan"); aturan "no auto-load" CLAUDE.md §7 berlaku untuk halaman Laporan, termasuk `AttendanceRecapReportView`.

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Semua fungsi submit mengikuti pola: `submitting = true` → panggil `api.*` → `toast.success` → `finally submitting = false`; error → `toast.error(e.message)` (ApiError memuat pesan server, termasuk 401/403/409/422).

**① Absen mandiri** — `AttendanceClockView.vue:46-61` `clock(clockType)`

```json
// POST /api/hr/attendance/clock   (satu-satunya field yang diterima BFF & api: extra=forbid)
{ "clock_type": "IN", "notes": "Kerja dari kantor" }
```

Toast sukses: "Absen masuk/pulang tercatat pukul HH:MM" (`res.return_time ?? res.arrive_time`), lalu `loadToday()`.
Respons `201` (IN) / `200` (OUT): `{attendance_id, attendance_date, attendance_status, arrival_status, arrive_time, return_time, work_hours}` (`service.py:120-138`).

**② Absensi manual HRD** — `AttendanceListView.vue:196-225` `submitManual()`

```json
// POST /api/hr/attendance/manual  → 201 {attendance_id, employee_id, attendance_date}
{
  "employee_id": "EMP-0001",
  "attendance_date": "2026-12-05",
  "attendance_status": "H",
  "arrive_time": "08:15",
  "return_time": "17:30",
  "attendance_symbol": "H",
  "notes": "Lupa absen"
}
```

**③ Koreksi** — `AttendanceListView.vue:227-245` `submitEdit()` → `PUT /api/hr/attendance/{attendance_id}`; body = `payloadFields()` (tanpa `employee_id` & `attendance_date`, **tidak bisa diubah**):

```json
{ "attendance_status": "I", "arrive_time": null, "return_time": null, "attendance_symbol": "I", "notes": "Izin sakit" }
```

**④ Import** — `AttendanceImportView.vue:69-107`

```text
POST /api/hr/attendance/import/preview   multipart/form-data  file=<xls|xlsx>
→ { preview_token, employee{employee_id,full_name}, summary{total_rows,valid_rows,invalid_rows}, rows[...], invalid_rows[...] }
POST /api/hr/attendance/import/commit    { "preview_token": "<uuid>" }
→ { succeeded_count, failed_count, succeeded[{attendance_id,attendance_date,attendance_status}], failed[{attendance_date,reason}] }
```

| Kode HTTP / error | Sumber | Perilaku FE |
|---|---|---|
| 401 `UNAUTHORIZED` | session habis | `client.ts` → redirect login |
| 403 `MENU_DENIED` / `FORBIDDEN` / `BRANCH_DENIED` / `EMPLOYEE_NOT_LINKED` | BFF/API | toast.error(pesan) |
| 409 `ALREADY_CLOCKED_IN`, `ALREADY_CLOCKED_OUT`, `CLOCK_IN_REQUIRED`, `ATTENDANCE_EXISTS`, `PREVIEW_INVALID`, `EMPLOYEE_INACTIVE` | API | toast.error(pesan) |
| 413/415/422 (file/format/validasi) | BFF `read_upload`, API parser, pydantic | toast.error; preview dikosongkan |

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, rekap, laporan

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: B1 (GET)

- **Daftar (tab Detail)** — baris: Tanggal (`dmy()`), Karyawan, Status, Simbol, Masuk, Pulang, Telat (menit), Lembur (jam), Jam Kerja, flag `meal_night`; paginasi di atas (`TablePagination`, default 25; `setPageSize`).
- **Rekap (tab Rekap)** — `summary_by_employee`: total hari, hadir/cuti/izin/sakit/alpa/tidak efektif, hari telat, total menit telat, total jam lembur, hari makan malam (`meal_night_days`, 0 bila `Lembur1` tidak berhak).
- **Detail** — `GET /{id}`; non-HR tidak menerima `notes`.
- **Koreksi** — tombol pensil hanya `isHrAdmin` ([A4](#cell-a4) ③).
- **Laporan Rekapitulasi Absensi** (`/hr/report/attendance-recap`, menu `hr.report.attendance-recap`) — **read-only**: BFF `hr/attendance_report.py:448-480` → report-api (`get_report_api` / `stream_report_export` `.xlsx`); filter cabang single-branch dikunci ke `primary_branch`. Tidak ada tulis DB; di luar cakupan matriks tulis.
- **Kode Absensi** (`/hr/parameter/attendance-codes`) — CRUD master `personalia.attendancesymbols` (`api-python/.../parameter/attendance_codes/service.py`), dokumen terpisah; hapus diblokir bila dipakai (`IN_USE`).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Prefix `/api/hr/attendance` (`bff-api/app/modules/hr/attendance.py:28`). Konteks yang **selalu dari session** (field klien bernama sama dibuang diam-diam, `_IGNORED_IDENTITY_KEYS` :51): `viewer_user_id`, `is_hr_admin`, `scope_branch`.

```python
# attendance.py:72-83
async def _is_hr_admin(request): return await has_menu(request, 'hr.attendance.manual', 'view')   # fail-closed
async def _ctx(request):  return {'viewer_user_id': session_user_id(request),
                                  'is_hr_admin': await _is_hr_admin(request), **branch_scope(request)}   # scope_branch
# attendance.py:61-69 — whitelist body: field di luar daftar (selain identitas yang diabaikan) → 422 "Field body tidak diizinkan"
def _body(raw, allowed): ...
```

| Method + path (BFF) | Gerbang `require_menu` | Whitelist body | Disuntik / ditimpa BFF | Target api-python | Baris |
|---|---|---|---|---|---|
| `GET /` | `hr.attendance.list`, `view` | – (query: `date_from`,`date_to`,`employee_id`,`status`,`page`,`page_size`≤200) | `viewer_user_id`, `is_hr_admin`, `scope_branch`; `date_to < date_from` → 422 | `GET /api/hr/attendance` | :115 |
| `GET /today` | `hr.attendance.clock`, `view` | – | `viewer_user_id` | `GET /api/hr/attendance/today` | :142 |
| `POST /clock` | `hr.attendance.clock`, `tambah` | `clock_type`, `notes` | konteks `_ctx` | `POST /clock` | :147 |
| `POST /manual` (201) | `hr.attendance.manual`, `tambah` | `employee_id`, `attendance_date`, `attendance_status`, `arrive_time`, `return_time`, `attendance_symbol`, `notes` | `resolve_branch(request, None)` (single-branch tanpa cabang utama → 403 `BRANCH_DENIED`; hasilnya tidak diteruskan, `scope_branch` dari `_ctx`) | `POST /manual` | :159 |
| `POST /import/preview` | `hr.attendance.import`, `view` + cek `_is_hr_admin` (403 `FORBIDDEN` "Aksi ini hanya untuk HRD.") | file | `read_upload(EXCEL_EXT, 2 MB)`; nama file diganti `import.<ext>` | `POST /import/preview` (multipart) | :172 |
| `POST /import/commit` | `hr.attendance.import`, `tambah` | `preview_token` | `_ctx` | `POST /import/commit` | :197 |
| `GET /lookups/employees` | salah satu `hr.attendance.list:view` / `hr.attendance.manual:view` / `hr.leave.request:view` | – (`search`≤100) | `_ctx` | `GET /lookups/employees` | :212 |
| `GET /lookups/symbols` | idem | – | – | `GET /lookups/symbols` | :224 |
| `GET /{attendance_id}` | `hr.attendance.list`, `detail` | – | `_ctx` | `GET /{id}` | :232 |
| `PUT /{attendance_id}` | `hr.attendance.manual`, `edit` | `attendance_status`, `arrive_time`, `return_time`, `attendance_symbol`, `notes` | `_ctx` | `PUT /{id}` | :241 |

Audit best-effort setelah downstream sukses (`_audit_ok` :95, `audit_hr`): event `attendance_clock`, `attendance_manual_created`, `attendance_import_previewed`, `attendance_import_committed`, `attendance_manual_updated` — hanya metadata ID/menu_key/jumlah (tanpa PII, isi file, atau `preview_token`).
Rujukan api-python: `hr/attendance/router.py:45-154` (route statis `/today`, `/clock`, `/manual`, `/import/*`, `/lookups/*` didefinisikan sebelum `/{attendance_id}`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Semua model `ConfigDict(extra="forbid")` (`hr/attendance/schema.py`).

| Model | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `ClockBody` (:14) | `clock_type` | `Literal["IN","OUT"]` | ya | – | – |
| | `notes` | `str \| None` | tidak | `None` | `max_length=300` |
| `ManualBody` (:33) | `employee_id` | `str` | ya | – | 1–20 karakter |
| | `attendance_date` | `date` | ya | – | (tidak boleh > hari ini: dicek di service, [B3](#cell-b3)) |
| | `attendance_status` | `Literal["H","I","S","A","C","T"]` | ya | – | – |
| | `arrive_time`, `return_time` | `str \| None` | tidak | `None` | `max_length=5`; `_check_hhmm` → `parse_hhmm` (`HH:MM` / `HH.MM`, jam ≤ 23, menit ≤ 59), selain itu "jam harus format HH:MM"; kosong/`-` → `None` |
| | `attendance_symbol` | `str \| None` | tidak | `None` | `max_length=10` |
| | `notes` | `str \| None` | tidak | `None` | `max_length=300` |
| `UpdateBody` (:52) | `attendance_status` (wajib), `arrive_time`, `return_time`, `attendance_symbol`, `notes` | idem `ManualBody` | – | – | idem; **tidak ada** `employee_id`/`attendance_date` |
| `ImportCommitBody` (:69) | `preview_token` | `UUID` | ya | – | – |

Query kontrak internal (router): `viewer_user_id` (`ViewerUserId`, max 50), `is_hr_admin` (bool, default `False` = fail-closed), `scope_branch` (`ScopeBranch`) — `router.py:42, 53-55`.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# service.py — helper
def _require_hr(is_hr_admin):                                 # :34
    if not is_hr_admin: tolak(403, 'FORBIDDEN', 'Aksi ini hanya untuk HRD.')
async def _self_employee(viewer_user_id, conn):               # :39
    actor = require_actor(viewer_user_id, 'viewer_user_id')   # kosong → 400 VALIDATION_ERROR (MissingIdentityError)
    emp = sql("B3.a", actor.upper())                          # access.resolve_viewer_employee
    if not emp: tolak(403, 'EMPLOYEE_NOT_LINKED', 'Akun Anda belum terhubung dengan data karyawan. Hubungi HRD.')

# rules.get_work_hours → repo.get_work_hours (repo.py:63)
rows = sql("B3.b")
if BEGINTIME/ENDTIME tidak ada / format salah: tolak(422, 'PARAMETER_MISSING', 'Parameter jam kerja (BEGINTIME/ENDTIME) belum diatur.')
meal_entitled = Lembur1.nilai_parameter > 0                   # nominal TIDAK pernah dikirim ke klien

# clock (service.py:100-138)
emp = await _self_employee(...); lock_employee(conn, emp, scope_branch)   # B3.c → 404 'Karyawan tidak ditemukan.' di luar cabang; 409 EMPLOYEE_INACTIVE bila isactive <> 'T'
if clock_type == 'IN':
    if row is not None:
        if row.arrive_time is not None: tolak(409, 'ALREADY_CLOCKED_IN', 'Absen datang hari ini sudah tercatat.')
        else:                           tolak(409, 'ATTENDANCE_EXISTS', 'Status absensi hari ini sudah ada. Hubungi HRD.')
else:  # OUT
    if row is None or row.arrive_time is None: tolak(409, 'CLOCK_IN_REQUIRED', 'Belum ada absen datang hari ini.')
    if row.return_time is not None:            tolak(409, 'ALREADY_CLOCKED_OUT', 'Absen pulang hari ini sudah tercatat.')

# manual (service.py:206-226)
_require_hr(is_hr_admin)
lock_employee(conn, body.employee_id.strip(), scope_branch)               # di luar cabang → 404
if body.attendance_date > now.date(): tolak(422, 'VALIDATION_ERROR', 'Tanggal absensi tidak boleh melewati hari ini.')
_check_symbol(conn, body.attendance_symbol)                               # B3.d → 422 'Kode absensi tidak terdaftar.'
if get_attendance_on_date(emp, date, for_update=True): tolak(409, 'ATTENDANCE_EXISTS', 'Absensi pada tanggal tersebut sudah ada. Gunakan koreksi.')
fields = rules.compute_fields(status, arrive, ret, hours)                 # format jam salah → 422 'Format jam harus HH:MM.'

# update (service.py:229-243)
_require_hr; row = get_attendance_detail(id, scope_branch, for_update=True) → None → 404 'Data absensi tidak ditemukan.'
_check_symbol; fields = compute_fields(...)
```

```sql
-- B3.a  pemetaan akun → karyawan (access.py:resolve_viewer_employee)
SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc WHERE upper(lc.login) = $1 LIMIT 1;

-- B3.b  jam kerja & hak makan malam (repo.py:63-70)
SELECT kode_parameter AS code, nilai_parameter AS numeric_value, nilai_parameter_string AS text_value
FROM personalia.parameterglobal WHERE kode_parameter IN ('BEGINTIME', 'ENDTIME', 'Lembur1');

-- B3.c  kunci baris karyawan + scope cabang (common.py:lock_employee)
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active, e.employeestatus AS employment_status,
       e.careerhistoryid AS career_history_id, e.workunitid AS work_unit_id, e.positionid AS position_id,
       e.rankhistoryid AS rank_history_id, e.rank AS rank
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2]  FOR UPDATE OF e;

-- B3.d  simbol terdaftar (repo.py:83-88; dicek dalam Python `any(s.symbol == symbol)`)
SELECT attendancesymbol AS symbol, symboldescription AS description, attendancestatus AS attendance_status
FROM personalia.attendancesymbols ORDER BY attendancesymbol;

-- B3.e  absensi pada tanggal tsb (repo.py:146-158)
SELECT a.attendanceid AS attendance_id, a.employeeid AS employee_id, to_char(a.attendancedate,'YYYY-MM-DD') AS attendance_date,
       a.attendancestatus AS attendance_status, a.arrivalstatus AS arrival_status, a.attendancesymbol AS attendance_symbol,
       a.arrivetime AS arrive_time, a.returntime AS return_time
FROM personalia.attendance a WHERE a.employeeid = $1 AND CAST(a.attendancedate AS DATE) = $2 [FOR UPDATE];

-- B3.f  jam server sebagai satu-satunya sumber waktu absen mandiri (repo.py:91-94)
SELECT LOCALTIMESTAMP AS now_ts;
```

**Rumus kolom turunan** — `rules.py` (hasil dihitung ulang server pada manual, koreksi, dan import; klien tidak mengirim telat/lembur):

```python
# compute_fields(status, arrive, ret, hours)  rules.py:98
if status not in {'H', 'T'}:                              # I/S/A/C → jam & telat/lembur dikosongkan (parity legacy)
    return (status, arrival_status=None, arrive=None, ret=None, late=0, overtime=0)
late = max(0, menit(arrive) - menit(hours.begin))         # rules.py:66; arrive None → 0
overtime = max(0, menit(ret) - menit(hours.end))          # rules.py:72; ret None → 0
arrival_status = 'NO' if arrive is None else ('TT' if late > 0 else 'NO')   # rules.py:82
# tampilan (service._present): work_hours = (ret - arrive)/60 (2 desimal) bila keduanya ada; meal_night = Lembur1>0 AND ret > 20:00
```

**Validasi import** — `service._classify` (:248-278), per baris Excel, urutan pemeriksaan:

| Urutan | Kondisi | Kode alasan (`invalid_rows[].reason`) |
|---|---|---|
| 1 | parser: tanggal/jam tidak dapat dibaca | `FORMAT_TIDAK_VALID` |
| 2 | tanggal kosong atau `> hari ini` | `TANGGAL_MASA_DEPAN` |
| 3 | tanggal sudah muncul di file | `DUPLIKAT_DI_FILE` |
| 4 | tanggal sudah ada di `attendance` karyawan tsb | `SUDAH_ADA` |
| 5 | kolom simbol kosong | `SIMBOL_KOSONG` |
| 6 | simbol tidak ada di `attendancesymbols` atau statusnya di luar `H/I/S/A/C/T` | `SIMBOL_TIDAK_VALID` |
| – | lolos | `status` diturunkan dari **simbol** (`sym.attendance_status`), jam → `compute_fields` |

Tingkat file (`import_parser.py`, `UploadError`): ekstensi ∈ {xls, xlsx} (415), ukuran ≤ 2 MB (413), signature OLE2/ZIP harus cocok ekstensi (415), batas zip-bomb (≤ 2000 entri, ≤ 50 MB terdekompres → 413), ≤ 400 baris data (422 "Jumlah baris melebihi 400"), sel B7 NIP mesin `^[A-Za-z0-9_-]{1,20}$` (422), file kosong (422). Layout: B7 = NIP mesin (`employee.attendanceid`), data mulai baris 12 sampai sel A kosong / `TOTAL`; A = tanggal, B = jam datang, E = jam pulang, L = simbol; kolom telat/lembur di file **diabaikan**.

```sql
-- B3.g  karyawan dari NIP mesin, dalam scope cabang (repo.py:99-107); hasil ≠ 1 baris → 422 'NIP mesin pada file tidak terdaftar di cabang Anda.'
SELECT e.employeeid AS employee_id, i.individuname AS full_name
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.attendanceid = $1 [AND i.branchcode = $2] LIMIT 2;

-- B3.h  tanggal yang sudah ada dalam rentang file (repo.py:245-251)
SELECT to_char(a.attendancedate,'YYYY-MM-DD') AS day FROM personalia.attendance a
WHERE a.employeeid = $1 AND CAST(a.attendancedate AS DATE) BETWEEN $2 AND $3;
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5) · (bukan jalur otorisasi — rujukan mesin maker-checker tidak berlaku: [../finance/00-authorization.md](../finance/00-authorization.md))

Kehadiran **tidak** membuat `otorisasi.submission`; tidak ada limit, hold guard, atau approver. Pengendalian integritas:

| Mekanisme | Implementasi | Rujukan |
|---|---|---|
| Batas transaksi | `async with transaction() as conn:` per aksi (clock, manual, koreksi, import commit); rollback otomatis bila exception | `service.py:102, 209, 234, 328` |
| Serialisasi per karyawan | `lock_employee` = `SELECT ... FROM personalia.employee ... FOR UPDATE OF e` di awal transaksi (clock, manual, import commit) | `common.py:lock_employee`, `service.py:104, 211, 334` |
| Kunci baris absensi | `get_attendance_on_date(..., for_update=True)` / `get_attendance_detail(..., for_update=True)` (`FOR UPDATE OF a`) | `repo.py:156-157, 181-182` |
| Generator ID | `next_attendance_id`: `pg_advisory_xact_lock(8_005_200)` → `MAX(attendanceid)` → `nextval('personalia.seq_attendance')`; bila `val <= max` → `setval(max+1)`. Kunci advisory sama dipakai aktivasi cuti ([05](05-leave.md#cell-b5-6)) | `repo.py:22, 256-266` |
| Tanpa duplikat | unique index `uq_attendance_employee_date` + `ON CONFLICT (employeeid, CAST(attendancedate AS DATE)) DO NOTHING` | `repo.py:281`, DDL `005_hr_attendance_leave.sql` §1 |
| Idempotensi clock | OUT hanya `WHERE returntime IS NULL` (`RETURNING`) | `repo.py:303-313` |
| Maker ≠ user lain | self-only: non-HR dipaksa ke karyawan dari `viewer_user_id`; baris orang lain → 404 (cek kepemilikan di SQL sebelum baca) | `service.py:170-175, 194-200` |

Urutan tulis tiap aksi: **clock** `lock_employee → LOCALTIMESTAMP → get_work_hours → get_attendance_on_date(FOR UPDATE) → (IN) next_attendance_id → INSERT | (OUT) UPDATE`.
**manual** `lock_employee → now → cek tanggal → cek simbol → cek duplikat(FOR UPDATE) → get_work_hours → compute_fields → next_attendance_id → INSERT`.
**koreksi** `get_attendance_detail(FOR UPDATE OF a) → cek simbol → get_work_hours → compute_fields → UPDATE`.
**import preview** (di luar transaksi bisnis) `DELETE kedaluwarsa → INSERT staging`; **import commit** `claim_preview (UPDATE consumed_at) → lock_employee → (per baris) next_attendance_id + INSERT ... ON CONFLICT`.

<a id="cell-b5"></a>
### Cell B5 · Posting ke tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

```python
# Ringkasan pemanggil per aksi
clock IN      → B5.5 (id) → B5.1 INSERT (status 'H', jam server)
clock OUT     → B5.2 UPDATE returntime
manual        → B5.5 (id) → B5.1 INSERT (nilai turunan dari compute_fields)
koreksi       → B5.3 UPDATE
import preview→ B5.4a (hapus kedaluwarsa) → B5.4b INSERT staging
import commit → B5.4c UPDATE klaim token → untuk tiap entri: B5.5 + B5.1 (notes = 'Import File HRD')
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · `INSERT personalia.attendance`

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.6

```sql
-- B5.1  attendance/repo.py:275-286 (insert_attendance)
INSERT INTO personalia.attendance (
  attendanceid, employeeid, attendancedate, attendancestatus, arrivalstatus, description,
  arrivetime, returntime, arriveovertime, arriveovertimeminute, returnovertime, totalovertime,
  arrivaluserinput, returnuserinput, attendancesymbol, statusenum
) VALUES ($1, $2, CAST($3 AS TIMESTAMP), $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $13, $14, $14)
ON CONFLICT (employeeid, CAST(attendancedate AS DATE)) DO NOTHING
RETURNING attendanceid AS attendance_id;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `attendanceid` ($1) | `next_attendance_id(conn)` | sequence + advisory lock ([B5.5](#cell-b5-5)) |
| `employeeid` ($2) | clock: karyawan dari `logincorporate`; manual: `body.employee_id.strip()`; import: `claimed.employee_id` | lookup / payload / staging |
| `attendancedate` ($3) | `datetime.combine(date, time.min)` (tengah malam) | clock: `LOCALTIMESTAMP::date` (server); manual: `payload.attendance_date`; import: `entry.attendance_date` |
| `attendancestatus` ($4) | clock: `'H'` (konstanta); manual: `payload.attendance_status`; import: `status` dari simbol | konstanta / payload / lookup `attendancesymbols` |
| `arrivalstatus` ($5) | `'NO'` / `'TT'` / `NULL` (`rules.arrival_status_for`; `NULL` bila status bukan H/T) | turunan |
| `description` ($6) | clock/manual: `notes`; import: `'Import File HRD'` | payload / konstanta (⚠ varchar(100), [Catatan](#catatan-review) #1) |
| `arrivetime` ($7) | clock: jam server (`microsecond=0`); manual: `parse_hhmm(arrive_time)`; import: `entry.arrive_time`; `NULL` bila status ∉ {H,T} | server / payload |
| `returntime` ($8) | clock IN: `NULL`; manual: `parse_hhmm(return_time)`; import: `entry.return_time` | idem |
| `arriveovertime` ($9) | `float(late_minutes // 60)` (jam telat, bulat) | turunan (`_overtime_cols`, repo.py:57) |
| `arriveovertimeminute` ($10) | `late_minutes % 60` | turunan |
| `returnovertime` ($11) | `round(overtime_minutes / 60, 2)` | turunan |
| `totalovertime` ($12) | nilai yang sama dengan `returnovertime` | turunan |
| `arrivaluserinput` ($13) | `actor` = `viewer_user_id` (strip, tidak di-uppercase) | session |
| `returnuserinput` ($13) | `actor` (sama) | session |
| `attendancesymbol` ($14) | `payload.attendance_symbol` / `entry.attendance_symbol`; clock: `NULL` | payload |
| `statusenum` ($14) | sama dengan `attendancesymbol` ⚠ (kolom `statusenum` varchar(10) diisi kode simbol) | payload |
| `overtime1`…`overtime5`, `arrivalterminalinput`, `returnterminalinput` | **tidak diisi** (`NULL`) ⚠ [Catatan](#catatan-review) #3 | – |

Cabang nilai: status ∈ {I,S,A,C} → `arrivalstatus/arrivetime/returntime = NULL`, `arriveovertime*`, `returnovertime`, `totalovertime` = 0 (`compute_fields`).
Clock IN: `late` dihitung terhadap `BEGINTIME`; `overtime = 0` (jam pulang belum ada).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Absen pulang (`UPDATE personalia.attendance`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: [B3](#cell-b3) (clock OUT)

```sql
-- B5.2  repo.py:309-311 (set_clock_out) — hanya bila returntime masih kosong
UPDATE personalia.attendance
SET returntime = $2, returnovertime = $3, totalovertime = $3, returnuserinput = $4
WHERE attendanceid = $1 AND returntime IS NULL
RETURNING attendanceid AS attendance_id;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `returntime` ($2) | jam server (`microsecond=0`) | `LOCALTIMESTAMP` |
| `returnovertime`, `totalovertime` ($3) | `minutes_to_hours(max(0, jam_pulang − ENDTIME))` | turunan dari `ENDTIME` |
| `returnuserinput` ($4) | `actor` | session |

0 baris ter-update → `409 ALREADY_CLOCKED_OUT`. ⚠ `notes` pada body OUT **dibuang** (tidak ada kolom yang ditulis, lihat [Catatan](#catatan-review) #2).

<a id="cell-b5-3"></a>
#### Cell B5.3 · Koreksi (`UPDATE personalia.attendance`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: [B3](#cell-b3) (PUT)

```sql
-- B5.3  repo.py:293-296 (update_attendance) — satu baris, kunci baris sudah dipegang (FOR UPDATE OF a)
UPDATE personalia.attendance SET
  attendancestatus = $2, arrivalstatus = $3, arrivetime = $4, returntime = $5,
  arriveovertime = $6, arriveovertimeminute = $7, returnovertime = $8, totalovertime = $8,
  attendancesymbol = $9, statusenum = $9, description = $10, returnuserinput = $11
WHERE attendanceid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `attendancestatus` ($2), `attendancesymbol`/`statusenum` ($9), `description` ($10) | `body.attendance_status`, `body.attendance_symbol`, `body.notes` | payload |
| `arrivalstatus` ($3), `arrivetime` ($4), `returntime` ($5) | hasil `compute_fields` (kosong bila status ∉ {H,T}) | turunan |
| `arriveovertime` ($6), `arriveovertimeminute` ($7), `returnovertime`/`totalovertime` ($8) | dari telat & lembur hasil hitung ulang | turunan |
| `returnuserinput` ($11) | `actor` | session |
| `employeeid`, `attendancedate`, `arrivaluserinput` | **tidak diubah** | – |

Tidak ada pembanding "sebelum/sesudah" (tanpa tabel riwayat perubahan absensi; hanya audit BFF `attendance_manual_updated`).

<a id="cell-b5-4"></a>
#### Cell B5.4 · Staging import (`personalia.attendance_import_preview`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: [B3](#cell-b3) (import)

```sql
-- B5.4a  repo.py:322 (insert_preview) — bersih-bersih tiap preview
DELETE FROM personalia.attendance_import_preview WHERE expires_at < now() - INTERVAL '1 day';

-- B5.4b  repo.py:324-330 — hanya bila ada ≥ 1 baris valid
INSERT INTO personalia.attendance_import_preview
  (preview_token, user_id, branch_scope, employee_id, payload, created_at, expires_at, consumed_at)
VALUES ($1, $2, $3, $4, CAST($5 AS JSONB), now(), now() + INTERVAL '30 minutes', NULL);

-- B5.4c  repo.py:335-341 (claim_preview) — di dalam transaksi commit; token sekali pakai
UPDATE personalia.attendance_import_preview SET consumed_at = now()
WHERE preview_token = $1 AND user_id = $2 AND branch_scope = $3 AND consumed_at IS NULL AND expires_at > now()
RETURNING employee_id, payload;
```

| Kolom (B5.4b) | Nilai | Asal |
|---|---|---|
| `preview_token` | `uuid.uuid4()` | server |
| `user_id` | `actor` (`viewer_user_id`) | session |
| `branch_scope` | `scope_branch or ''` | session (BFF `branch_scope`) |
| `employee_id` | karyawan hasil `find_employee_by_nip` | lookup B3.g |
| `payload` | JSON array baris valid (`line, attendance_date, attendance_status, attendance_symbol, arrival_status, arrive_time, return_time, late_minutes, overtime_minutes`) | hasil `_classify` |
| `expires_at` | `now() + 30 menit` (`PREVIEW_TTL_MINUTES`) | konstanta |

Klaim gagal (token bukan milik user, beda cabang, sudah dipakai, kedaluwarsa) → `409 PREVIEW_INVALID` "Token preview tidak valid, sudah kedaluwarsa, atau sudah dipakai. Unggah ulang file.".
`claim_preview` dan penulisan absensi berada di **satu transaksi**: bila langkah sesudahnya melempar exception (mis. `lock_employee` → 409 `EMPLOYEE_INACTIVE`), klaim ikut rollback dan token tidak terbakar.

<a id="cell-b5-5"></a>
#### Cell B5.5 · Generator `attendanceid`

> 🧭 Bagian dari [B5](#cell-b5) · Dipakai oleh B5.1

```sql
-- B5.5  repo.py:258-265 (next_attendance_id)
SELECT pg_advisory_xact_lock($1);                                       -- $1 = 8005200 (LOCK_KEY_ATTENDANCE_ID)
SELECT COALESCE(MAX(a.attendanceid), 0) AS cur FROM personalia.attendance a;
SELECT nextval('personalia.seq_attendance') AS val;
SELECT setval('personalia.seq_attendance', $1, true);                    -- hanya bila val <= cur → $1 = cur + 1
```

`personalia.attendance.attendanceid` = `integer NOT NULL` **tanpa DEFAULT** (cek `information_schema` dev) — ID wajib diberikan aplikasi. Kunci advisory bersifat transaksi (`xact`) → dilepas saat COMMIT/ROLLBACK.

<a id="cell-b5-6"></a>
#### Cell B5.6 · Penulis lain ke tabel yang sama

> 🧭 Bagian dari [B5](#cell-b5) · Referensi lintas dokumen

| Penulis | Cara | Dokumen |
|---|---|---|
| Aktivasi cuti/izin | `INSERT personalia.attendance (attendanceid, employeeid, attendancedate, attendancestatus, description)` per hari kerja, status `C` (cuti) / `I` (izin), `ON CONFLICT DO NOTHING` | [05-leave.md](05-leave.md#cell-b5-6) |
| Data legacy | baris historis (DB dev: 5.061 baris; `overtime1..5` seluruhnya 0) | – |

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Clock IN pertama hari ini | `201` | +1 baris `attendance` (status H, `arrivetime` server) | `{attendance_id, attendance_date, attendance_status:'H', arrival_status, arrive_time, return_time:null, work_hours:null}` |
| Clock IN lagi (sudah ada jam datang) | `409 ALREADY_CLOCKED_IN` | – | – |
| Clock IN, baris hari ini sudah ada tanpa jam datang (mis. HRD input `A`/`C`) | `409 ATTENDANCE_EXISTS` | – | – |
| Clock OUT sesudah IN | `200` | `returntime`, `returnovertime`, `totalovertime`, `returnuserinput` terisi | `{…, return_time, work_hours}` |
| Clock OUT tanpa IN / sudah OUT | `409 CLOCK_IN_REQUIRED` / `409 ALREADY_CLOCKED_OUT` | – | – |
| Akun belum terhubung `logincorporate` | `403 EMPLOYEE_NOT_LINKED` | – | – |
| Manual valid | `201` | +1 baris `attendance` | `{attendance_id, employee_id, attendance_date}` |
| Manual: bukan HRD | `403 FORBIDDEN` | – | – |
| Manual: karyawan di luar cabang / tidak ada | `404 NOT_FOUND` "Karyawan tidak ditemukan." | – | – |
| Manual: tanggal masa depan / simbol tak terdaftar / jam salah | `422 VALIDATION_ERROR` | – | – |
| Manual: absensi tanggal itu sudah ada | `409 ATTENDANCE_EXISTS` | – | – |
| Koreksi valid | `200` | 1 baris `attendance` di-UPDATE | `{attendance_id, employee_id, attendance_date}` |
| Koreksi: id tidak ada / di luar cabang | `404` "Data absensi tidak ditemukan." | – | – |
| Preview: ada baris valid | `200` | +1 baris `attendance_import_preview` | `{preview_token, employee, summary, rows, invalid_rows}` |
| Preview: semua baris tidak valid | `200`, `preview_token = null` | tidak ada staging | `rows=[]` |
| Preview: NIP tidak terdaftar di cabang | `422` "NIP mesin pada file tidak terdaftar di cabang Anda." | – | – |
| Commit sukses | `200` | N baris `attendance` (+ `consumed_at` terisi) | `{succeeded_count, failed_count, succeeded[], failed[]}` |
| Commit: sebagian bentrok (`ON CONFLICT`) | `200`, `failed[].reason='SUDAH_ADA'` | hanya baris yang tidak bentrok (commit parsial dalam satu transaksi) | idem |
| Commit: token invalid | `409 PREVIEW_INVALID` | – | – |
| Parameter jam kerja kosong | `422 PARAMETER_MISSING` | – | – |
| Tanpa `viewer_user_id` | `400 VALIDATION_ERROR` ("Identitas pengguna (viewer_user_id) wajib diisi") | – | – |

<a id="cell-b7"></a>
### Cell B7 · Query baca (list, rekap, detail, lookup)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

```python
# service.list_attendance (:162-188)
if date_to < date_from: tolak(422, 'Tanggal akhir tidak boleh sebelum tanggal awal.')
if (date_to - date_from).days > 366: tolak(422, 'Rentang tanggal maksimal 366 hari.')
self_emp = None if is_hr_admin else _self_employee(viewer_user_id)
if self_emp and requested and requested != self_emp: return kosong        # non-HR tidak bisa melihat orang lain
rows, total   = sql("B7.a")      # paging, urut attendancedate DESC, employeeid
summary       = sql("B7.b")      # GROUP BY karyawan, LIMIT 500, rentang & filter sama (BUKAN hanya halaman aktif)
```

```sql
-- B7.a  list (repo.py:30-38, 186-213) — scope cabang lewat individu.branchcode (attendance tak punya branch_code)
SELECT a.attendanceid AS attendance_id, e.employeeid AS employee_id, i.individuname AS full_name, w.description AS work_unit_name,
       p.description AS position_name, i.branchcode AS branch_code, to_char(a.attendancedate,'YYYY-MM-DD') AS attendance_date,
       a.attendancestatus AS attendance_status, a.arrivalstatus AS arrival_status, a.attendancesymbol AS attendance_symbol,
       a.arrivetime AS arrive_time, a.returntime AS return_time,
       CAST(COALESCE(a.arriveovertime,0) AS INTEGER)*60 + COALESCE(a.arriveovertimeminute,0) AS late_minutes,
       COALESCE(a.totalovertime,0) AS overtime_hours
FROM personalia.attendance a JOIN personalia.employee e ON e.employeeid = a.employeeid
JOIN personalia.individu i ON i.individuid = e.individuid
LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid LEFT JOIN personalia.position p ON p.positionid = e.positionid
WHERE CAST(a.attendancedate AS DATE) BETWEEN $1 AND $2 [AND e.employeeid = $n] [AND a.attendancestatus = $n] [AND i.branchcode = $n]
ORDER BY a.attendancedate DESC, e.employeeid LIMIT $x OFFSET $y;

-- B7.b  rekap per karyawan (repo.py:216-242): COUNT(*) total_days; SUM(CASE attendancestatus='H'|'C'|'I'|'S'|'A'|'T') present/leave/permit/sick/absent/ineffective;
--       late_days = jumlah baris dengan arriveovertime>0 OR arriveovertimeminute>0; late_minutes_total; overtime_hours_total = SUM(totalovertime);
--       meal_night_days = SUM(CASE WHEN a.returntime > '20:00' THEN 1 ELSE 0 END)    -- $k = MEAL_CUTOFF
-- B7.c  detail (repo.py:161-183): kolom list + a.description AS notes; non-HR menambah AND a.employeeid = $n (anti-IDOR); FOR UPDATE OF a bila untuk koreksi
-- B7.d  lookup karyawan (repo.py:110-130): employee aktif (isactive='T'), ILIKE nama/ID (karakter LIKE di-escape), self_employee untuk non-HR, LIMIT 200
```

---

## Matriks skenario → data terbentuk

| Skenario | `attendance` | `attendance_import_preview` | Kolom khas |
|---|---|---|---|
| Clock IN pertama hari ini | I × 1 | – | `H`, `arrivetime`=jam server, `arrivalstatus` NO/TT, `description`=notes |
| Clock IN duplikat | – (409) | – | – |
| Clock OUT sesudah IN | U × 1 | – | `returntime`, `returnovertime`=`totalovertime`, `returnuserinput` |
| Manual `H`/`T` + jam | I × 1 | – | telat & lembur dihitung dari `BEGINTIME`/`ENDTIME` |
| Manual `I`/`S`/`A`/`C` | I × 1 | – | jam & telat/lembur dikosongkan/0; simbol opsional |
| Manual tanggal sudah ada | – (409) | – | – |
| Koreksi (apa pun) | U × 1 | – | `employeeid`/`attendancedate`/`arrivaluserinput` tetap |
| Import preview, ≥ 1 baris valid | – | I × 1 (JSONB N baris) | TTL 30 mnt |
| Import preview, 0 baris valid | – | – | `preview_token=null` |
| Import commit, semua baris baru | I × N | U × 1 (`consumed_at`) | `description='Import File HRD'`, status dari simbol |
| Import commit, sebagian sudah ada | I × (N−k) | U × 1 | `failed[]` memuat `SUDAH_ADA` × k |
| Import commit, token invalid/kedaluwarsa | – | – | 409 |
| Aktivasi cuti/izin (modul Cuti) | I × (hari kerja) | – | `C`/`I`, `description`='Cuti Kerja'/'Izin Kerja' — [05](05-leave.md) |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `web-vue/src/modules/hr/routes.ts:90-114` | – |
| Clock FE → BFF | A4/B1 | `AttendanceClockView.vue:46-61` → `bff-api/.../hr/attendance.py:147-156` | – |
| Gerbang menu + konteks session | B1 | `attendance.py:72-80, 61-69` | – |
| Validasi body | B2 | `api-python/.../attendance/schema.py:14-69` | – |
| Pemetaan akun → karyawan | B3 | `hr/access.py:resolve_viewer_employee`, `service.py:39-44` | B3.a |
| Jam kerja & rumus turunan | B3 | `repo.py:63-80`, `rules.py:66-98` | B3.b |
| Kunci karyawan | B3/B4 | `hr/common.py:lock_employee`, `service.py:104, 211, 334` | B3.c |
| Cek duplikat | B3 | `repo.py:146-158` | B3.e |
| ID baru | B5.5 | `repo.py:256-266` | B5.5 |
| INSERT absensi | B5.1 | `repo.py:269-287` | B5.1 |
| UPDATE clock-out | B5.2 | `repo.py:303-313` | B5.2 |
| UPDATE koreksi | B5.3 | `repo.py:290-300` | B5.3 |
| Parser Excel | B3 | `attendance/import_parser.py` (`read_excel_upload`, `parse_single_employee_sheet`) | – |
| Klasifikasi baris import | B3 | `service.py:248-278` | B3.g, B3.h |
| Staging preview / klaim token | B5.4 | `repo.py:318-347` | B5.4a–c |
| Commit import | B4/B5 | `service.py:325-361` | B5.4c, B5.1 |
| Query baca | B7 | `repo.py:186-251`, `service.py:162-201` | B7.a–d |
| DDL guard & staging | – | `infra/db/migrations/personalia/005_hr_attendance_leave.sql` | – |

---

## Catatan review

Bukti `file:baris` dari kode; poin bertanda *(DDL dev)* telah dicek read-only ke `mziss_laz_dev` (`information_schema`/`pg_indexes`). Belum diuji E2E; skema produksi belum dicek.

| # | Temuan | Bukti | Dampak |
|---|---|---|---|
| 1 | ⚠ **Panjang `notes` melebihi kolom DB.** `ClockBody.notes`/`ManualBody.notes`/`UpdateBody.notes` = `max_length=300`, tetapi `personalia.attendance.description` = `varchar(100)` *(DDL dev)*. Input 101–300 karakter lolos FE/BFF/pydantic lalu gagal di INSERT/UPDATE (`StringDataRightTruncation`) | `schema.py:14,33,52`; FE tanpa `maxlength` (`AttendanceClockView.vue`, `AttendanceListView.vue`) | HTTP 500 (bukan 422) dan transaksi rollback; clock-in dengan catatan panjang gagal total |
| 2 | ⚠ **Catatan pada absen pulang dibuang.** `service.clock` jalur OUT tidak meneruskan `body.notes` ke `set_clock_out` (hanya `returntime`, lembur, `returnuserinput`); FE tetap mengirim `notes` pada OUT dan menampilkan toast sukses | `service.py:130-138`, `repo.py:303-313`, `AttendanceClockView.vue:49-52` | Catatan karyawan hilang diam-diam |
| 3 | ⚠ **`overtime1`…`overtime5` tidak pernah diisi** oleh insert/update kehadiran (hanya `arriveovertime*`, `returnovertime`, `totalovertime`). Di DB dev 0 dari 5.061 baris punya nilai non-nol. Penggajian membaca kolom tersebut sebagai variabel formula `OT1…OT5` → selalu 0 (hanya `OTT` = `SUM(totalovertime)` bermakna) | `repo.py:275-286`; `payroll/repo.py:238-247` ([06](06-payroll.md#catatan-review) #3) | Formula gaji lembur berbasis `OT1–OT5` menghasilkan 0 |
| 4 | ⚠ **Simbol tidak diverifikasi konsisten dengan status** pada manual/koreksi: `_check_symbol` hanya memastikan simbol ada di `attendancesymbols`; status diambil dari `body.attendance_status`. Di jalur import, status justru diturunkan dari simbol | `service.py:56-60, 215, 238` vs `service.py:262-267` | Baris dapat bertanda status `H` dengan simbol bermakna cuti (data tidak konsisten) |
| 5 | ⚠ **Penentuan "HRD" tidak seragam antar sub-fitur.** Kehadiran: `is_hr_admin` = pemegang menu `hr.attendance.manual:view` (`attendance.py:72-74`). Cuti & penggajian: `pii_tier` dari **nama role** (`_common.py:90-103`, `payroll.py:41-56`) | idem | Role baru yang diberi menu tetapi tidak masuk daftar role (atau sebaliknya) mendapat akses berbeda di tiap fitur |
| 6 | ⚠ **Update koreksi hanya mengubah `returnuserinput`**; `arrivaluserinput` tetap pembuat awal, dan tidak ada riwayat nilai sebelum/ sesudah koreksi (hanya audit BFF `attendance_manual_updated` berisi ID) | `repo.py:293-296` | Jejak audit koreksi lemah di level DB |
| 7 | ⚠ **Aktor (`viewer_user_id`) boleh sampai 50 karakter, sedangkan kolom `arrivaluserinput`/`returnuserinput` = varchar(20)** *(DDL dev)*; aktor ditulis apa adanya dari session (tanpa `.upper()` di api-python) | `access.py:ViewerUserId`, `repo.py:283-284` | Username > 20 karakter → 500 (kemungkinan kecil, tergantung data user) |
| 8 | ⚠ **Import: preview tidak memeriksa karyawan aktif, commit memeriksa** (`lock_employee(require_active=True)`): preview sukses → commit `409 EMPLOYEE_INACTIVE` (token ikut rollback sehingga masih bisa dipakai, tetapi tidak akan pernah berhasil) | `service.py:287-296` vs `:334`, `common.py:lock_employee` | UX membingungkan untuk karyawan nonaktif |
| 9 | ⚠ **Hari makan malam**: kriteria `returntime > 20:00` di kehadiran (`MEAL_CUTOFF`, repo.py:238) vs `EXTRACT(HOUR FROM returntime) >= 20` di penggajian (`payroll/repo.py:244`) — berbeda pada tepat 20:00:00 dan penggajian mengabaikan hak `Lembur1` | `rules.py:21, 78`; `payroll/repo.py:244` | Jumlah `UML` di slip dapat berbeda dari `meal_night_days` laporan |
| 10 | ℹ Daftar tidak membatasi jumlah baris rekap ke halaman aktif: `summary_by_employee` dihitung atas **seluruh rentang** (maks 500 karyawan, `SUMMARY_LIMIT`), `rows` dipaginasi — rentang ≤ 366 hari | `service.py:27-28, 176-183` | Hanya catatan perilaku; tanpa bug |
| 11 | ℹ Unique index `uq_attendance_employee_date` dan seed menu sudah ada di DB dev; produksi bergantung pada urutan apply 005 (idempoten, dilewati bila ada duplikat — `RAISE NOTICE`) | `005_hr_attendance_leave.sql` §1 | Bila indeks tidak terbentuk di produksi, `ON CONFLICT (employeeid, CAST(attendancedate AS DATE))` akan error (tidak ada arbiter) |
