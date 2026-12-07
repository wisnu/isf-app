# TSD HR / Kepegawaian — Kinerja: Parameter, Bobot Bidang Kerja, Sasaran Kerja & Penilaian Kinerja (personalia.performanceappraisal · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian · review DB & alur proses |
| Fungsi | (1) Master Parameter Kinerja (pohon 3 level) · (2) Bobot parameter per bidang kerja · (3) Sasaran Kerja & Pencapaian (unggah dokumen per karyawan/tahun) · (4) Penilaian Kinerja / PA (hitung skor di server, tanggapan karyawan 1×, file legal PDF) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), skema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.performance.parameters` · `hr.performance.unit-weights` · `hr.performance.targets` · `hr.performance.appraisals` · `hr.performance.appraisal-reviews` · `hr.performance.legal-files` (aksi `view` / `detail` / `tambah` / `edit` / `hapus`) |
| entity_type | **– (tidak lewat `otorisasi.submission`)**. Semua fitur ini **menulis langsung** ke tabel `personalia.*` setelah RBAC menu + tier akses (ADR-0003 butir 8 hanya mewajibkan otorisasi untuk entity HR/GA yang didaftarkan; Grup 8 tidak mendaftarkan entity) |
| Kode transaksi | – (bukan transaksi keuangan; tidak ada limit/jurnal) |
| File acuan FE | `web-vue/src/modules/hr/views/performance/{PerformanceParameterListView,UnitPerformanceWeightView,TargetAchievementListView,AppraisalListView,AppraisalFormView,AppraisalDetailView,LegalFileListView}.vue`; `components/{ParameterModal,UnitWeightModal,PerformanceUploadModal,FileSlotLinks,AppraisalItemRows,OpinionBadge,ConfirmDeleteModal}.vue`; `composables/{usePagedList,useEmployeeLookups}.ts`; `types/performance.ts`; `routes.ts:213-271`; `menu.ts:92-102` |
| File acuan BFF | `bff-api/app/modules/hr/performance.py` (seluruh file, 430 baris); helper `hr/_common.py` (`read_scope`, `pii_tier_for`, `relay`, `audit_hr`, `require_any_menu_actions`) |
| File acuan api-python | `api-python/app/modules/hr/performance/{_common.py,scoring.py}`, `performance/parameters/*`, `performance/unit_weights/*`, `performance/targets/*`, `performance/appraisals/*`; helper bersama `hr/{access,common,errors,ids}.py`; migrasi `infra/db/migrations/personalia/007_hr_performance_development.sql`; seed izin `infra/db/migrations/seed/seed-menu-hr-performance.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/` kecuali disebut lain. Dokumen **tidak untuk dieksekusi**. Dokumen saudara:
> [08-development-training-achievement.md](08-development-training-achievement.md) (PPK/EDP memakai helper upload yang sama dengan Sasaran Kerja).
> Mesin maker-checker keuangan ([`../finance/00-authorization.md`](../finance/00-authorization.md)) **tidak dipakai** di sini.

Ringkasan:

1. **Parameter Kinerja** (`performanceparameter`): pohon induk→anak, `level` dihitung server (root = 0), penanda indikator `isdetaillevel='T'` (daun yang dinilai 0–5). Dijaga dari siklus, induk detail/nonaktif, dan hapus bila masih dipakai (anak / bobot / item penilaian).
2. **Bobot Bidang Kerja** (`performanceworkunitparameter`): bobot 1–100 per (bidang kerja, parameter non-detail); jumlah bobot **per grup saudara** (induk sama) dalam satu bidang kerja ≤ 100, dicek di bawah advisory lock + `FOR UPDATE`.
3. **Sasaran Kerja & Pencapaian** (`targetachievement`): satu baris per (karyawan, tahun) — UNIQUE di DB. Empat *slot* file (`target`, `target_legal`, `achievement`, `achievement_legal`) disimpan di disk `<hr-files>/performance/` dengan nama uuid; kolom DB hanya berisi nama tersimpan. Slot `*_legal` hanya HR.
4. **Penilaian Kinerja / PA** (`performanceappraisal` + `performanceitem`): penilai = HR (tier `full`) atau atasan langsung/berjenjang (tier `supervisor`); menilai diri sendiri ditolak (termasuk HR). Indikator wajib lengkap sesuai bidang kerja karyawan; **seluruh skor dihitung di server** (`scoring.py`) dalam satu transaksi: 1 header + N item (daun + node induk) + `UPDATE employee`. Tanggapan karyawan (ST/SC/TS) **1× final**; file legal PDF hanya HR. Tidak ada endpoint ubah/hapus PA.
5. Identitas (`updated_by`), `pii_tier`, `viewer_user_id`, `scope_branch` **selalu dari session BFF**, bukan dari klien. Audit hanya metadata ID ke `isf_auth.audit_log` (tanpa skor/catatan/isi file).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /hr/performance/* + /hr/development/plans<br/>guard meta.menu_key"]
        A2["A2 Layar: ParameterModal · UnitWeightModal · PerformanceUploadModal · AppraisalForm · AppraisalDetail"]
        A3["A3 Lookup: parameters/lookup · lookups/work-units · lookups/supervisors · appraisals/form-items"]
        A4["A4 Simpan (api.post / put / patch / uploadPut)"]
        A5["A5 Daftar · detail · export · template · unduh"]
    end
    subgraph BFF["BFF · bff-api · hr/performance.py"]
        B1["B1 require_menu(key, action) · read_scope(request)<br/>updated_by ← session · audit_hr(metadata)"]
    end
    subgraph API["api-python · hr/performance/*"]
        B2["B2 Pydantic: Parameter* · UnitWeight* · AppraisalCreate/Review"]
        B3["B3 Validasi + otorisasi tier (employee_level / _authorize_appraiser)"]
        B4["B4 transaction(): lock → validasi ulang → tulis"]
        B5["B5.x INSERT / UPDATE / DELETE per tabel"]
    end
    subgraph DB["PostgreSQL · mziss_laz · personalia"]
        T1[("performanceparameter<br/>performanceworkunitparameter")]
        T2[("targetachievement · employee")]
        T3[("performanceappraisal · performanceitem")]
        FS[["disk /data/hr-files/performance"]]
        AL[("isf_auth.audit_log (DB auth)")]
    end
    subgraph F1["① SEBELUM TULIS — baca & kunci, belum ada perubahan"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3
        B3 --> L1[("SELECT … FOR UPDATE<br/>employee / parameter / grup bobot")]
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
| [A4](#cell-a4) | Simpan / ajukan (payload) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain: daftar, detail, status, hapus, export, template, unduh, cetak | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & otorisasi tier | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (tanpa otorisasi) | SIMPAN | B3 | B5 |
| [B5.1](#cell-b5-1) | `performanceparameter` | TULIS | B4 | B5.2 |
| [B5.2](#cell-b5-2) | `performanceworkunitparameter` | TULIS | B4 | B5.3 |
| [B5.3](#cell-b5-3) | Perhitungan skor PA (`scoring.py`) | TULIS | B3 | B5.4 |
| [B5.4](#cell-b5-4) | `performanceappraisal` (header PA) | TULIS | B5.3 | B5.5 |
| [B5.5](#cell-b5-5) | `performanceitem` (rincian) | TULIS | B5.4 | B5.6 |
| [B5.6](#cell-b5-6) | `employee` (penunjuk PA / target) | TULIS | B5.5, B5.7 | B6 |
| [B5.7](#cell-b5-7) | `targetachievement` (upsert slot file) + disk | TULIS | B4 | B5.6 |
| [B5.8](#cell-b5-8) | Tanggapan karyawan (UPDATE PA, 1×) | TULIS | B3 | B6 |
| [B5.9](#cell-b5-9) | File legal PA (UPDATE PA + disk) | TULIS | B3 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5.x | – |
| [B7](#cell-b7) | Query baca (list/detail/export/unduh) | Referensi | A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/hr/performance/parameters` | `hr-performance-parameters` | `PerformanceParameterListView.vue` | `hr.performance.parameters` |
| `/hr/performance/unit-weights` | `hr-performance-unit-weights` | `UnitPerformanceWeightView.vue` | `hr.performance.unit-weights` |
| `/hr/performance/targets` | `hr-performance-targets` | `TargetAchievementListView.vue` | `hr.performance.targets` |
| `/hr/performance/appraisals` | `hr-performance-appraisals` | `AppraisalListView.vue` | `hr.performance.appraisals` |
| `/hr/performance/appraisals/new` | `hr-performance-appraisal-new` | `AppraisalFormView.vue` | `hr.performance.appraisals` |
| `/hr/performance/appraisals/:id` | `hr-performance-appraisal-detail` | `AppraisalDetailView.vue` | `hr.performance.appraisals` |
| `/hr/performance/appraisal-reviews` | `hr-performance-appraisal-reviews` | `AppraisalListView.vue` (komponen sama; `isReview` = `route.meta.menu_key === 'hr.performance.appraisal-reviews'`) | `hr.performance.appraisal-reviews` |
| `/hr/performance/appraisal-reviews/:id` | `hr-performance-appraisal-review-detail` | `AppraisalDetailView.vue` | `hr.performance.appraisal-reviews` |
| `/hr/performance/legal-files` | `hr-performance-legal-files` | `LegalFileListView.vue` | `hr.performance.legal-files` |

Rujukan: `web-vue/src/modules/hr/routes.ts:213-271` (urutan `appraisals/new` **sebelum** `appraisals/:id` — benar); menu sidebar `menu.ts:92-102`; key terdaftar di `shared/constants/menu-keys.ts:196-202`. Semua route `meta.domain: 'hr'`.

```python
# app/router/guards.ts (beforeEach) — kosmetik; BFF tetap 403 MENU_DENIED
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})
```

Gating tombol memakai `usePermission(menuKey)` (snapshot `auth.menus` saat login — perubahan `role_menu` baru berlaku setelah logout+login):

| Layar | Tombol / aksi | Syarat `v-if` | Aksi BFF yang sebenarnya dituntut |
|---|---|---|---|
| Parameter | Tambah / Edit / Hapus / toggle status | `canAdd` / `canEdit` / `canDelete` / `canEdit` | `tambah` / `edit` / `hapus` / `edit` |
| Bobot | Tambah / Edit / Hapus | `canAdd` / `canEdit` / `canDelete` | `tambah` / `edit` / `hapus` |
| Sasaran Kerja | Unggah (atas & per baris) | `canAdd \|\| canEdit` (`TargetAchievementListView.vue:63,99,116`) | **`edit`** (`performance.py:296`) ⚠ [#3](#catatan-review) |
| Penilaian (daftar) | Buat Penilaian | `!isReview && perm.canAdd` (`AppraisalListView.vue:201`) | `tambah` |
| Penilaian (daftar) | Ikon Detail | `perm.canDetail \|\| perm.canView` | `detail` **atau** `view` pada `appraisals` / `appraisal-reviews` |
| Detail PA | Panel tanggapan | server menandai `viewer_role === 'owner'` **dan** `employee_opinion` kosong (`AppraisalDetailView.vue:33`) | `edit` pada `appraisal-reviews` |
| File Legal | Unggah/Ganti | `canEdit` (`hr.performance.legal-files`) | `edit` pada `legal-files` |

Matriks izin dari seed `seed-menu-hr-performance.sql` (hanya yang relevan):

| Role | parameters / unit-weights | targets | appraisals | appraisal-reviews | legal-files |
|---|---|---|---|---|---|
| ADM, ADMIN, GA, SPVGA | view detail tambah edit hapus | view detail tambah edit | view detail tambah | view detail | view detail edit |
| SPVADM | view detail | – | – | – | – |
| MGR, GM, DIR | – | view detail tambah edit | view detail tambah | view detail **edit** | view detail |
| STAFF | – | view detail tambah edit | – | view detail **edit** | view detail |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Semua daftar memakai `usePagedList` (pagination di **atas** tabel, default 25, `TablePagination`, pencarian debounce 300 ms, `list.reset()` bila filter berubah). Komponen umum: `Button`, `Input`, `Select`, `SearchSelect`, `DateField` (v-model ISO), `Modal`; tanggal tampil via `dmy()`.

**A2.1 Modal Parameter** (`components/ParameterModal.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Kode | `parameterId` | string (maks 20; disabled saat edit) | ya (hanya `create`) | `!parameterId.trim()` → "Kode parameter wajib diisi" | `Input` | `parameter_id` |
| Induk | `parentId` | string | tidak | – | `SearchSelect` (`all-label="(Tanpa induk)"`) | `parent_id` (`'' → null`) |
| Nama | `name` | string (maks 100) | ya | `!name.trim()` → "Nama parameter wajib diisi" | `Input` | `parameter_name` |
| Deskripsi | `description` | string (maks 500) | tidak | – | `Input` | `description` (`'' → null`) |
| Status | `isActive` | `'T'\|'F'` (default `T`) | – | – | `Select` | `is_active` |
| Indikator (level detail) | `isDetail` | `'T'\|'F'` (default `F`) | – | – | `Select` | `is_detail_level` |

**A2.2 Modal Bobot** (`components/UnitWeightModal.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Bidang Kerja | `workUnitId` (prefill dari filter; disabled saat edit) | string | ya | `!workUnitId` | `SearchSelect` | `work_unit_id` |
| Parameter | `parameterId` (disabled saat edit) | string | ya | `!parameterId` | `SearchSelect` | `parameter_id` |
| Bobot (%) | `weight` | number | ya | integer 1–100 (`UnitWeightModal.vue:40`) | `Input type=number` | `weight_percentage` |

**A2.3 Modal Unggah** (`components/PerformanceUploadModal.vue`, dipakai juga PPK — [08](08-development-training-achievement.md))

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk request |
|---|---|---|---|---|---|---|
| Karyawan | `employeeId` (terkunci bila dibuka dari baris) | string | ya | `!employeeId` | `SearchSelect remote` | path `{employee_id}` |
| Tahun | `year` (default tahun berjalan) | string 4 digit | ya | `/^\d{4}$/` | `Input` | path `{period_year}` |
| Jenis berkas (slot) | `slotKey` | `target`·`target_legal`·`achievement`·`achievement_legal` | ya | – | `Select` (opsi dari `uploadableSlots(TARGET_SLOTS, roles)` — slot `*_legal` hanya muncul bila role ∈ `ADM/ADMIN/GA/SPVGA`, `types/performance.ts:158-164`) | path `{slot}` |
| Tanggal Dokumen | `documentDate` | ISO | ya | `!documentDate` | `DateField` | form `document_date` |
| File | `file` | File | ya | ekstensi ∈ `currentSlot.accept` (doc/docx/xls/xlsx atau pdf), ≤ 10 MB | `<input type=file>` | form `file` |
| Template | tombol "Unduh template" | – | – | karyawan terpilih + tahun valid | – | GET `…/targets/template` |

**A2.4 Form Penilaian** (`views/performance/AppraisalFormView.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE (`save()` :65-80) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Karyawan yang Dinilai | `employeeId` → memicu `onEmployee` | string | ya | "Karyawan wajib dipilih" | `SearchSelect remote` | `employee_id` |
| Periode Awal | `initialPeriod` | ISO | ya | "Periode awal, periode akhir, dan tanggal penilaian wajib diisi" | `DateField` | `initial_period` |
| Periode Akhir | `endingPeriod` | ISO | ya | idem | `DateField` | `ending_period` |
| Tanggal Penilaian | `appraisalDate` | ISO | ya | idem | `DateField` | `appraisal_date` |
| Catatan Penilai | `annotation` (maks 500) | string | tidak | – | `Input` | `appraisal_annotation` (`'' → null`) |
| Nilai per indikator | `values[parameter_id]` (string) | angka 0–5 (koma → titik) | ya, semua indikator | `raw===''`/NaN/`<0`/`>5` → `Nilai "<nama>" harus angka 0–5` | `Input type=number` | `items[].{parameter_id, value}` |

Indikator dikelompokkan per `group_name ?? parent_id ?? 'Lainnya'` (`computed groups`). Tombol Simpan `disabled` bila `saving || !items.length`.

**A2.5 Detail PA** (`AppraisalDetailView.vue`): header (NIP/nama, bidang kerja, jabatan, golongan, periode, tanggal, penilai, total & skala, catatan), pohon rincian (`AppraisalItemRows`), panel tanggapan (radio ST/SC/TS + catatan; **catatan wajib** untuk SC/TS), tombol File Legal (bila `has_legal_file`), Export Excel, Cetak (`window.print()`). **A2.6 File Legal** (`LegalFileListView.vue`): daftar PA + ikon unduh/unggah PDF (≤ 10 MB, `.pdf`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Gate BFF |
|---|---|---|---|
| Mount daftar (semua layar) | `GET /api/hr/performance/{parameters\|unit-weights\|targets\|appraisals}` | isi tabel (param `page`,`page_size`,`search`, filter) | `view` pada key terkait |
| Buka `ParameterModal` / `UnitWeightModal` | `GET /api/hr/performance/parameters/lookup` | opsi Induk / Parameter (hanya `isactive='T' AND isdetaillevel='F'`) | `hr.performance.parameters:view` ⚠ [#2](#catatan-review) |
| Mount `UnitPerformanceWeightView`, modal Bobot (create) | `GET /api/hr/lookups/work-units` | opsi Bidang Kerja | login + `view` salah satu dari `hr.employees/placements/trainings/achievements/report.employee-list` (`bff-api/.../hr/lookups.py:12-15`) |
| Buka `AppraisalFormView` & modal Unggah (tanpa karyawan terkunci); setiap ketik di `SearchSelect` | `GET /api/hr/lookups/supervisors?search=` | opsi Karyawan (maks 50 baris, aktif, ter-scope cabang & visibilitas tier) | **`hr.employees` `tambah` atau `edit`** (`lookups.py:16`) ⚠ [#1](#catatan-review) |
| Pilih karyawan di Form PA | `GET /api/hr/performance/appraisals/form-items?employee_id=` | info karyawan + daftar indikator valid untuk bidang kerjanya | `view` pada `appraisals` **atau** `appraisal-reviews` |
| Detail PA | `GET /api/hr/performance/appraisals/{id}` | header + pohon + `viewer_role` | `detail` pada `appraisals` atau `appraisal-reviews` |
| Modal Unggah → "Unduh template" | `GET /api/hr/performance/targets/template?employee_id=&period_year=` | template xlsx Sasaran Kerja | `hr.performance.targets:view` |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola semua aksi tulis (`shared/api/client.ts`): `loading=true` → panggil → **toast sukses** → `emit('saved')`/reload; `catch` → `error` + **toast error** (`e instanceof ApiError ? e.message : <default>`); `finally` `loading=false`. `401 UNAUTHORIZED` ditangani global (`client.ts:40` → `unauthorizedHandler`). `403 MENU_DENIED` / `409` / `422` tampil sebagai `ApiError.message` dari server. Tidak ada penanganan khusus per-kode di komponen.

**A4.1 Tambah / ubah Parameter** (`ParameterModal.vue:40-67`)

```json
// POST /api/hr/performance/parameters
{ "parameter_id": "KP01", "parameter_name": "Kualitas Kerja", "description": null,
  "parent_id": null, "is_active": "T", "is_detail_level": "F" }
// PUT /api/hr/performance/parameters/KP01   (tanpa parameter_id)
{ "parameter_name": "Kualitas Kerja", "description": "…", "parent_id": null, "is_active": "T", "is_detail_level": "F" }
```

Toast: "Parameter berhasil ditambahkan" / "Parameter berhasil diperbarui"; default error "Gagal menyimpan parameter".

**A4.2 Tambah / ubah Bobot** (`UnitWeightModal.vue:37-66`)

```json
// POST /api/hr/performance/unit-weights
{ "work_unit_id": "HC", "parameter_id": "KP01", "weight_percentage": 40 }
// PUT /api/hr/performance/unit-weights/HC/KP01
{ "weight_percentage": 50 }
```

**A4.3 Simpan Penilaian Kinerja** (`AppraisalFormView.vue:65-99`)

```json
// POST /api/hr/performance/appraisals
{ "employee_id": "1234567", "initial_period": "2026-01-01", "ending_period": "2026-12-31",
  "appraisal_date": "2026-12-07", "appraisal_annotation": null,
  "items": [ { "parameter_id": "KP0101", "value": 4 }, { "parameter_id": "KP0102", "value": 3.5 } ] }
// → 201 { "data": { "appraisal_id": 123, "employee_id": "1234567", "year_period": "2026",
//                   "total_value": 4.1, "general_value_scale": "BA" }, "meta": {…} }
```

Sukses → toast "Penilaian berhasil disimpan" lalu `router.push({ name: 'hr-performance-appraisal-detail', params: { id } })`. Nilai dikirim sebagai angka JS; pembulatan & skor dihitung **server** (FE tidak menghitung).

**A4.4 Tanggapan karyawan** (`AppraisalDetailView.vue:50-68`)

```json
// POST /api/hr/performance/appraisals/123/review
{ "employee_opinion": "SC", "opinion_annotation": "Catatan wajib untuk SC/TS" }
```

Validasi FE: pilih tanggapan; catatan wajib bila SC/TS. Sukses → toast "Tanggapan berhasil dikirim" + `load()` ulang.

**A4.5 Unggah file Sasaran / Pencapaian** (`PerformanceUploadModal.vue:72-102`)

```
PUT /api/hr/performance/targets/1234567/2026/files/achievement      (multipart/form-data)
  file          = <binary>          (≤ 10 MB; ext sesuai slot)
  document_date = 2026-12-07        (ISO)
```

`api.uploadPut(...)` (`client.ts:139`). Toast "File berhasil diunggah".

**A4.6 Unggah file legal PA** (`LegalFileListView.vue:40-60`): `PUT /api/hr/performance/appraisals/{id}/legal-file` multipart `file` (PDF ≤ 10 MB). Toast "File legal berhasil diunggah".

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET/PATCH/DELETE)

| Aksi | Layar | Request | Catatan |
|---|---|---|---|
| Daftar + paging + cari | semua | `GET …?page=&page_size=&search=` (+ `is_active`; `work_unit_id`; `period_year`; `year_period`) | filter tahun dikirim hanya bila `^\d{4}$` |
| Aktif/Nonaktif parameter | Parameter | `PATCH /parameters/{id}/status` `{ "is_active": "T"\|"F" }` | toast "Status parameter diperbarui"; tombol per baris `toggling` |
| Hapus parameter / bobot | Parameter, Bobot | `DELETE /parameters/{id}` · `DELETE /unit-weights/{wu}/{param}` via `ConfirmDeleteModal` | 409 `IN_USE` bila masih dipakai ([B3](#cell-b3)) |
| Unduh dokumen slot | Sasaran Kerja | `GET /targets/{target_id}/files/{slot}` (`FileSlotLinks`) | tombol hanya untuk slot `has=true` |
| Unduh template | modal Unggah | `GET /targets/template` | xlsx |
| Detail PA / Export / Legal / Cetak | Detail PA | `GET /appraisals/{id}` · `/export` · `/legal-file` · `window.print()` | export: `blob()` → `downloadBlob(..., penilaian-kinerja-{id}.xlsx)` |
| Revisi PA | – | **tidak ada** (tidak ada PUT/DELETE PA) | lihat [#7](#catatan-review) |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

Prefix `/api/hr/performance` (`bff-api/app/modules/hr/performance.py:34`), target api-python path identik (`_B = "/api/hr/performance"`). Konstanta key: `PARAM`, `UNITW`, `TARGET`, `APPR`, `REVIEW`, `LEGAL` (`performance.py:36-41`).

| Method + path | `require_menu(key, action)` | Param/field yang dikirim ke api-python | Audit (`audit_hr` event) |
|---|---|---|---|
| `GET /parameters` | `PARAM, view` | `page,page_size,search,is_active,parent_id,is_detail_level` | – |
| `GET /parameters/lookup` | `PARAM, view` | – | – |
| `GET /parameters/{id}` | `PARAM, detail` | – | – |
| `POST /parameters` | `PARAM, tambah` | body + **`updated_by`=session user** | `hr_performance_parameter_created` {menu_key, parameter_id} |
| `PUT /parameters/{id}` | `PARAM, edit` | body + `updated_by` | `…_updated` |
| `PATCH /parameters/{id}/status` | `PARAM, edit` | `{is_active, updated_by}` | `…_status_changed` |
| `DELETE /parameters/{id}` | `PARAM, hapus` | query `updated_by` | `…_deleted` |
| `GET /unit-weights` | `UNITW, view` | `page,page_size,work_unit_id` | – |
| `POST /unit-weights` | `UNITW, tambah` | body + `updated_by` | `hr_performance_unit_weight_created` {menu_key, work_unit_id, parameter_id} |
| `PUT /unit-weights/{wu}/{param}` | `UNITW, edit` | `{weight_percentage, updated_by}` | `…_updated` |
| `DELETE /unit-weights/{wu}/{param}` | `UNITW, hapus` | query `updated_by` | `…_deleted` |
| `GET /targets` | `TARGET, view` | `read_scope` + `page,page_size,period_year,employee_id,work_unit_id,search` | – |
| `GET /targets/template` | `TARGET, view` | `read_scope` + `employee_id, period_year` | – |
| `PUT /targets/{emp}/{year}/files/{slot}` | `TARGET, edit` | multipart `updated_by`, `document_date`, file; query `read_scope`; nama file klien **tidak** diteruskan (`upload.{ext}`) | `hr_performance_target_file_uploaded` {menu_key, employee_id, period_year, slot} |
| `GET /targets/{target_id}` | `TARGET, detail` | `read_scope` | – |
| `GET /targets/{target_id}/files/{slot}` | `TARGET, detail` | `read_scope` | – |
| `GET /appraisals` | `APPR,view` **atau** `REVIEW,view` | `read_scope` + `employee_id,year_period,search,page,page_size` | – |
| `GET /appraisals/form-items` | `APPR,view` atau `REVIEW,view` | `read_scope` + `employee_id` | – |
| `POST /appraisals` | `APPR, tambah` | `body.model_dump(mode="json")` + `updated_by`; query `read_scope` | `hr_performance_appraisal_created` {menu_key, employee_id, item_count} |
| `GET /appraisals/{id}` | `APPR,detail` atau `REVIEW,detail` | `read_scope` | – |
| `POST /appraisals/{id}/review` | `REVIEW, edit` | `{employee_opinion, opinion_annotation, updated_by}` + `read_scope` | `hr_performance_appraisal_reviewed` {menu_key, appraisal_id} — **tanpa isi opini** |
| `GET /appraisals/{id}/export` | `APPR,detail` atau `REVIEW,detail` | `read_scope` | – |
| `PUT /appraisals/{id}/legal-file` | `LEGAL, edit` | multipart `updated_by`, file PDF; `read_scope` | `hr_performance_appraisal_legal_uploaded` |
| `GET /appraisals/{id}/legal-file` | `LEGAL,detail` atau `REVIEW,detail` | `read_scope` | – |

`read_scope(request)` (`_common.py:106-112`) = `branch_scope(request)` (`scope_branch=primary_branch` bila `branch_access='single'`, kosong bila `'all'`; 403 `BRANCH_DENIED` bila tak ada cabang utama — `session_ctx.py:138-154`) + `pii_tier` + `viewer_user_id`:

```python
def pii_tier_for(request):                      # hr/_common.py:96-103  (fail-closed)
    roles = {r.strip().upper() for r in session['roles']}
    if roles & {"ADM","ADMIN","GA","SPVGA"}: return "full"
    if roles & {"MGR","GM","DIR"}:           return "supervisor"
    return "self"
```

Validasi tambahan di BFF: path param `IdPath` (`^[A-Za-z0-9_-]{1,50}$`), `IntId` (1…2³¹−1), `YearPath` (`^\d{4}$`), `TargetSlot` (4 nilai); body Pydantic menduplikasi batas api-python (`performance.py:101-114,198-206,323-339`). Unggah file divalidasi `read_upload(file, allowed_ext, max_bytes=JOBDESK_MAX_BYTES)` (docstring `performance.py:71`: ekstensi + MIME + magic + 10 MB) sebelum diteruskan multipart `PUT`. Respons downstream diteruskan apa adanya oleh `relay()` (JSON tak valid → 502 `UPSTREAM_ERROR`); unduhan: media type di luar daftar putih → `application/octet-stream`, header `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store` (`performance.py:53-95`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**`ParameterCreate` / `ParameterUpdate` / `ParameterStatus`** (`parameters/schema.py`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `parameter_id` (hanya create) | str | ya | – | 1–20 karakter; di service `norm_id` (UPPER, `[A-Za-z0-9_-]`, ≤ 50) + ≤ 20 |
| `parameter_name` | str | ya | – | 1–100 |
| `description` | str\|None | tidak | None | ≤ 500 |
| `parent_id` | str\|None | tidak | None | ≤ 20 |
| `is_active` | str | – | `"T"` | regex `^[TF]$` |
| `is_detail_level` | str | – | `"F"` | regex `^[TF]$` |
| `updated_by` | str | diisi BFF | `""` | `require_actor` (kosong → `MissingIdentityError` → 400) |

**`UnitWeightCreate` / `UnitWeightUpdate`** (`unit_weights/schema.py`): `work_unit_id` (1–50), `parameter_id` (1–20), `weight_percentage` int `1…100`, `updated_by`.

**`AppraisalCreate`** (`appraisals/schema.py:15-24`): `employee_id` (1–20), `initial_period` date, `ending_period` date, `appraisal_date` date, `appraisal_annotation` (≤ 500, opsional), `items` list 1–200 `AppraisalItemIn{parameter_id 1–50, value Decimal 0…5 (max_digits 6, decimal_places 4)}`, `updated_by`. **Tanpa `last_salary`** (keputusan O8). **`AppraisalReview`**: `employee_opinion` ∈ `{ST,SC,TS}`, `opinion_annotation` (≤ 500), `updated_by`.

**Upload** (form, bukan Pydantic): `file` (UploadFile), `document_date` (`date` wajib untuk slot target; tidak ada untuk legal PA), `updated_by`. Slot dipetakan oleh whitelist konstan `TARGET_SLOTS` (`performance/_common.py:26-30`):

| slot | kolom file | kolom tanggal | kelompok ekstensi (`uploads.py:25-27`) |
|---|---|---|---|
| `target` | `targetfile` | `targetdate` | doc: `doc, docx, xls, xlsx` |
| `target_legal` | `targetlegalfile` | `targetdate` | pdf |
| `achievement` | `achievementfile` | `achievementdate` | doc |
| `achievement_legal` | `achievementlegalfile` | `achievementdate` | pdf |

<a id="cell-b3"></a>
### Cell B3 · Validasi & otorisasi tier

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

Helper akses (`hr/access.py`): `pii_tier` `full` = HR semua karyawan (dalam scope cabang); `supervisor` = diri sendiri + **bawahan langsung** (`employee.supervisorid`); `self` = hanya diri. `viewer_emp` = `personalia.logincorporate.employeeid` (1:1 dari login); tanpa mapping, tier non-full **tidak melihat siapa pun** (fail-closed). Di luar jangkauan = **404** (bukan 403).

```sql
-- access.py:44 resolve_viewer_employee
SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc WHERE upper(lc.login) = $1 LIMIT 1
-- access.py:56 employee_level  ($2 hanya bila scope_branch; FOR UPDATE OF e bila for_update=True)
SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 AND i.branchcode = $2 [FOR UPDATE OF e]
```

```python
def employee_level(employee_id, scope_branch, pii_tier, viewer_user_id, for_update):     # access.py:56-89
    row = sql(SELECT … FOR UPDATE OF e) ;  tolak(404, 'NOT_FOUND', 'Karyawan tidak ditemukan.') if not row
    if pii_tier == 'full': return FULL
    viewer_emp = resolve_viewer_employee(viewer_user_id)
    if viewer_emp is None: tolak(404)                      # fail-closed
    if employee_id == viewer_emp: return OWNER
    if pii_tier == 'supervisor' and row.supervisor_id == viewer_emp: return LIMITED   # hanya LANGSUNG
    tolak(404)
```

**B3.1 Parameter** (`parameters/service.py`)

```python
def create_parameter(body):                                           # :132-147
    pid = _pid(body.parameter_id)                                     # UPPER, regex, ≤ 20  → 422 "ID parameter hanya boleh huruf, angka, '-' atau '_' (maks 50 karakter)." / "ID parameter maksimal 20 karakter."
    parent = _norm_parent(body.parent_id)
    async with transaction():
        pg_advisory_xact_lock(LOCK_PARAMETER=8_007_010)
        if sql("SELECT 1 … WHERE parameterid=$1"): tolak(409,'DUPLICATE','ID parameter sudah dipakai.')
        level = _resolve_level(conn, pid, parent)
        INSERT …
def _resolve_level(conn, parameter_id, parent_id):                    # :80-107
    if not parent_id: return 0
    cur = parent_id; depth = 0; seen = {}
    while cur:
        if parameter_id and cur == parameter_id: tolak(422,'Parameter induk tidak valid: membentuk siklus (circular).')
        if cur in seen or depth > 10:           tolak(422,'Struktur parameter tidak valid (siklus/terlalu dalam).')
        row = sql("SELECT parentid, level, isactive, isdetaillevel FROM personalia.performanceparameter WHERE parameterid=$1", cur)
        if not row: tolak(422,'Parameter induk tidak ditemukan.')
        if depth == 0:
            if row.isdetaillevel == 'T': tolak(422,'Parameter induk tidak boleh bertipe detail (indikator).')
            if row.isactive != 'T':      tolak(422,'Parameter induk harus aktif.')
            parent_level = row.level or 0
        cur = row.parentid; depth += 1
    return parent_level + 1
def update_parameter(pid, body):                                      # :150-175
    lock(LOCK_PARAMETER); SELECT … FOR UPDATE → 404 'Parameter tidak ditemukan.'
    level = _resolve_level(...)
    if body.is_detail_level == 'T':
        if COUNT(children) > 0: tolak(409,'IN_USE','Parameter yang memiliki anak tidak boleh dijadikan detail.')
        if COUNT(performanceworkunitparameter where parameterid) > 0: tolak(409,'IN_USE','Parameter yang punya bobot unit kerja tidak boleh dijadikan detail.')
    UPDATE …; _relevel_descendants(conn, pid, level)
def delete_parameter(pid):                                            # :190-209
    SELECT … FOR UPDATE → 404
    for guard in (anak, bobot unit, performanceitem): if COUNT>0: tolak(409,'IN_USE', <pesan>)
       # 'Parameter masih memiliki parameter anak.' / 'Parameter masih dipakai pada bobot bidang kerja.' / 'Parameter sudah dipakai pada penilaian kinerja.'
    DELETE …
```

**B3.2 Bobot** (`unit_weights/service.py`)

```python
def create_unit_weight(body):                                         # :81-106
    wid, pid = _ids(...)                                              # norm_id UPPER; pid ≤ 20
    pg_advisory_xact_lock(LOCK_UNIT_WEIGHT=8_007_020, hashtext(wid))  # kunci 2-arg: per bidang kerja
    unit = sql("SELECT status FROM personalia.workunit WHERE workunitid=$1")
    if not unit:            tolak(404,'Bidang kerja tidak ditemukan.')
    if unit.status != 'A':  tolak(409,'WORK_UNIT_INACTIVE','Bidang kerja tidak aktif.')
    param = sql("SELECT parentid, isactive, isdetaillevel FROM personalia.performanceparameter WHERE parameterid=$1")
    if not param: tolak(404,'Parameter tidak ditemukan.')
    if param.isactive != 'T' or param.isdetaillevel != 'F': tolak(422,'Parameter harus aktif dan bukan tingkat detail (indikator).')
    if sql("SELECT 1 … performanceworkunitparameter WHERE workunitid,parameterid"): tolak(409,'DUPLICATE','Parameter sudah ditetapkan pada bidang kerja ini.')
    used = _used_in_group(conn, wid, param.parentid, exclude=None)    # SELECT … FOR UPDATE OF w, saudara = p.parentid IS NOT DISTINCT FROM $2
    if used + weight > 100: tolak(422, f'Total bobot melebihi 100% (terpakai {used}%, sisa {100-used}%).')
    INSERT
```

`update_unit_weight` memakai pola sama (kunci, `FOR UPDATE OF w`, `_used_in_group(exclude=pid)`); `delete_unit_weight` mengunci baris lalu DELETE; tidak ada → 404 `Bobot tidak ditemukan.`

**B3.3 Penilaian Kinerja** (`appraisals/service.py:191-278`)

```python
def create_appraisal(body, actor_user, scope_branch, pii_tier, viewer_user_id):
    if body.initial_period.year != body.ending_period.year: tolak(422,'Periode awal dan akhir harus dalam tahun yang sama.')
    if body.initial_period > body.ending_period:            tolak(422,'Periode awal tidak boleh setelah periode akhir.')
    if pii_tier not in ('full','supervisor'):               tolak(403,'APPRAISER_FORBIDDEN','Anda tidak berwenang membuat penilaian.')
    submitted = {}                                           # parameter_id → value; duplikat → 422 'Indikator duplikat dalam penilaian.'
    year_period = str(body.ending_period.year)
    async with transaction() as conn:
        target = _load_target(conn, body.employee_id, scope_branch, for_update=True)   # 404 'Karyawan tidak ditemukan.'
        actor_emp = resolve_viewer_employee(viewer_user_id)
        _authorize_appraiser(conn, target.employee_id, actor_emp, pii_tier)
        if target.is_active != 'T': tolak(409,'EMPLOYEE_INACTIVE','Karyawan tidak aktif.')
        if not target.work_unit_id: tolak(422,'Karyawan belum memiliki unit kerja.')
        if sql("SELECT 1 FROM personalia.performanceappraisal WHERE employeeid=$1 AND yearperiod=$2"):
            tolak(409,'DUPLICATE_APPRAISAL', f'Karyawan sudah dinilai untuk tahun {year_period}.')
        valid_ids = {leaf.parameter_id for leaf in _valid_leaves(conn, unit)}
        if not valid_ids: tolak(422,'Unit kerja karyawan belum memiliki indikator kinerja.')
        if set(submitted) != valid_ids: tolak(422,'Seluruh indikator wajib diisi dan hanya indikator yang valid untuk unit kerja karyawan.')
        parents, weights = _tree_inputs(conn, sorted(valid_ids), unit)
        score = compute_scores(...)       # ScoringError → 422 (pesan scoring)
        # → B5.4 … B5.6
def _authorize_appraiser(conn, target_emp, actor_emp, pii_tier):      # :56-64
    if actor_emp and actor_emp == target_emp: tolak(403,'SELF_APPRAISAL_FORBIDDEN','Tidak boleh menilai diri sendiri.')   # termasuk HR
    if pii_tier == 'full': return
    if pii_tier != 'supervisor' or not actor_emp: tolak(403,'APPRAISER_FORBIDDEN','Anda tidak berwenang menilai karyawan ini.')
    if not _in_chain(conn, target_emp, actor_emp): tolak(403,'APPRAISER_FORBIDDEN','Hanya atasan langsung/berjenjang atau HR yang dapat menilai.')
```

```sql
-- appraisals/service.py:103 _load_target  ($2 = scope_branch bila ada; FOR UPDATE OF e saat create)
SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id, e.workunitid AS work_unit_id,
       e.positionid AS position_id, e.rank AS rank, e.isactive AS is_active, i.individuname AS full_name,
       rh.rankeffectivedate AS rank_effective_date, ch.effectivedate AS position_effective_date
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
LEFT JOIN personalia.rankhistory rh ON rh.rankhistoryid = e.rankhistoryid
LEFT JOIN personalia.careerhistory ch ON ch.careerhistoryid = e.careerhistoryid
WHERE e.employeeid = $1 [AND i.branchcode = $2] [FOR UPDATE OF e];

-- :42 _in_chain — rantai atasan berjenjang (maks 10 tingkat)
WITH RECURSIVE chain(employeeid, supervisorid, depth) AS (
  SELECT employeeid, supervisorid, 1 FROM personalia.employee WHERE employeeid = $1
  UNION ALL
  SELECT e.employeeid, e.supervisorid, c.depth + 1 FROM personalia.employee e
  JOIN chain c ON e.employeeid = c.supervisorid WHERE c.depth < $3
) SELECT 1 AS ok FROM chain WHERE supervisorid = $2 LIMIT 1;   -- $1 target, $2 actor_emp, $3 = 10

-- :125 _valid_leaves — indikator aktif yang induknya terdaftar pada bidang kerja karyawan
SELECT p.parameterid AS parameter_id, p.parametername AS parameter_name, p.description AS description,
       p.parentid AS parent_id, g.parametername AS group_name
FROM personalia.performanceparameter p
LEFT JOIN personalia.performanceparameter g ON g.parameterid = p.parentid
WHERE p.isactive = 'T' AND p.isdetaillevel = 'T' AND p.parentid IN (
  SELECT w.parameterid FROM personalia.performanceworkunitparameter w WHERE w.workunitid = $1)
ORDER BY p.parentid, p.parameterid;

-- :141 _tree_inputs — leluhur semua daun + bobot HANYA unit kerja karyawan
WITH RECURSIVE anc(parameterid, parentid, depth) AS (
  SELECT parameterid, parentid, 0 FROM personalia.performanceparameter WHERE parameterid = ANY(CAST($1 AS VARCHAR[]))
  UNION ALL SELECT p.parameterid, p.parentid, a.depth + 1 FROM personalia.performanceparameter p
  JOIN anc a ON p.parameterid = a.parentid WHERE a.depth < $2
) SELECT DISTINCT parameterid, parentid FROM anc;                   -- $1 = daun, $2 = 10
SELECT parameterid, weightpercentage FROM personalia.performanceworkunitparameter
WHERE workunitid = $1 AND parameterid = ANY(CAST($2 AS VARCHAR[]));  -- $1 = unit karyawan, $2 = semua node
```

**B3.4 Tanggapan (review)** (`appraisals/service.py:397-423`): catatan wajib untuk SC/TS (`'Catatan wajib diisi untuk tanggapan 'Setuju dengan catatan' atau 'Tidak setuju'.'`, 422); `_load_visible(for_update=True)` → bukan `owner` → 403 `REVIEW_FORBIDDEN` `'Hanya karyawan yang dinilai yang dapat menanggapi penilaian.'`; baris sudah berisi tanggapan → 409 `ALREADY_REVIEWED` `'Penilaian sudah ditanggapi dan tidak dapat diubah.'`.

```python
def _visibility_role(conn, target_emp, pii_tier, viewer_emp):          # :67-77  (urutan penting)
    if viewer_emp and target_emp == viewer_emp: return 'owner'          # menang atas 'full'
    if pii_tier == 'full': return 'full'
    if not viewer_emp: tolak(404,'Penilaian tidak ditemukan.')
    if pii_tier == 'supervisor' and _in_chain(conn, target_emp, viewer_emp): return 'supervisor'
    tolak(404,'Penilaian tidak ditemukan.')                              # IDOR → 404
```

**B3.5 Upload Sasaran Kerja** (`targets/service.py:100-146`, router `targets/router.py:47-58`):

```python
def upload_file(...):
    actor = require_actor(updated_by)
    col, datecol, kind = slot_spec(TARGET_SLOTS, slot)          # 422 'Slot file tidak dikenal.'
    data, ext = read_slot_upload(file, kind)                    # ext + magic + 10 MB; xlsx/docx: validate_office_content + parse_xlsx_safely
    set_file(...):
        require_legal_writer(slot, pii_tier)                    # slot *_legal & tier != full → 403 FORBIDDEN 'File legal hanya dapat diunggah oleh HR.' (SEBELUM file disimpan)
        year = norm_year(period_year)                            # 422 'Tahun periode harus 4 digit (mis. 2026).'
        …
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis (tanpa otorisasi)

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)…

Fitur ini **tidak** membuat `otorisasi.submission`; tidak ada limit, approve, dispatcher, atau sweeper. Satu request = satu `async with transaction() as conn` (asyncpg, rollback otomatis). Pola umum:

| Fitur | Lock (urutan) | Isi transaksi |
|---|---|---|
| Parameter create/update | `pg_advisory_xact_lock(8_007_010)` → (update) `SELECT … FOR UPDATE` baris parameter | cek → INSERT/UPDATE → (update) re-level turunan |
| Parameter status/delete | `SELECT … FOR UPDATE` baris parameter (**tanpa** advisory lock) | UPDATE / guard referensial → DELETE |
| Bobot create/update/delete | `pg_advisory_xact_lock(8_007_020, hashtext(work_unit_id))` → `FOR UPDATE OF w` baris grup saudara | cek total ≤ 100 → INSERT/UPDATE/DELETE |
| PA create | `SELECT … FOR UPDATE OF e` (karyawan) → `ids.next_id` ⇒ `pg_advisory_xact_lock(8_008_000+idx)` per alias (`performanceappraisal`=+0, `performanceitem`=+1) | validasi → hitung skor → 1×INSERT header → N×INSERT item → UPDATE employee |
| PA review / legal | `SELECT … FOR UPDATE OF pa` (`_load_visible(for_update=True)`) | UPDATE PA |
| Target upload | `employee_level(for_update=True)` ⇒ `FOR UPDATE OF e` → `SELECT … FOR UPDATE` baris target (tahun) → (baru) `ids.next_id('targetachievement')` ⇒ lock `8_008_002` | INSERT/UPDATE target → UPDATE employee |

ID: `ids.next_id` (`hr/ids.py:50-67`) = `max(nextval(seq), MAX(pk)+1)` di bawah advisory lock xact-level; bila sequence tertinggal → `setval(seq, val, true)`. Alias G8 → `performanceappraisal` (`personalia.seq_performanceappraisal`), `performanceitem`, `targetachievement`, `employeedevelopmentprogram`; kunci `8_008_000 + indeks` (`ids.py:39-47`). `personalia.id_gen` **tidak dipakai**.

**Idempotensi / duplikasi**: PA dilindungi cek `SELECT 1 …(employeeid, yearperiod)` di bawah kunci baris karyawan **dan** UNIQUE `uq_performanceappraisal_employee_year`; target dilindungi `uq_targetachievement_employee_period`. Parameter/bobot dilindungi PK (`parameterid` / `(workunitid, parameterid)`). **Tidak ada FK** di DB dev (hanya PK & UNIQUE yang ada di `pg_constraint` untuk tabel-tabel ini) — integritas referensial dijaga aplikasi.

**File (target & legal PA)**: file ditulis ke disk **sebelum** transaksi (`uploads.save_file` → `<uuid>.<ext>` di `settings.jobdesk_repo_dir`/`performance`, default `/data/hr-files`, `config.py:10`); bila transaksi gagal (`except`) file baru dihapus (`delete_stored`); file lama (slot yang diganti) dihapus **sesudah** commit, best-effort.

<a id="cell-b5-1"></a>
### Cell B5.1 · `personalia.performanceparameter`

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
# POST /parameters
async with transaction() as conn:
    lock(8_007_010); cek duplikat; level = _resolve_level(...)
    sql("B5.1.a", INSERT)
# PUT /parameters/{id}
    lock; FOR UPDATE; level = _resolve_level; guard detail;  sql("B5.1.b", UPDATE);  _relevel_descendants → sql("B5.1.c", UPDATE per turunan)
# PATCH …/status  : FOR UPDATE; sql("B5.1.d")      # DELETE : FOR UPDATE; 3 guard; sql("B5.1.e")
```

```sql
-- B5.1.a  parameters/service.py:141  (INSERT)
INSERT INTO personalia.performanceparameter
  (parameterid, parametername, description, parentid, isactive, level, isdetaillevel)
VALUES ($1, $2, $3, $4, $5, $6, $7);
-- B5.1.b  :169  (UPDATE)
UPDATE personalia.performanceparameter SET parametername = $1, description = $2, parentid = $3,
  isactive = $4, level = $5, isdetaillevel = $6 WHERE parameterid = $7;
-- B5.1.c  :123  (re-level turunan, iteratif; per anak = level induk + 1)
UPDATE personalia.performanceparameter SET level = $1 WHERE parameterid = $2;
-- B5.1.d  :186
UPDATE personalia.performanceparameter SET isactive = $1 WHERE parameterid = $2;
-- B5.1.e  :208
DELETE FROM personalia.performanceparameter WHERE parameterid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `parameterid` | `norm_id(parameter_id)` UPPER | payload `parameter_id` (create) / path (update, delete) |
| `parametername` | `.strip()` | payload `parameter_name` |
| `description` | `(description or '').strip() or None` | payload `description` |
| `parentid` | UPPER bila ada, selain itu NULL | payload `parent_id` (`_norm_parent`) |
| `isactive` | `'T'`/`'F'` | payload `is_active` (default `T`); `PATCH` → payload `is_active` |
| `level` | root `0`; selain itu level induk + 1 | **dihitung** `_resolve_level` (klien tidak bisa mengisi) |
| `isdetaillevel` | `'T'`/`'F'` | payload `is_detail_level` (default `F`) |
| `weightpercentage` | **tidak diisi** (kolom legacy ada di tabel) | – |

Tidak ada kolom aktor/waktu di tabel ini; `updated_by` hanya divalidasi (`require_actor`), tidak disimpan. Data dev: 4 root (level 0), 13 level-1 (12 grup + 1 daun), 27 level-2 (26 daun + 1 non-detail).

<a id="cell-b5-2"></a>
### Cell B5.2 · `personalia.performanceworkunitparameter`

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B5.3](#cell-b5-3)

```sql
-- B5.2.a  unit_weights/service.py:104
INSERT INTO personalia.performanceworkunitparameter (workunitid, parameterid, weightpercentage)
VALUES ($1, $2, $3);
-- B5.2.b  :121
UPDATE personalia.performanceworkunitparameter SET weightpercentage = $1
WHERE workunitid = $2 AND parameterid = $3;
-- B5.2.c  :135
DELETE FROM personalia.performanceworkunitparameter WHERE workunitid = $1 AND parameterid = $2;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `workunitid` | `norm_id(work_unit_id)` UPPER | payload / path |
| `parameterid` | `norm_id(parameter_id)` UPPER | payload / path |
| `weightpercentage` | int 1–100 | payload `weight_percentage` (diverifikasi grup ≤ 100) |

Total yang dibaca guard: `_used_in_group` (`:68-73`) = SUM bobot saudara (parameter dengan `parentid` sama, `IS NOT DISTINCT FROM` sehingga root = grup NULL) pada bidang kerja itu, dikunci `FOR UPDATE OF w`.

<a id="cell-b5-3"></a>
### Cell B5.3 · Perhitungan skor PA (`scoring.py`)

> 🧭 Tahap: TULIS · Dari: [B3](#cell-b3) · Lanjut: [B5.4](#cell-b5-4)

Fungsi murni (tanpa DB), `compute_scores(leaf_values, parents, weights)` — `scoring.py:63-127`:

```python
leaves = {pid: q2(v)}                                 # q2 = Decimal quantize 0.01 ROUND_HALF_UP
tolak(ScoringError) bila: daun kosong · nilai di luar 0–5 · induk = diri sendiri (siklus) · daun juga menjadi induk · kedalaman > 10 · node induk tanpa anak
untuk tiap daun (urut pid):  ItemScore(value=v, weight=None, subtotal=v, scale=value_scale(v))
untuk tiap node induk (urut kedalaman TERDALAM dulu, lalu id):
    weight_sum = Σ (anak.weight or 0)
    sub_sum    = Σ anak.subtotal
    value      = q2(sub_sum / jumlah_anak) if weight_sum == 0 else q2(sub_sum)   # anak daun tak berbobot → RATA-RATA; anak berbobot → JUMLAH subtotal
    weight     = weights.get(node) or 1                                           # bobot unit kerja karyawan; default 1 bila tak terdaftar
    raw        = value * weight * 0.01          # raw tanpa pembulatan disimpan utk total
    subtotal   = q2(raw);  scale = value_scale(value)
total = q2(Σ raw semua akar);  scale_total = value_scale(total)
value_scale: <2.50 'KR' · <3.50 'CK' · <4.50 'BA' · ≥4.50 'BS'
```

Contoh hitung (ilustrasi dari rumus di atas, bukan data DB): akar `R` (bobot 100) → grup `G1` (60) berisi daun `L1=4`, `L2=3`; grup `G2` (40) berisi daun `L3=5`.

| node | value | weight | subtotal | scale | keterangan |
|---|---|---|---|---|---|
| L1 | 4.00 | NULL | 4.00 | BA | daun |
| L2 | 3.00 | NULL | 3.00 | CK | daun |
| L3 | 5.00 | NULL | 5.00 | BS | daun |
| G1 | 3.50 | 60 | 2.10 | BA | anak tak berbobot → rata-rata (4+3)/2; 3.5×60×0.01 |
| G2 | 5.00 | 40 | 2.00 | BS | 5×40×0.01 |
| R | 4.10 | 100 | 4.10 | BA | anak berbobot → jumlah (2.10+2.00); 4.10×100×0.01 |

`total_value` = 4.10, `generalvaluescale` = `BA`. Urutan `ItemScore` yang dikembalikan = daun (urut id) → node induk dari terdalam ke akar (aman untuk INSERT).

<a id="cell-b5-4"></a>
### Cell B5.4 · `personalia.performanceappraisal` (header PA)

> 🧭 Tahap: TULIS · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5)

```python
pa_id = await ids.next_id(conn, "performanceappraisal")            # lock 8_008_000
item_ids = { it.parameter_id: await ids.next_id(conn, "performanceitem") for it in score.items }   # N× lock 8_008_001
evaluator = actor_emp if (actor_emp and pii_tier == "supervisor") else target.supervisor_id
sql("B5.4.a", INSERT header)
```

```sql
-- B5.4.a  appraisals/service.py:241
INSERT INTO personalia.performanceappraisal (performanceappraisalid, employeeid, workunit, position,
  rank, rankeffectivedate, positioneffectivedate, initialperiod, endingperiod, yearperiod, appraisaldate,
  appraisalannotation, evaluatoremployee, totalvalue, generalvaluescale, inputuser, inputdate)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16, CAST(NOW() AS TIMESTAMP));
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `performanceappraisalid` | `next_id('performanceappraisal')` | sequence `personalia.seq_performanceappraisal` + `MAX+1` |
| `employeeid` | `target.employee_id` | `_load_target` (kanonik dari DB, bukan input mentah) |
| `workunit` | `employee.workunitid` | lookup `_load_target` |
| `position` | `employee.positionid` | lookup |
| `rank` | `employee.rank` | lookup |
| `rankeffectivedate` | `rankhistory.rankeffectivedate` | LEFT JOIN `rankhistory` via `employee.rankhistoryid` |
| `positioneffectivedate` | `careerhistory.effectivedate` | LEFT JOIN `careerhistory` via `employee.careerhistoryid` |
| `initialperiod`, `endingperiod`, `appraisaldate` | `to_ts(date)` (midnight) | payload `initial_period`, `ending_period`, `appraisal_date` |
| `yearperiod` | `str(ending_period.year)` | **dihitung** dari `ending_period` |
| `appraisalannotation` | `annotation or None` | payload `appraisal_annotation` |
| `evaluatoremployee` | `actor_emp` bila tier `supervisor`; selain itu `employee.supervisorid` (bisa NULL) | lookup `logincorporate` / `employee` |
| `totalvalue` | `float(score.total)` | hasil [B5.3](#cell-b5-3) |
| `generalvaluescale` | `score.scale` | hasil B5.3 |
| `inputuser` | `actor_user[:20]` | session user (dipotong 20 karakter, kolom `varchar(20)`) |
| `inputdate` | `CAST(NOW() AS TIMESTAMP)` | DB |
| *tidak diisi*: `lastsalary` (O8), `inputterminal`, `employeeopinion`, `opinionannotation`, `opinion_at/by`, `filelegalpa`, `legal_uploaded_at/by` | NULL | diisi kemudian oleh B5.8 / B5.9 |

<a id="cell-b5-5"></a>
### Cell B5.5 · `personalia.performanceitem` (rincian)

> 🧭 Tahap: TULIS · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

```python
for it in score.items:                    # urutan: daun → node induk bawah→atas
    sql("B5.5.a", INSERT)                 # satu INSERT per item; parentid → item_ids[parent] (id item induk, bukan id parameter)
```

```sql
-- B5.5.a  appraisals/service.py:254
INSERT INTO personalia.performanceitem (performanceitemid, performanceappraisalid, parameterid,
  parentid, value, subtotalvalue, valueweightpercentage, performancevaluescale)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `performanceitemid` | `item_ids[it.parameter_id]` | `next_id('performanceitem')`, dialokasi sebelum INSERT |
| `performanceappraisalid` | `pa_id` | B5.4 |
| `parameterid` | `it.parameter_id` | daun: payload `items[].parameter_id`; induk: hasil telusur leluhur |
| `parentid` | `item_ids.get(it.parent_parameter_id)` atau NULL untuk akar | `parents` dari `_tree_inputs` |
| `value` | `float(it.value)` | daun: payload `value` (dibulatkan 2 desimal); induk: hasil agregasi |
| `subtotalvalue` | `float(it.subtotal)` | B5.3 |
| `valueweightpercentage` | `it.weight` (NULL untuk daun) | `performanceworkunitparameter.weightpercentage` atau default 1 |
| `performancevaluescale` | `it.scale` | `value_scale(value)` |

Jumlah baris = (#daun) + (#node induk pada leluhur semua daun).

<a id="cell-b5-6"></a>
### Cell B5.6 · `personalia.employee` (penunjuk terakhir)

> 🧭 Tahap: TULIS · Dari: [B5.5](#cell-b5-5), [B5.7](#cell-b5-7) · Lanjut: [B6](#cell-b6)

```sql
-- B5.6.a  appraisals/service.py:263  (PA)
UPDATE personalia.employee SET performanceappraisalid = $1 WHERE employeeid = $2;   -- $1 = pa_id, $2 = emp_id
-- B5.6.b  targets/service.py:140  (Sasaran Kerja)
UPDATE personalia.employee SET targetachievementid = $1 WHERE employeeid = $2;      -- $1 = target_id, $2 = eid
```

Menunjuk ke PA/target **terbaru yang ditulis**, tanpa membandingkan tahun (jika PA tahun lama dibuat belakangan, penunjuk ikut mundur — lihat [#8](#catatan-review)). Baris `employee` sudah terkunci (`FOR UPDATE OF e`) sejak awal transaksi.

<a id="cell-b5-7"></a>
### Cell B5.7 · `personalia.targetachievement` (upsert slot file) + disk

> 🧭 Tahap: TULIS · Dari: [B4](#cell-b4) · Lanjut: [B5.6](#cell-b5-6)

```python
def set_file(employee_id, period_year, slot, data, ext, document_date, actor, ...):      # targets/service.py:100-146
    require_legal_writer(slot, pii_tier)                         # 403 sebelum menyentuh disk
    year = norm_year(period_year); column, date_col, _ = slot_spec(TARGET_SLOTS, slot)
    new_name = uploads.save_file(perf_dir(), data, ext)          # ① tulis disk (uuid)
    old_name = None
    try:
        async with transaction() as conn:
            employee_level(eid, ..., conn=conn, for_update=True)  # kunci employee; 404 bila di luar jangkauan
            snap = employee_snapshot(conn, eid)                   # 404 / 409 EMPLOYEE_INACTIVE
            cur  = sql("B5.7.a", SELECT … FOR UPDATE)
            if cur is None and slot.startswith('achievement'): tolak(409,'TARGET_REQUIRED','Sasaran kerja tahun ini belum diunggah.')
            if cur is None:
                target_id = next_id('targetachievement'); sql("B5.7.b", INSERT)
            else:
                target_id = cur.target_id; old_name = cur.stored; sql("B5.7.c", UPDATE)
            sql("B5.6.b", UPDATE employee)
    except BaseException:  uploads.delete_stored(base, new_name); raise      # rollback file baru
    if old_name: uploads.delete_stored(base, old_name)           # ② hapus file slot lama SESUDAH commit
```

```sql
-- B5.7.a  :118  ({column} dari whitelist TARGET_SLOTS, bukan input user)
SELECT targetachievementid AS target_id, {column} AS stored FROM personalia.targetachievement
WHERE employeeid = $1 AND periodyear = $2 ORDER BY targetachievementid DESC LIMIT 1 FOR UPDATE;
-- B5.7.b  :127  (baris baru)
INSERT INTO personalia.targetachievement (targetachievementid, employeeid, periodyear, evaluatoremployee,
  inputdate, inputuser, workunit, positionid, rank, {column}, {date_col})
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11);
-- B5.7.c  :136  (baris ada → ganti file slot itu saja)
UPDATE personalia.targetachievement SET {column} = $1, {date_col} = $2 WHERE targetachievementid = $3;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `targetachievementid` | `next_id('targetachievement')` | sequence `personalia.seq_targetachievement` + `MAX+1` |
| `employeeid` | `eid` (`.strip()`) | path `{employee_id}` (sudah lolos `employee_level`) |
| `periodyear` | `norm_year(period_year)` | path `{period_year}` |
| `evaluatoremployee` | `snap.supervisor_id` | lookup `employee_snapshot` |
| `inputdate` | `datetime.now()` (waktu app, bukan DB) | app |
| `inputuser` | `actor[:20]` | session user (hanya saat INSERT) |
| `workunit`, `positionid`, `rank` | snapshot `employee.workunitid/positionid/rank` | lookup `employee_snapshot` (tanpa gaji) |
| `{column}` | `new_name` = `<uuid>.<ext>` | `uploads.save_file` |
| `{date_col}` | `_ts(document_date)` | form `document_date` |
| *tidak diisi*: `lastsalary` (O8), `inputterminal`, `positioneffectivedate`, `rankeffectivedate`, `updated_at`, `updated_by` | NULL | `updated_at/updated_by` ada di tabel (migrasi 007 d) **tetapi tidak pernah ditulis** ⚠ [#4](#catatan-review) |

Pada UPDATE, hanya satu slot + kolom tanggalnya yang berubah; `target` & `target_legal` berbagi `targetdate`, `achievement` & `achievement_legal` berbagi `achievementdate` ⚠ [#5](#catatan-review).

<a id="cell-b5-8"></a>
### Cell B5.8 · Tanggapan karyawan (UPDATE PA, sekali)

> 🧭 Tahap: TULIS · Dari: [B3](#cell-b3) · Lanjut: [B6](#cell-b6)

```sql
-- B5.8.a  appraisals/service.py:411  (guard ganda: employeeopinion IS NULL pada WHERE + RETURNING)
UPDATE personalia.performanceappraisal SET employeeopinion = $2, opinionannotation = $3,
  opinion_at = CAST(NOW() AS TIMESTAMP), opinion_by = $4
WHERE performanceappraisalid = $1 AND employeeopinion IS NULL RETURNING performanceappraisalid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `employeeopinion` | `ST` / `SC` / `TS` | payload `employee_opinion` |
| `opinionannotation` | `note or None` (`.strip()`) | payload `opinion_annotation` |
| `opinion_at` | `NOW()` | DB |
| `opinion_by` | `actor_user[:20]` | session user |

Tak ada baris ter-update (sudah ditanggapi) → 409 `ALREADY_REVIEWED`. Baris PA dikunci `FOR UPDATE OF pa` lebih dulu.

<a id="cell-b5-9"></a>
### Cell B5.9 · File legal PA (UPDATE PA + disk)

> 🧭 Tahap: TULIS · Dari: [B3](#cell-b3) · Lanjut: [B6](#cell-b6)

```python
def set_legal_file(appraisal_id, data, ext, actor_user, ...):                 # appraisals/service.py:482-510
    base = _legal_dir(); new_name = None; old_name = None
    try:
        async with transaction() as conn:
            row, role, _ = _load_visible(conn, id, ..., for_update=True)       # 404 bila tak terlihat
            if pii_tier != 'full': tolak(403,'LEGAL_UPLOAD_FORBIDDEN','Hanya HR yang dapat mengunggah file legal penilaian.')
            old_name = row._legal_name
            new_name = uploads.save_file(base, data, ext)                      # disk DI DALAM transaksi
            sql("B5.9.a", UPDATE)
    except Exception: if new_name: uploads.delete_stored(base, new_name); raise
    if old_name: uploads.delete_stored(base, old_name)                         # sesudah commit
```

```sql
-- B5.9.a  appraisals/service.py:499
UPDATE personalia.performanceappraisal SET filelegalpa = $2,
  legal_uploaded_at = CAST(NOW() AS TIMESTAMP), legal_uploaded_by = $3
WHERE performanceappraisalid = $1;       -- $2 = nama file uuid, $3 = actor_user[:20]
```

Ekstensi hanya `pdf` (`LEGAL_EXT`, router `appraisals/router.py:96` memanggil `uploads.read_upload(allowed_ext=LEGAL_EXT)` **sebelum** cek tier — file dibaca ke memori dulu; ditolak setelahnya bila bukan HR).

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5.x](#cell-b5-1)

Error domain `HrError` → `{"error":{"code","message"},"meta":…}` lewat `hr_error_handler` (`api-python/app/main.py:168-170`); `UploadError` lewat handler sejenis; `MissingIdentityError` → 400 `VALIDATION_ERROR` (`main.py:162-165`). Respons dibungkus `ok(...)` → `{"data": …, "meta": …}`.

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Parameter dibuat | 201 | +1 `performanceparameter` | `{parameter_id, level}` |
| ID parameter ada | 409 `DUPLICATE` | tidak ada | pesan "ID parameter sudah dipakai." |
| Induk siklus / detail / nonaktif / tidak ada / terlalu dalam | 422 `VALIDATION_ERROR` | tidak ada | pesan di [B3.1](#cell-b3) |
| Ubah detail padahal punya anak / bobot | 409 `IN_USE` | tidak ada | – |
| Hapus parameter masih dipakai (anak / bobot / item) | 409 `IN_USE` | tidak ada | – |
| Parameter/bobot tidak ada | 404 `NOT_FOUND` | – | "Parameter tidak ditemukan." / "Bobot tidak ditemukan." |
| Bobot duplikat | 409 `DUPLICATE` | – | – |
| Bidang kerja tidak aktif | 409 `WORK_UNIT_INACTIVE` | – | – |
| Total bobot grup > 100 | 422 `VALIDATION_ERROR` | – | "Total bobot melebihi 100% (terpakai X%, sisa Y%)." |
| PA dibuat | 201 | +1 PA, +N item, U `employee` | `{appraisal_id, employee_id, year_period, total_value, general_value_scale}` |
| Tier bukan full/supervisor | 403 `APPRAISER_FORBIDDEN` | – | – |
| Menilai diri sendiri | 403 `SELF_APPRAISAL_FORBIDDEN` | – | – |
| Atasan di luar rantai | 403 `APPRAISER_FORBIDDEN` | – | – |
| Karyawan di luar scope/tidak terlihat | 404 `NOT_FOUND` | – | "Karyawan tidak ditemukan." |
| Karyawan nonaktif | 409 `EMPLOYEE_INACTIVE` | – | – |
| PA tahun itu sudah ada | 409 `DUPLICATE_APPRAISAL` | – | – |
| Indikator tidak lengkap / tidak valid / duplikat; periode salah | 422 `VALIDATION_ERROR` | – | pesan [B3.3](#cell-b3) |
| Tanggapan kedua | 409 `ALREADY_REVIEWED` | – | – |
| Tanggapan oleh non-pemilik | 403 `REVIEW_FORBIDDEN` | – | – |
| Unggah slot legal oleh non-HR | 403 `FORBIDDEN` | file tidak disimpan | "File legal hanya dapat diunggah oleh HR." |
| Slot pencapaian tanpa sasaran | 409 `TARGET_REQUIRED` | file baru dihapus (rollback) | – |
| Format file / isi tak sesuai | 415 `UNSUPPORTED_MEDIA_TYPE` | – | – |
| File kosong | 422 `VALIDATION_ERROR` ("File kosong.") | – | – |
| Penyimpanan tidak tersedia | 503 `STORAGE_UNAVAILABLE` | – | – |
| Menu tidak dimiliki | 403 `MENU_DENIED` (BFF, + `audit_log menu_denied`) | – | – |
| Session habis | 401 `UNAUTHORIZED` (BFF) | – | FE redirect login |
| Validasi Pydantic/path (BFF atau api-python) | 422 | – | format body error FastAPI ⚠ tidak ditelusuri apakah ada handler global |

<a id="cell-b7"></a>
### Cell B7 · Query baca (referensi)

> 🧭 Tahap: Referensi · Dari: [A5](#cell-a5)

Semua daftar berpola `WHERE TRUE` + filter dinamis berparameter + `COUNT(*)` terpisah + `LIMIT/OFFSET`; `like_pattern()` meng-escape `\ % _` (`hr/common.py:128`).

```sql
-- list PA (appraisals/service.py:281-336 ; visibilitas berjenjang via _visibility_clause)
SELECT pa.performanceappraisalid AS appraisal_id, pa.employeeid AS employee_id, i.individuname AS full_name,
  pa.workunit AS work_unit_id, pa.yearperiod AS year_period, to_char(pa.appraisaldate,'YYYY-MM-DD') AS appraisal_date,
  pa.totalvalue AS total_value, pa.generalvaluescale AS general_value_scale, pa.employeeopinion AS employee_opinion,
  (pa.filelegalpa IS NOT NULL AND pa.filelegalpa <> '') AS has_legal_file
FROM personalia.performanceappraisal pa JOIN personalia.employee e ON e.employeeid = pa.employeeid
JOIN personalia.individu i ON i.individuid = e.individuid
WHERE TRUE [AND i.branchcode=$n] [visibility] [AND pa.employeeid=$n] [AND pa.yearperiod=$n] [AND (pa.employeeid ILIKE … OR i.individuname ILIKE …)]
ORDER BY pa.appraisaldate DESC, pa.performanceappraisalid DESC LIMIT $n OFFSET $n;
```

- Visibilitas PA tier `supervisor` = diri + **semua bawahan berjenjang** (CTE `sub`, kedalaman ≤ 10, `service.py:80-100`); tier `self` = diri; `full` = semua dalam scope cabang.
- Detail PA: `_DETAIL_SQL` (`service.py:317-336`) + item `_items()` (`:368`, urut `pp.level, pi.performanceitemid`) → `_build_tree()`; respons menyertakan `viewer_role` (`full|owner|supervisor`). Kolom internal `_legal_name` dibuang (`_public`).
- Export: `build_xlsx()` (`:434`), sel teks lewat `safe_cell()` (anti formula-injection), dibangun di `asyncio.to_thread`; **tanpa `last_salary`**. Template Sasaran Kerja: `build_template_xlsx` (`_common.py`) — kolom "No, Sasaran Kerja, Indikator, Bobot (%), Target, Pencapaian".
- Daftar target: `visibility_clause` (`access.py:92-105`) → tier `supervisor` hanya **bawahan langsung** (beda dengan PA) ⚠ [#1](#catatan-review).

---

## Matriks skenario → data terbentuk

| # | Skenario | `performanceparameter` | `performanceworkunitparameter` | `performanceappraisal` | `performanceitem` | `targetachievement` | `employee` | Disk |
|---|---|---|---|---|---|---|---|---|
| 1 | Tambah parameter root | I 1 (level 0) | – | – | – | – | – | – |
| 2 | Tambah parameter anak | I 1 (level = induk+1) | – | – | – | – | – | – |
| 3 | Ubah parameter (pindah induk) | U 1 + U n turunan (re-level) | – | – | – | – | – | – |
| 4 | Aktif/nonaktif | U 1 | – | – | – | – | – | – |
| 5 | Hapus parameter bebas pakai | D 1 | – | – | – | – | – | – |
| 6 | Hapus parameter dipakai | 409, tidak ada perubahan | | | | | | |
| 7 | Tambah / ubah / hapus bobot | – | I 1 / U 1 / D 1 | – | – | – | – | – |
| 8 | PA oleh HR (tier full) | – | – | I 1 (`evaluatoremployee`=atasan langsung karyawan) | I (L daun + K induk) | – | U 1 (`performanceappraisalid`) | – |
| 9 | PA oleh atasan (tier supervisor, dalam rantai) | – | – | I 1 (`evaluatoremployee`=penilai) | I (L+K) | – | U 1 | – |
| 10 | PA oleh atasan di luar rantai / diri sendiri | 403, tidak ada perubahan | | | | | | |
| 11 | PA tahun sama sudah ada | 409 `DUPLICATE_APPRAISAL` | | | | | | |
| 12 | Tanggapan karyawan pertama | – | – | U 1 (opini) | – | – | – | – |
| 13 | Tanggapan kedua | 409 `ALREADY_REVIEWED` | | | | | | |
| 14 | Unggah legal PA (HR) | – | – | U 1 (`filelegalpa`) | – | – | – | +1 file, −1 file lama |
| 15 | Unggah `target` (belum ada baris tahun itu) | – | – | – | – | I 1 | U 1 (`targetachievementid`) | +1 file |
| 16 | Unggah slot apa pun pada baris yang ada | – | – | – | – | U 1 (slot + tanggal) | U 1 | +1 file, −1 file lama (slot itu) |
| 17 | Unggah `achievement*` tanpa baris target | 409 `TARGET_REQUIRED` | | | | | | file baru dihapus |
| 18 | Unggah `*_legal` oleh non-HR | 403, tidak ada perubahan | | | | | | tidak ada file |

---

## Keterlacakan

| Langkah | Cell | file:baris | SQL |
|---|---|---|---|
| Route & guard menu | A1 | `web-vue/.../hr/routes.ts:213-271` | – |
| Form PA, payload | A2/A4 | `AppraisalFormView.vue:65-99` | – |
| Gate menu BFF PA | B1 | `bff-api/app/modules/hr/performance.py:342-381` | – |
| `read_scope`, `pii_tier_for` | B1 | `bff-api/app/modules/hr/_common.py:96-112` | – |
| Pydantic PA | B2 | `api-python/.../appraisals/schema.py:10-30` | – |
| Otorisasi penilai | B3 | `appraisals/service.py:42-77` | B3 (`_in_chain`) |
| Indikator valid & pohon | B3 | `appraisals/service.py:125-158` | `_valid_leaves`, `_tree_inputs` |
| Hitung skor | B5.3 | `performance/scoring.py:63-127` | – |
| INSERT header PA | B5.4 | `appraisals/service.py:241-252` | B5.4.a |
| INSERT item | B5.5 | `appraisals/service.py:254-262` | B5.5.a |
| UPDATE employee (PA) | B5.6 | `appraisals/service.py:263-266` | B5.6.a |
| Tanggapan | B5.8 | `appraisals/service.py:397-423` | B5.8.a |
| Legal PA | B5.9 | `appraisals/service.py:482-510` | B5.9.a |
| Parameter CRUD | B5.1 | `parameters/service.py:132-209` | B5.1.a–e |
| Bobot CRUD | B5.2 | `unit_weights/service.py:81-138` | B5.2.a–c |
| Upsert target + file | B5.7 | `targets/service.py:100-146` | B5.7.a–c, B5.6.b |
| Slot & tier legal | B2/B3 | `performance/_common.py:26-62` | – |
| Generator ID | B4 | `hr/ids.py:44-67` | – |
| Handler error | B6 | `api-python/app/main.py:162-175` | – |
| Skema/UNIQUE | B4 | `infra/db/migrations/personalia/007_hr_performance_development.sql` | – |

---

<a id="catatan-review"></a>
## Catatan review

Dasar: pembacaan kode `dev` + seed izin + pengecekan skema **read-only** di `mziss_laz_dev` (`information_schema`, `pg_constraint`; tidak ada tulis). **Belum diuji E2E.** Tabel PA di dev masih 0 baris (`performanceappraisal`), `targetachievement` 5 baris.

1. ⚠ **Pemilih karyawan terkunci untuk penilai atasan & staf.** Semua pemilih karyawan (`AppraisalFormView`, modal Unggah tanpa karyawan terkunci) memanggil `GET /api/hr/lookups/supervisors`, yang dijaga `hr.employees` **`tambah` atau `edit`** (`bff-api/.../hr/lookups.py:16`). Seed memberi `MGR/GM/DIR/STAFF` hanya `view`/`detail` pada `hr.employees` (`seed-menu-hr-employee-career.sql:118-125`). Akibat: MGR/GM/DIR (yang diberi `tambah` PA) tidak dapat mencari karyawan di Form PA (403 `MENU_DENIED`), dan STAFF/MGR tidak dapat memakai tombol "Unggah" teratas Sasaran Kerja (hanya tombol per baris yang mengunci karyawan). Selain itu `list_supervisors` memakai `visibility_clause` yang membatasi tier `supervisor` pada **bawahan langsung** (`access.py:103-104`, plus `LIMIT 50` `lookups/service.py:12`) sedangkan PA mengizinkan penilaian **berjenjang** (`appraisals/service.py:42-77`). Perlu verifikasi E2E dengan user MGR.
2. ⚠ **Lookup lintas-menu.** `UnitPerformanceWeightView`/`UnitWeightModal` memuat bidang kerja dari `/api/hr/lookups/work-units` yang hanya menerima `view` pada `hr.employees|placements|trainings|achievements|report.employee-list` (`lookups.py:12-15`), bukan `hr.performance.*`. Role `SPVADM` (view-only pada `unit-weights` di seed) tidak memegang menu-menu itu di seed HR yang saya baca → dropdown bidang kerja gagal (toast error), daftar tetap tampil. `LegalFileListView` memakai `GET /appraisals` yang dijaga `appraisals|appraisal-reviews:view` (`performance.py:342`), bukan `legal-files:view` — latent (semua role pemegang `legal-files` di seed juga memegang `appraisal-reviews`).
3. ⚠ **FE vs BFF aksi unggah.** FE menampilkan tombol unggah bila `canAdd || canEdit` (`TargetAchievementListView.vue:63,99,116`, `DevelopmentPlanListView.vue:61`), BFF menuntut `edit` (`performance.py:296`). Seed selalu memberi `tambah` & `edit` bersamaan, jadi latent.
4. ⚠ **Jejak aktor di DB tidak lengkap.** `performanceparameter` & `performanceworkunitparameter` tidak punya kolom aktor/waktu; `updated_by` hanya divalidasi lalu dibuang. `targetachievement.updated_at/updated_by` ditambah migrasi 007 (d) dan ada di DB dev, tetapi `INSERT`/`UPDATE` tidak menulisnya (`targets/service.py:127-138`); `inputuser` hanya diisi saat INSERT sehingga penggantian file berikutnya tidak tercatat di DB. Satu-satunya jejak = `isf_auth.audit_log` (best-effort, `audit_hr` menelan exception — `_common.py:45-53`).
5. ⚠ **Kolom tanggal dibagi antar slot.** `target` & `target_legal` memakai `targetdate`; `achievement` & `achievement_legal` memakai `achievementdate` (`performance/_common.py:26-30`). Mengunggah PDF legal oleh HR menimpa tanggal dokumen kerja (UPDATE `{date_col} = $2`, `targets/service.py:137`).
6. ⚠ **Skor bergantung kelengkapan bobot.** `weights.get(n) or 1` (`scoring.py:118`): parameter tanpa bobot unit kerja memakai bobot 1 tanpa error (perilaku legacy), sehingga akar tanpa bobot menghasilkan `value × 1 × 0.01` (total sangat kecil). Guard bobot hanya `≤ 100` per grup (`unit_weights/service.py:76-78`), tidak mewajibkan `= 100`. Total PA yang tersimpan (`totalvalue`, `valueweightpercentage`) merupakan snapshot — perubahan bobot sesudahnya tidak mengubah PA lama (benar), tetapi tidak ada validasi kelengkapan konfigurasi saat PA dibuat.
7. ⚠ **PA tidak bisa dikoreksi.** Tidak ada endpoint PUT/DELETE PA (`appraisals/router.py`); satu-satunya perubahan sesudah simpan adalah tanggapan 1× dan penggantian file legal. UNIQUE `(employeeid, yearperiod)` membuat kesalahan input hanya dapat diperbaiki lewat SQL manual. (Keputusan desain O2 — dicatat sebagai keterbatasan operasional.)
8. ⚠ **Penunjuk `employee.performanceappraisalid / targetachievementid`** ditimpa tanpa membandingkan tahun (`appraisals/service.py:263`, `targets/service.py:139`); PA/target tahun lampau yang ditulis belakangan menjadi "terbaru". Pembaca lain yang mengandalkan kolom ini (laporan/profil) perlu dicek.
9. ⚠ **Integritas referensial hanya di aplikasi.** Tabel `performanceparameter`, `performanceitem`, `performanceworkunitparameter`, `targetachievement`, `performanceappraisal` tidak punya FK (hanya PK + UNIQUE di DB dev). `set_status` dan `delete_parameter` tidak mengambil `LOCK_PARAMETER` (`parameters/service.py:178-209`, hanya `FOR UPDATE` baris sendiri) sementara `create_parameter` mengambilnya tanpa mengunci baris induk → ada celah balapan "tambah anak vs hapus induk" yang meninggalkan anak yatim. Migrasi 007 sendiri membersihkan 238 `performanceitem` & 384 `performanceworkunitparameter` yatim di dev (komentar header), menandakan masalah ini pernah terjadi.
10. ℹ **Ketelitian kecil:** `ids.next_id` dipanggil sekali per item PA (N kali kunci advisory + `MAX(pk)`), transaksi PA besar memegang kunci `8_008_001` hingga commit; kolom legacy `performanceparameter.weightpercentage` & `performanceappraisal.lastsalary` tidak dipakai (sengaja, O8); `evaluatoremployee` PA oleh HR diisi atasan langsung karyawan, bukan HR penilai (aktor sebenarnya hanya di `inputuser`, 20 karakter).
