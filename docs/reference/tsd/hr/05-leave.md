# TSD HR / Kepegawaian — Cuti Kerja & Plafond (tulis langsung · 2 tahap review → aktivasi · `personalia.offwork*`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian (`hr`) · review DB & alur proses |
| Fungsi | Plafond cuti (buat/ubah/sinkron/reset/tutup tahun), pengajuan cuti-izin oleh karyawan, **tinjauan (tahap 1)** oleh atasan/HR, **aktivasi (tahap 2)** oleh HR (potong plafond + buat absensi), riwayat |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.leave.quota` (view, tambah, edit) · `hr.leave.request` (view, tambah) · `hr.leave.review` (view, detail, edit) · `hr.leave.activation` (view, detail, edit) · `hr.leave.history` (view, detail) |
| entity_type | **– (tidak lewat `otorisasi.submission`)**. Maker-checker milik sendiri: status `offwork.applicationstatus` × `offworkstatus` + aturan "pemohon ≠ peninjau ≠ pengaktivasi" (K8) |
| Kode transaksi | – (bukan transaksi keuangan; tidak ada jurnal) |
| File acuan FE | `web-vue/src/modules/hr/views/leave/{LeaveQuotaView,LeaveRequestView,LeaveReviewView,LeaveActivationView,LeaveHistoryView}.vue`, `components/leave/LeaveRequestDetailModal.vue`, `types/leave.ts`, `routes.ts:116-143` |
| File acuan BFF | `bff-api/app/modules/hr/leave.py`, `hr/_common.py` (`read_scope`, `pii_tier_for`, `require_any_menu_actions`) |
| File acuan api-python | `api-python/app/modules/hr/leave/{router,schema,service,repo}.py`; `hr/{access,common,errors}.py` |
| DDL / seed | `infra/db/migrations/personalia/005_hr_attendance_leave.sql`, `infra/db/migrations/seed/seed-menu-hr-attendance-leave.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Dasar domain HR (PII tier, scope cabang): [ADR-0003](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md).
> Aktivasi menulis baris absensi ke tabel yang dibahas di [04-attendance.md](04-attendance.md#cell-b5-1).

Ringkasan:

1. **Plafond** (`personalia.offworkplafond`, satu baris per karyawan): HR membuat (`POST /quotas`), mengubah (`PUT /quotas/{employee_id}`), menyinkronkan karyawan baru (`/quotas/sync-missing`), mereset sisa tahun lalu (`/quotas/reset-previous`), dan menutup tahun (`/quotas/year-rollover`, idempoten per tahun × cabang lewat `offwork_rollover_log`).
2. **Pengajuan** (`POST /requests`): karyawan mengajukan untuk **dirinya sendiri** (jenis `R` cuti tahunan, `M` melahirkan/keguguran, `P` izin). Server menghitung jumlah **hari kerja Senin–Jumat** (`intervalday`); pengajuan masuk dengan status `applicationstatus='B'`, `offworkstatus='B'`.
   Insert 2 baris: `offwork` + subtipe (`offworkregular` / `offworkmaternity` / `offworkpermit`).
3. **Tahap 1 — Tinjauan** (`POST /requests/{id}/review`): atasan langsung (tier `supervisor`) atau HR (`full`) menyetujui (`applicationstatus='S'`) atau menolak (`'T'` + `rejection_reason` wajib). Tidak ada perubahan saldo/absensi.
4. **Tahap 2 — Aktivasi** (`POST /requests/{id}/activate`): hanya HR; dalam **satu transaksi** mengubah `offworkstatus='A'`, memotong plafond (kecuali cuti bersalin & izin Umroh), dan `INSERT` absensi tiap hari kerja (`C` untuk cuti, `I` untuk izin; `ON CONFLICT DO NOTHING`).
5. Tidak ada endpoint **batal/hapus pengajuan** maupun pembatalan aktivasi.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /hr/leave/{quotas,requests/new,review,activation,history}"]
        A2["A2 Layar: Quota · Request · Review · Activation · History"]
        A3["A3 Lookup: saldo saya · karyawan · daftar per stage"]
        A4["A4 Simpan: plafond · pengajuan · review · aktivasi"]
    end
    subgraph BFF["BFF · bff-api (hr/leave.py)"]
        B1["B1 require_menu(key, action) · whitelist body · actor_user_id ditimpa dari session<br/>pii_tier (role) · scope_branch · viewer_user_id dari session"]
    end
    subgraph API["api-python (hr/leave)"]
        B2["B2 Pydantic extra=forbid"]
        B3["B3 Validasi: tier · hari kerja · tumpang tindih · saldo · maker≠checker"]
        B4["B4 transaction(): lock → klaim status → tulis"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        P[("offworkplafond · offwork_rollover_log")]
        R[("offwork · offworkregular/maternity/permit")]
        AT[("attendance")]
    end
    subgraph F1["① PENGAJUAN & TINJAUAN — saldo/absensi belum disentuh"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4
        B4 --> R
        R -. "B/B" .-> RV{"Review"}
        RV -- "S (setuju)" --> SB["status S/B menunggu aktivasi"]
        RV -- "T (tolak + alasan)" --> TT(["selesai: T/B"])
    end
    subgraph F2["② AKTIVASI (HR) — satu transaksi"]
        SB --> ACT["B5.6 claim_activation S/B → S/A"]
        ACT --> DED[("UPDATE offworkplafond (potong)")]
        ACT --> ATT[("INSERT attendance C/I per hari kerja")]
    end
    B4 --> P
    DED --> P
    ATT --> AT
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan (plafond, pengajuan, review, aktivasi) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar per stage, detail, riwayat | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Posting ke tabel (B5.1–B5.8) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Query baca | Referensi | A3, A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/hr/leave/quotas` | `hr-leave-quota` | `LeaveQuotaView.vue` | `hr.leave.quota` |
| `/hr/leave/requests/new` | `hr-leave-request` | `LeaveRequestView.vue` | `hr.leave.request` |
| `/hr/leave/review` | `hr-leave-review` | `LeaveReviewView.vue` | `hr.leave.review` |
| `/hr/leave/activation` | `hr-leave-activation` | `LeaveActivationView.vue` | `hr.leave.activation` |
| `/hr/leave/history` | `hr-leave-history` | `LeaveHistoryView.vue` | `hr.leave.history` |

Rujukan: `web-vue/src/modules/hr/routes.ts:116-143`; key terdaftar di `shared/constants/menu-keys.ts:182-186`. Guard `beforeEach` kosmetik (redirect dashboard `?denied=`); BFF tetap 403 `MENU_DENIED`.

- Gating tombol memakai `usePermission(MENU_KEY)`: `LeaveQuotaView.vue:32` (`canAdd`, `canEdit`), `LeaveReviewView.vue:31` / `LeaveActivationView.vue:33` (`canDetail`, `canEdit`), `LeaveRequestView.vue:28` (`canAdd` → seluruh form `v-if="canAdd"`), `LeaveHistoryView.vue:31` (`canDetail`).
- Peran → menu (komentar seed `seed-menu-hr-attendance-leave.sql:30-40`): ADM/ADMIN/GA/SPVGA = seluruh 10 menu Kehadiran & Cuti (tanpa hapus); STAFF = `request` (view, tambah) + `history` (view, detail; own-only); MGR/GM/DIR = `review` (view, detail, edit) + `request` + `history` (hanya bawahan langsung).
- Tier data (BFF `_common.pii_tier_for`, dari **nama role** session): `full` = ADM/ADMIN/GA/SPVGA, `supervisor` = MGR/GM/DIR, selain itu `self` (fail-closed) — `bff-api/.../hr/_common.py:90-103`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**(a) Pengajuan Cuti — `LeaveRequestView.vue`** (tab `R` Cuti Tahunan · `M` Cuti Melahirkan · `P` Izin; komponen `DateField`, `Input`, `Select`, `Alert`, `Button`). **Tidak ada field karyawan** (ESS: pemohon = akun login).

| Label | v-model (`form.*`) | Tipe | Wajib | Validasi FE (`buildPayload` :95-141) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Tanggal Pengajuan | `application_date` (default `todayIso()`) | ISO | ya | kosong → "Tanggal pengajuan wajib diisi" | `DateField` | `application_date` |
| Alamat Selama Cuti | `offwork_address` | string | ya | kosong → "Alamat selama cuti wajib diisi" (⚠ tanpa `maxlength`; DB varchar(200), [Catatan](#catatan-review) #2) | `Input` | `offwork_address` |
| Tanggal Mulai | `begin` | ISO | ya | kosong → "Tanggal mulai dan selesai wajib diisi" | `DateField` | `<tipe>.offwork_begin` |
| Tanggal Selesai | `end` | ISO | ya | `end < begin` → "Tanggal selesai tidak boleh sebelum tanggal mulai"; `:min=form.begin` | `DateField` | `<tipe>.offwork_end` |
| Tahun Cuti (tab R) | `regular_year` (pilihan: tahun ini / tahun lalu) | `'YYYY'` | ya | – | `Select` | `regular.offwork_year` |
| Catatan (tab R) | `regular_note` | string | tidak | – | `Input` | `regular.note` (`'' → null`) |
| Jenis (tab M) | `maternity_type` | `'M'|'K'` | ya | – | `Select` (Melahirkan/Keguguran) | `maternity.maternity_type` |
| Jumlah Anak (tab M) | `children` | int | ya | integer 0–20 → "Jumlah anak harus 0–20" | `Input type=number` | `maternity.children` |
| Perkiraan Melahirkan (tab M) | `estimate_date` | ISO \| null | tidak | – | `DateField` | `maternity.estimate_date` |
| Alasan Izin (tab P) | `permit_description` | int 0–8 (`PERMIT_LABEL`; 7 = Umroh) | ya | – | `Select` | `permit.permit_description` |
| Keterangan (tab P) | `permit_note` | string | tidak | – (⚠ DB varchar(100)) | `Input` | `permit.description` (`'' → null`) |

Panel "Saldo Cuti Saya": Tahun Berjalan, Sisa Tahun Lalu, Sisa Tahun Ini, Total Saldo (dari `GET /quotas/my`).

**(b) Plafond — `LeaveQuotaView.vue`** (filter: pencarian, tahun [default tahun ini], status tunjangan; aksi: Tambah, Edit, Sinkron Karyawan Baru, Reset Plafond Tahun Lalu, Tutup Tahun Cuti; `Modal`, `SearchSelect remote`, `TablePagination`).

| Form | Field (`state`) | Tipe | Wajib | Validasi FE | Payload |
|---|---|---|---|---|---|
| Tambah | Karyawan (`createForm.employee_id`) | string | ya | "Pilih karyawan terlebih dahulu" | `employee_id` |
| | Tahun (`current_year`, default tahun ini) | `'YYYY'` | ya | `YEAR_RE` → "Tahun harus 4 digit" | `current_year` |
| | Plafond tahun berjalan (`current_year_plafond`, default 12) | int | ya | `isPlafond`: bulat 0–365 | `current_year_plafond` |
| Edit | `previous_year_plafond`, `current_year_plafond` | int | ya | bulat 0–365 | idem |
| | `is_previous_allowance_taken`, `is_current_allowance_taken` | `'T'|'F'` | ya | – | idem |
| | `previous_allowance_date`, `current_allowance_date` | ISO \| null | tidak | – | idem |
| Tutup Tahun (modal konfirmasi) | `rolloverYear` | `'YYYY'` | ya | 4 digit | `year` |

**(c) Tinjauan / Aktivasi / Riwayat** — tabel pengajuan per stage (filter: pencarian, jenis cuti) dengan `LeaveRequestDetailModal` (detail via `GET /requests/{id}`).
Tinjauan: tombol Setujui (`decide(id,'S',null)`) dan Tolak (modal; `rejectReason` wajib → "Alasan penolakan wajib diisi", `LeaveReviewView.vue:121-130`). Aktivasi: modal konfirmasi dengan `DateField` "Tanggal tunjangan" (hanya `leave_type='R'`; `body.allowance_taken_date = ... || null`, `LeaveActivationView.vue:100-108`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| GET (BFF) | Kapan | Dipakai untuk | Gerbang BFF |
|---|---|---|---|
| `/api/hr/leave/quotas/my` | `onMounted` `LeaveRequestView` (`loadQuota` :75) + sesudah pengajuan sukses | Saldo diri sendiri | `hr.leave.request:view` |
| `/api/hr/leave/quotas?year=&search=&allowance_taken=&page=&page_size=` | `onMounted` + tiap filter/paging (`LeaveQuotaView.loadList` :52) | Tabel plafond | `hr.leave.quota:view` |
| `/api/hr/attendance/lookups/employees?search=` | `openCreate()` + ketikan SearchSelect (composable `useAttendanceLookups`) | Opsi karyawan pada form Tambah plafond | salah satu `hr.attendance.list/manual/leave.request:view` ([04 B1](04-attendance.md#cell-b1)) |
| `/api/hr/leave/requests?stage=<s>&leave_type=&search=&page=&page_size=` | `onMounted` tiap view; `stage` = `pending_review` (Tinjauan), `pending_activation` (Aktivasi), `history` (Riwayat) | Daftar per tahap | salah satu `view` pada `hr.leave.{review,activation,history,request}` |
| `/api/hr/leave/requests/{offwork_id}` | klik "Detail" (`LeaveRequestDetailModal`:32) | Detail + subtipe + saldo | salah satu `detail`: `review`, `activation`, `history`, atau `request:view` |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola semua fungsi: `submitting/busy/saving = true` → `api.*` → `toast.success` → `finally false`; error → `toast.error(e.message)`.

**① Pengajuan** — `LeaveRequestView.vue:147-162` `submit()` → `POST /api/hr/leave/requests` (201)

```json
// leave_type 'R' — tab Cuti Tahunan
{ "application_date": "2026-12-07", "offwork_address": "Jl. Mawar 5, Bandung", "leave_type": "R",
  "regular": { "offwork_begin": "2026-12-22", "offwork_end": "2026-12-24", "offwork_year": "2026", "note": null } }
// leave_type 'M'
{ "application_date": "2026-12-07", "offwork_address": "…", "leave_type": "M",
  "maternity": { "offwork_begin": "2026-12-14", "offwork_end": "2027-03-12", "maternity_type": "M", "children": 1, "estimate_date": "2026-12-14" } }
// leave_type 'P'
{ "application_date": "2026-12-07", "offwork_address": "…", "leave_type": "P",
  "permit": { "offwork_begin": "2026-12-10", "offwork_end": "2026-12-11", "permit_description": 2, "description": "Duka keluarga" } }
```

Toast: "Pengajuan #{offwork_id} berhasil dikirim ({interval_day} hari kerja)"; respons `{offwork_id, application_status:'B', offwork_status:'B', interval_day}`.

**② Review** — `LeaveReviewView.vue:95-115` `decide()` → `POST /api/hr/leave/requests/{id}/review`

```json
{ "decision": "S", "rejection_reason": null }          // setuju
{ "decision": "T", "rejection_reason": "Bentrok proyek akhir tahun" }   // tolak
```

**③ Aktivasi** — `LeaveActivationView.vue:100-123` `confirmActivate()` → `POST /api/hr/leave/requests/{id}/activate`

```json
{ "allowance_taken_date": "2026-12-22" }      // hanya R; selain itu null
```

Toast: "Pengajuan #{id} diaktivasi: {deducted_days} hari dipotong, {attendance_days_created} absensi dibuat[, n tanggal sudah ada absensi (tidak ditimpa)]".

**④ Plafond** — `LeaveQuotaView.vue`

```json
// POST /api/hr/leave/quotas (201)   — submitCreate :115
{ "employee_id": "EMP-0001", "current_year": "2026", "current_year_plafond": 12 }
// PUT /api/hr/leave/quotas/EMP-0001 — submitEdit :156
{ "previous_year_plafond": 3, "current_year_plafond": 12, "is_previous_allowance_taken": "F",
  "previous_allowance_date": null, "is_current_allowance_taken": "F", "current_allowance_date": null }
// POST /api/hr/leave/quotas/sync-missing  {}        — syncMissing :184  → {created, candidates}
// POST /api/hr/leave/quotas/reset-previous {}       — runConfirmed :216 → {updated}
// POST /api/hr/leave/quotas/year-rollover           — runConfirmed :234
{ "year": "2026" }                                    // → {year,new_year,rolled,skipped,already_done}
```

| Kode HTTP / error | Sumber | Perilaku FE |
|---|---|---|
| 401 `UNAUTHORIZED` | session | redirect login |
| 403 `MENU_DENIED`, `FORBIDDEN` ("Hanya HR yang dapat mengelola plafond & proses cuti." / "Anda tidak berwenang meninjau cuti."), `SELF_APPROVAL_NOT_ALLOWED` | BFF/API | toast.error |
| 404 `NOT_FOUND` (karyawan/pengajuan di luar wewenang atau cabang) | API | toast.error |
| 409 `OVERLAP`, `INSUFFICIENT_QUOTA`, `ALREADY_PROCESSED`, `NOT_ACTIVATABLE`, `QUOTA_EXISTS`, `EMPLOYEE_INACTIVE` | API | toast.error |
| 422 `VALIDATION_ERROR` (pydantic, hari kerja 0, tahun cuti, `employee_id` wajib, rollover tahun) | API/BFF | toast.error |
| `already_done=true` (rollover ulang) | API | `toast.warning("Tutup tahun {year} sudah pernah dijalankan")` |

<a id="cell-a5"></a>
### Cell A5 · Daftar per stage, detail, riwayat

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

- **Daftar** memuat saat mount (bukan laporan "Tampilkan"); paginasi di atas (`TablePagination`, default 25). Baris: ID pengajuan, karyawan, jenis, tanggal (`dmy()`), hari kerja, status.
- **Riwayat** (`LeaveHistoryView.vue:44`): `stage=history` = `(S ∧ offworkstatus∈{A,K}) ∨ T`; label status via `statusLabel` (:71) dan `APPLICATION_STATUS_LABEL` (`B` Menunggu Tinjauan, `S` Menunggu Aktivasi, `T` Ditolak, `A`/`K` Diaktivasi).
- **Stage `mine`** (default endpoint) = pengajuan milik viewer; dipakai bila `stage` tidak dikirim.
- **Tidak ada** layar edit/batal pengajuan, maupun pembatalan aktivasi.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Prefix `/api/hr/leave` (`bff-api/app/modules/hr/leave.py:32`). Konteks **selalu dari session** (`_ctx` → `read_scope`, `_common.py:106-112`): `scope_branch` (`branch_scope`), `pii_tier`, `viewer_user_id`. Body mutasi: field di luar whitelist → 422 "Field body tidak diizinkan" (`_body` :75-81); field identitas klien (`actor_user_id`, `viewer_user_id`, `pii_tier`, `scope_branch`, `is_hr_admin`) dibuang (:57-59); **`actor_user_id` ditimpa dari session** (`_with_actor` :84-86).

| Method + path (BFF) | Gerbang | Whitelist body | Catatan BFF | Target api-python | Baris |
|---|---|---|---|---|---|
| `GET /quotas/my` | `hr.leave.request`, `view` | – | hanya `viewer_user_id` | `GET /quotas/my` | :122 |
| `POST /quotas/sync-missing` | `hr.leave.quota`, `tambah` | – (`{}` + actor) | audit `leave_quota_synced` | `POST /quotas/sync-missing` | :129 |
| `POST /quotas/reset-previous` | `hr.leave.quota`, `edit` | – | audit `leave_quota_reset_previous` | `POST /quotas/reset-previous` | :141 |
| `POST /quotas/year-rollover` | `hr.leave.quota`, `edit` | `year` | audit `leave_year_rollover` (+year) | `POST /quotas/year-rollover` | :153 |
| `GET /quotas` | `hr.leave.quota`, `view` | – (`search`,`year`,`allowance_taken`,`page`,`page_size`≤200) | `_ctx` | `GET /quotas` | :165 |
| `POST /quotas` (201) | `hr.leave.quota`, `tambah` | `employee_id`, `current_year`, `current_year_plafond` | audit `leave_quota_created` | `POST /quotas` | :182 |
| `PUT /quotas/{employee_id}` | `hr.leave.quota`, `edit` | `previous_year_plafond`, `current_year_plafond`, `is_previous_allowance_taken`, `previous_allowance_date`, `is_current_allowance_taken`, `current_allowance_date` | `IdPath` `^[A-Za-z0-9_-]{1,50}$`, `seg()` | `PUT /quotas/{id}` | :191 |
| `GET /requests` | salah satu `view` pada `review/activation/history/request` (`require_any_menu`) | – (`stage` ≤30, `search`, `leave_type` `^[RMP]$`, paging) | `stage` **tidak** diikat ke menu ([Catatan](#catatan-review) #8) | `GET /requests` | :209 |
| `POST /requests` (201) | `hr.leave.request`, `tambah` | `employee_id`, `application_date`, `offwork_address`, `leave_type`, `regular`, `maternity`, `permit` | bila **tidak** memegang `hr.leave.quota:view` → `employee_id` dibuang (:230-231) | `POST /requests` | :227 |
| `GET /requests/{offwork_id}` | salah satu: `review:detail`, `activation:detail`, `history:detail`, `request:view` | – | `_ctx` | `GET /requests/{id}` | :239 |
| `POST /requests/{id}/review` | `hr.leave.review`, `edit` | `decision`, `rejection_reason` | audit `leave_request_reviewed` (+decision) | `POST /requests/{id}/review` | :248 |
| `POST /requests/{id}/activate` | `hr.leave.activation`, `edit` | `allowance_taken_date` | audit `leave_request_activated` | `POST /requests/{id}/activate` | :263 |

Audit best-effort (`_audit_ok` :103-116) hanya metadata (ID, menu_key, keputusan) — tanpa alamat cuti, alasan, atau PII.
Rujukan api-python: `hr/leave/router.py` (route statis `/quotas/{my,sync-missing,reset-previous,year-rollover}`, `/requests` sebelum rute param). Query internal: `scope_branch`, `pii_tier` (pattern `^(full|supervisor|self)$`, default `self`), `viewer_user_id`.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Semua `ConfigDict(extra="forbid")` (`leave/schema.py`; `actor_user_id` 1–50 karakter pada model tulis, diisi BFF).

| Model (baris) | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `QuotaCreate` (:14) | `employee_id` | str 1–50 | ya | – | – |
| | `current_year` | str | ya | – | pola `^[0-9]{4}$` |
| | `current_year_plafond` | int | ya | – | 0 ≤ x ≤ 365 |
| `QuotaUpdate` (:22) | `previous_year_plafond`, `current_year_plafond` | int | ya | – | 0–365 |
| | `is_previous_allowance_taken`, `is_current_allowance_taken` | `Literal["T","F"]` | tidak | `"F"` | – |
| | `previous_allowance_date`, `current_allowance_date` | `date \| None` | tidak | `None` | – |
| `YearRolloverBody` (:38) | `year` | str | ya | – | `^[0-9]{4}$` |
| `RegularPart` (:42) | `offwork_begin`, `offwork_end` | date | ya | – | – |
| | `offwork_year` | str | ya | – | `^[0-9]{4}$` |
| | `note` | str \| None | tidak | `None` | `max_length=300` |
| `MaternityPart` (:50) | `offwork_begin`, `offwork_end` | date | ya | – | – |
| | `maternity_type` | `Literal["M","K"]` | tidak | `"M"` | – |
| | `children` | int | tidak | `0` | 0–20 |
| | `estimate_date` | date \| None | tidak | `None` | – |
| `PermitPart` (:59) | `offwork_begin`, `offwork_end` | date | ya | – | – |
| | `permit_description` | int | ya | – | 0–8 |
| | `description` | str \| None | tidak | `None` | `max_length=300` |
| `RequestCreate` (:67) | `employee_id` | str \| None (≤50) | tidak | `None` | diabaikan untuk non-HR |
| | `application_date` | date | ya | – | – |
| | `offwork_address` | str | ya | – | 1–300 |
| | `leave_type` | `Literal["R","M","P"]` | ya | – | `_one_subtype`: bagian sesuai `leave_type` wajib ada; `offwork_end ≥ offwork_begin` ("Tanggal selesai tidak boleh sebelum tanggal mulai.") |
| `ReviewBody` (:90) | `decision` | `Literal["S","T"]` | ya | – | `decision='T'` → `rejection_reason` wajib non-kosong ("Alasan penolakan wajib diisi.") |
| | `rejection_reason` | str \| None | tidak | `None` | `max_length=300` |
| `ActivateBody` (:105) | `allowance_taken_date` | date \| None | tidak | `None` | – |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# Tier akses (service.py:28-31, 238-239, 254-260)
require_hr(pii_tier):  if pii_tier != 'full': tolak(403, 'FORBIDDEN', 'Hanya HR yang dapat mengelola plafond & proses cuti.')
mode = {'full': 'all', 'supervisor': 'supervised'}.get(pii_tier, 'self')          # daftar pengajuan

# create_request (service.py:271-309)
async with transaction() as conn:
    if pii_tier == 'full':
        if not body.employee_id: tolak(422, 'employee_id wajib diisi untuk pengajuan oleh HR.')
        target = body.employee_id.strip()
    else:
        target = resolve_viewer_employee(body.actor_user_id)                      # B3.a
        if not target: tolak(404, 'Anda tidak terdaftar sebagai karyawan.')
    lock_employee(conn, target, scope_branch, require_active=True)                # B3.b → 404 / 409 EMPLOYEE_INACTIVE
    days = workdays(begin, end)                                                   # Senin–Jumat saja
    if not days: tolak(422, 'Rentang tanggal tidak mengandung hari kerja.')
    if leave_type == 'R' and offwork_year not in (tahun_ini, tahun_lalu): tolak(422, 'Tahun cuti hanya tahun berjalan atau tahun sebelumnya.')
    if find_overlap(conn, target, begin, end): tolak(409, 'OVERLAP', 'Tanggal cuti bertumpuk dengan pengajuan lain.')     # B3.c
    if needs_deduction(leave_type, permit_description):                           # R: ya · P: ya kecuali 7 (Umroh) · M: tidak
        quota = lock_quota(conn, target, scope_branch)                            # B3.d (FOR UPDATE)
        balance = (previous + current) if quota else 0
        if len(days) > balance: tolak(409, 'INSUFFICIENT_QUOTA', 'Saldo cuti tidak mencukupi.')

# review_request (service.py:312-332)
if pii_tier not in ('full', 'supervisor'): tolak(403, 'FORBIDDEN', 'Anda tidak berwenang meninjau cuti.')
row = lock_request(conn, id, scope_branch)                                        # B3.e FOR UPDATE OF ow → None → 404
_check_not_self(actor, viewer_emp, row)           # actor == pengaju (userinput) ATAU viewer_emp == karyawan pemohon → 403 SELF_APPROVAL_NOT_ALLOWED
if pii_tier == 'supervisor' and viewer_emp != row.supervisor_id: tolak(404)       # bukan bawahan langsung
if row.application_status != 'B' or row.offwork_status != 'B': tolak(409, 'ALREADY_PROCESSED', 'Pengajuan sudah diproses.')

# activate_request (service.py:335-391)
require_hr(pii_tier); row = lock_request(...); _check_not_self(...)
if actor == row.reviewed_by: tolak(403, 'SELF_APPROVAL_NOT_ALLOWED', 'Aktivator tidak boleh sama dengan peninjau.')
if row.application_status != 'S' or row.offwork_status != 'B': tolak(409, 'NOT_ACTIVATABLE', 'Pengajuan belum disetujui atau sudah diaktifkan.')
if allowance_taken_date and leave_type != 'R': tolak(422, 'Tanggal tunjangan hanya untuk cuti tahunan.')

# split_deduction (service.py:74-84) — potong bucket tahun yang cocok dulu
if offwork_year == current_year: take_cur = min(current, days); take_prev = days - take_cur
else:                            take_prev = min(previous, days); take_cur = days - take_prev
if take_prev > previous or take_cur > current: tolak(409, 'INSUFFICIENT_QUOTA', 'Saldo cuti tidak mencukupi.')

# year_rollover (service.py:173-214)
if year not in (tahun_ini, tahun_lalu): tolak(422, 'Tahun rollover hanya tahun berjalan atau tahun lalu.')
```

```sql
-- B3.a  hr/access.py:resolve_viewer_employee
SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc WHERE upper(lc.login) = $1 LIMIT 1;

-- B3.b  hr/common.py:lock_employee  (sama seperti [04 B3.c](04-attendance.md#cell-b3))
SELECT e.employeeid AS employee_id, … FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF e;

-- B3.c  tumpang tindih (leave/repo.py:348-358) — status B/B, S/B, S/A dihitung; T dan K diabaikan
SELECT COUNT(*) AS cnt FROM personalia.offwork ow
WHERE ow.employeeid = $1
  AND ((ow.applicationstatus = 'B' AND ow.offworkstatus = 'B') OR (ow.applicationstatus = 'S' AND ow.offworkstatus IN ('B','A')))
  AND CAST(ow.offworkbegin AS DATE) <= $3 AND CAST(ow.offworkend AS DATE) >= $2;      -- $1 = target · $2 = begin · $3 = end

-- B3.d  kunci plafond (leave/repo.py:108-121)
SELECT op.employeeid AS employee_id, op.currentyear AS current_year, op.previousyearplafond AS previous_year_plafond,
       op.currentyearplafond AS current_year_plafond
FROM personalia.offworkplafond op JOIN personalia.employee e ON e.employeeid = op.employeeid
JOIN personalia.individu i ON i.individuid = e.individuid
WHERE op.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF op;

-- B3.e  kunci pengajuan (leave/repo.py:332-345)
SELECT ow.offworkid AS offwork_id, ow.employeeid AS employee_id, ow.userinput AS requested_by, ow.userapprover AS reviewed_by,
       ow.applicationstatus AS application_status, ow.offworkstatus AS offwork_status, ow.offworktype AS leave_type,
       ow.intervalday AS interval_day, CAST(ow.offworkbegin AS DATE) AS offwork_begin, CAST(ow.offworkend AS DATE) AS offwork_end,
       e.supervisorid AS supervisor_id
FROM personalia.offwork ow JOIN personalia.employee e ON e.employeeid = ow.employeeid JOIN personalia.individu i ON i.individuid = e.individuid
WHERE ow.offworkid = $1 [AND i.branchcode = $2] FOR UPDATE OF ow;
```

Fungsi murni: `workdays(begin,end)` (Senin–Jumat, `weekday() < 5`, **tidak** memperhitungkan hari libur nasional) — `service.py:54-62`; `years_of_service` / `is_cuti_besar_year` (kelipatan 5 tahun masa kerja > 0) — :39-51.

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5) · (bukan jalur otorisasi — [../finance/00-authorization.md](../finance/00-authorization.md) tidak berlaku)

Status pengajuan (kolom `offwork.applicationstatus` × `offworkstatus`):

| Kondisi | `applicationstatus` | `offworkstatus` | Ditulis oleh | Bisa lanjut ke |
|---|---|---|---|---|
| Baru diajukan | `B` | `B` | `insert_offwork` (B5.3) | Review: `S` / `T` |
| Disetujui, menunggu aktivasi | `S` | `B` | `claim_review` (B5.4) | Aktivasi `S/A` |
| Ditolak | `T` | `B` | `claim_review` | – (final) |
| Diaktivasi | `S` | `A` | `claim_activation` (B5.5) | – (final) |
| `K` (kedaluwarsa, label FE "Diaktivasi") | `S` | `K` | **tidak ditulis modul ini** (hanya dibaca di filter riwayat/overlap) | – |

Batas transaksi: setiap endpoint tulis = satu `async with transaction() as conn:` (create_quota, update_quota, sync, reset, rollover, create_request, review, activate) — `service.py:117, 134, 148, 164, 190, 274, 318, 340`.

| Mekanisme | Implementasi | Rujukan |
|---|---|---|
| Lock karyawan | `lock_employee ... FOR UPDATE OF e` saat create plafond & create pengajuan | `service.py:118, 284` |
| Lock plafond | `lock_quota ... FOR UPDATE OF op` sebelum cek saldo (submit) dan sebelum potong (aktivasi) | `service.py:296, 365`; `repo.py:121` |
| Lock pengajuan | `lock_request ... FOR UPDATE OF ow` pada review & aktivasi | `repo.py:344` |
| Klaim atomik status | `UPDATE ... WHERE applicationstatus='B' AND offworkstatus='B' RETURNING` (review) dan `... 'S' AND 'B'` (aktivasi): 0 baris → 409 | `repo.py:390-409` |
| ID | `reserve_ids(conn,'offwork',1)`, `reserve_ids(conn,'attendance',n)`: `pg_advisory_xact_lock` + `setval(seq, GREATEST(MAX(pk), last_value) + n)`. Kunci offwork `8_006_001`, attendance `8_005_200` (sama dengan [04 B5.5](04-attendance.md#cell-b5-5)) | `repo.py:20-58` |
| Idempotensi rollover | `INSERT offwork_rollover_log ... ON CONFLICT (rollover_year, scope_branch) DO NOTHING` + ROLLBACK bila tidak ada baris | `repo.py:183-191`, `service.py:169-214` |
| Anti self-approval | `_check_not_self` + `actor ≠ reviewed_by` pada aktivasi | `service.py:95-98, 346-347` |
| IDOR | detail/daftar di luar wewenang = 404; non-HR dipaksa `mode='self'/'supervised'` | `service.py:238-260` |

Urutan tulis: **create_request** `lock_employee → validasi → lock_quota(bila potong) → reserve_ids('offwork') → INSERT offwork → INSERT subtipe`.
**review** `lock_request → cek → claim_review (UPDATE)`.
**activate** `lock_request → cek → get_subtype → claim_activation (UPDATE status) → [bila potong] lock_quota → set_plafond (+ set_allowance_taken + set_regular_allowance_flag) → reserve_ids('attendance', n) → INSERT attendance × n`. Exception di langkah mana pun ⇒ **rollback seluruhnya** (termasuk klaim status → pengajuan tetap `S/B`).

<a id="cell-b5"></a>
### Cell B5 · Posting ke tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

```python
# Pemanggil per aksi (ringkas)
POST /quotas              → B5.1 INSERT offworkplafond (previous=0, is_previous_allowance_taken='T', allowance='50', iscutibesar='T')
PUT  /quotas/{emp}        → B5.2 UPDATE offworkplafond
POST /quotas/sync-missing → untuk tiap kandidat: B5.1 INSERT (12/25 hari, allowance '50'/'200', cuti besar sesuai masa kerja)
POST /quotas/reset-previous → B5.7a UPDATE (massal per scope)
POST /quotas/year-rollover  → B5.7b INSERT log → B5.7c UPDATE per karyawan
POST /requests            → B5.3 INSERT offwork → B5.3b INSERT subtipe
POST /requests/{id}/review   → B5.4 UPDATE offwork (applicationstatus)
POST /requests/{id}/activate → B5.5 UPDATE offwork (offworkstatus) → B5.6 potong plafond → B5.6b INSERT attendance
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · `INSERT personalia.offworkplafond` (buat / sinkron)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.2

```sql
-- B5.1  leave/repo.py:129-132 (insert_quota)
INSERT INTO personalia.offworkplafond (employeeid, empid, currentyear, previousyearplafond, currentyearplafond,
  ispreviousallowancetaken, iscurrentallowancetaken, iscutibesar, allowance)
VALUES ($1, $1, $2, $3, $4, $5, 'F', $6, $7)
ON CONFLICT (employeeid) DO NOTHING RETURNING employeeid;
```

| Kolom | `POST /quotas` (manual) | `sync-missing` | Asal |
|---|---|---|---|
| `employeeid`, `empid` ($1) | `body.employee_id.strip()` (dua kolom diisi sama) | `cand.employee_id` | payload / lookup |
| `currentyear` ($2) | `body.current_year` | `str(today.year)` | payload / server |
| `previousyearplafond` ($3) | `0` | `0` | konstanta |
| `currentyearplafond` ($4) | `body.current_year_plafond` | `25` bila cuti besar, selain itu `12` | payload / aturan masa kerja |
| `ispreviousallowancetaken` ($5) | `'T'` | `'T'` | konstanta |
| `iscurrentallowancetaken` | `'F'` | `'F'` | konstanta |
| `iscutibesar` ($6) | `'T'` (**tidak** memeriksa cuti besar) | `'B'` bila `is_cuti_besar_year(masa kerja)`, selain itu `'T'` | konstanta / aturan |
| `allowance` ($7) | `'50'` | `'200'` bila cuti besar, selain itu `'50'` | konstanta / aturan |
| `previousallowancedate`, `currentallowancedate`, `cutibesarbegin` | tidak diisi (NULL) | tidak diisi | – |

`ON CONFLICT` bentrok → baris tidak dibuat; `create_quota` lalu `409 QUOTA_EXISTS` "Plafond cuti karyawan sudah ada."; `sync` menghitung `created` hanya yang berhasil.
Kandidat sinkron (`repo.py:152-165`): karyawan `isactive='T'`, `employeeentrydate IS NOT NULL`, masa kerja ≥ 1 tahun (`entry ≤ today − 365 hari`), `NOT EXISTS` baris plafond, dalam scope cabang. Plafond: `PK = employeeid` (`offworkplafond_pkey` *(DDL dev)*); constraint `chk_offworkplafond_current_nonneg (currentyearplafond >= 0)`.

<a id="cell-b5-2"></a>
#### Cell B5.2 · `UPDATE personalia.offworkplafond` (ubah manual)

> 🧭 Bagian dari [B5](#cell-b5)

```sql
-- B5.2  leave/repo.py:140-142 (update_quota) — setelah lock_quota (404 'Plafond cuti tidak ditemukan.' bila tidak ada)
UPDATE personalia.offworkplafond SET previousyearplafond = $2, currentyearplafond = $3, ispreviousallowancetaken = $4,
  previousallowancedate = $5, iscurrentallowancetaken = $6, currentallowancedate = $7
WHERE employeeid = $1 RETURNING employeeid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `previousyearplafond` ($2), `currentyearplafond` ($3) | payload | `body.*` |
| `ispreviousallowancetaken` ($4), `iscurrentallowancetaken` ($6) | payload (`'T'/'F'`) | `body.*` |
| `previousallowancedate` ($5), `currentallowancedate` ($7) | `to_ts(date)` atau `NULL` | `body.*` |

<a id="cell-b5-3"></a>
#### Cell B5.3 · `INSERT personalia.offwork` + subtipe (pengajuan)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.4

```sql
-- B5.3  leave/repo.py:365-371 (insert_offwork)
INSERT INTO personalia.offwork (offworkid, applicationdate, offworkbegin, offworkend, intervalday, applicationstatus, offworkstatus,
  userinput, dateinput, employeeid, offworktype, offworkaddress, updated_at)
VALUES ($1, $2, $3, $4, $5, 'B', 'B', $6, NOW(), $7, $8, $9, NOW());

-- B5.3b  subtipe (leave/repo.py:374-387, satu sesuai leave_type)
INSERT INTO personalia.offworkregular (offworkid, offworkyear, isallowancetaken, note) VALUES ($1, $2, 'F', $3);                       -- R
INSERT INTO personalia.offworkmaternity (offworkid, maternitytype, children, maternityestimatedate) VALUES ($1, $2, $3, $4);          -- M
INSERT INTO personalia.offworkpermit (offworkid, permitdescription, description) VALUES ($1, $2, $3);                                 -- P
```

| Kolom `offwork` | Nilai | Asal |
|---|---|---|
| `offworkid` ($1) | `reserve_ids(conn,'offwork',1)[0]` | sequence + advisory lock (8_006_001) |
| `applicationdate` ($2) | `to_ts(body.application_date)` | payload |
| `offworkbegin`, `offworkend` ($3, $4) | `to_ts(part.offwork_begin/end)` | payload (bagian subtipe) |
| `intervalday` ($5) | `len(workdays(begin,end))` | dihitung server |
| `applicationstatus`, `offworkstatus` | `'B'`, `'B'` | konstanta |
| `userinput` ($6) | `body.actor_user_id.strip()` | session (BFF) |
| `dateinput` | `NOW()` | server DB |
| `employeeid` ($7) | HR: `body.employee_id`; selain itu karyawan dari `logincorporate` | payload / lookup |
| `offworktype` ($8) | `body.leave_type` | payload |
| `offworkaddress` ($9) | `body.offwork_address.strip()` | payload (⚠ varchar(200)) |
| `updated_at` | `NOW()` | server DB |
| `rejection_reason`, `userapprover`, `dateapprover`, `userproceed`, `dateproceed`, `comebackworkdate`, `terminalinput/approver/proceed` | tidak diisi (NULL) | – |

Subtipe: `offworkyear` ($2, R) = `regular.offwork_year`; `note` ($3) = `regular.note`; `isallowancetaken='F'`. `maternitytype`/`children`/`maternityestimatedate` dari `maternity.*`. `permitdescription` (int) / `description` dari `permit.*` (⚠ `offworkpermit.description` varchar(100), `offworkregular.note` varchar(200)).

<a id="cell-b5-4"></a>
#### Cell B5.4 · Review (`UPDATE personalia.offwork`)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.5

```sql
-- B5.4  leave/repo.py:393-395 (claim_review) — klaim atomik dari B/B
UPDATE personalia.offwork SET applicationstatus = $2, rejection_reason = $3, userapprover = $4, dateapprover = NOW(), updated_at = NOW()
WHERE offworkid = $1 AND applicationstatus = 'B' AND offworkstatus = 'B' RETURNING offworkid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `applicationstatus` ($2) | `'S'` atau `'T'` | `body.decision` |
| `rejection_reason` ($3) | `body.rejection_reason` bila `decision='T'`, selain itu `NULL` | payload |
| `userapprover` ($4) | `actor` | session |
| `dateapprover` | `NOW()` | DB |
| `offworkstatus` | **tidak diubah** (`'B'`) | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Klaim aktivasi (`UPDATE personalia.offwork`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: B5.4 · Lanjut: B5.6

```sql
-- B5.5  leave/repo.py:404-406 (claim_activation) — hanya dari S/B
UPDATE personalia.offwork SET offworkstatus = 'A', userproceed = $2, dateproceed = NOW(), updated_at = NOW()
WHERE offworkid = $1 AND applicationstatus = 'S' AND offworkstatus = 'B' RETURNING offworkid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `offworkstatus` | `'A'` | konstanta |
| `userproceed` ($2) | `actor` | session |
| `dateproceed` | `NOW()` | DB |

<a id="cell-b5-6"></a>
#### Cell B5.6 · Potong plafond & buat absensi (dalam transaksi aktivasi yang sama)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: B5.5 · Lanjut: [B6](#cell-b6)

```python
# service.activate_request (:351-391)
deduct = needs_deduction(leave_type, permit_description)         # R ✔ · P ✔ (kecuali Umroh=7) · M ✘
days   = row.interval_day                                        # = hari kerja saat pengajuan (bukan dihitung ulang)
if deduct:
    quota = lock_quota(...) or tolak(409, 'INSUFFICIENT_QUOTA', 'Saldo cuti tidak tersedia.')
    take_prev, take_cur = split_deduction(days, offwork_year or quota.current_year, quota.current_year, prev, cur)   # lihat B3
    sql("B5.6a", prev - take_prev, cur - take_cur)
    if body.allowance_taken_date:                                # hanya cuti tahunan (R) — dicek di B3
        bucket = 'previous' if offwork_year != quota.current_year else 'current'
        sql("B5.6c", bucket, date);  sql("B5.6d")
day_list = workdays(begin, end);  status = 'I' if leave_type == 'P' else 'C'
ids = reserve_ids(conn, 'attendance', len(day_list))
for day, att_id in zip(day_list, ids): sql("B5.6b", att_id, emp, day, status, description)      # created++ / conflicts.append(day)
```

```sql
-- B5.6a  leave/repo.py:226-228 (set_plafond)
UPDATE personalia.offworkplafond SET previousyearplafond = $2, currentyearplafond = $3 WHERE employeeid = $1;
-- B5.6c  leave/repo.py:235-240 (set_allowance_taken) — SQL konstan per bucket
UPDATE personalia.offworkplafond SET ispreviousallowancetaken = 'T', previousallowancedate = $2 WHERE employeeid = $1;   -- bucket 'previous'
UPDATE personalia.offworkplafond SET iscurrentallowancetaken  = 'T', currentallowancedate  = $2 WHERE employeeid = $1;   -- bucket 'current'
-- B5.6d  leave/repo.py:413
UPDATE personalia.offworkregular SET isallowancetaken = 'T' WHERE offworkid = $1;
-- B5.6b  leave/repo.py:421-423 (insert_attendance_day) — absensi per hari kerja
INSERT INTO personalia.attendance (attendanceid, employeeid, attendancedate, attendancestatus, description)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (employeeid, (CAST(attendancedate AS DATE))) DO NOTHING RETURNING attendanceid;
```

| Kolom (B5.6b) | Nilai | Asal |
|---|---|---|
| `attendanceid` ($1) | `reserve_ids(...,'attendance',n)[i]` | sequence `seq_attendance` + advisory lock 8_005_200 |
| `employeeid` ($2) | `row.employee_id` | `offwork` yang dikunci |
| `attendancedate` ($3) | `to_ts(day)` untuk tiap hari Senin–Jumat dalam [begin,end] | dihitung |
| `attendancestatus` ($4) | `'I'` bila `leave_type='P'`, selain itu `'C'` (termasuk **cuti bersalin `M`**) | konstanta per jenis |
| `description` ($5) | `'Izin Kerja'` / `'Cuti Kerja'` | konstanta |
| `attendancesymbol`, `arrivalstatus`, `arrivetime`, `returntime`, `arrivaluserinput`, `returnuserinput`, `statusenum`, kolom lembur | tidak diisi (NULL) | – |

| Kolom `offworkplafond` (B5.6a) | Nilai | Asal |
|---|---|---|
| `previousyearplafond` ($2) | `prev − take_prev` | hasil `split_deduction` |
| `currentyearplafond` ($3) | `cur − take_cur` | idem |

Pemotongan bucket: `offwork_year == currentyear` → habiskan **tahun berjalan** dulu, sisa dari tahun lalu; selain itu sebaliknya. Respons: `deducted_days = interval_day` (**tidak** dikurangi hari yang bentrok dengan absensi sudah ada), `attendance_days_created`, `attendance_conflict_dates[]`.

<a id="cell-b5-7"></a>
#### Cell B5.7 · Reset tahun lalu & tutup tahun (rollover)

> 🧭 Bagian dari [B5](#cell-b5)

```sql
-- B5.7a  leave/repo.py:176-177 (reset_previous) — massal dalam scope cabang, tanpa filter tahun
UPDATE personalia.offworkplafond op SET previousyearplafond = 0, ispreviousallowancetaken = 'T'
WHERE op.employeeid IN (SELECT e.employeeid FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
                        WHERE TRUE [AND i.branchcode = $1])
RETURNING op.employeeid;

-- B5.7b  leave/repo.py:186-188 (claim_rollover) — klaim idempoten
INSERT INTO personalia.offwork_rollover_log (rollover_year, scope_branch, executed_by, executed_at)
VALUES (CAST($1 AS INTEGER), $2, $3, NOW()) ON CONFLICT (rollover_year, scope_branch) DO NOTHING RETURNING id;   -- $2 = scope_branch atau '*'

-- B5.7c1  leave/repo.py:198-206 (list_rollover_rows) — kunci baris tahun tsb
SELECT op.employeeid AS employee_id, op.currentyearplafond AS current_year_plafond, op.iscurrentallowancetaken AS is_current_allowance_taken,
       op.currentallowancedate AS current_allowance_date, e.employeeentrydate AS entry_date
FROM personalia.offworkplafond op JOIN personalia.employee e ON e.employeeid = op.employeeid JOIN personalia.individu i ON i.individuid = e.individuid
WHERE op.currentyear = $1 [AND i.branchcode = $2] ORDER BY op.employeeid FOR UPDATE OF op;

-- B5.7c2  leave/repo.py:213-216 (apply_rollover) — per karyawan
UPDATE personalia.offworkplafond SET previousyearplafond = $3, ispreviousallowancetaken = $4, previousallowancedate = $5,
  currentyear = $6, currentyearplafond = $7, iscurrentallowancetaken = 'F', currentallowancedate = NULL,
  iscutibesar = $8, allowance = $9, cutibesarbegin = $10
WHERE employeeid = $1 AND currentyear = $2 RETURNING employeeid;
```

| Kolom (B5.7c2) | Nilai | Asal |
|---|---|---|
| `previousyearplafond` ($3) | `int(currentyearplafond)` saat ini | baris terkunci |
| `ispreviousallowancetaken` ($4), `previousallowancedate` ($5) | `iscurrentallowancetaken or 'F'`, `currentallowancedate` | baris terkunci |
| `currentyear` ($6) | `str(int(year)+1)` | server |
| `currentyearplafond` ($7) | `25` bila cuti besar, selain itu `12` | `is_cuti_besar_year(years_of_service(entry, today))` |
| `iscurrentallowancetaken` / `currentallowancedate` | `'F'` / `NULL` | konstanta |
| `iscutibesar` ($8), `allowance` ($9), `cutibesarbegin` ($10) | cuti besar: `'B'`, `'200'`, `to_ts(today)`; selain itu `'T'`, `'50'`, `NULL` | aturan masa kerja |

Rollover: klaim log + pemrosesan baris dalam satu transaksi. Jika `year` tak punya baris dalam scope → `raise _NothingToRoll` → **ROLLBACK** (klaim log tidak tersimpan), respons `{rolled:0, skipped:0, already_done:false}`. `already_done=true` bila klaim `(tahun, scope)` sudah ada. Sisa tahun lalu sebelumnya **ditimpa** oleh sisa tahun berjalan.

<a id="cell-b5-8"></a>
#### Cell B5.8 · Generator ID `offwork`

> 🧭 Bagian dari [B5](#cell-b5) · Dipakai oleh B5.3

```sql
-- B5.8  leave/repo.py:51-56 (reserve_ids) — n ID berurutan
SELECT pg_advisory_xact_lock($1);          -- 8006001 (offwork) / 8005200 (attendance)
SELECT setval('personalia.seq_offwork', GREATEST(COALESCE((SELECT MAX(offworkid) FROM personalia.offwork), 0),
                                                  (SELECT last_value FROM personalia.seq_offwork)) + $1, true);   -- $1 = n; hasil = last; ID = last-n+1 … last
```

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Pengajuan valid | `201` | +1 `offwork` (B/B) + 1 subtipe | `{offwork_id, application_status:'B', offwork_status:'B', interval_day}` |
| Pengajuan: tumpang tindih | `409 OVERLAP` | – | – |
| Pengajuan: saldo < hari kerja (R / P≠Umroh) | `409 INSUFFICIENT_QUOTA` | – | – |
| Pengajuan: hari kerja = 0 / tahun cuti salah / `employee_id` kosong (HR) | `422 VALIDATION_ERROR` | – | – |
| Pengajuan: akun belum terhubung karyawan | `404` "Anda tidak terdaftar sebagai karyawan." | – | – |
| Review setuju | `200` | `offwork.applicationstatus='S'`, `userapprover`, `dateapprover` | `{offwork_id, application_status:'S', offwork_status:'B'}` |
| Review tolak | `200` | `applicationstatus='T'`, `rejection_reason` terisi | `{…, application_status:'T'}` |
| Review: pemohon memproses sendiri | `403 SELF_APPROVAL_NOT_ALLOWED` | – | – |
| Review: bukan bawahan langsung (supervisor) / id tak ada | `404` | – | – |
| Review/aktivasi sudah diproses | `409 ALREADY_PROCESSED` / `409 NOT_ACTIVATABLE` | – | – |
| Aktivasi sukses | `200` | `offworkstatus='A'`, plafond berkurang, N baris `attendance` (C/I) | `{offwork_id, activated:true, deducted_days, attendance_days_created, attendance_conflict_dates[]}` |
| Aktivasi: peninjau = pengaktivasi | `403 SELF_APPROVAL_NOT_ALLOWED` | – | – |
| Aktivasi: saldo kurang saat potong | `409 INSUFFICIENT_QUOTA` | **rollback** (status tetap S/B) | – |
| Aktivasi: bukan HR | `403 FORBIDDEN` | – | – |
| Plafond dibuat / sudah ada | `201` / `409 QUOTA_EXISTS` | +1 / – `offworkplafond` | `{employee_id,current_year,current_year_plafond}` |
| Plafond diubah | `200` | 1 baris di-UPDATE | `{employee_id, updated:true}` |
| Sinkron karyawan baru | `200` | N baris `offworkplafond` | `{created, candidates}` |
| Reset tahun lalu | `200` | semua plafond dalam scope di-UPDATE | `{updated}` |
| Rollover pertama | `200` | +1 `offwork_rollover_log`, K baris `offworkplafond` di-UPDATE | `{year,new_year,rolled,skipped,already_done:false}` |
| Rollover ulang (tahun×cabang sama) | `200` | – | `already_done:true` |
| Rollover: tahun bukan tahun ini/lalu | `422` "Tahun rollover hanya tahun berjalan atau tahun lalu." | – | – |

<a id="cell-b7"></a>
### Cell B7 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

```sql
-- B7.a  daftar pengajuan (leave/repo.py:259-291) — filter stage dari _STAGE_SQL (konstanta whitelist)
--   pending_review     : ow.applicationstatus='B' AND ow.offworkstatus='B'
--   pending_activation : ow.applicationstatus='S' AND ow.offworkstatus='B'
--   history            : (S AND offworkstatus IN ('A','K')) OR applicationstatus='T'
--   mine               : TRUE (+ AND ow.employeeid = <viewer_emp>)
--   mode self → AND ow.employeeid = $viewer ; mode supervised → AND (ow.employeeid = $v OR e.supervisorid = $v) ; viewer tak terpetakan → AND FALSE
-- B7.b  detail (leave/repo.py:294-311) + subtipe (get_subtype :314-329, SQL konstan per R/M/P) + saldo (get_quota :104-105)
-- B7.c  daftar plafond (leave/repo.py:63-101; `iscutibesar='B'` → is_cuti_besar; entry_date dari employee.employeeentrydate)
```

Visibilitas detail (`service.get_request` :247-268): `full` ∨ pemilik ∨ (supervisor ∧ `viewer_emp == supervisor_id`) selain itu **404**; alamat cuti (`offworkaddress`) hanya di detail.

---

## Matriks skenario → data terbentuk

| Skenario | `offworkplafond` | `offwork` | subtipe | `offwork_rollover_log` | `attendance` |
|---|---|---|---|---|---|
| Plafond manual baru | I × 1 | – | – | – | – |
| Sinkron karyawan baru (k kandidat) | I × k | – | – | – | – |
| Pengajuan `R` (cuti tahunan) | – (hanya dibaca/dikunci) | I × 1 (B/B) | `offworkregular` I × 1 | – | – |
| Pengajuan `M` (bersalin/keguguran) | – | I × 1 | `offworkmaternity` I × 1 | – | – |
| Pengajuan `P` (izin) | – | I × 1 | `offworkpermit` I × 1 | – | – |
| Review setuju | – | U × 1 (S/B) | – | – | – |
| Review tolak | – | U × 1 (T/B + alasan) | – | – | – |
| Aktivasi `R` (+ tanggal tunjangan) | U × 1 (potong + flag tunjangan) | U × 1 (S/A) | `offworkregular` U × 1 (`isallowancetaken='T'`) | – | I × n hari kerja (`C`) |
| Aktivasi `R` tanpa tanggal tunjangan | U × 1 (potong) | U × 1 | – | – | I × n (`C`) |
| Aktivasi `P` ≠ Umroh | U × 1 (potong) | U × 1 | – | – | I × n (`I`) |
| Aktivasi `P` Umroh (7) | – (tidak dipotong) | U × 1 | – | – | I × n (`I`) |
| Aktivasi `M` | – (tidak dipotong) | U × 1 | – | – | I × n (`C`) |
| Aktivasi dengan hari bentrok absensi | sama seperti jenisnya | sama | – | – | I × (n − k); k tercantum di `attendance_conflict_dates` |
| Aktivasi gagal (saldo kurang) | – (rollback) | – (rollback) | – | – | – |
| Reset tahun lalu | U × (karyawan dalam scope) | – | – | – | – |
| Tutup tahun (pertama) | U × K | – | – | I × 1 | – |
| Tutup tahun (ulang) | – | – | – | – | – |
| Tutup tahun, tak ada baris | – (rollback) | – | – | – (rollback) | – |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `web-vue/src/modules/hr/routes.ts:116-143` | – |
| Submit FE (pengajuan / review / aktivasi / plafond) | A4 | `LeaveRequestView.vue:147`, `LeaveReviewView.vue:95`, `LeaveActivationView.vue:100`, `LeaveQuotaView.vue:115,156,184,212` | – |
| Gerbang menu + whitelist + actor | B1 | `bff-api/.../hr/leave.py:57-86, 122-275` | – |
| Tier PII dari role | B1 | `bff-api/.../hr/_common.py:90-112` | – |
| Validasi body | B2 | `api-python/.../leave/schema.py:14-105` | – |
| Hari kerja, potong bucket, self-approval | B3 | `leave/service.py:54-98` | – |
| Validasi create/review/aktivasi | B3 | `leave/service.py:271-391` | B3.a–e |
| Tumpang tindih | B3 | `leave/repo.py:348-358` | B3.c |
| Insert plafond | B5.1 | `leave/repo.py:124-135` | B5.1 |
| Update plafond | B5.2 | `leave/repo.py:138-149` | B5.2 |
| Insert pengajuan + subtipe | B5.3 | `leave/repo.py:361-387` | B5.3 / B5.3b |
| Review | B5.4 | `leave/repo.py:390-398` | B5.4 |
| Klaim aktivasi | B5.5 | `leave/repo.py:401-409` | B5.5 |
| Potong plafond / absensi | B5.6 | `leave/repo.py:224-240, 412-426`; `service.py:363-391` | B5.6a–d |
| Reset & rollover | B5.7 | `leave/repo.py:168-221`; `service.py:162-214` | B5.7a–c |
| Generator ID | B5.8 | `leave/repo.py:20-58` | B5.8 |
| Query baca | B7 | `leave/repo.py:63-345`; `service.py:217-268` | B7.a–c |
| DDL | – | `infra/db/migrations/personalia/005_hr_attendance_leave.sql` | – |

---

## Catatan review

Bukti `file:baris` dari kode; poin *(DDL dev)* diverifikasi read-only ke `mziss_laz_dev`. Belum diuji E2E; skema produksi belum dicek.

| # | Temuan | Bukti | Dampak |
|---|---|---|---|
| 1 | ⚠ **Pengajuan tidak bisa dibatalkan dan bisa "terjebak" `S/B`.** Cek saldo saat pengajuan hanya membandingkan hari kerja dengan saldo **saat itu** (tidak memperhitungkan pengajuan lain yang masih B/B atau S/B). Beberapa pengajuan bisa lolos bersamaan; saat aktivasi, saldo kurang → `409 INSUFFICIENT_QUOTA` + rollback. Karena review hanya dari `B/B` dan tidak ada endpoint batal/tolak-ulang, pengajuan itu tetap `S/B` sampai plafond dinaikkan | `service.py:296-299, 363-372`; `repo.py:390-409`; router tanpa endpoint batal | Antrian aktivasi macet; perlu intervensi data |
| 2 | ⚠ **Panjang teks Pydantic > panjang kolom DB** *(DDL dev)*: `offwork_address` (300 vs `offwork.offworkaddress` varchar(200)), `RegularPart.note` (300 vs `offworkregular.note` varchar(200)), `PermitPart.description` (300 vs `offworkpermit.description` varchar(100)). FE tanpa `maxlength` | `schema.py:49, 63, 71`; `LeaveRequestView.vue` | Input melebihi batas → `StringDataRightTruncation` → HTTP 500 dan rollback (bukan 422) |
| 3 | ⚠ **HR (tier `full`) tidak dapat memakai form pengajuan.** API mewajibkan `employee_id` bila `pii_tier='full'` (422 "employee_id wajib diisi untuk pengajuan oleh HR."), sedangkan form FE tidak punya field karyawan (ESS) dan tidak pernah mengirim `employee_id`. Role ADM/ADMIN/GA/SPVGA memegang `hr.leave.request:tambah` | `service.py:275-278`; `LeaveRequestView.vue:95-141`; `seed-menu-hr-attendance-leave.sql:30-32` | Pengajuan atas nama sendiri maupun karyawan lain oleh HR selalu gagal 422 |
| 4 | ⚠ **Hari libur nasional tidak dikecualikan.** `workdays()` hanya melewati Sabtu/Minggu; `intervalday`, pemotongan plafond, dan jumlah baris absensi `C/I` mengikuti Senin–Jumat | `service.py:54-62` | Plafond terpotong untuk hari libur; absensi `C/I` dibuat pada tanggal merah |
| 5 | ⚠ **`deducted_days` selalu `interval_day`** walau sebagian hari bentrok dengan absensi yang sudah ada (`ON CONFLICT DO NOTHING` → tidak ditimpa). Hari bentrok tetap memotong plafond tetapi absensi lama (mis. `H`) dipertahankan; hanya dilaporkan di toast | `service.py:373, 387-391` | Potongan plafond ≠ jumlah absensi `C/I` yang tercipta |
| 6 | ⚠ **Pembuatan plafond manual tidak mengenal cuti besar.** `POST /quotas` memaksa `iscutibesar='T'`, `allowance='50'`, `ispreviousallowancetaken='T'`; hanya `sync-missing` dan `year-rollover` menghitung `iscutibesar='B'`/`allowance='200'`/`25` hari | `service.py:119-123` vs `:150-157, 199-209` | Karyawan dengan masa kerja kelipatan 5 tahun yang dibuat manual tidak mendapat cuti besar |
| 7 | ⚠ **Tidak ada pelacakan "siapa" pada operasi plafond massal**: `reset-previous` dan `sync-missing` tidak menulis aktor ke DB (parameter `actor` tidak dipakai di repo); hanya rollover mencatat `executed_by` di `offwork_rollover_log`. `reset-previous` tidak idempoten dan tidak dibatasi tahun | `service.py:141-166`; `repo.py:168-180` | Jejak audit hanya di audit BFF (`leave_quota_*`) |
| 8 | ⚠ **`GET /requests`: parameter `stage` tidak diikat ke menu.** BFF mengizinkan salah satu dari 4 menu `view`; `stage` sembarang (`pending_review`, `pending_activation`, `history`) dapat diminta siapa pun yang punya salah satu menu — pembatasan hanya lewat `pii_tier` (self/supervised/all) | `leave.py:209-224`, `service.py:230-244` | Pemegang `hr.leave.request` saja (MGR/GM/DIR) dapat melihat antrian aktivasi/riwayat bawahannya; bukan kebocoran lintas karyawan, tetapi tidak sesuai matriks menu |
| 9 | ⚠ **Dua kriteria "HR" berbeda di BFF** untuk satu endpoint: `employee_id` dipertahankan bila memegang `hr.leave.quota:view` (menu), sedangkan API memutuskan lewat `pii_tier` (nama role). Role dengan menu quota tetapi bukan ADM/ADMIN/GA/SPVGA → body `employee_id` diabaikan diam-diam | `leave.py:230-231` vs `service.py:275-283`; `_common.py:90-103` | Perilaku bergantung kombinasi menu & role |
| 10 | ⚠ **Lookup karyawan form plafond memakai endpoint Kehadiran**, dengan `is_hr_admin` dari menu `hr.attendance.manual:view`. Pemegang `hr.leave.quota` tanpa menu `manual` hanya melihat dirinya sendiri di lookup | `useAttendanceLookups.ts:197`; `attendance.py:72-74, 212-221` | Pada seed saat ini role pemegang `quota` juga memegang `manual`, jadi tidak muncul — tetapi kopling rapuh |
| 11 | ℹ **Status `K` tidak pernah ditulis** modul ini; FE memberi label "Diaktivasi" dan riwayat menyertakan `S/K`. Kolom `comebackworkdate` & `terminal*` tidak diisi | `repo.py:254`, `LeaveHistoryView.vue:71`; `types/leave.ts:APPLICATION_STATUS_LABEL` | Hanya data legacy; tidak ada proses kedaluwarsa |
| 12 | ℹ **Rollover menimpa `previousyearplafond`** dengan sisa tahun berjalan (sisa tahun lalu yang belum dipakai hilang) dan hanya mengizinkan `year` ∈ {tahun ini, tahun lalu}; klaim log dipisah per `scope_branch` (`'*'` untuk semua cabang) — rollover `'*'` sesudah rollover per cabang aman karena `WHERE currentyear = year` (baris sudah bergeser) | `service.py:182-214`; `repo.py:213-216` | Perilaku disengaja (O8); catatan agar tim HR paham |
| 13 | ℹ **Maker ≠ checker** ditegakkan: pemohon (akun `userinput` atau karyawan yang sama) tidak boleh review/aktivasi; peninjau tidak boleh mengaktivasi. Tetapi HR (`full`) boleh meninjau pengajuan karyawan mana pun, bukan hanya bawahan | `service.py:95-98, 324-325, 346-347` | Sesuai desain K8; dicatat untuk auditor |
