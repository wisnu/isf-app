# TSD HR / Kepegawaian — Pengembangan (PPK/EDP), Pelatihan & Prestasi Karyawan (employeedevelopmentprogram · training/employeetraining · achievement · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian · review DB & alur proses |
| Fungsi | (1) **Program Pengembangan Karyawan (PPK/EDP)** — unggah dokumen per karyawan/tahun (slot `edp` xls/xlsx + `edp_legal` pdf) · (2) **Pelatihan Karyawan** — CRUD `training` + `employeetraining` · (3) **Prestasi Karyawan** — CRUD `achievement` |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), skema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.development.plans` · `hr.trainings` · `hr.achievements` (aksi `view` / `detail` / `tambah` / `edit` / `hapus`) |
| entity_type | **– (tidak lewat `otorisasi.submission`)**: semua menulis langsung setelah RBAC menu + scope cabang. BFF menyebut eksplisit "Tulis langsung (RBAC + audit ID saja)" (`bff-api/app/modules/hr/training.py:1`, `achievement.py:1`) |
| Kode transaksi | – (bukan transaksi keuangan) |
| File acuan FE | `web-vue/src/modules/hr/views/development/DevelopmentPlanListView.vue`, `views/trainings/TrainingListView.vue`, `views/achievements/AchievementListView.vue`; `components/{PerformanceUploadModal,FileSlotLinks,TrainingModal,AchievementModal,ConfirmDeleteModal}.vue`; `composables/{usePagedList,useEmployeeLookups}.ts`; `types/performance.ts` (`EDP_SLOTS`, `PlanRow`, `uploadableSlots`); `routes.ts:73-83,231-235`; `menu.ts:21-22,99` |
| File acuan BFF | `bff-api/app/modules/hr/{development,training,achievement}.py`; helper `hr/performance.py` (`upload_file`, `download_file`, `YearPath`), `hr/_common.py` |
| File acuan api-python | `api-python/app/modules/hr/development/plans/{router,service}.py`; `hr/training/{router,schema,service}.py`; `hr/achievement/{router,schema,service}.py`; helper `hr/performance/_common.py`, `hr/{access,common,errors,ids}.py`; migrasi `infra/db/migrations/personalia/007_hr_performance_development.sql`; seed `seed-menu-hr-employee-career.sql`, `seed-menu-hr-performance.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/` kecuali disebut lain. Dokumen **tidak untuk dieksekusi**. Mekanisme upload slot (whitelist, tier legal, penyimpanan uuid) identik dengan Sasaran Kerja di
> [07-performance.md](07-performance.md#cell-b5-7); mesin maker-checker keuangan ([`../finance/00-authorization.md`](../finance/00-authorization.md)) **tidak dipakai**.

Ringkasan:

1. **PPK/EDP** (`employeedevelopmentprogram`): satu baris per (karyawan, tahun) — UNIQUE `uq_edp_employee_period`. Slot `edp` (xls/xlsx) dan `edp_legal` (pdf, **hanya HR**) disimpan di `<hr-files>/performance/` (nama uuid). Unggah = *upsert* (buat baris bila belum ada, selain itu ganti file slot) + `UPDATE employee.edpid`.
2. **Pelatihan**: satu pelatihan = 1 baris `personalia.training` (`trainingtype='E'`, materi + penyelenggara) **dan** 1 baris `personalia.employeetraining` (tanggal mulai/selesai, lokasi, biaya, sertifikat) dengan `trainingid` yang sama. Biaya disimpan sebagai **string numerik kanonik** (`varchar(20)`). Baris `employeetraining` yatim (tanpa `training`) tetap terbaca & dapat dihapus, tidak dapat diubah.
3. **Prestasi**: 1 baris `personalia.achievement` (nama, tanggal, instansi).
4. Penulisan Pelatihan/Prestasi mengunci baris karyawan (`FOR UPDATE OF e`) dalam scope cabang; **tidak ada** pemeriksaan tier PII pada jalur tulis (hanya menu + cabang) — lihat [#1](#catatan-review). Identitas `updated_by` dari session BFF; audit hanya metadata ID ke `isf_auth.audit_log`.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /hr/development/plans · /hr/trainings · /hr/achievements<br/>guard meta.menu_key"]
        A2["A2 Layar: PerformanceUploadModal · TrainingModal · AchievementModal"]
        A3["A3 Lookup: lookups/supervisors · daftar paging"]
        A4["A4 Simpan: uploadPut · api.post · api.put"]
        A5["A5 Daftar · hapus · template · unduh"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(key, action)<br/>updated_by ← session · branch_scope / read_scope<br/>audit_hr(metadata)"]
    end
    subgraph API["api-python · hr/*"]
        B2["B2 Pydantic: TrainingCreate/Update · AchievementCreate/Update · form upload"]
        B3["B3 Validasi: tanggal · biaya kanonik · slot/tier legal · lock_employee"]
        B4["B4 transaction(): lock employee → tulis"]
        B5["B5.x INSERT / UPDATE / DELETE per tabel"]
    end
    subgraph DB["PostgreSQL · mziss_laz · personalia"]
        T1[("training · employeetraining")]
        T2[("achievement")]
        T3[("employeedevelopmentprogram · employee")]
        FS[["disk /data/hr-files/performance"]]
        AL[("isf_auth.audit_log (DB auth)")]
    end
    subgraph F1["① SEBELUM TULIS — validasi & kunci baris karyawan"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3
        B3 --> L1[("SELECT … FOR UPDATE OF e")]
    end
    subgraph F2["② TULIS — satu transaksi DB (rollback bila gagal)"]
        B3 --> B4 --> B5
        B5 --> T1
        B5 --> T2
        B5 --> T3
        B5 -. "file: save sebelum, hapus lama sesudah commit" .-> FS
    end
    B1 -. "sesudah respons < 300" .-> AL
    A5 -. GET .-> B1
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain: daftar, hapus, template, unduh | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (tanpa otorisasi) | SIMPAN | B3 | B5 |
| [B5.1](#cell-b5-1) | Pelatihan: INSERT `training` + `employeetraining` | TULIS | B4 | B5.2 |
| [B5.2](#cell-b5-2) | Pelatihan: UPDATE | TULIS | B4 | B6 |
| [B5.3](#cell-b5-3) | Pelatihan: DELETE | TULIS | B4 | B6 |
| [B5.4](#cell-b5-4) | Prestasi: INSERT / UPDATE / DELETE `achievement` | TULIS | B4 | B6 |
| [B5.5](#cell-b5-5) | PPK: upsert `employeedevelopmentprogram` + disk | TULIS | B4 | B5.6 |
| [B5.6](#cell-b5-6) | PPK: `employee.edpid` | TULIS | B5.5 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5.x | – |
| [B7](#cell-b7) | Query baca (list/detail/template/unduh/kartu) | Referensi | A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/hr/development/plans` | `hr-development-plans` | `DevelopmentPlanListView.vue` | `hr.development.plans` |
| `/hr/trainings` | `hr-trainings` | `TrainingListView.vue` | `hr.trainings` |
| `/hr/achievements` | `hr-achievements` | `AchievementListView.vue` | `hr.achievements` |

Rujukan: `web-vue/src/modules/hr/routes.ts:73-83` (trainings, achievements), `:231-235` (plans); sidebar `menu.ts:21-22,99`; key terdaftar `shared/constants/menu-keys.ts:174-175,199`. Semua `meta.domain: 'hr'`. Guard `beforeEach` bersifat kosmetik (redirect `dashboard?denied=<key>`); BFF tetap `403 MENU_DENIED`.

Gating tombol memakai `usePermission(menuKey)` (snapshot `auth.menus` saat login):

| Layar | Tombol / aksi | Syarat `v-if` | Aksi BFF yang dituntut |
|---|---|---|---|
| PPK | Unggah (atas & per baris), kolom Aksi | `canAdd \|\| canEdit` (`DevelopmentPlanListView.vue:61,96,112`) | **`edit`** (`development.py:55`) ⚠ [#3](#catatan-review) |
| PPK | Unduh file slot | `FileSlotLinks` (slot `has=true`) | `detail` (`development.py:68`) |
| Pelatihan | Tambah | `canAdd` | `tambah` |
| Pelatihan | Edit | `canEdit && !row.is_orphan` (`TrainingListView.vue:139`) | `edit` |
| Pelatihan | Hapus | `canDelete` (juga untuk baris yatim) | `hapus` |
| Prestasi | Tambah / Edit / Hapus | `canAdd` / `canEdit` / `canDelete` | `tambah` / `edit` / `hapus` |

Matriks izin seed (hanya yang relevan, `seed-menu-hr-employee-career.sql`, `seed-menu-hr-performance.sql`):

| Role | `hr.trainings` | `hr.achievements` | `hr.development.plans` |
|---|---|---|---|
| ADM, ADMIN, GA, SPVGA | view detail tambah edit hapus | view detail tambah edit hapus | view detail tambah edit |
| MGR, GM, DIR, STAFF | – (tidak ada baris seed) | – | view detail tambah edit |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Semua daftar memakai `usePagedList` (pagination di **atas** tabel, default 25, `TablePagination`, pencarian debounce 300 ms). Tanggal tampil via `dmy()`, biaya via `rupiah()`.

**A2.1 Daftar PPK** — kolom: NIP, Nama, Tahun, Tgl Dokumen (`edp_date`), File (tautan unduh per slot), Aksi. Filter: pencarian + tahun (4 digit). **A2.2 Daftar Pelatihan** — kolom: NIP, Nama, Materi, Penyelenggara, Mulai, Selesai, Lokasi, Biaya, Aksi; filter: pencarian (NIP/nama/materi/penyelenggara), rentang tanggal mulai (`DateField` ×2, `date_to` `:min=dateFrom`). Baris yatim menampilkan "Materi tidak tersedia". **A2.3 Daftar Prestasi** — NIP, Nama, Prestasi, Tanggal, Instansi, Aksi.

**A2.4 Modal Unggah PPK** (`PerformanceUploadModal.vue`; props `basePath='/api/hr/development/plans'`, `slots=uploadableSlots(EDP_SLOTS, roles)`, `employeeId`/`periodYear` bila dibuka dari baris)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk request |
|---|---|---|---|---|---|---|
| Karyawan | `employeeId` (terkunci bila dari baris) | string | ya | `!employeeId` → "Karyawan wajib dipilih" | `SearchSelect remote` | path `{employee_id}` |
| Tahun | `year` (default tahun berjalan) | 4 digit | ya | `/^\d{4}$/` → "Tahun periode harus 4 digit" | `Input` | path `{period_year}` |
| Jenis berkas (slot) | `slotKey` | `edp` (xls, xlsx) · `edp_legal` (pdf; hanya muncul bila role ∈ `ADM/ADMIN/GA/SPVGA`, `types/performance.ts:152-164`) | ya | – | `Select` | path `{slot}` |
| Tanggal Dokumen | `documentDate` | ISO | ya | "Tanggal dokumen wajib diisi" | `DateField` | form `document_date` |
| File | `file` | File | ya | ekstensi ∈ `accept` slot ("Format file harus …"); ≤ 10 MB ("Ukuran file maksimal 10 MB") | `<input type=file>` | form `file` |
| Template | tombol | – | – | karyawan + tahun valid | – | `GET …/plans/template` |

**A2.5 Modal Pelatihan** (`components/TrainingModal.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE (`save()` :49-55) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Karyawan (hanya create) | `employeeId` | string | ya (create) | "Karyawan wajib dipilih" | `SearchSelect remote` | `employee_id` |
| Mulai | `startDate` | ISO | ya | "Tanggal, materi, lokasi, dan penyelenggara wajib diisi" | `DateField` | `start_date` |
| Selesai | `endDate` (`:min=startDate`) | ISO | ya | idem; `endDate < startDate` → "Tanggal selesai tidak boleh sebelum tanggal mulai" | `DateField` | `end_date` |
| Materi | `topic` (maks 100) | string | ya | idem | `Input` | `topic` |
| Penyelenggara | `institution` (maks 100) | string | ya | idem | `Input` | `institution` |
| Lokasi | `location` (maks 100) | string | ya | idem | `Input` | `location` |
| No. Sertifikat | `certificate` (maks 30) | string | tidak | – | `Input` | `certificate` (`'' → null`) |
| Biaya | `cost` | number \| null | tidak | – | `AmountInput` | `cost_amount` (`null → 0`) |

**A2.6 Modal Prestasi** (`components/AchievementModal.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE (`save()` :40-45) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Karyawan (hanya create) | `employeeId` | string | ya (create) | "Karyawan wajib dipilih" | `SearchSelect remote` | `employee_id` |
| Nama Prestasi | `name` (maks 100) | string | ya | "Nama prestasi, tanggal, dan instansi wajib diisi" | `Input` | `achievement_name` |
| Tanggal | `date` | ISO | ya | idem | `DateField` | `achievement_date` |
| Instansi | `institution` (maks 100) | string | ya | idem | `Input` | `institution` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Gate BFF |
|---|---|---|---|
| Mount daftar | `GET /api/hr/development/plans` · `/api/hr/trainings` · `/api/hr/achievements` (`page`, `page_size`, `search`; + `period_year` / `date_from`,`date_to`) | isi tabel | `view` pada key terkait |
| Buka modal Tambah (tanpa karyawan terkunci) & setiap ketik di `SearchSelect` | `GET /api/hr/lookups/supervisors?search=` | opsi Karyawan (maks 50 baris, aktif, scope cabang & visibilitas tier) | **`hr.employees` `tambah` atau `edit`** (`bff-api/.../hr/lookups.py:16`) — untuk HR (ADM/ADMIN/GA/SPVGA) terpenuhi; untuk MGR/GM/DIR/STAFF tidak (lihat [#2](#catatan-review)) |
| Modal Unggah → "Unduh template" | `GET /api/hr/development/plans/template?employee_id=&period_year=` | template xlsx PPK | `hr.development.plans:view` |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola semua aksi tulis: `loading=true` → panggil → **toast sukses** → `emit('saved')` → `list.load()`; `catch` → `error` + **toast error** (`ApiError.message` atau teks default); `finally` `loading=false`. `401 UNAUTHORIZED` ditangani global (`shared/api/client.ts:40`). Tidak ada penanganan khusus per kode 403/409/422 — pesan server ditampilkan apa adanya.

**A4.1 Unggah file PPK** (`PerformanceUploadModal.vue:72-102`)

```
PUT /api/hr/development/plans/1234567/2026/files/edp        (multipart/form-data, api.uploadPut)
  file          = <binary .xls|.xlsx>      (≤ 10 MB)
  document_date = 2026-12-07
```

Toast "File berhasil diunggah"; default error "Gagal mengunggah file".

**A4.2 Tambah / ubah Pelatihan** (`TrainingModal.vue:49-81`)

```json
// POST /api/hr/trainings
{ "employee_id": "1234567", "start_date": "2026-03-02", "end_date": "2026-03-04",
  "location": "Jakarta", "topic": "Manajemen Proyek", "institution": "Lembaga X",
  "certificate": null, "cost_amount": 1500000 }
// → 201 { "data": { "training_id": 4321 }, "meta": {…} }
// PUT /api/hr/trainings/4321     (tanpa employee_id; karyawan tidak dapat dipindah)
{ "start_date": "…", "end_date": "…", "location": "…", "topic": "…", "institution": "…", "certificate": null, "cost_amount": 0 }
```

Toast: "Pelatihan berhasil ditambahkan" / "Pelatihan berhasil diperbarui"; default error "Gagal menyimpan pelatihan".

**A4.3 Tambah / ubah Prestasi** (`AchievementModal.vue:40-67`)

```json
// POST /api/hr/achievements
{ "employee_id": "1234567", "achievement_name": "Karyawan Teladan", "achievement_date": "2026-08-17", "institution": "Yayasan Y" }
// PUT /api/hr/achievements/77   → { "achievement_name": "…", "achievement_date": "…", "institution": "…" }
```

Toast "Prestasi berhasil ditambahkan" / "Prestasi berhasil diperbarui".

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

| Aksi | Layar | Request | Catatan |
|---|---|---|---|
| Daftar + paging + cari + filter | semua | `GET …?page=&page_size=&search=` (+ `period_year`; `date_from`,`date_to`) | filter tahun dikirim hanya bila `^\d{4}$` |
| Hapus pelatihan / prestasi | Pelatihan, Prestasi | `DELETE /api/hr/trainings/{id}` · `DELETE /api/hr/achievements/{id}` lewat `ConfirmDeleteModal` | hapus fisik; pelatihan yatim boleh dihapus |
| Unduh dokumen slot PPK | PPK | `GET /api/hr/development/plans/{edp_id}/files/{slot}` (`FileSlotLinks` → `api.downloadBlob`) | – |
| Unduh template PPK | modal Unggah | `GET …/plans/template` | xlsx |
| Detail satu pelatihan / prestasi | – | endpoint `GET /api/hr/trainings/{id}` & `/achievements/{id}` ada di BFF, **tidak dipanggil** oleh view daftar | – |
| Kartu pelatihan | – | api-python `GET /api/hr/trainings/employees/{id}/card` **tanpa route BFF**; ekspor kartu ada di `reports.py` (`/employees/{id}/training-card/export.xlsx`, di luar dokumen ini) | lihat [B7](#cell-b7) |
| Edit pelatihan yatim | Pelatihan | tombol edit disembunyikan (`!row.is_orphan`); BE juga menolak 404 | konsisten FE↔BE |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

Prefix & target api-python identik dengan path BFF (`_B`). Identitas `updated_by` **selalu** dari `require_menu(...)` (session), bukan klien.

| Method + path | `require_menu(key, action)` | Param/field ke api-python | Audit (`audit_hr`) |
|---|---|---|---|
| `GET /api/hr/development/plans` | `hr.development.plans`, `view` | `read_scope` + `page,page_size,period_year,employee_id,search` | – |
| `GET /api/hr/development/plans/template` | `view` | `read_scope` + `employee_id, period_year` | – |
| `PUT /api/hr/development/plans/{emp}/{year}/files/{slot}` | `edit` | multipart `updated_by`, `document_date`, file (nama klien diganti `upload.{ext}`); query `read_scope`; slot `^(edp\|edp_legal)$`; ekstensi `_SLOT_EXT` (`edp`→`EDP_EXT`, `edp_legal`→`PDF_EXT`) | `hr_development_plan_file_uploaded` {menu_key, employee_id, period_year, slot} |
| `GET /api/hr/development/plans/{edp_id}/files/{slot}` | `detail` | `read_scope` | – |
| `GET /api/hr/trainings` | `hr.trainings`, `view` | `read_scope` + `page,page_size,employee_id,search,date_from,date_to` | – |
| `GET /api/hr/trainings/{id}` | `view` | `read_scope` | – |
| `POST /api/hr/trainings` | `tambah` | `body.model_dump(mode="json")` + `updated_by`; query **`branch_scope(request)` saja** | `hr_training_created` {menu_key, employee_id} |
| `PUT /api/hr/trainings/{id}` | `edit` | body + `updated_by`; query `branch_scope` | `hr_training_updated` {menu_key, training_id} |
| `DELETE /api/hr/trainings/{id}` | `hapus` | query `branch_scope` + `updated_by` | `hr_training_deleted` |
| `GET /api/hr/achievements` | `hr.achievements`, `view` | `read_scope` + `page,page_size,employee_id,search` | – |
| `GET /api/hr/achievements/{id}` | `view` | `read_scope` | – |
| `POST /api/hr/achievements` | `tambah` | body + `updated_by`; query `branch_scope` | `hr_achievement_created` |
| `PUT /api/hr/achievements/{id}` | `edit` | body + `updated_by`; query `branch_scope` | `hr_achievement_updated` |
| `DELETE /api/hr/achievements/{id}` | `hapus` | query `branch_scope` + `updated_by` | `hr_achievement_deleted` |

`read_scope(request)` = `branch_scope` (`scope_branch=primary_branch` bila `branch_access='single'`; kosong bila `'all'`; 403 `BRANCH_DENIED` bila tak ada cabang utama) + `pii_tier` (role ∈ `ADM/ADMIN/GA/SPVGA` → `full`; `MGR/GM/DIR` → `supervisor`; lainnya `self`, fail-closed) + `viewer_user_id` (`hr/_common.py:96-112`, `session_ctx.py:138-154`). **Jalur tulis Pelatihan/Prestasi hanya meneruskan `branch_scope`** — `pii_tier` & `viewer_user_id` tidak dikirim (`training.py:137-138,149-150,160-162`; `achievement.py:223-224,235-237,247-249`). Validasi BFF: `IntId`, `IdPath`, `YearPath`; body Pydantic menduplikasi batas api-python (`training.py:92-103`, `achievement.py:186-193`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**`TrainingCreate` / `TrainingUpdate`** (`hr/training/schema.py`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `employee_id` (hanya create) | str | ya | – | 1–20 |
| `start_date`, `end_date` | date | ya | – | – (urutan dicek service) |
| `location` | str | ya | – | 1–100 |
| `topic` | str | ya | – | 1–100 |
| `cost_amount` | Decimal | ya | – | `≥ 0`, `max_digits=18`, `decimal_places=2` |
| `certificate` | str\|None | tidak | None | ≤ 30 |
| `institution` | str | ya | – | 1–100 |
| `updated_by` | str | diisi BFF | `""` | `require_actor` (kosong → 400 `VALIDATION_ERROR`) |

**`AchievementCreate` / `AchievementUpdate`** (`hr/achievement/schema.py`): `employee_id` (hanya create, 1–20), `achievement_name` 1–100, `achievement_date` date, `institution` 1–100, `updated_by`.

**Upload PPK** (form): `file`, `document_date: date` (wajib), `updated_by`; path `employee_id`, `period_year`, `slot`. Slot whitelist `EDP_SLOTS` (`hr/performance/_common.py:32-35`):

| slot | kolom file | kolom tanggal | kelompok ekstensi |
|---|---|---|---|
| `edp` | `edpfile` | `edpdate` | `edp`: `xls`, `xlsx` |
| `edp_legal` | `edplegalfile` | `edpdate` | `pdf` |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

Helper `lock_employee` (`hr/common.py:30-43`) dan `employee_level` (`hr/access.py:56-89`; dirinci di [07 B3](07-performance.md#cell-b3)):

```sql
-- hr/common.py:30 lock_employee  ($2 hanya bila scope_branch; selalu FOR UPDATE OF e)
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active, e.employeestatus AS employment_status,
       e.careerhistoryid AS career_history_id, e.workunitid AS work_unit_id, e.positionid AS position_id,
       e.rankhistoryid AS rank_history_id, e.rank AS rank
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF e;
```

**B3.1 Pelatihan** (`hr/training/service.py`)

```python
def create_training(body, scope_branch):                                    # :133-151
    _check_dates(start, end)       # end < start → 422 'Tanggal selesai tidak boleh sebelum tanggal mulai.'
    cost = canonical_cost(body.cost_amount)
    async with transaction() as conn:
        emp = lock_employee(conn, body.employee_id, scope_branch)           # 404 'Karyawan tidak ditemukan.' ; nonaktif → 409 EMPLOYEE_INACTIVE 'Karyawan tidak aktif.'
        tid = ids.next_id(conn, 'training')
        → B5.1
def canonical_cost(value):                                                   # :34-42
    if value < 0: tolak(422, 'Biaya pelatihan tidak boleh negatif.')
    q = value.quantize(Decimal('0.01'))
    text = str(int(q)) if q == q.to_integral_value() else format(q, 'f').rstrip('0')   # 1500000.00 → '1500000' ; 1500000.50 → '1500000.5'
    if len(text) > 20: tolak(422, 'Biaya pelatihan terlalu besar.')
    return text
def _owner(conn, training_id, scope_branch, allow_orphan):                  # :119-130
    row = sql("SELECT et.employeeid, (t.trainingid IS NULL) AS is_orphan FROM personalia.employeetraining et
               LEFT JOIN personalia.training t ON t.trainingid = et.trainingid
               WHERE et.trainingid = $1 AND (t.trainingid IS NULL OR t.trainingtype = 'E')")
    if not row or not row.employee_id or (row.is_orphan and not allow_orphan): tolak(404, 'Pelatihan tidak ditemukan.')
    lock_employee(conn, row.employee_id, scope_branch, require_active=False)  # karyawan nonaktif TETAP boleh diubah/dihapus
```

`update_training` memanggil `_owner(allow_orphan=False)`; `delete_training` memanggil `_owner(allow_orphan=True)`. **Tidak ada** pengecekan `pii_tier`/`viewer_user_id` di `create/update/delete` (parameter diterima router tetapi tidak diteruskan — `training/router.py:54-78`).

**B3.2 Prestasi** (`hr/achievement/service.py`): `create_achievement` → `lock_employee(conn, employee_id, scope_branch)` (404 / 409 `EMPLOYEE_INACTIVE`); `update`/`delete` → `_owner` (`SELECT employeeid FROM personalia.achievement WHERE achievementid = $1` → 404 `Prestasi tidak ditemukan.`) lalu `lock_employee(require_active=False)`. Tidak ada validasi bisnis lain (tanggal tidak dibatasi, tidak ada cek duplikat).

**B3.3 PPK** (`hr/development/plans/{router,service}.py`)

```python
def upload_file(employee_id, period_year, slot, file, document_date, updated_by, ...):    # router.py:46-57
    actor = require_actor(updated_by, 'updated_by')
    _col, _d, kind = slot_spec(EDP_SLOTS, slot)                # 422 'Slot file tidak dikenal.'
    data, ext = read_slot_upload(file, kind)                   # ext∈{xls,xlsx}|{pdf}, magic, ≤10 MB; xlsx → validate_office_content + parse_xlsx_safely (anti zip-bomb)
    set_file(...):                                             # service.py:80-120
        require_legal_writer(slot, pii_tier)                   # slot edp_legal & tier != 'full' → 403 FORBIDDEN 'File legal hanya dapat diunggah oleh HR.' (sebelum disk)
        year = norm_year(period_year)                          # 422 'Tahun periode harus 4 digit (mis. 2026).'
        …
        employee_level(eid, ..., for_update=True)              # 404 bila di luar scope / tidak terlihat (tier self: hanya dirinya; supervisor: bawahan LANGSUNG)
        snap = employee_snapshot(conn, eid)                    # 404 ; nonaktif → 409 EMPLOYEE_INACTIVE
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis (tanpa otorisasi)

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)…

Tidak ada `otorisasi.submission`, limit, approve, dispatcher, maupun sweeper. Satu request = satu `async with transaction() as conn` (rollback otomatis).

| Fitur | Lock (urutan) | Isi transaksi |
|---|---|---|
| Pelatihan create | `FOR UPDATE OF e` (karyawan) → `ids.next_id('training')` ⇒ `pg_advisory_xact_lock(8_005_008)` | INSERT `training` → INSERT `employeetraining` |
| Pelatihan update / delete | (SELECT `_owner` tanpa kunci) → `FOR UPDATE OF e` | UPDATE `training` + `employeetraining` / DELETE `employeetraining` + `training` |
| Prestasi create | `FOR UPDATE OF e` → `ids.next_id('achievement')` ⇒ lock `8_005_009` | INSERT `achievement` |
| Prestasi update / delete | `FOR UPDATE OF e` | UPDATE / DELETE `achievement` |
| PPK upload | `FOR UPDATE OF e` (`employee_level(for_update=True)`) → `SELECT … FOR UPDATE` baris EDP (tahun itu) → (baru) `next_id('employeedevelopmentprogram')` ⇒ lock `8_008_003` | INSERT/UPDATE EDP → UPDATE `employee` |

Generator ID `hr/ids.py:50-67`: `max(nextval(seq), MAX(pk)+1)` di bawah advisory lock xact-level; `setval` bila sequence tertinggal; alias → sequence: `training` → `personalia.seq_training`, `achievement` → `personalia.seq_achievement`, `employeedevelopmentprogram` → `personalia.seq_employeedevelopmentprogram` (ketiganya ada di DB dev). Kunci: grup 5 `8_005_000 + indeks` (training = 8, achievement = 9), grup 8 `8_008_000 + indeks` (`ids.py:38-47`).

**Idempotensi**: PPK dilindungi UNIQUE `uq_edp_employee_period (employeeid, periodyear)` + baris karyawan terkunci; Pelatihan/Prestasi **tidak punya** UNIQUE bisnis (pengiriman ganda membuat baris ganda). Di DB dev hanya PK/UNIQUE yang ada di `pg_constraint` — **tidak ada FK**: `employeetraining.trainingid → training.trainingid` tidak dipaksa DB, sehingga baris yatim mungkin (dev: 5 `employeetraining` tanpa `training`; 109 `employeetraining` vs 104 `training` bertipe `E`).

**File (PPK)**: `uploads.save_file` menulis `<uuid>.<ext>` ke `<settings.jobdesk_repo_dir>/performance` (default `/data/hr-files`) **sebelum** transaksi; gagal → file baru dihapus (`except BaseException`); file lama slot yang diganti dihapus **sesudah** commit (best-effort).

<a id="cell-b5-1"></a>
### Cell B5.1 · Pelatihan — INSERT `personalia.training` + `personalia.employeetraining`

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
async with transaction() as conn:
    emp = lock_employee(conn, body.employee_id, scope_branch)          # FOR UPDATE OF e
    tid = await ids.next_id(conn, "training")
    sql("B5.1.a", INSERT training)                                      # header materi
    sql("B5.1.b", INSERT employeetraining)                              # detail karyawan, trainingid sama
return {"training_id": tid}
```

```sql
-- B5.1.a  training/service.py:140
INSERT INTO personalia.training (trainingid, individuid, materi, institution, trainingtype)
VALUES ($1, $2, $3, $4, 'E');
-- B5.1.b  training/service.py:145
INSERT INTO personalia.employeetraining
  (trainingid, trainingdate, trainingvalue, certificate, traininglocation, employeeid, trainingdateend)
VALUES ($1, $2, $3, $4, $5, $6, $7);
```

| Tabel · Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `training.trainingid` | `next_id('training')` | sequence `personalia.seq_training` + `MAX+1` |
| `training.individuid` | `emp.individu_id` | lookup `lock_employee` (`employee.individuid`) |
| `training.materi` | `topic.strip()` | payload `topic` |
| `training.institution` | `institution.strip()` | payload `institution` |
| `training.trainingtype` | `'E'` (literal) | konstanta (pelatihan eksternal/karyawan; filter baca `_TYPE_OK`) |
| `employeetraining.trainingid` | `tid` | sama dengan `training.trainingid` (1:1) |
| `employeetraining.trainingdate` | `to_ts(start_date)` (midnight) | payload `start_date` |
| `employeetraining.trainingvalue` | `canonical_cost(cost_amount)` → string (`varchar(20)`) | payload `cost_amount` |
| `employeetraining.certificate` | `(certificate or '').strip() or None` | payload `certificate` |
| `employeetraining.traininglocation` | `location.strip()` | payload `location` |
| `employeetraining.employeeid` | `emp.employee_id` (kanonik DB) | lookup `lock_employee` |
| `employeetraining.trainingdateend` | `to_ts(end_date)` | payload `end_date` |

Kolom tabel `training`/`employeetraining` hanya yang di atas (sesuai `information_schema` dev): tidak ada kolom aktor/waktu.

<a id="cell-b5-2"></a>
### Cell B5.2 · Pelatihan — UPDATE

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

```python
async with transaction() as conn:
    _owner(conn, training_id, scope_branch, allow_orphan=False)         # 404 bila tak ada / yatim; FOR UPDATE OF e
    sql("B5.2.a", UPDATE training)
    sql("B5.2.b", UPDATE employeetraining)
```

```sql
-- B5.2.a  training/service.py:160
UPDATE personalia.training SET materi = $1, institution = $2 WHERE trainingid = $3 AND trainingtype = 'E';
-- B5.2.b  training/service.py:165
UPDATE personalia.employeetraining SET trainingdate = $1, trainingdateend = $2,
  trainingvalue = $3, certificate = $4, traininglocation = $5 WHERE trainingid = $6;
```

Nilai bind: `$1,$2` dari `topic`, `institution`; `to_ts(start_date)`, `to_ts(end_date)`, `canonical_cost(cost_amount)`, `certificate`, `location`; `$3/$6` = `training_id` (path). `employeeid`/`individuid` **tidak** berubah.

<a id="cell-b5-3"></a>
### Cell B5.3 · Pelatihan — DELETE

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

```python
async with transaction() as conn:
    _owner(conn, training_id, scope_branch, allow_orphan=True)          # yatim boleh dihapus
    sql("B5.3.a", DELETE employeetraining)
    sql("B5.3.b", DELETE training)                                      # tidak error bila sudah tak ada (yatim)
```

```sql
-- B5.3.a  training/service.py:176
DELETE FROM personalia.employeetraining WHERE trainingid = $1;
-- B5.3.b  training/service.py:177
DELETE FROM personalia.training WHERE trainingid = $1 AND trainingtype = 'E';
```

Hapus **fisik**, tanpa arsip/riwayat. Urutan: detail dulu, header kemudian, dalam satu transaksi.

<a id="cell-b5-4"></a>
### Cell B5.4 · Prestasi — INSERT / UPDATE / DELETE `personalia.achievement`

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

```python
# create
async with transaction() as conn:
    emp = lock_employee(conn, body.employee_id, scope_branch);  new_id = next_id(conn, 'achievement');  sql("B5.4.a")
# update / delete
async with transaction() as conn:
    _owner(conn, achievement_id, scope_branch);  sql("B5.4.b")  /  sql("B5.4.c")
```

```sql
-- B5.4.a  achievement/service.py:82
INSERT INTO personalia.achievement (achievementid, employeeid, achievementname, achievementdate, institution)
VALUES ($1, $2, $3, $4, $5);
-- B5.4.b  :95
UPDATE personalia.achievement SET achievementname = $1, achievementdate = $2, institution = $3 WHERE achievementid = $4;
-- B5.4.c  :105
DELETE FROM personalia.achievement WHERE achievementid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `achievementid` | `next_id('achievement')` | sequence `personalia.seq_achievement` + `MAX+1` |
| `employeeid` | `emp.employee_id` | lookup `lock_employee` |
| `achievementname` | `achievement_name.strip()` | payload |
| `achievementdate` | `to_ts(achievement_date)` | payload |
| `institution` | `institution.strip()` | payload |

<a id="cell-b5-5"></a>
### Cell B5.5 · PPK — upsert `personalia.employeedevelopmentprogram` + disk

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B5.6](#cell-b5-6)

```python
def set_file(employee_id, period_year, slot, data, ext, document_date, actor, ...):     # plans/service.py:80-120
    require_legal_writer(slot, pii_tier)
    year = norm_year(period_year); column, _date_col, _ = slot_spec(EDP_SLOTS, slot)      # _date_col TIDAK dipakai; SQL memakai literal edpdate
    new_name = uploads.save_file(perf_dir(), data, ext)                                   # ① disk
    old_name = None
    try:
        async with transaction() as conn:
            employee_level(eid, ..., conn=conn, for_update=True)
            snap = employee_snapshot(conn, eid)
            cur = sql("B5.5.a", SELECT … FOR UPDATE)
            if cur is None:
                edp_id = next_id(conn, 'employeedevelopmentprogram');  sql("B5.5.b", INSERT)
            else:
                edp_id = cur.edp_id;  old_name = cur.stored;            sql("B5.5.c", UPDATE)
            sql("B5.6.a", UPDATE employee)
    except BaseException: uploads.delete_stored(base, new_name); raise
    if old_name: uploads.delete_stored(base, old_name)                                    # ② sesudah commit
    return {edp_id, employee_id, period_year, slot}
```

```sql
-- B5.5.a  plans/service.py:97  ({column} dari whitelist EDP_SLOTS)
SELECT edpid AS edp_id, {column} AS stored FROM personalia.employeedevelopmentprogram
WHERE employeeid = $1 AND periodyear = $2 ORDER BY edpid DESC LIMIT 1 FOR UPDATE;
-- B5.5.b  plans/service.py:104  (baris baru)
INSERT INTO personalia.employeedevelopmentprogram (edpid, employeeid, periodyear, evaluatoremployee, inputdate, edpdate, {column})
VALUES ($1, $2, $3, $4, $5, $6, $7);
-- B5.5.c  plans/service.py:112  (baris ada → ganti file slot itu)
UPDATE personalia.employeedevelopmentprogram SET {column} = $1, edpdate = $2 WHERE edpid = $3;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `edpid` | `next_id('employeedevelopmentprogram')` | sequence `personalia.seq_employeedevelopmentprogram` + `MAX+1` |
| `employeeid` | `eid` (`.strip()`) | path `{employee_id}` (lolos `employee_level`) |
| `periodyear` | `norm_year(period_year)` | path `{period_year}` |
| `evaluatoremployee` | `snap.supervisor_id` | lookup `employee_snapshot` (atasan langsung saat ini) |
| `inputdate` | `datetime.now()` (waktu app) | app |
| `edpdate` | `_ts(document_date)` | form `document_date` |
| `{column}` (`edpfile` / `edplegalfile`) | `<uuid>.<ext>` | `uploads.save_file` |
| *tidak diisi*: `updated_at`, `updated_by` | NULL | kolom ada (migrasi 007 d) **namun tidak ditulis**; parameter `actor` pada `set_file` **tidak dipakai** ⚠ [#4](#catatan-review) |

`edp` dan `edp_legal` berbagi `edpdate` ⚠ [#5](#catatan-review).

<a id="cell-b5-6"></a>
### Cell B5.6 · PPK — `employee.edpid`

> 🧭 Tahap: TULIS · Dari: [B5.5](#cell-b5-5) · Lanjut: [B6](#cell-b6)

```sql
-- B5.6.a  plans/service.py:114
UPDATE personalia.employee SET edpid = $1 WHERE employeeid = $2;     -- $1 = edp_id, $2 = eid
```

Menunjuk EDP yang **terakhir ditulis**, tanpa membandingkan tahun (sama seperti `targetachievementid` di [07 B5.6](07-performance.md#cell-b5-6)). Baris karyawan sudah terkunci sejak `employee_level(for_update=True)`.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5.x](#cell-b5-1)

Error domain `HrError` → `{"error":{"code","message"}}` via `hr_error_handler` (`api-python/app/main.py:168-170`); `UploadError` via handler sejenis; `MissingIdentityError` → 400 `VALIDATION_ERROR` (`main.py:162-165`). Sukses dibungkus `ok(...)`.

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Pelatihan dibuat | 201 | +1 `training`, +1 `employeetraining` | `{training_id}` |
| Pelatihan diubah | 200 | U 1 `training`, U 1 `employeetraining` | `{training_id}` |
| Pelatihan dihapus | 200 | D 1 `employeetraining`, D ≤1 `training` | `{training_id}` |
| Prestasi dibuat / diubah / dihapus | 201 / 200 / 200 | I 1 / U 1 / D 1 `achievement` | `{achievement_id}` |
| PPK diunggah (baru) | 200 | +1 EDP, U 1 `employee`, +1 file | `{edp_id, employee_id, period_year, slot}` |
| PPK diunggah (baris ada) | 200 | U 1 EDP (slot + `edpdate`), U 1 `employee`, +1 file −1 file lama | idem |
| Tanggal selesai < mulai | 422 `VALIDATION_ERROR` | tidak ada | "Tanggal selesai tidak boleh sebelum tanggal mulai." |
| Biaya negatif / > 20 karakter | 422 `VALIDATION_ERROR` | tidak ada | "Biaya pelatihan tidak boleh negatif." / "Biaya pelatihan terlalu besar." |
| Karyawan tidak ada / di luar cabang / (PPK) tak terlihat | 404 `NOT_FOUND` | tidak ada | "Karyawan tidak ditemukan." |
| Karyawan nonaktif (create / PPK) | 409 `EMPLOYEE_INACTIVE` | tidak ada | "Karyawan tidak aktif." |
| Pelatihan/prestasi tidak ada (atau pelatihan yatim saat update) | 404 `NOT_FOUND` | tidak ada | "Pelatihan tidak ditemukan." / "Prestasi tidak ditemukan." |
| Slot tak dikenal | 422 `VALIDATION_ERROR` | tidak ada | "Slot file tidak dikenal." |
| Tahun bukan 4 digit | 422 `VALIDATION_ERROR` | tidak ada | "Tahun periode harus 4 digit (mis. 2026)." |
| `edp_legal` oleh non-HR | 403 `FORBIDDEN` | tidak ada file | "File legal hanya dapat diunggah oleh HR." |
| Ekstensi / isi file salah | 415 `UNSUPPORTED_MEDIA_TYPE` | – | – |
| File kosong | 422 `VALIDATION_ERROR` | – | "File kosong." |
| Penyimpanan tidak tersedia | 503 `STORAGE_UNAVAILABLE` | – | – |
| Menu tidak dimiliki | 403 `MENU_DENIED` (BFF, + `audit_log menu_denied`) | – | – |
| Session habis | 401 `UNAUTHORIZED` (BFF) | – | FE redirect login |
| Validasi Pydantic/path | 422 | – | format body FastAPI ⚠ tidak ditelusuri apakah ada handler global |

<a id="cell-b7"></a>
### Cell B7 · Query baca (referensi)

> 🧭 Tahap: Referensi · Dari: [A5](#cell-a5)

Daftar memakai `WHERE …` dinamis berparameter + `COUNT(*)` terpisah + `LIMIT/OFFSET` (`page_size` ≤ 200); `like_pattern()` meng-escape `\ % _`. Visibilitas: `visibility_clause` (`access.py:92-105`) — `full` semua (dalam scope cabang), `supervisor` = diri + **bawahan langsung**, `self` = diri; tanpa mapping `logincorporate` → `AND FALSE`.

```sql
-- Pelatihan (training/service.py:17-31)
SELECT et.trainingid AS training_id, et.employeeid AS employee_id, i.individuname AS full_name,
  to_char(et.trainingdate,'YYYY-MM-DD') AS start_date, to_char(et.trainingdateend,'YYYY-MM-DD') AS end_date,
  et.traininglocation AS location, t.materi AS topic, et.trainingvalue AS cost_amount,
  et.certificate AS certificate, t.institution AS institution, (t.trainingid IS NULL) AS is_orphan
FROM personalia.employeetraining et
LEFT JOIN personalia.training t ON t.trainingid = et.trainingid          -- LEFT: baris yatim tetap terbaca
JOIN personalia.employee e ON e.employeeid = et.employeeid
JOIN personalia.individu i ON i.individuid = e.individuid
WHERE (t.trainingid IS NULL OR t.trainingtype = 'E') [AND i.branchcode=$n] [visibility] [AND et.employeeid=$n]
  [AND (… ILIKE materi/penyelenggara/nama/NIP)] [AND et.trainingdate >= $n] [AND et.trainingdate <= $n]
ORDER BY et.trainingdate DESC, et.trainingid DESC LIMIT $n OFFSET $n;
-- Prestasi (achievement/service.py:14-23): FROM personalia.achievement a JOIN employee e JOIN individu i … ORDER BY a.achievementdate DESC, a.achievementid DESC
-- PPK (development/plans/service.py:18-28): FROM personalia.employeedevelopmentprogram d JOIN employee e JOIN individu i … ORDER BY d.periodyear DESC, d.employeeid, d.edpid DESC
```

- Filter tanggal pelatihan hanya pada **tanggal mulai** (`et.trainingdate`), bukan irisan rentang.
- `get_training_card(employee_id)` (`training/service.py:96-116`): header karyawan + seluruh pelatihan urut naik; hanya tersedia di api-python (`/hr/trainings/employees/{id}/card`), tidak ada route BFF — ekspor kartu ada di `bff-api/.../hr/reports.py:70`.
- Template PPK: `build_template_xlsx("Program Pengembangan Karyawan {year}", info, cols)` (sel lewat `safe_cell`), kolom "No, Kompetensi yang Dikembangkan, Program / Kegiatan, Waktu Pelaksanaan, Keterangan" (`plans/service.py:64-77`). Unduh file: `get_file_path` → `employee_level` (404 bila tak terlihat) → `uploads.resolve_stored` (404 bila nama tak valid / file tak ada).

---

## Matriks skenario → data terbentuk

| # | Skenario | `training` | `employeetraining` | `achievement` | `employeedevelopmentprogram` | `employee` | Disk |
|---|---|---|---|---|---|---|---|
| 1 | Tambah pelatihan | I 1 (`trainingtype='E'`) | I 1 | – | – | – | – |
| 2 | Ubah pelatihan | U 1 | U 1 | – | – | – | – |
| 3 | Hapus pelatihan normal | D 1 | D 1 | – | – | – | – |
| 4 | Hapus pelatihan yatim | D 0 (tidak ada baris) | D 1 | – | – | – | – |
| 5 | Ubah pelatihan yatim | 404, tidak ada perubahan | | | | | |
| 6 | Tambah pelatihan untuk karyawan nonaktif | 409 `EMPLOYEE_INACTIVE` | | | | | |
| 7 | Ubah / hapus pelatihan karyawan nonaktif | sesuai #2/#3 (`require_active=False`) | | | | | |
| 8 | Tambah / ubah / hapus prestasi | – | – | I 1 / U 1 / D 1 | – | – | – |
| 9 | Unggah `edp` — baris tahun itu belum ada | – | – | – | I 1 | U 1 (`edpid`) | +1 file |
| 10 | Unggah `edp` / `edp_legal` — baris ada | – | – | – | U 1 (slot + `edpdate`) | U 1 | +1 file, −1 file lama (slot itu) |
| 11 | Unggah `edp_legal` oleh non-HR | 403, tidak ada perubahan | | | | | tidak ada file |
| 12 | Unggah gagal di tengah transaksi | rollback; file baru dihapus | | | | | |
| 13 | Pengguna single-branch menulis karyawan cabang lain | 404 (via `lock_employee` + `scope_branch`) | | | | | |

---

## Keterlacakan

| Langkah | Cell | file:baris | SQL |
|---|---|---|---|
| Route & guard menu | A1 | `web-vue/.../hr/routes.ts:73-83,231-235` | – |
| Modal Pelatihan / Prestasi, payload | A2/A4 | `TrainingModal.vue:49-81`, `AchievementModal.vue:40-67` | – |
| Modal Unggah PPK | A2/A4 | `PerformanceUploadModal.vue:72-102` | – |
| Gate menu & scope BFF | B1 | `bff-api/app/modules/hr/{training.py:133-165,achievement.py:219-251,development.py:51-70}` | – |
| `read_scope` / `pii_tier_for` | B1 | `bff-api/app/modules/hr/_common.py:96-112` | – |
| Pydantic | B2 | `api-python/.../training/schema.py`, `achievement/schema.py` | – |
| `canonical_cost`, `_check_dates` | B3 | `training/service.py:34-47` | – |
| Kunci karyawan | B3/B4 | `hr/common.py:30-43` | `lock_employee` |
| INSERT training + employeetraining | B5.1 | `training/service.py:133-151` | B5.1.a–b |
| UPDATE pelatihan | B5.2 | `training/service.py:154-170` | B5.2.a–b |
| DELETE pelatihan | B5.3 | `training/service.py:173-178` | B5.3.a–b |
| Prestasi CRUD | B5.4 | `achievement/service.py:77-106` | B5.4.a–c |
| Upsert EDP + disk | B5.5 | `development/plans/service.py:80-120` | B5.5.a–c |
| UPDATE `employee.edpid` | B5.6 | `development/plans/service.py:114` | B5.6.a |
| Slot & tier legal | B2/B3 | `hr/performance/_common.py:32-62` | – |
| Generator ID | B4 | `hr/ids.py:38-67` | – |
| Handler error | B6 | `api-python/app/main.py:162-175` | – |
| Skema / UNIQUE EDP | B4 | `infra/db/migrations/personalia/007_hr_performance_development.sql` | – |

---

<a id="catatan-review"></a>
## Catatan review

Dasar: pembacaan kode `dev`, seed izin, dan pengecekan skema **read-only** di `mziss_laz_dev` (`information_schema`, `pg_constraint`, `COUNT(*)`; tidak ada tulis). **Belum diuji E2E.** Dev: `training` 104 baris (semua `E`), `employeetraining` 109 (5 yatim), `achievement` 3, `employeedevelopmentprogram` 3.

1. ⚠ **Jalur tulis Pelatihan/Prestasi tanpa pemeriksaan tier PII.** Router api-python menerima `pii_tier`/`viewer_user_id` tetapi `create/update/delete` hanya memakai `scope_branch` (`training/router.py:54-78`, `achievement/router.py` serupa; service `create_training(body, *, scope_branch)`), dan BFF hanya mengirim `branch_scope` (`training.py:137-138`). Siapa pun yang memegang `hr.trainings`/`hr.achievements` aksi `tambah/edit/hapus` dapat menulis untuk **karyawan mana pun dalam cabangnya** (untuk user `all` — semua cabang). Saat ini aman karena seed hanya memberi izin tulis ke ADM/ADMIN/GA/SPVGA, tetapi perlindungan sepenuhnya bergantung konfigurasi `role_menu`, bukan kode.
2. ⚠ **Pemilih karyawan butuh `hr.employees` `tambah|edit`** (`bff-api/.../hr/lookups.py:16`) padahal layar PPK diberi `tambah/edit` ke MGR/GM/DIR/STAFF (seed Grup 8). Untuk mereka daftar & unduh jalan, tetapi tombol "Unggah" teratas (tanpa karyawan terkunci) gagal 403 di pemilih; hanya tombol per baris (karyawan terkunci) yang bekerja — sehingga **PPK pertama** seorang staf (belum ada baris) tidak dapat diunggah sendiri. Sama dengan temuan #1 di [07](07-performance.md#catatan-review). Perlu verifikasi E2E.
3. ⚠ **FE vs BFF aksi unggah**: FE menampilkan tombol bila `canAdd || canEdit`, BFF menuntut `edit` (`development.py:55`). Latent (seed memberi keduanya bersamaan).
4. ⚠ **Jejak aktor PPK hilang di DB.** `set_file(…, actor, …)` menerima `actor` tetapi tidak pernah memakainya (`development/plans/service.py:80-120`); `inputuser` memang tidak ada di tabel EDP, dan `updated_at/updated_by` (ditambahkan migrasi 007 d, ada di DB dev) tidak ditulis. `training`/`employeetraining`/`achievement` tidak punya kolom aktor sama sekali. Satu-satunya jejak = `isf_auth.audit_log` via `audit_hr` (best-effort; exception ditelan, `_common.py:45-53`).
5. ⚠ **`edpdate` dibagi antar slot.** `edp` dan `edp_legal` memakai kolom tanggal yang sama; `_date_col` dari `EDP_SLOTS` dibuang (`plans/service.py:86`) dan SQL memakai literal `edpdate` (`:105,112`). Mengunggah PDF legal oleh HR menimpa tanggal dokumen kerja.
6. ⚠ **Biaya pelatihan = string, bukan numerik.** `employeetraining.trainingvalue` bertipe `varchar(20)`; kode menyimpan string kanonik (`'1500000'`, `'1500000.5'` — nol di ujung dibuang, `training/service.py:34-42`). Agregasi/laporan harus `CAST` dan menangani nilai legacy non-numerik; FE menampilkan via `rupiah(Number(v))`, nilai non-numerik tampil apa adanya.
7. ⚠ **Tanpa FK & tanpa UNIQUE bisnis.** Baris yatim `employeetraining` terbukti ada di dev (5). Hapus pelatihan menghapus dua tabel secara manual (`training/service.py:176-177`) — jika ada proses lain menulis `employeetraining` tanpa `training`, hasil yatim lagi. Pelatihan/Prestasi tidak punya pengecekan duplikat (klik ganda / retry membuat baris ganda; `usePagedList` tidak memberi idempotency key).
8. ⚠ **`employee.edpid` ditimpa tanpa memeriksa tahun** (`plans/service.py:114`); EDP tahun lampau yang diunggah belakangan menjadi "terbaru" (sama dengan #8 di [07](07-performance.md#catatan-review)).
9. ⚠ **Jangkauan tier `supervisor` tidak konsisten antar fitur.** Daftar/unduh/unggah PPK, Pelatihan, Prestasi memakai `employee_level`/`visibility_clause` yang hanya mengenal **bawahan langsung** (`employee.supervisorid`, `access.py:87-88,103-104`), sedangkan PA (dokumen 07) memakai rantai **berjenjang**. Seorang DIR melihat PA seluruh bawahan tidak langsung tetapi tidak PPK/pelatihan mereka.
10. ℹ **File yatim di disk** dimungkinkan bila proses mati antara commit dan `delete_stored` file lama (penghapusan sesudah commit, best-effort); tidak ada job pembersih yang ditemukan di modul ini. Pelatihan yatim yang boleh dihapus tetapi tak boleh diubah adalah keputusan sadar (komentar `training/service.py:16`, `allow_orphan`).
