# TSD HR / Kepegawaian — Karyawan, Aktivasi, Foto & Penempatan/Grade/Kontrak (hr_employee · personalia.employee)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian · review DB & alur proses |
| Fungsi | (1) Tambah/ubah profil karyawan lewat maker-checker `otorisasi.submission`; (2) aktivasi/nonaktivasi, unggah foto, penempatan, grade, kontrak = **tulis langsung** (tanpa otorisasi) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.employees` (aksi `view`/`detail`/`tambah`/`edit`/`hapus`), `hr.placements`; approver: `hr.approval.employee` (aksi `view`/`edit`, tanpa halaman) |
| entity_type | `hr_employee` (module `hr`; `payload.action` = `create` \| `edit`). Aktivasi, foto, penempatan, grade, kontrak **tidak** memakai entity_type |
| Kode transaksi | – (tidak ada di `ENTITY_TRANSACTION_CODE` → limit selalu 0; entity ber-hold → tidak pernah bypass → selalu `PENDING`) |
| File acuan FE | `web-vue/src/modules/hr/{routes.ts, menu.ts}`, `views/employees/{EmployeeListView,EmployeeFormView,EmployeeDetailView,EmployeeCardView}.vue`, `views/placements/PlacementListView.vue`, `components/{ActivationModal,PlacementModal,GradeModal,ContractModal,ConfirmDeleteModal,EmployeeChildRows,EmployeePhoto}.vue`, `composables/{useEmployeeLookups,usePagedList}.ts`, `types/employee.ts` |
| File acuan BFF | `bff-api/app/modules/hr/{employees,career,lookups,_common}.py`; `bff-api/app/modules/finance/monitoring.py:37,71,110,396` (registrasi entity) |
| File acuan api-python | `api-python/app/modules/hr/employees/{router,schema,service,authorization}.py`, `hr/career/{router,schema,service}.py`, `hr/lookups/*`, `hr/{access,common,errors,ids}.py`; registri otorisasi `finance/monitoring/authorization/service.py:87-88,118` |
| ADR | [`docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md) (O1–O8) |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker umum
> (save-and-submit, approve, dispatcher, sweeper) ada di [../finance/00-authorization.md](../finance/00-authorization.md)
> ([save-and-submit](../finance/00-authorization.md#cell-b3), [approve](../finance/00-authorization.md#cell-b5),
> [dispatch](../finance/00-authorization.md#cell-b6), [registry](../finance/00-authorization.md#cell-b10)) — di sini hanya
> bagian spesifik HR. Konvensi cell: [../finance/README.md §4](../finance/README.md#cara-membaca).

Ringkasan:

1. **Tambah/ubah profil** (`hr.employees:tambah|edit`) tidak menulis ke `personalia.*`. FE → `POST/PUT /api/hr/employees[/{id}]` → BFF mem-whitelist payload lalu memanggil
   `save-and-submit` (`entity_type='hr_employee'`). Di api-python **guard** `employee_submit_guard` memvalidasi penuh, mengunci per-NIP (advisory lock + 1 submission PENDING/PROCESSING per NIP)
   dan **mengganti isi payload dengan payload kanonik** sebelum dipersist ke `otorisasi.submission`. Selalu `PENDING` (tanpa bypass limit).
2. Setelah approver SPVGA (menu `hr.approval.employee`) menyetujui → `dispatch_employee` **menghitung ulang** validasi lalu menulis dalam **satu transaksi**:
   create → `individu` + `employee` + `careerhistory` (+ `rankhistory` bila grade diisi) + UPDATE pointer `employee` + baris child (keluarga, pendidikan formal/non-formal, riwayat kerja, organisasi, training/seminar);
   edit → UPDATE sparse `individu`/`employee` + upsert/hapus baris child (hapus = baris yang tidak lagi dikirim).
3. **Tulis langsung** (hak `edit`/`tambah`/`hapus` pada menu terkait, tanpa submission): aktivasi/nonaktivasi (`employee`, `individu`, `employeeactivehistory`), foto (`individu.photo1..3` + file disk),
   penempatan (`careerhistory` + pointer `employee`), grade (`rankhistory` + `employee.rank`), kontrak (`contracthistory`). Pelaku **tidak** tersimpan di tabel bisnis; hanya `isf_auth.audit_log` via BFF (best-effort).
4. Akses baca dibatasi **tier PII** (`full` / `supervisor` / `self`) yang ditentukan BFF dari **nama role** session dan ditegakkan di api-python (`hr/access.py`); karyawan di luar visibilitas = 404.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A2["A2 EmployeeFormView / DetailView / ListView / PlacementListView"]
        A4["A4 Ajukan profil (POST/PUT)"]
        A5["A5-A7 Aktivasi · Foto · Penempatan · Grade · Kontrak (tulis langsung)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(hr.employees, tambah/edit)<br/>build_payload whitelist · resolve_branch · audit_hr"]
    end
    subgraph API["api-python"]
        B3["B3 canonicalize + _validate_db (guard)"]
        B4["B4 INSERT otorisasi.submission → PENDING"]
        B5["B5 dispatch_employee (1 transaksi)"]
        B6["B6-B8 service aktivasi · foto · career (1 transaksi per aksi)"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        S[("otorisasi.submission")]
        P[("individu · employee · careerhistory · rankhistory · family · education* · workexperience · organizationexperience · training* · employeeactivehistory · contracthistory")]
    end
    subgraph F1["① SEBELUM APPROVE — tabel personalia belum disentuh"]
        A2 --> A4 --> B1 --> B3 --> B4 --> S
    end
    S --> Q(["Antrian Otorisasi — approver SPVGA (00#cell-b5) → PROCESSING"])
    Q -. BackgroundTask .-> B5
    subgraph F2["② SESUDAH APPROVE — dispatcher"]
        B5 --> P
        B5 --> AU[("UPDATE submission AUTHORIZED, result_entity_id = individuid")]
        B5 -- "gagal" --> PE[("PENDING + dispatch_error")]
    end
    A5 --> B1
    B1 -. "jalur tulis langsung" .-> B6 --> P
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (form, daftar, detail, penempatan) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Ajukan profil karyawan (create / edit) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aktivasi / nonaktivasi | FE → langsung | A2 | [B1](#cell-b1) → [B6](#cell-b6) |
| [A6](#cell-a6) | Unggah & tampil foto | FE → langsung | A2 | B1 → [B7](#cell-b7) |
| [A7](#cell-a7) | Penempatan, grade, kontrak | FE → langsung | A2 | B1 → [B8](#cell-b8) |
| [A8](#cell-a8) | Daftar, filter, detail, kartu | FE | A1 | B1 (GET) → [B10](#cell-b10) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4–A8 | B3 / B6–B8 |
| [B2](#cell-b2) | Model input (`EmployeePayload` & body lain) | SIMPAN/DISPATCH | B1 | B3 |
| [B3](#cell-b3) | Validasi (canonicalize + DB) | SIMPAN & DISPATCH | B2 | B4 |
| [B4](#cell-b4) | Simpan submission, guard & hold | SIMPAN | B3 | 00#cell-b5 → B5 |
| [B5](#cell-b5) | Dispatch / posting (B5.1–B5.8) | DISPATCH | B4 / approve | B9 |
| [B6](#cell-b6) | Aktivasi / nonaktivasi (B6.1–B6.3) | LANGSUNG | B1 | B9 |
| [B7](#cell-b7) | Foto | LANGSUNG | B1 | B9 |
| [B8](#cell-b8) | Penempatan, grade, kontrak (B8.1–B8.3) | LANGSUNG | B1 | B9 |
| [B9](#cell-b9) | Hasil & error | HASIL | B4–B8 | – |
| [B10](#cell-b10) | Query baca (list/detail/lookup/tier PII) | Referensi | A3, A8 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/hr/employees` | `hr-employees` | `EmployeeListView.vue` | `hr.employees` |
| `/hr/employees/new` | `hr-employees-new` | `EmployeeFormView.vue` | `hr.employees` |
| `/hr/employees/:id` | `hr-employees-detail` | `EmployeeDetailView.vue` | `hr.employees` |
| `/hr/employees/:id/edit` | `hr-employees-edit` | `EmployeeFormView.vue` (`isEdit` bila `route.name === 'hr-employees-edit'`) | `hr.employees` |
| `/hr/employees/:id/card` | `hr-employees-card` | `EmployeeCardView.vue` | `hr.employees` |
| `/hr/placements` | `hr-placements` | `PlacementListView.vue` | `hr.placements` |

Rujukan: `web-vue/src/modules/hr/routes.ts:36-71`; sidebar `modules/hr/menu.ts:16-22` (grup "Karyawan"); key terdaftar di `shared/constants/menu-keys.ts:172-173`.

```python
# app/router/guards.ts:25-28 (beforeEach)
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})     # kosmetik; BFF tetap 403 MENU_DENIED
```

Gating tombol memakai `usePermission(menuKey)` (`shared/composables/usePermission.ts:4-14`) yang membaca `auth.menuActions[menuKey]`:

| Elemen UI | Syarat tampil | Rujukan |
|---|---|---|
| Tombol "Tambah Karyawan" | `canAdd` (`tambah`) | `EmployeeListView.vue:75` |
| Ikon Detail | `canDetail` | `EmployeeListView.vue:141-150` |
| Ikon Edit | `canEdit && row.is_active === 'T'` | `EmployeeListView.vue:151-160` |
| Ikon Kartu | `canDetail` | `EmployeeListView.vue:161-170` |
| Tombol Edit (detail) | `emp.canEdit && isActive && profile.access_level === 'full'` (`canEditProfile`) | `EmployeeDetailView.vue:54,134` |
| Tombol Nonaktifkan / Aktifkan | `emp.canEdit && isActive` / `emp.canEdit && !isActive` | `EmployeeDetailView.vue:137,140` |
| Tambah Penempatan (detail) | `plc.canAdd && isActive` | `EmployeeDetailView.vue:224` |
| Edit / Hapus penempatan (detail) | `plc.canEdit` / `plc.canDelete` | `EmployeeDetailView.vue:233,236` |
| Tambah Grade | `emp.canEdit && isActive`; Edit grade `emp.canEdit`; Hapus grade `emp.canDelete` | `EmployeeDetailView.vue:244,253,256` |
| Tambah Kontrak | `emp.canEdit && isActive && profile.employment_status === 'K'` | `EmployeeDetailView.vue:264` |
| Tombol di `PlacementListView` | Tambah `canAdd`; Edit `canEdit`; Hapus `canDelete && !row.is_current` | `PlacementListView.vue:62,118-137` |

Hak per role (seed `infra/db/migrations/seed/seed-menu-hr-employee-career.sql`): `hr.employees` & `hr.placements` penuh (`view,detail,tambah,edit,hapus`) untuk `ADM`, `ADMIN`, `GA`, `SPVGA`;
`hr.employees` hanya `view,detail` untuk `MGR`, `GM`, `DIR`, `STAFF`. Approver: `SPVGA` memegang `hr.approval.employee` (`view`,`edit`) — `seed-menu-hr-otorisasi.sql`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Layar `EmployeeFormView.vue` (tab: Pribadi & Kepegawaian · Keluarga · Pendidikan · Riwayat Kerja & Organisasi · Training & Seminar · Foto — `:31-38`). Komponen: `Input`, `Select`, `DateField`, `SearchSelect`, `AmountInput`, `EmployeeChildRows`, `EmployeePhoto`, `Button`.
Mode edit menolak memuat bila `access_level !== 'full'` ("Anda tidak memiliki akses penuh…") atau `is_active === 'F'` (`:183-190`).

**Data Pribadi / Alamat / Kepegawaian** (`form` reactive `:100-108`; opsi di `types/employee.ts:188-244`)

| Label | v-model | Tipe | Wajib (`*` / `validate()` :221-244) | Komponen | Key payload |
|---|---|---|---|---|---|
| Nama Lengkap | `form.full_name` | string ≤50 | ya | `Input` | `full_name` |
| Inisial (3 huruf) | `form.initial_name` | string ≤3 | ya | `Input` | `initial_name` |
| Jenis Kelamin | `form.gender` | `L`/`P` | tidak | `Select` | `gender` |
| Status Pernikahan | `form.marital` | `TK,K,K0,K1,K2,K3,KN` | tidak | `Select` | `marital` |
| Tempat Lahir | `form.birth_place` | ≤50 | tidak | `Input` | `birth_place` |
| Tanggal Lahir | `form.birth_date` | ISO `YYYY-MM-DD` | tidak | `DateField` | `birth_date` |
| Agama | `form.religion` | 1–6 | tidak | `Select` | `religion` (int) |
| Jumlah Tanggungan | `form.dependent` | number | tidak | `Input type=number` | `dependent` (int) |
| Pendidikan Terakhir | `form.formal_education` | 0–8 | tidak | `Select` | `formal_education` (int) |
| Tipe Identitas | `form.identity_type` | `K,S,F,P` | tidak | `Select` | `identity_type` |
| No. Identitas | `form.identity_number` | ≤30 | tidak | `Input` | `identity_number` |
| No. Rekening | `form.account_no` | ≤20 | tidak | `Input` | `account_no` |
| Telepon | `form.personal_phone` | ≤20 | tidak | `Input` | `personal_phone` |
| HP Pribadi | `form.mobile_personal` | ≤40 | **ya** ("HP pribadi wajib diisi") | `Input` | `mobile_personal` |
| HP Kantor | `form.mobile_corporate` | ≤40 | tidak | `Input` | `mobile_corporate` |
| Email Pribadi / Kantor | `form.personal_email` / `form.corporate_email` | ≤60 | tidak | `Input type=email` | `personal_email` / `corporate_email` |
| Alamat, Kelurahan, Kecamatan, Kota, Kode Pos | `form.address_street/kelurahan/kecamatan/city/postal_code` | ≤200/50/50/50/10 | tidak | `Input` | `address_*` |
| NIP | `form.employee_id` | `^[A-Za-z0-9][A-Za-z0-9_-]{0,19}$` | ya (create); **disabled** saat edit | `Input` (blur → `checkNip`) | `employee_id` |
| Status Karyawan | `form.employment_status` | `T`Tetap `K`Kontrak `M`Magang `S`Staff Ahli | ya | `Select` | `employment_status` |
| Tanggal Masuk | `form.entry_date` | ISO | ya | `DateField` | `entry_date` |
| Bidang Kerja | `form.work_unit_id` | kode | ya — **hanya create** | `SearchSelect` | `work_unit_id` |
| Jabatan | `form.position_id` | kode (opsi = jabatan milik unit terpilih) | ya — **hanya create** | `SearchSelect` | `position_id` |
| Grade Awal | `form.rank` | 0–99 | tidak — hanya create | `Input type=number` | `rank` |
| Tgl Efektif Grade | `form.rank_effective_date` | ISO | tidak — hanya create | `DateField` | `rank_effective_date` |
| Tgl Penempatan | `form.placement_date` | ISO | tidak — hanya create | `DateField` | `placement_date` |
| Atasan | `form.supervisor_id` | NIP | tidak | `SearchSelect remote` | `supervisor_id` |
| ID Absensi | `form.attendance_id` | ≤20 | tidak (blur → `checkAttendance`) | `Input` | `attendance_id` |
| Gaji Pokok (Rp) | `form.basic_salary` | number | ya, `> 0` ("Gaji pokok wajib diisi") | `AmountInput` | `basic_salary` |

Mode edit menampilkan Bidang Kerja/Jabatan dan Grade sebagai teks **terkunci** ("ubah lewat menu Penempatan / Detail → Grade") dan **tidak mengirim** `rank`, `work_unit_id`, `position_id`, `placement_date`, `rank_effective_date` (`buildPayload` :257-260).

**Baris child** (`EmployeeChildRows`, tombol tambah/hapus per baris; batas `:max`; kolom `:47-77`)

| Tab / key payload | Kolom (key → label, `*` wajib) | Maks FE |
|---|---|---|
| Keluarga `families` | `relationship` Hubungan* (1 Suami/Istri,2 Anak,3 Ayah,4 Ibu,5 Kakak,6 Adik) · `family_name` Nama* (≤100) · `gender` · `birth_place` (≤60) · `birth_date` · `education` (0–8) · `work_sector` (≤100) | 20 |
| Pendidikan Formal `formal_educations` | `edu_year` (4 digit) · `institution` (≤100) · `education_level` Jenjang* (0–8) | 20 |
| Pendidikan Non-Formal `nonformal_educations` | `edu_year` · `institution` · `name`* (≤100) | 30 |
| Riwayat Pekerjaan `work_experiences` / Organisasi `organization_experiences` | `year` · `institution`* (≤100) · `position` (≤100) · `job_desk` (≤200) | 30 / 30 |
| Training & Seminar `training_seminars` | `year` · `topic`* (≤100) · `institution` (≤100) · `status` (≤100) | 50 |

Validasi FE tambahan: tahun harus `^[0-9]{4}$`; kolom `required` kosong → "`<label>` wajib diisi (baris N)" (`:234-241`).

**Daftar karyawan** `EmployeeListView.vue`: filter pencarian (NIP/nama, debounce 300 ms via `usePagedList`), Bidang Kerja (`SearchSelect`), Status (`Select` T/K/M/S), Aktif (`T`/`F`), Cabang (hanya bila `auth.user.branch_access === 'all'` dan cabang > 1). Pagination **di atas tabel** (`TablePagination`, default 25/halaman, teks "X–Y dari Z data"). Kolom: NIP, Nama, Bidang Kerja, Jabatan, Grade, Status, Tgl Masuk (`dmy()`), Aktif, Aksi.

**Detail** `EmployeeDetailView.vue`: tab Profil · Karier · Grade · Kontrak · Pelatihan · Prestasi · Riwayat Aktivasi (`:42-50`); modal `PlacementModal`, `GradeModal`, `ContractModal`, `ActivationModal`, `ConfirmDeleteModal` (`:326-332`). Tab Pelatihan/Prestasi memakai menu `hr.trainings`/`hr.achievements` (di luar dokumen ini).
Profil `access_level='limited'` (atasan) menampilkan catatan "Akses terbatas" dan kolom sensitif tidak ada (lihat [B10](#cell-b10)).

> Output: state form di memori; belum ada request tulis.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Semua GET lewat `shared/api/client.ts` (`api.get`, unwrap `data`). Error lookup → toast error (tidak ditelan).

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` Form/List | `GET /api/hr/lookups/work-units` | Opsi Bidang Kerja (`work_unit_id — work_unit_name`) | `useEmployeeLookups.ts:21-31` |
| Ganti Bidang Kerja (create) | `GET /api/hr/lookups/work-unit-positions?work_unit_id=` | Opsi Jabatan milik unit; `position_id` direset | `useEmployeeLookups.ts:33-47`, `EmployeeFormView.vue:125-130` |
| Mount Form (+ tiap ketikan atasan) | `GET /api/hr/lookups/supervisors?search=&exclude_employee_id=` | Opsi Atasan (maks 50) | `useEmployeeLookups.ts:49-67`, `EmployeeFormView.vue:310-314` |
| Blur NIP (create) | `GET /api/hr/employees/check-availability?employee_id=` | `available` → tampil "NIP tersedia/sudah dipakai" | `EmployeeFormView.vue:134-144` |
| Blur ID Absensi | `GET …/check-availability?attendance_id=&exclude_employee_id=` (exclude = NIP sendiri saat edit) | idem | `:145-158` |
| Mount (edit) | `GET /api/hr/employees/{id}` | Isi form dari profil (`fillFromProfile`); wajib `access_level === 'full'` & aktif | `:178-200` |
| Modal Penempatan | `GET /api/hr/lookups/{work-units,work-unit-positions,supervisors}` | pilih karyawan (bila dari daftar penempatan), unit, jabatan | `PlacementModal.vue:33-41` |

<a id="cell-a4"></a>
### Cell A4 · Ajukan profil karyawan (create / edit)

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submit():                                         # EmployeeFormView.vue:264-286
    formError = validate()                            # :221-244
    if formError: toast.error(formError); return
    saving = True
    try:
        payload = buildPayload()                      # :246-262
        if isEdit:   api.put(f'/api/hr/employees/{employeeId}', payload)
        else:        api.post('/api/hr/employees', payload)
        toast.success('Diajukan, menunggu otorisasi SPVGA')   # respons tidak dibaca
        router.push('hr-employees')
    except Exception as e:
        formError = e.message; toast.error(formError)
    finally:
        saving = False

def buildPayload():
    p = {'action': 'edit' if isEdit else 'create', 'employee_id': NIP.strip().upper()}
    for k in SCALAR_TEXT_KEYS: p[k] = orNull(form[k])     # '' → null (juga untuk alamat)
    for k in ('dependent','formal_education','religion'): p[k] = toInt(form[k])
    p['basic_salary'] = form.basic_salary
    if not isEdit:
        for k in ('work_unit_id','position_id','placement_date','rank_effective_date'): p[k] = orNull(form[k])
        p['rank'] = toInt(form.rank)
    p.update(buildChildren())                             # selalu mengirim SEMUA 6 daftar child (id bila baris lama)
    return p
```

Contoh payload **create** (data fiktif; nama field asli):

```json
{
  "action": "create",
  "employee_id": "EMP-2026-001",
  "full_name": "Budi Contoh",
  "initial_name": "BCO",
  "gender": "L",
  "birth_place": "Bandung",
  "birth_date": "1995-04-12",
  "identity_type": "K",
  "identity_number": "3273000000000001",
  "dependent": 1,
  "supervisor_id": "EMP-2020-007",
  "employment_status": "K",
  "entry_date": "2026-12-01",
  "personal_phone": null,
  "mobile_personal": "081200000000",
  "mobile_corporate": null,
  "personal_email": "budi@example.test",
  "corporate_email": null,
  "marital": "K1",
  "address_street": "Jl. Contoh No. 1",
  "address_kelurahan": null, "address_kecamatan": null, "address_city": "Bandung", "address_postal_code": null,
  "account_no": "1234567890",
  "attendance_id": "EMP2026001",
  "formal_education": 5,
  "religion": 1,
  "basic_salary": 6500000,
  "work_unit_id": "IT",
  "position_id": "STAFF",
  "placement_date": "2026-12-01",
  "rank": 3,
  "rank_effective_date": "2026-12-01",
  "families": [ { "relationship": 1, "family_name": "Siti Contoh", "gender": "P", "birth_date": "1996-02-02", "education": 5 } ],
  "formal_educations": [ { "edu_year": "2017", "institution": "Univ. Contoh", "education_level": 5 } ],
  "nonformal_educations": [], "work_experiences": [], "organization_experiences": [], "training_seminars": []
}
```

Contoh payload **edit** (`PUT /api/hr/employees/EMP-2026-001`): sama, tetapi `action:"edit"`, tanpa `work_unit_id/position_id/placement_date/rank/rank_effective_date`, dan baris child lama membawa `"id": <int>` (baris tanpa `id` = baru).

Respons sukses (diunwrap): `{ "submission_id": 1234, "status": "PENDING", "transaction_id": null, "bypassed_auth": false }` — BFF meneruskan apa adanya (`relay`); FE tidak membacanya.

| HTTP / kode | Sumber | Tampilan FE |
|---|---|---|
| 401 `UNAUTHORIZED` | BFF `current_user_id_or_401` | `unauthorizedHandler` → login |
| 403 `MENU_DENIED` | `require_menu('hr.employees', 'tambah'\|'edit')` | toast + `formError` (banner merah) |
| 403 `BRANCH_DENIED` | `resolve_branch` | idem |
| 404 `NOT_FOUND` | pra-cek `PUT` (karyawan tidak ada / lintas cabang) atau guard edit | idem |
| 409 `DUPLICATE` / `PENDING_SUBMISSION` / `EMPLOYEE_INACTIVE` | guard api-python ([B3](#cell-b3), [B4](#cell-b4)) | idem |
| 422 `VALIDATION_ERROR` | BFF `build_payload` ("Data '<kind>' tidak valid") atau guard "Payload karyawan tidak valid — …" | idem |

`saving` mengunci tombol (`:disabled="saving"`, label "Mengajukan..."), direset di `finally`.

> Output: 1 baris `otorisasi.submission` (lihat [B4](#cell-b4)) berstatus `PENDING`; tabel `personalia.*` **belum** tersentuh.

<a id="cell-a5"></a>
### Cell A5 · Aktivasi / nonaktivasi

> 🧭 Tahap: FE → langsung · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1) → [B6](#cell-b6)

`ActivationModal.vue` (dibuka dari tombol di detail). Field: Tanggal Efektif (`DateField`, default hari ini, wajib), Keterangan (`Input`, maxlength 100 saat nonaktif / 200 saat aktif; **wajib** saat nonaktif).

```python
async def save():                                     # ActivationModal.vue:22-40
    if not effectiveDate: error = 'Tanggal efektif wajib diisi'; return
    if isDeactivate and not description.strip(): error = 'Keterangan nonaktif wajib diisi'; return
    loading = True
    try:
        api.post(f'/api/hr/employees/{employeeId}/{action}',          # action = 'activate' | 'deactivate'
                 {'effective_date': effectiveDate, 'description': description.strip() or None})
        toast.success('Karyawan dinonaktifkan' / 'Karyawan diaktifkan'); emit('saved')   # → reload detail
    except Exception as e: error = e.message; toast.error(error)
    finally: loading = False
```

Payload: `{ "effective_date": "2026-12-07", "description": "Resign" }`. Error khas: 409 `PENDING_SUBMISSION`, `ALREADY_INACTIVE`, `ALREADY_ACTIVE`; 404 bila karyawan di luar scope.

<a id="cell-a6"></a>
### Cell A6 · Unggah & tampil foto

> 🧭 Tahap: FE → langsung · Dari: [A2](#cell-a2) · Lanjut: B1 → [B7](#cell-b7)

Tab "Foto" `EmployeeFormView.vue:351-367` (hanya mode edit; create menampilkan catatan "unggah setelah karyawan dibuat dan disetujui"). Tiga slot: `profile` (Foto Profil), `signature` (Tanda Tangan), `initial_paraf` (Paraf).
Validasi FE `uploadPhoto` (:288-308): tipe `image/jpeg|image/png`, ukuran ≤ 2 MB; `FormData{photo_type, file}` → `api.upload('/api/hr/employees/{id}/photos')` → toast "Foto berhasil diunggah" → `photoVersion++` (refresh `EmployeePhoto`). Unggahan **langsung tersimpan**, tidak lewat otorisasi. Tampil foto: `EmployeePhoto.vue` → `GET /api/hr/employees/{id}/photos/{type}`.

<a id="cell-a7"></a>
### Cell A7 · Penempatan, grade, kontrak

> 🧭 Tahap: FE → langsung · Dari: [A2](#cell-a2) · Lanjut: B1 → [B8](#cell-b8)

| Modal / halaman | Field | Validasi FE | Request |
|---|---|---|---|
| `PlacementModal` (create) | Karyawan (`SearchSelect remote`, hanya bila dibuka dari `PlacementListView`), Bidang Kerja, Jabatan, Tanggal Efektif (`DateField`) | semua wajib | `POST /api/hr/employees/{id}/placements` `{work_unit_id, position_id, effective_date}` (`PlacementModal.vue:51-57`) |
| `PlacementModal` (edit) | Tanggal Efektif | wajib | `PUT /api/hr/placements/{career_history_id}` `{effective_date}` (`:58-60`) |
| Hapus penempatan | `ConfirmDeleteModal` | tombol disembunyikan untuk `is_current` (daftar) | `DELETE /api/hr/placements/{career_history_id}` |
| `GradeModal` (create) | Grade (`Input number`), Tanggal Efektif | integer 0–99 ("Grade harus bilangan bulat 0–99") | `POST /api/hr/employees/{id}/grades` `{rank, effective_date}` (`GradeModal.vue:35-40`) |
| `GradeModal` (edit) | Tanggal Efektif | wajib | `PUT /api/hr/grades/{rank_history_id}` `{effective_date}` |
| Hapus grade | `ConfirmDeleteModal` | – | `DELETE /api/hr/grades/{rank_history_id}` |
| `ContractModal` | No. Kontrak (≤100), Mulai, Akhir (`DateField :min=startDate`), Keterangan (≤100) | no/mulai/akhir wajib; akhir ≥ mulai | `POST /api/hr/employees/{id}/contracts` `{contract_no, start_date, end_date, description}` (`ContractModal.vue:31-36`) |

Semua modal: `loading` dikunci, toast sukses, toast+banner error, reset di `finally`; sukses → `emit('saved')` → daftar/detail dimuat ulang. Id baris riwayat berasal dari `career_histories[].id` / `rank_histories[].id` pada profil ([B10](#cell-b10)).

<a id="cell-a8"></a>
### Cell A8 · Daftar, filter, detail, kartu

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Query: [B10](#cell-b10)

| Aksi | Endpoint BFF | Kondisi | Rujukan |
|---|---|---|---|
| Muat daftar karyawan (auto-load saat mount; filter/sort memicu `list.reset()`) | `GET /api/hr/employees?page&page_size&search&work_unit_id&employment_status&is_active&branch` | `hr.employees:view` | `EmployeeListView.vue:30-46` |
| Muat daftar penempatan | `GET /api/hr/placements?page&page_size&search` | `hr.placements:view` | `PlacementListView.vue:27` |
| Detail | `GET /api/hr/employees/{id}` | `view` | `EmployeeDetailView.vue:64-75` |
| Kartu karyawan | `GET /api/hr/employees/{id}` (profil) → cetak | `canDetail` | `EmployeeCardView.vue:27` |
| Kartu pelatihan | `GET …/training-card/export.xlsx` | di luar dokumen ini | `EmployeeDetailView.vue:95-108` |

> Catatan: ini halaman daftar master (bukan laporan) sehingga auto-load pada mount diperkenankan.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN / LANGSUNG · Dari: [A4](#cell-a4)–[A8](#cell-a8) · Lanjut: [B3](#cell-b3) / [B6](#cell-b6)–[B8](#cell-b8)

Prefix router `/api/hr`; `_MENU = 'hr.employees'`, `_PLC = 'hr.placements'`. Semua tulis meneruskan `updated_by = user_id` (dari session) ke api-python; klien tidak bisa menimpanya.

| Method + path (BFF) | Guard `require_menu(key, aksi)` | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /employees` | `hr.employees`, `view` | `read_scope(request)` (tier, viewer, scope cabang); `branch` → `resolve_branch` | `GET /api/hr/employees` | `employees.py:128-151` |
| `GET /employees/check-availability` | `hr.employees`, **`tambah`** | – | `GET …/check-availability` | `:154-163` |
| `GET /employees/{id}` | `view` | `read_scope` | `GET /api/hr/employees/{id}` | `:166-170` |
| `POST /employees` | `tambah` | `resolve_branch(request, None)` | `POST /api/finance/monitoring/authorization/save-and-submit/?user_id=&branch_code=` | `:176-184`, `_submit :107-122` |
| `PUT /employees/{id}` | `edit` | pra-cek `GET detail` (`branch_scope`, `pii_tier:"full"`) → `resolve_branch(request, detail.branch_code)` | idem (save-and-submit) | `:187-208` |
| `POST /employees/{id}/activate` · `/deactivate` | `edit` | `branch_scope` → `scope_branch` | `POST /api/hr/employees/{id}/(de)activate` | `:214-241` |
| `POST /employees/{id}/photos` | `edit` | `branch_scope` | `POST …/photos` (multipart) | `:247-269` |
| `GET /employees/{id}/photos/{type}` | `view` | `read_scope` | `GET …/photos/{type}` (stream) | `:272-289` |
| `GET /placements`, `GET /employees/{id}/placements` | `hr.placements`, `view` | `read_scope` | `GET /api/hr/placements…` | `career.py:61-81` |
| `POST /employees/{id}/placements` | `hr.placements`, `tambah` | `branch_scope` | `POST …/placements` | `career.py:84-90` |
| `PUT /placements/{id}` · `DELETE /placements/{id}` | `hr.placements`, `edit` · `hapus` | `branch_scope` | `PUT/DELETE /api/hr/placements/{id}` | `:93-107` |
| `GET /employees/{id}/grades` · `…/contracts` | `hr.employees`, `view` | `read_scope` | `GET …` | `:113-115,146-148` |
| `POST /employees/{id}/grades` · `…/contracts` | `hr.employees`, **`edit`** | `branch_scope` | `POST …` | `:118-123,151-156` |
| `PUT /grades/{id}` · `DELETE /grades/{id}` | `hr.employees`, `edit` · `hapus` | `branch_scope` | `PUT/DELETE /api/hr/grades/{id}` | `:126-140` |
| `GET /lookups/work-units` · `/work-unit-positions` | login + salah satu menu HR `view` (`hr.employees, hr.placements, hr.trainings, hr.achievements, hr.report.employee-list`) | – | `GET /api/hr/lookups/…` | `lookups.py:12-30` |
| `GET /lookups/supervisors` | login + (`hr.employees` `tambah` **atau** `edit`) | `read_scope` | `GET …/supervisors` | `lookups.py:33-44` |

Hal penting BFF:

```python
# _common.py:90-103 — tier PII dari NAMA role session (fail-closed → 'self')
_FULL_ROLES = {'ADM','ADMIN','GA','SPVGA'}; _SUPERVISOR_ROLES = {'MGR','GM','DIR'}
def pii_tier_for(request):
    roles = {str(r).strip().upper() for r in session.roles}
    if roles & _FULL_ROLES:        return 'full'
    if roles & _SUPERVISOR_ROLES:  return 'supervisor'
    return 'self'

# _common.py:106-112 — read_scope: param baca SELALU dari session (param klien bernama sama diabaikan)
read_scope = {**branch_scope(request), 'pii_tier': pii_tier_for(request), 'viewer_user_id': session_user_id(request)}

# employees.py:78-97 — build_payload: whitelist field (SCALAR_KEYS 32 key + 6 CHILD_KEYS, tiap child dipotong ke kolom yang diizinkan)
def build_payload(raw, action, employee_id):
    if not dict(raw): tolak(422, 'VALIDATION_ERROR', 'Body harus berupa objek JSON')
    payload = {k: raw[k] for k in SCALAR_KEYS if k in raw}
    for kind, allowed in CHILD_KEYS.items():
        if kind in raw and raw[kind] is not None:
            if not list(raw[kind]) or len(raw[kind]) > 100:  tolak(422, f"Data '{kind}' tidak valid")
            payload[kind] = [{k: item[k] for k in allowed if k in item} for item in raw[kind]]   # item non-dict → 422
    payload['action'] = action
    payload['employee_id'] = employee_id if action == 'edit' else raw.get('employee_id')   # edit: dari path
    return payload
```

- `resolve_branch` (lihat [finance/README](../finance/README.md) cell B1): `branch_access='all'` → `requested or primary_branch or '001'`; single → `primary_branch` (403 `BRANCH_DENIED` bila beda). Untuk **create**, `branch_code` submission = cabang user (`requested=None`); untuk **edit** = `branch_code` karyawan hasil pra-cek (single-branch yang menyentuh cabang lain → 403).
- Pra-cek edit memakai `pii_tier:"full"` hard-coded agar HR penuh dapat membaca keberadaan karyawan; hasil detail dibuang kecuali `branch_code` (`employees.py:196-207`).
- Audit (best-effort, tanpa PII): `hr_employee_submitted {menu_key, employee_id, submission_id, action}`, `hr_employee_activated|deactivated`, `hr_employee_photo_uploaded {…photo_type}`, `hr_placement_created|updated|deleted`, `hr_grade_*`, `hr_contract_created` — `_common.py:45-53` menelan kegagalan audit (`logger.warning`).
- Registrasi entity di BFF `finance/monitoring.py`: `_ENTITY_MENU['hr_employee']='hr.employees'` (:37), `_ENTITY_APPROVER_MENU['hr_employee']='hr.approval.employee'` (:71), `_ENTITY_VIEW_NEEDS_WRITE` (:110 → melihat submission sebagai maker butuh `tambah`/`edit`, bukan `view`), `_HR_SAVE_AND_SUBMIT_ONLY` (:396 → `POST /submission/` langsung ditolak `DIRECT_SUBMISSION_DISABLED`).
- Foto: `read_upload(PHOTO_EXT, PHOTO_MAX_BYTES)` di BFF; nama file klien tidak diteruskan (`photo.{ext}`), media type dari ekstensi (`employees.py:255-265`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`EmployeePayload` (`hr/employees/schema.py:167-211`; `extra='ignore'`; semua string di-`strip`, kosong → `None`, karakter kontrol ditolak — `_clean` :52-61). Pesan error dibangun dari `loc + msg` saja (tanpa nilai → tanpa PII, `_fmt_errors` :298-303).

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `action` | `'create'`/`'edit'` | ya | – | Literal |
| `employee_id` | str | ya | – | UPPER; `^[A-Z0-9][A-Z0-9_-]{0,19}$` |
| `full_name` | str ≤50 | create (`CREATE_REQUIRED`) | None | – |
| `initial_name` | str ≤3 | create | None | – |
| `gender` | str ≤1 | tidak | None | `L`/`P` |
| `birth_place` | str ≤50 | tidak | None | – |
| `birth_date`, `entry_date`, `rank_effective_date`, `placement_date` | date | `entry_date` wajib (create) | None | rentang 1900-01-01…2100-12-31 |
| `identity_type` | str ≤1 | tidak | None | `K,S,F,P` |
| `identity_number` | str ≤30 | tidak | None | – |
| `dependent` | int 0–99 | tidak | None | – |
| `supervisor_id`, `attendance_id` | str ≤20 | tidak | None | UPPER; `^[A-Z0-9][A-Z0-9_-]{0,19}$` |
| `employment_status` | str ≤1 | create | None | `T,K,M,S` |
| `rank` | int 0–99 | tidak | None | – |
| `work_unit_id`, `position_id` | str ≤50 | create | None | UPPER |
| `personal_phone` ≤20, `mobile_personal` ≤40 (create wajib), `mobile_corporate` ≤40 | str | – | None | – |
| `personal_email`, `corporate_email` | str ≤60 | tidak | None | regex `[^@\s]+@[^@\s]+\.[^@\s]+` |
| `formal_education` | int 0–8 | tidak | None | – |
| `marital` | str ≤2 | tidak | None | `TK,K,K0,K1,K2,K3,KN` |
| `religion` | int 0–6 | tidak | None | – |
| `address_street` ≤200, `address_kelurahan` ≤50, `address_kecamatan` ≤50, `address_city` ≤50, `address_postal_code` ≤10 | str | tidak | None | – |
| `account_no` | str ≤20 | tidak | None | – |
| `basic_salary` | float | create | None | numerik, finite, `0 ≤ x ≤ 1e12` (`_salary` :281-295) |
| `families` | list[`FamilyIn`] | tidak | None | maks 20 |
| `formal_educations` | list[`FormalEducationIn`] | tidak | None | maks 20 |
| `nonformal_educations` | list[`NonformalEducationIn`] | tidak | None | maks 30 |
| `work_experiences` / `organization_experiences` | list[`WorkExperienceIn`] | tidak | None | maks 30 / 30 |
| `training_seminars` | list[`TrainingSeminarIn`] | tidak | None | maks 50 |

Konstanta: `CREATE_REQUIRED = full_name, initial_name, employment_status, entry_date, work_unit_id, position_id, mobile_personal, basic_salary` (:46-49); `REQUIRED_NOT_NULL` (tak boleh dikosongkan saat edit) = `full_name, initial_name, employment_status, entry_date` (:45); `LOCKED_ON_EDIT = rank, rank_effective_date, work_unit_id, position_id, placement_date` (:44).

Model child (`_Child`: `id: int|None gt=0`, `extra='ignore'`, semua string di-strip):

| Model | Field (wajib `*`) |
|---|---|
| `FamilyIn` | `relationship`* int 1–6 · `family_name`* 1–100 · `gender` L/P · `birth_place` ≤60 · `birth_date` · `education` int 0–8 · `work_sector` ≤100 |
| `FormalEducationIn` | `edu_year` 4 digit · `institution` ≤100 · `education_level`* int 0–8 |
| `NonformalEducationIn` | `edu_year` · `institution` · `name`* 1–100 |
| `WorkExperienceIn` / `OrganizationExperienceIn` | `year` · `institution`* 1–100 · `position` ≤100 · `job_desk` ≤200 |
| `TrainingSeminarIn` | `year` · `topic`* 1–100 · `institution` ≤100 · `status` ≤100 |

Body lain (`schema.py:314-337`, BFF `employees.py:68-77`): `ActivateBody{effective_date: date (1900–2100), description ≤200, updated_by ≤50}`; `DeactivateBody` = idem tetapi `description` **wajib** 1–100 (kolom `employee.nonactivedescription` = varchar(100)). Career (`career/schema.py`): `PlacementCreate{work_unit_id, position_id (1–50), effective_date, updated_by}`, `EffectiveDateBody{effective_date}`, `GradeCreate{rank 0–99, effective_date}`, `ContractCreate{contract_no 1–100, start_date, end_date, description ≤100}`.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) / [B5](#cell-b5) · Gagal: [B9](#cell-b9)

**(a) `canonicalize(payload, branch_code)`** — murni (tanpa DB), dipakai guard **dan** dispatcher (`authorization.py:104-147`):

```python
branch = branch_code.strip().upper()
if not branch or len(branch) > 5: raise ValueError('branch_code tidak valid')
p = parse_payload(payload)                                   # B2; error → ValueError('Payload karyawan tidak valid — loc: msg; …')
canon = {'action': p.action, 'employee_id': p.employee_id}
for key in SCALAR_KEYS:                                      # 32 key, urutan tetap
    if action == 'edit' and key in LOCKED_ON_EDIT: continue  # rank/penempatan diubah lewat endpoint career
    value = getattr(p, key)
    if action == 'create':
        if value is not None: canon[key] = iso(value)        # None dibuang
    elif key in p.model_fields_set:                          # edit = sparse: hanya key yang DIKIRIM
        if value is None and key in REQUIRED_NOT_NULL: raise ValueError(f'{key} tidak boleh dikosongkan')
        canon[key] = iso(value)                              # None eksplisit → akan di-UPDATE menjadi NULL
if action == 'create':
    missing = [k for k in CREATE_REQUIRED if canon.get(k) is None]
    if missing: raise ValueError('Field wajib belum diisi: ' + ', '.join(missing))
if canon.get('supervisor_id') == p.employee_id: raise ValueError('Atasan langsung tidak boleh diri sendiri')
for key in CHILD_KEYS:                                       # 6 daftar child
    items = getattr(p, key)
    if items is None: continue                               # daftar tidak dikirim = tidak disentuh
    if len(items) > MAX_CHILDREN[key]: raise ValueError(f'{key}: maksimal N baris')
    rows = [it.model_dump(mode='json') for it in items]
    if action == 'create': drop id dari semua baris
    else:
        drop id None; if id ganda: raise ValueError(f'{key}: id baris ganda')
    canon[key] = rows
```

**(b) `_validate_db(conn, canon, branch_code)`** (`:152-210`) — referensial + kunci baris; dipanggil di guard (sebelum persist) dan di dispatcher (hitung ulang):

```python
if action == 'create':
    if sql('B3.a', emp_id):  raise 409 DUPLICATE 'NIP sudah digunakan karyawan lain.'
    if not sql('B3.b', work_unit_id, position_id): raise 422 'Kombinasi bidang kerja & jabatan tidak valid atau tidak aktif.'
else:
    row = sql('B3.c', emp_id, branch)                        # FOR UPDATE OF e
    if not row:               raise 404 NOT_FOUND 'Karyawan tidak ditemukan.'
    if row.is_active != 'T':  raise 409 EMPLOYEE_INACTIVE 'Karyawan non-aktif tidak dapat diubah.'
if canon.attendance_id and sql('B3.d', attendance_id, emp_id):
    raise 409 DUPLICATE 'Kode absensi sudah digunakan karyawan lain.'
if canon.supervisor_id:
    sup = sql('B3.e', supervisor_id, branch)
    if not sup or sup.employee_id.upper() == ctx.employee_id.upper():
        raise 422 'Atasan langsung tidak valid (harus karyawan aktif di cabang yang sama).'
    canon.supervisor_id = sup.employee_id                    # kanonisasi huruf sesuai DB
if action == 'edit':
    for kind in CHILD_KEYS if kind in canon:
        owned[kind] = {id | sql('B3.f[kind]', individu_id)}
        for item in canon[kind]: if 'id' in item and item.id not in owned[kind]:
            raise 422 f'{kind}: baris tidak ditemukan pada karyawan ini.'   # anti-IDOR
```

```sql
-- B3.a  authorization.py:158-160
SELECT 1 AS x FROM personalia.employee WHERE upper(employeeid) = $1 LIMIT 1;             -- $1 = payload.employee_id

-- B3.b  authorization.py:162-168  (kombinasi unit-jabatan terdaftar & kedua master aktif)
SELECT 1 AS x FROM personalia.workunitposition wup
JOIN personalia.workunit w ON w.workunitid = wup.workunitid
JOIN personalia.position p ON p.positionid = wup.positionid
WHERE wup.workunitid = $1 AND wup.positionid = $2 AND w.status = 'A' AND p.status = 'A';

-- B3.c  authorization.py:171-176  (edit: karyawan + scope cabang + kunci baris)
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE upper(e.employeeid) = $1 AND i.branchcode = $2 FOR UPDATE OF e;                    -- $2 = branch_code submission

-- B3.d  authorization.py:183-187
SELECT 1 AS x FROM personalia.employee WHERE upper(attendanceid) = $1 AND upper(employeeid) <> $2 LIMIT 1;

-- B3.e  authorization.py:190-195
SELECT s.employeeid AS employee_id FROM personalia.employee s
JOIN personalia.individu si ON si.individuid = s.individuid
WHERE upper(s.employeeid) = $1 AND s.isactive = 'T' AND si.branchcode = $2;

-- B3.f  authorization.py:57-72  (kepemilikan baris child; diskriminator konstan)
SELECT familyid AS id FROM personalia.family WHERE individuid = $1;
SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'F';   -- formal_educations
SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'N';   -- nonformal_educations
SELECT workexperienceid AS id FROM personalia.workexperience WHERE individuid = $1;
SELECT organizationexperienceid AS id FROM personalia.organizationexperience WHERE individuid = $1;
SELECT trainingid AS id FROM personalia.training WHERE individuid = $1 AND trainingtype = 'S';       -- training_seminars
```

Hal yang **tidak** divalidasi: siklus atasan lebih dari 1 tingkat (hanya "bukan diri sendiri"); keunikan `identity_number`/`account_no`; konsistensi `employment_status` dengan riwayat kontrak; panjang sudah dijaga pydantic (sesuai kolom `varchar`).

<a id="cell-b4"></a>
### Cell B4 · Simpan submission, guard & hold

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: approve → [00#cell-b5](../finance/00-authorization.md#cell-b5); dispatch → [B5](#cell-b5) · Mekanisme umum [00#cell-b3](../finance/00-authorization.md#cell-b3)

`save_and_submit` (`finance/monitoring/authorization/service.py:587-599`) memanggil `_submit_guard('hr_employee', …)` → `employee_submit_guard` (`_HOLD_GUARD_PROVIDERS['hr_employee']` :118) **sebelum** payload dipersist:

```python
@asynccontextmanager
async def employee_submit_guard(payload, branch_code, exclude_submission_id=None):     # authorization.py:236-261
    try: canon = canonicalize(payload, branch_code)                                    # B3(a)
    except Exception as e: raise EmployeeGuardError(422, 'VALIDATION_ERROR', safe_error(e))
    async with transaction() as conn:                                                  # transaksi DB tetap TERBUKA selama blok `yield`
        sql('B4.a', lock_key(canon.employee_id))                                       # advisory xact lock per NIP
        if sql('B4.b', employee_id, exclude_submission_id):
            raise EmployeeGuardError(409, 'PENDING_SUBMISSION', 'Karyawan ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
        try: _validate_db(conn, canon, branch_code)                                    # B3(b); EmployeeValidationError → status/kode asli
        except Exception: raise EmployeeGuardError(422 'VALIDATION_ERROR', safe_error(e))
        payload.clear(); payload.update(canon)                                         # GANTI isi payload dengan payload kanonik
        yield                                                                          # → INSERT submission + keputusan (di koneksi lain)
```

```python
# service.py:587-599 + 540-584 (ringkas) — entity hr_employee
config = sql(get_entity_config)                    # otorisasi.entity_config; hr_employee terdaftar (module 'hr', level_required 1)
nilai_limit = get_user_limit_for_entity(...)       # ENTITY_TRANSACTION_CODE tidak memuat hr_employee → 0.0
async with _submit_guard(...):                     # di atas
    sub_id = sql('B4.c')                           # INSERT submission (status default DRAFT)
    # _decide_and_finalize: bypassed = nilai_limit > 0 and ... and entity_type not in HOLD_GUARDED_ENTITIES  → SELALU False
    repo.submit_submission(sub_id)                 # B4.d: DRAFT → PENDING
```

```sql
-- B4.a  authorization.py:246
SELECT pg_advisory_xact_lock(hashtext($1));                       -- $1 = 'hr_employee:' || UPPER(NIP)

-- B4.b  authorization.py:213-222 (_pending_submission)
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1                                          -- 'hr_employee'
  AND s.status = ANY(CAST($2 AS TEXT[]))                          -- ['PENDING','PROCESSING']
  AND upper(s.payload->>'employee_id') = $3                       -- UPPER(NIP)
  [AND s.id <> $4]                                                -- exclude_submission_id (revisi)
LIMIT 1;

-- B4.c  authorization/repo.py:9-23
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5) RETURNING id;
-- $1 'hr_employee' · $2 'hr' (dari BFF _MODULE) · $3 branch_code (BFF resolve_branch) · $4 json.dumps(payload KANONIK) · $5 user_id session

-- B4.d  authorization/repo.py:67-78 (submit_submission, payload=None → tanpa menimpa payload)
UPDATE otorisasi.submission SET status = 'PENDING', level_current = 1, submitted_at = NOW(), updated_at = NOW()
WHERE id = $1 AND status IN ('DRAFT', 'REJECTED') RETURNING id;
```

Catatan konkurensi: INSERT & UPDATE submission memakai koneksi pool lain dan ter-commit **sebelum** guard keluar; karena advisory lock + `FOR UPDATE OF e` (jalur edit) dipegang sampai blok selesai, submit kedua untuk NIP yang sama menunggu lalu melihat baris PENDING → 409. Guard yang sama dipasang di jalur submit DRAFT dan revisi REJECTED (`service.py:161,597,617`), tetapi FE HR tidak punya jalur tersebut (selalu POST save-and-submit baru).
Approve (cek maker≠checker, level, `PROCESSING`, BackgroundTask): [00#cell-b5](../finance/00-authorization.md#cell-b5); approver harus memegang `hr.approval.employee:edit` (BFF `_ENTITY_APPROVER_MENU`). Dispatcher dipanggil dengan `user_id = submitted_by`, `branch_code = submission.branch_code` — `dispatch_employee` **membuang** `user_id` (`authorization.py:268`).

> Output: 1 baris `otorisasi.submission` (`entity_type='hr_employee'`, status `PENDING`, `payload` = kanonik). Registrasi dispatcher: `service.py:87-88` (`register_dispatcher('hr_employee', dispatch_employee)`).

<a id="cell-b5"></a>
### Cell B5 · Dispatch / posting (`dispatch_employee`)

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4) / approve · Sub: B5.1 → B5.8 · Lanjut: [B9](#cell-b9) · Mekanisme dispatcher umum: [00#cell-b6](../finance/00-authorization.md#cell-b6)

Batas transaksi: satu `async with transaction() as conn:` (`authorization.py:271`) → rollback otomatis bila exception. Lock: `pg_advisory_xact_lock(hashtext('hr_employee:NIP'))` (:272), lalu `_validate_db` (jalur edit memakai `FOR UPDATE OF e`), dan `next_id()` memegang advisory lock per tabel. Idempotensi: dijaga klaim `dispatch_started_at` di otorisasi (00); fungsi ini sendiri tidak idempoten (NIP duplikat → 409 saat diulang, sehingga create tidak bisa terposting ganda).

```python
async def dispatch_employee(payload, user_id, branch_code) -> int:            # authorization.py:266-276
    canon = canonicalize(dict(payload), branch_code)                           # B3(a) dihitung ULANG
    async with transaction() as conn:
        sql('B5.0', lock_key(NIP))                                             # advisory xact lock (sama dengan guard)
        ctx = _validate_db(conn, canon, branch_code)                           # B3(b) dihitung ULANG
        if canon.action == 'create': return _create(conn, canon, branch)       # B5.1–B5.7
        return _edit(conn, canon, ctx)                                         # B5.8
    # return individuid → submission.result_entity_id
```

Generator ID `next_id(conn, alias)` (`hr/ids.py:55-62`): `pg_advisory_xact_lock(key)` → `MAX(pk)` → `nextval(seq)`; bila `nextval <= MAX` maka `setval(seq, MAX+1)`. `personalia.id_gen` **tidak** dipakai.

| alias | tabel (PK) | sequence | kunci advisory |
|---|---|---|---|
| `individu` | `personalia.individu (individuid)` | `personalia.seq_individu` | 8005000 |
| `careerhistory` | `careerhistory (careerhistoryid)` | `seq_careerhistory` | 8005001 |
| `rankhistory` | `rankhistory (rankhistoryid)` | `seq_rankhistory` | 8005002 |
| `employeeactivehistory` | `(historyid)` | `seq_employeeactivehistory` | 8005003 |
| `family` | `(familyid)` | `seq_family` | 8005004 |
| `education` | `(educationid)` | `seq_education` | 8005005 |
| `workexperience` | `(workexperienceid)` | `seq_workexperience` | 8005006 |
| `organizationexperience` | `(organizationexperienceid)` | `seq_organizationexperience` | 8005007 |
| `training` | `(trainingid)` | `seq_training` | 8005008 |

```sql
-- next_id (ids.py:55-62)
SELECT pg_advisory_xact_lock($1);                       -- $1 = _lock_key(alias)
SELECT COALESCE(MAX(<pk>), 0) FROM <tabel>;             -- tabel/pk = whitelist konstan
SELECT nextval($1);                                     -- $1 = nama sequence
SELECT setval($1, $2, true);                            -- hanya bila nextval <= MAX → $2 = MAX+1
```

<a id="cell-b5-1"></a>
#### B5.1 · `personalia.individu` (create)

```python
individu_id = next_id(conn, 'individu')                                # authorization.py:286
sql('B5.1')                                                            # :290-294
```

```sql
-- B5.1  authorization.py:290-294 — 25 kolom: 3 tetap + 22 dari _INDIVIDU_COLS (urutan dict)
INSERT INTO personalia.individu (individuid, branchcode, individustatus,
    individuname, initialname, gender, birthplace, birthdate, identitytype, identitynumber, dependent,
    phonenumber, mobilenumberpersonal, mobilenumbercorporate, emailpersonal, emailcorporate,
    formaleducation, marital, religion, addressstreet, addresskelurahan, addresskecamatan, addresscity,
    addresspostalcode, accountno)
VALUES ($1, $2, $3, $4, $5, …, $25);
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `individuid` | `next_id('individu')` | sequence + MAX |
| `branchcode` | `branch_code.strip().upper()` | submission.branch_code (BFF `resolve_branch`) |
| `individustatus` | `'A'` | konstanta |
| `individuname` | `full_name` | payload |
| `initialname` | `initial_name` | payload |
| `gender`, `birthplace`, `identitytype`, `identitynumber`, `dependent` | `gender`, `birth_place`, `identity_type`, `identity_number`, `dependent` | payload (None bila tak dikirim) |
| `birthdate` | `datetime(birth_date, 00:00)` (`_val`) | payload |
| `phonenumber` | `personal_phone` | payload |
| `mobilenumberpersonal`, `mobilenumbercorporate` | `mobile_personal`, `mobile_corporate` | payload |
| `emailpersonal`, `emailcorporate` | `personal_email`, `corporate_email` | payload |
| `formaleducation`, `marital`, `religion` | `formal_education`, `marital`, `religion` | payload |
| `addressstreet`, `addresskelurahan`, `addresskecamatan`, `addresscity`, `addresspostalcode` | `address_street`, `address_kelurahan`, `address_kecamatan`, `address_city`, `address_postal_code` | payload |
| `accountno` | `account_no` | payload |
| (tidak diisi) | `individuno`, `individutype`, `addressstate`, `addresssubdistrict`, `photo1..3` | NULL — kolom legacy / foto (foto lewat [B7](#cell-b7)) |

<a id="cell-b5-2"></a>
#### B5.2 · `personalia.employee` (create)

```sql
-- B5.2  authorization.py:295-302
INSERT INTO personalia.employee (employeeid, individuid, workunitid, positionid, rank, isactive,
    supervisorid, employeestatus, employeeentrydate, basicsalary, attendanceid)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `employeeid` | `canon.employee_id` (UPPER) | payload |
| `individuid` | id dari B5.1 | sequence |
| `workunitid`, `positionid` | `canon.work_unit_id`, `canon.position_id` | payload (sudah lolos B3.b) |
| `rank` | `canon.get('rank')` | payload (boleh NULL) |
| `isactive` | `'T'` | konstanta |
| `supervisorid` | `canon.get('supervisor_id')` (dikanonisasi B3.e) | payload |
| `employeestatus` | `canon.employment_status` | payload |
| `employeeentrydate` | `datetime(entry_date)` | payload |
| `basicsalary` | `canon.basic_salary` | payload |
| `attendanceid` | `canon.get('attendance_id')` | payload |
| (tidak diisi) | `careerhistoryid`, `rankhistoryid` (diisi B5.5), `salaryhistoryid`, `performanceappraisalid`, `targetachievementid`, `edpid`, `nonactive*` | NULL — pointer modul lain / diisi kemudian |

<a id="cell-b5-3"></a>
#### B5.3 · `personalia.careerhistory` (create)

```sql
-- B5.3  authorization.py:303-309
INSERT INTO personalia.careerhistory (careerhistoryid, employeeid, workunitid, positionid, effectivedate)
VALUES ($1, $2, $3, $4, $5);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `careerhistoryid` | `next_id('careerhistory')` | sequence + MAX |
| `employeeid` | NIP | payload |
| `workunitid`, `positionid` | idem B5.2 | payload |
| `effectivedate` | `datetime(placement_date or entry_date)` | payload (`placement_date` default = `entry_date`) |

<a id="cell-b5-4"></a>
#### B5.4 · `personalia.rankhistory` (create, hanya bila `rank` diisi)

```python
rank_id = None
if canon.get('rank') is not None:                                          # :310-317
    rank_id = next_id(conn, 'rankhistory'); sql('B5.4')
```

```sql
-- B5.4  authorization.py:313-317
INSERT INTO personalia.rankhistory (rankhistoryid, employeeid, rank, rankeffectivedate) VALUES ($1, $2, $3, $4);
-- $1 next_id('rankhistory') · $2 NIP · $3 canon.rank · $4 datetime(rank_effective_date or entry_date)
```

<a id="cell-b5-5"></a>
#### B5.5 · UPDATE pointer `employee` (create)

```sql
-- B5.5  authorization.py:318-321
UPDATE personalia.employee SET careerhistoryid = $1, rankhistoryid = $2 WHERE employeeid = $3;
-- $1 id B5.3 · $2 id B5.4 (NULL bila rank kosong) · $3 NIP
```

<a id="cell-b5-6"></a>
#### B5.6 · Baris child — INSERT (create) / insert-update-delete (edit)

`_CHILD_WRITERS` (`authorization.py:495-510`), selalu dibatasi `individuid`. Create: setiap item → `insert`. Edit: item ber-`id` → `update`, tanpa `id` → `insert`, lalu **hapus** id milik karyawan yang tidak ada di daftar (`gone = owned − keep`, :353-355).

```sql
-- families — insert :361-367 · update :370-376 · delete :379-383
INSERT INTO personalia.family (familyid, individuid, gender, familyname, birthdate, birthplace, relationships, education, worksector)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9);
UPDATE personalia.family SET gender = $1, familyname = $2, birthdate = $3, birthplace = $4,
       relationships = $5, education = $6, worksector = $7 WHERE familyid = $8 AND individuid = $9;
DELETE FROM personalia.family WHERE familyid = ANY(CAST($1 AS INTEGER[])) AND individuid = $2;

-- formal_educations (etype 'F', child formaleducation) & nonformal_educations (etype 'N', child nonformaleducation) — :386-426
INSERT INTO personalia.education (educationid, individuid, eduyear, eduinstitution, educationtype) VALUES ($1, $2, $3, $4, $5);
INSERT INTO personalia.formaleducation (educationid, educationname) VALUES ($1, $2)                 -- educationname = education_level (int)
    ON CONFLICT (educationid) DO UPDATE SET educationname = EXCLUDED.educationname;
INSERT INTO personalia.nonformaleducation (educationid, educationname) VALUES ($1, $2)              -- educationname = name (varchar 100)
    ON CONFLICT (educationid) DO UPDATE SET educationname = EXCLUDED.educationname;
UPDATE personalia.education SET eduyear = $1, eduinstitution = $2
    WHERE educationid = $3 AND individuid = $4 AND educationtype = $5;                              -- lalu upsert child di atas
DELETE FROM personalia.<formaleducation|nonformaleducation> WHERE educationid IN
    (SELECT educationid FROM personalia.education WHERE individuid = $2 AND educationtype = $3
       AND educationid = ANY(CAST($1 AS INTEGER[])));                                               -- child dihapus DULU
DELETE FROM personalia.education WHERE individuid = $2 AND educationtype = $3
    AND educationid = ANY(CAST($1 AS INTEGER[]));

-- work_experiences / organization_experiences — _simple_writers :429-454
INSERT INTO personalia.workexperience (workexperienceid, individuid, workyear, workinstitution, workposition, workjobdesk)
VALUES ($1, $2, $3, $4, $5, $6);
INSERT INTO personalia.organizationexperience (organizationexperienceid, individuid, orgyear, orginstitution, orgposition, orgjobdesk)
VALUES ($1, $2, $3, $4, $5, $6);
UPDATE personalia.<tabel> SET <4 kolom> = $1..$4 WHERE <pk> = $5 AND individuid = $6;
DELETE FROM personalia.<tabel> WHERE <pk> = ANY(CAST($1 AS INTEGER[])) AND individuid = $2;

-- training_seminars — :457-492
INSERT INTO personalia.training (trainingid, individuid, materi, institution, trainingtype) VALUES ($1, $2, $3, $4, 'S');
INSERT INTO personalia.trainingseminar (trainingid, status, year) VALUES ($1, $2, $3)
    ON CONFLICT (trainingid) DO UPDATE SET status = EXCLUDED.status, year = EXCLUDED.year;
UPDATE personalia.training SET materi = $1, institution = $2
    WHERE trainingid = $3 AND individuid = $4 AND trainingtype = 'S';                               -- lalu upsert trainingseminar
DELETE FROM personalia.trainingseminar WHERE trainingid IN (SELECT trainingid FROM personalia.training
    WHERE individuid = $2 AND trainingtype = 'S' AND trainingid = ANY(CAST($1 AS INTEGER[])));
DELETE FROM personalia.training WHERE individuid = $2 AND trainingtype = 'S' AND trainingid = ANY(CAST($1 AS INTEGER[]));
```

| Tabel | Kolom → sumber (key payload item) |
|---|---|
| `family` | `familyid`=`next_id('family')`; `individuid`=B5.1; `gender`=`gender`; `familyname`=`family_name`; `birthdate`=`birth_date`; `birthplace`=`birth_place`; `relationships`=`relationship`; `education`=`education`; `worksector`=`work_sector` |
| `education` | `educationid`=`next_id('education')`; `eduyear`=`edu_year`; `eduinstitution`=`institution`; `educationtype`=`'F'`/`'N'` (konstanta) |
| `formaleducation` | `educationid` (= id `education`); `educationname`=`education_level` |
| `nonformaleducation` | `educationid`; `educationname`=`name` |
| `workexperience` | `workyear`=`year`; `workinstitution`=`institution`; `workposition`=`position`; `workjobdesk`=`job_desk` |
| `organizationexperience` | `orgyear`=`year`; `orginstitution`=`institution`; `orgposition`=`position`; `orgjobdesk`=`job_desk` |
| `training` | `materi`=`topic`; `institution`=`institution`; `trainingtype`=`'S'` |
| `trainingseminar` | `trainingid` (= id `training`); `status`=`status`; `year`=`year` |

Upsert child (`ON CONFLICT … DO UPDATE`) dipakai karena id baru dari `next_id` bisa bertabrakan dengan baris yatim legacy di tabel child (komentar kode :389, `:457`).

<a id="cell-b5-7"></a>
#### B5.7 · Return create

`return int(individu_id)` → `otorisasi.submission.result_entity_id` = **`individuid`** (bukan NIP). Tidak ada penulisan `salaryhistory`/gaji histori, absensi, kuota cuti, atau `appadmin` user login dalam create (pemetaan login↔karyawan `personalia.logincorporate` diurus modul `appadmin/users`).

<a id="cell-b5-8"></a>
#### B5.8 · Edit — UPDATE sparse `individu` & `employee`

```python
async def _edit(conn, canon, ctx):                                         # authorization.py:328-356
    for cols, table, key_col, key in ((_INDIVIDU_COLS,'personalia.individu','individuid',individu_id),
                                      (_EMPLOYEE_COLS,'personalia.employee','employeeid',emp_id)):
        keys = [k for k in cols if k in canon]                             # hanya key yang dikirim (termasuk yang bernilai None)
        if not keys: continue
        sql('B5.8', table, keys)
    for kind in CHILD_KEYS if kind in canon:                               # B5.6: update / insert / delete (omission = hapus)
        ...
    return individu_id
```

```sql
-- B5.8  authorization.py:337-340 — kolom di-SET dinamis dari whitelist konstan
UPDATE personalia.individu SET <kolom_db> = $1, … WHERE individuid = $N;
UPDATE personalia.employee SET <kolom_db> = $1, … WHERE employeeid = $N;
```

`_EMPLOYEE_COLS` (kolom `employee` yang bisa diubah via edit): `supervisor_id→supervisorid`, `employment_status→employeestatus`, `entry_date→employeeentrydate`, `basic_salary→basicsalary`, `attendance_id→attendanceid`. Semua `_INDIVIDU_COLS` (22 kolom, tabel B5.1) bisa diubah. **Tidak** diubah oleh edit: `branchcode`, `individustatus`, `workunitid`, `positionid`, `rank`, pointer riwayat, foto.

> Output create: 1× `individu`, 1× `employee`, 1× `careerhistory`, 0–1× `rankhistory`, 1× UPDATE `employee`, + N baris child. Output edit: 0–2× UPDATE (`individu`,`employee`) + INSERT/UPDATE/DELETE child.

<a id="cell-b6"></a>
### Cell B6 · Aktivasi / nonaktivasi (tulis langsung)

> 🧭 Tahap: LANGSUNG · Dari: [B1](#cell-b1) · Lanjut: [B9](#cell-b9)

Router: `POST /hr/employees/{id}/activate|deactivate` (`router.py:63-72`) → `require_actor(body.updated_by)` (400 bila kosong) → service. Tidak ada submission; satu transaksi per aksi.

```python
async def _lock_employee(conn, employee_id, scope_branch):                       # service.py:257-272
    sql('B6.0', lock_key(employee_id))                                           # advisory lock yang SAMA dengan guard hr_employee
    row = sql('B6.1', employee_id, scope_branch)                                 # FOR UPDATE OF e (+ filter cabang bila single) → 404
    assert_no_pending_submission(conn, row.employee_id)                          # 409 PENDING_SUBMISSION
    return row

async def deactivate(employee_id, body, scope_branch):                           # :279-296
    async with transaction() as conn:
        row = _lock_employee(...)
        if row.is_active != 'T': raise 409 ALREADY_INACTIVE 'Karyawan sudah non-aktif.'
        sql('B6.2', effective_date, description, NIP)                            # UPDATE employee
        individu_off = not _individu_in_external_use(conn, row.individu_id, NIP) # B6.4 (3 SELECT)
        if individu_off: sql('B6.3', individu_id)                                # individustatus = 'N'
        _history(conn, NIP, 'F', description, effective_date)                    # B6.5
    return {employee_id, is_active:'F', individu_deactivated: individu_off}

async def activate(employee_id, body, scope_branch):                             # :299-313
    async with transaction() as conn:
        row = _lock_employee(...)
        if row.is_active == 'T': raise 409 ALREADY_ACTIVE 'Karyawan sudah aktif.'
        sql('B6.6', NIP); sql('B6.7', individu_id)                               # individustatus = 'A' (selalu)
        _history(conn, NIP, 'T', description, effective_date)
```

```sql
-- B6.0  service.py:258
SELECT pg_advisory_xact_lock(hashtext($1));                                      -- 'hr_employee:' || UPPER(NIP)

-- B6.1  service.py:259-265
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF e;

-- B6.2  service.py:285-288  (nonaktif)
UPDATE personalia.employee SET isactive = 'F', nonactivedate = $1, nonactivedescription = $2 WHERE employeeid = $3;
-- $1 datetime(effective_date) · $2 description (wajib, ≤100) · $3 NIP

-- B6.3  service.py:291-294
UPDATE personalia.individu SET individustatus = 'N' WHERE individuid = $1;       -- hanya bila individu_off

-- B6.4  service.py:246-252 — individu masih dipakai peran lain?
SELECT 1 AS x FROM personalia.regionrepresentation WHERE individuid = $1 LIMIT 1;
SELECT 1 AS x FROM personalia.externalcontact WHERE individuid = $1 LIMIT 1;
SELECT 1 AS x FROM fund.marketer WHERE employeeid = $1 AND status = 'A' LIMIT 1;

-- B6.5  service.py:316-322  (_history)
INSERT INTO personalia.employeeactivehistory (historyid, employeeid, activestatus, description, changedate)
VALUES ($1, $2, $3, $4, $5);
-- $1 next_id('employeeactivehistory') · $2 NIP · $3 'F' | 'T' · $4 description · $5 datetime(effective_date)

-- B6.6  service.py:306-309  (aktif kembali)
UPDATE personalia.employee SET isactive = 'T', nonactivedate = NULL, nonactivedescription = NULL WHERE employeeid = $1;
-- B6.7  service.py:310
UPDATE personalia.individu SET individustatus = 'A' WHERE individuid = $1;
```

| Tabel | Kolom → sumber |
|---|---|
| `employee` | `isactive` = `'F'`/`'T'` (konstanta); `nonactivedate` = `effective_date` / NULL; `nonactivedescription` = `description` / NULL |
| `individu` | `individustatus` = `'N'` (bila tak dipakai peran lain) / `'A'` |
| `employeeactivehistory` | `historyid`=`next_id`; `employeeid`=NIP; `activestatus`=`'F'`/`'T'`; `description`=`description` (≤200); `changedate`=`effective_date` |

`updated_by` hanya divalidasi (`require_actor`) — **tidak** ditulis ke tabel mana pun.

<a id="cell-b7"></a>
### Cell B7 · Foto (tulis langsung)

> 🧭 Tahap: LANGSUNG · Dari: [B1](#cell-b1) · Lanjut: [B9](#cell-b9)

`POST /hr/employees/{id}/photos` (`router.py:75-85`) → `read_image_upload` (ekstensi `jpg/jpeg/png`; stream ≤ 2 MB; magic bytes JPEG/PNG harus cocok ekstensi — `service.py:341-360`) → `upload_photo` (:374-418).

```python
PHOTO_TYPES = {'profile':'photo1','signature':'photo2','initial_paraf':'photo3'}          # service.py:25
async def upload_photo(employee_id, photo_type, data, ext, scope_branch):
    column = PHOTO_TYPES.get(photo_type)  or raise 422 'photo_type harus profile, signature, atau initial_paraf.'
    base = photo_dir()                    # settings.jobdesk_repo_dir/employee-photos; kosong → 503 STORAGE_UNAVAILABLE
    try:
        async with transaction() as conn:
            row = sql('B7.a', employee_id, scope_branch)                    # FOR UPDATE OF e (+ cabang) → 404
            new_name = f'{NIP}_{photo_type}_{uuid4().hex}.{ext}'
            base.mkdir(); (base/new_name).write_bytes(data)                 # file ditulis SEBELUM UPDATE
            sql('B7.b', new_name, row.individu_id)
    except Exception:
        _unlink(new_name); raise                                            # DB gagal → hapus file yatim
    if old_name and old_name != new_name: _unlink(old_name)                 # hapus foto lama SETELAH commit
```

```sql
-- B7.a  service.py:386-392  (column = whitelist konstan photo1|photo2|photo3)
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, i.<column> AS old_photo
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF e;
-- B7.b  service.py:408-410
UPDATE personalia.individu SET <photo1|photo2|photo3> = $1 WHERE individuid = $2;       -- $1 = nama file di disk
```

Baca foto (`get_photo` :429-): tier PII dihitung via `employee_level`; `signature` & `initial_paraf` hanya `full`/`owner` (selain itu 403 `FORBIDDEN` "Anda tidak berwenang melihat berkas ini."); nama file wajib cocok regex `^[A-Za-z0-9_-]{1,20}_(profile|signature|initial_paraf)_[0-9a-f]{32}\.(jpg|png)$` dan `resolve()` harus di bawah `photo_dir()`; respons `Cache-Control: private, no-store`, `nosniff`.
Tidak ada pemeriksaan `PENDING_SUBMISSION` atau `is_active` pada unggah foto.

<a id="cell-b8"></a>
### Cell B8 · Penempatan, grade, kontrak (tulis langsung)

> 🧭 Tahap: LANGSUNG · Dari: [B1](#cell-b1) · Lanjut: [B9](#cell-b9)

Helper `lock_employee(conn, employee_id, scope_branch, require_active=True)` (`hr/common.py:29-49`) — **tidak** memakai advisory lock `hr_employee:*` dan **tidak** memeriksa submission tertunda:

```sql
-- B8.0  common.py:32-40
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active, e.employeestatus AS employment_status,
       e.careerhistoryid AS career_history_id, e.workunitid AS work_unit_id, e.positionid AS position_id,
       e.rankhistoryid AS rank_history_id, e.rank AS rank
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1 [AND i.branchcode = $2] FOR UPDATE OF e;
-- 404 'Karyawan tidak ditemukan.'; require_active & is_active != 'T' → 409 EMPLOYEE_INACTIVE 'Karyawan tidak aktif.'
```

<a id="cell-b8-1"></a>
#### B8.1 · Penempatan (`careerhistory`)

```python
async def create_placement(employee_id, body, scope_branch):                     # career/service.py:93-123
    wu, pos = body.work_unit_id.upper(), body.position_id.upper()
    async with transaction() as conn:
        emp = lock_employee(conn, employee_id, scope_branch)                     # B8.0 (aktif wajib)
        if not sql('B8.1a', wu, pos): raise 422 'Kombinasi unit kerja dan jabatan tidak terdaftar.'   # TANPA cek status aktif
        if emp.work_unit_id == wu and emp.position_id == pos: raise 409 PLACEMENT_UNCHANGED 'Jabatan Dan Unit Kerja Tidak Berubah'
        last = sql('B8.1b', NIP)
        if last and eff <= last.last_date: raise 422 'Tanggal efektif harus lebih baru dari penempatan terakhir.'
        new_id = next_id(conn, 'careerhistory'); sql('B8.1c'); sql('B8.1d')
async def update_placement(career_history_id, body, scope_branch):               # :126-141
    owner = _placement_owner(conn, id, scope_branch)                             # SELECT careerhistory → lock_employee(require_active=False)
    prev = sql('B8.1e', NIP, id)                                                 # MAX(effectivedate) WHERE careerhistoryid < id
    if prev and eff <= prev.prev_date: raise 422 'Tanggal efektif harus lebih baru dari penempatan sebelumnya.'
    sql('B8.1f')
async def delete_placement(career_history_id, scope_branch):                     # :144-150
    owner = _placement_owner(...)
    if owner.employee.career_history_id == id: raise 409 ACTIVE_PLACEMENT 'Penempatan aktif tidak dapat dihapus.'
    sql('B8.1g')
```

```sql
-- B8.1a career/service.py:97-100
SELECT 1 AS x FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2;
-- B8.1b :105-108
SELECT MAX(effectivedate) AS last_date FROM personalia.careerhistory WHERE employeeid = $1;
-- B8.1c :113-117
INSERT INTO personalia.careerhistory (careerhistoryid, employeeid, workunitid, positionid, effectivedate) VALUES ($1, $2, $3, $4, $5);
-- B8.1d :118-122
UPDATE personalia.employee SET careerhistoryid = $1, workunitid = $2, positionid = $3 WHERE employeeid = $4;
-- B8.1e :129-133
SELECT MAX(effectivedate) AS prev_date FROM personalia.careerhistory WHERE employeeid = $1 AND careerhistoryid < $2;
-- B8.1f :137-140
UPDATE personalia.careerhistory SET effectivedate = $1 WHERE careerhistoryid = $2;
-- B8.1g :149
DELETE FROM personalia.careerhistory WHERE careerhistoryid = $1;
```

| Operasi | Tabel | Kolom → sumber |
|---|---|---|
| create | `careerhistory` | `careerhistoryid`=`next_id`; `employeeid`=`emp.employee_id` (hasil lock); `workunitid`/`positionid`=`body.*` UPPER; `effectivedate`=`datetime(body.effective_date)` |
| create | `employee` | `careerhistoryid`=id baru; `workunitid`, `positionid` = `body.*` (**rank tidak berubah**) |
| update | `careerhistory` | hanya `effectivedate`; **`employee` tidak disentuh** |
| delete | `careerhistory` | baris dihapus bila bukan pointer aktif |

<a id="cell-b8-2"></a>
#### B8.2 · Grade (`rankhistory`)

```python
async def create_grade(employee_id, body, scope_branch):                         # career/service.py:184-206
    emp = lock_employee(...)
    if emp.rank is not None and emp.rank == body.rank: raise 409 GRADE_UNCHANGED 'Grade tidak berubah dari grade saat ini.'
    last = sql('B8.2a'); if last and eff <= last.last_date: raise 422 'Tanggal efektif harus lebih baru dari grade terakhir.'
    new_id = next_id(conn, 'rankhistory'); sql('B8.2b'); sql('B8.2c')
# update_grade (:209-224): prev = MAX(rankeffectivedate) WHERE rankhistoryid < id → 422 '…lebih baru dari grade sebelumnya.' → UPDATE rankeffectivedate
# delete_grade (:227-233): pointer aktif → 409 ACTIVE_GRADE 'Grade aktif tidak dapat dihapus.' → DELETE
```

```sql
-- B8.2a  :189-192
SELECT MAX(rankeffectivedate) AS last_date FROM personalia.rankhistory WHERE employeeid = $1;
-- B8.2b  :197-201
INSERT INTO personalia.rankhistory (rankhistoryid, employeeid, rank, rankeffectivedate) VALUES ($1, $2, $3, $4);
-- B8.2c  :202-205
UPDATE personalia.employee SET rankhistoryid = $1, rank = $2 WHERE employeeid = $3;
-- B8.2d  :220-223 / :232
UPDATE personalia.rankhistory SET rankeffectivedate = $1 WHERE rankhistoryid = $2;
DELETE FROM personalia.rankhistory WHERE rankhistoryid = $1;
```

<a id="cell-b8-3"></a>
#### B8.3 · Kontrak (`contracthistory`)

```python
async def create_contract(employee_id, body, scope_branch):                      # career/service.py:252-278
    contract_no = body.contract_no.strip()
    if not _CONTRACT_NO_RE.fullmatch(contract_no): raise 422 "Nomor kontrak hanya boleh huruf, angka, '/', '.', '-' atau '_'."
    if body.end_date < body.start_date: raise 422 'Tanggal akhir kontrak tidak boleh sebelum tanggal mulai.'
    async with transaction() as conn:
        emp = lock_employee(...)
        if emp.employment_status != 'K': raise 409 NOT_CONTRACT_EMPLOYEE 'Hanya karyawan berstatus Kontrak yang dapat memiliki kontrak.'
        if sql('B8.3a', contract_no): raise 409 DUPLICATE_CONTRACT_NO 'Nomor kontrak sudah digunakan.'
        try: sql('B8.3b')
        except UniqueViolationError: raise 409 DUPLICATE_CONTRACT_NO
```

```sql
-- B8.3a :262-265  (PK contracthistory = contractno saja, global lintas karyawan)
SELECT 1 AS x FROM personalia.contracthistory WHERE upper(contractno) = upper($1);
-- B8.3b :269-275
INSERT INTO personalia.contracthistory (employeeid, contractno, initialcontractperiod, endcontractperiod, description)
VALUES ($1, $2, $3, $4, $5);
-- $1 emp.employee_id · $2 contract_no · $3 datetime(start_date) · $4 datetime(end_date) · $5 description.strip() or NULL
```

Tidak ada endpoint update/hapus kontrak.

<a id="cell-b9"></a>
### Cell B9 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4)–[B8](#cell-b8)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Create/edit valid, submit | `PENDING` | 1 baris `otorisasi.submission` (payload kanonik); `personalia.*` tak berubah | 200 `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false}` |
| Payload invalid (B2/B3a) | – (tidak dibuat) | tidak ada | 422 `VALIDATION_ERROR` "Payload karyawan tidak valid — …" |
| NIP sudah ada (create) / kode absensi dipakai | – | tidak ada | 409 `DUPLICATE` |
| Karyawan tidak ada / lintas cabang (edit) | – | tidak ada | 404 `NOT_FOUND` |
| Karyawan non-aktif (edit) | – | tidak ada | 409 `EMPLOYEE_INACTIVE` |
| Ada submission `hr_employee` PENDING/PROCESSING utk NIP | – | tidak ada | 409 `PENDING_SUBMISSION` |
| Approve → dispatch sukses | `PROCESSING` → `AUTHORIZED` | B5 terbentuk; `result_entity_id = individuid` | – (background) |
| Approve → dispatch gagal (mis. NIP kini duplikat, unit-jabatan nonaktif) | kembali `PENDING` + `dispatch_error` (`safe_error`, ≤500) | rollback penuh B5 | Antrian Otorisasi menampilkan error ([00#cell-b6](../finance/00-authorization.md#cell-b6)) |
| Aktivasi/nonaktivasi sukses | – | B6 | 200 `{employee_id, is_active, [individu_deactivated]}` |
| Aktivasi: sudah aktif / non-aktif; ada submission tertunda | – | tidak ada | 409 `ALREADY_ACTIVE` / `ALREADY_INACTIVE` / `PENDING_SUBMISSION` |
| `updated_by` kosong (tulis langsung) | – | tidak ada | 400 `VALIDATION_ERROR` (`MissingIdentityError`) |
| Foto: ekstensi/magic salah, >2 MB, kosong, storage tak ada | – | tidak ada | 415 / 413 / 422 / 503 `STORAGE_UNAVAILABLE` |
| Penempatan/grade/kontrak: pelanggaran aturan | – | tidak ada | 409 `PLACEMENT_UNCHANGED`/`GRADE_UNCHANGED`/`ACTIVE_PLACEMENT`/`ACTIVE_GRADE`/`NOT_CONTRACT_EMPLOYEE`/`DUPLICATE_CONTRACT_NO`/`EMPLOYEE_INACTIVE`; 422 validasi tanggal/kombinasi |

Error domain HR (`HrError`/`UploadError`) → JSON `{"error": {"code", "message"}}` (`hr/errors.py:36-38`; handler `api-python/app/main.py:168-175`).

<a id="cell-b10"></a>
### Cell B10 · Query baca (list / detail / lookup / tier PII)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A8](#cell-a8)

**Tier PII** (`hr/access.py`): BFF mengirim `pii_tier` & `viewer_user_id` (dari session). `viewer_emp` = `logincorporate.employeeid` untuk login tsb (fail-closed bila tak ada).

| Tier | Role (BFF `_FULL_ROLES`/`_SUPERVISOR_ROLES`) | Visibilitas |
|---|---|---|
| `full` | `ADM`, `ADMIN`, `GA`, `SPVGA` | semua karyawan dalam scope cabang; `access_level='full'` |
| `supervisor` | `MGR`, `GM`, `DIR` | diri sendiri (`owner`) + bawahan langsung `employee.supervisorid = viewer_emp` (`limited`: kolom `SENSITIVE_FIELDS` dibuang) |
| `self` | lainnya (default) | hanya diri sendiri |

```sql
-- resolve_viewer_employee  access.py:44-47
SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc WHERE upper(lc.login) = $1 LIMIT 1;
-- employee_level  access.py:62-66 (+ AND i.branchcode = $2 bila scope_branch) — tak ada/di luar scope/tak terlihat → 404
SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid WHERE e.employeeid = $1;
-- visibility_clause (list/search/lookup) — fragmen tambahan
--   full: ''  ·  supervisor: AND (e.employeeid = $n OR e.supervisorid = $n)  ·  self: AND e.employeeid = $n  ·  viewer tak terpetakan: AND FALSE
```

**Daftar karyawan** (`service.py:60-108`): `ILIKE '%…%' ESCAPE '\'` pada `e.employeeid` & `i.individuname` (karakter `% _ \` di-escape); filter `workunitid`, `positionid`, `employeestatus` (T/K/M/S → 422 selainnya), `isactive` (T/F), `branchcode`; `add_branch_filter(i.branchcode)`; sort whitelist `employee_id|full_name|entry_date|work_unit_name|rank` (selain itu `i.individuname`), `ORDER BY …, e.employeeid ASC LIMIT/OFFSET`; `COUNT(*)` terpisah. Default `page_size` 25 (maks 200).
**Profil** (`get_employee` :201-215): `employee_level` → `_PROFILE_SQL` (join `employee`, `individu`, `workunit`, `position`, atasan; kolom diberi alias Inggris) + 12 query child (`_CHILD_SQL` :138-198: `families`, `formal_educations`, `nonformal_educations`, `work_experiences`, `organization_experiences`, `training_seminars`, `career_histories`, `rank_histories`, `contract_histories`, `active_histories`, `trainings`, `achievements`) → `mask_profile(level)` → `access_level`.
**Cek ketersediaan** (:221-241): tepat salah satu `employee_id`/`attendance_id`; format `EMPLOYEE_ID_RE`; global (tidak dibatasi cabang) → `{available: bool}`.
**Lookup** (`lookups/service.py`): `work-units` (aktif, ILIKE, maks 500), `work-unit-positions` (pasangan dgn kedua master aktif, maks 500), `supervisors` (karyawan aktif, scope cabang + tier, maks 50, urut nama).
**Penempatan** (`career/service.py:33-77`): `GET /hr/placements` join `careerhistory`–`employee`–`individu`–`workunit`–`position`, `is_current = (ch.careerhistoryid = e.careerhistoryid)`, filter cabang + visibilitas + `employee_id`/search; urut `effectivedate DESC, careerhistoryid DESC`.

---

## Matriks skenario → data terbentuk

| Skenario | `otorisasi.submission` | `individu` | `employee` | `careerhistory` | `rankhistory` | child (`family`, `education`+`formal/nonformal`, `workexperience`, `organizationexperience`, `training`+`trainingseminar`) | `employeeactivehistory` | `contracthistory` |
|---|---|---|---|---|---|---|---|---|
| Create tanpa `rank`, tanpa child (approved) | 1 (PENDING→AUTHORIZED) | +1 | +1 (+1 UPDATE pointer) | +1 | 0 | 0 | 0 | 0 |
| Create dengan `rank` | idem | +1 | +1 (+1 UPDATE) | +1 | +1 | 0 | 0 | 0 |
| Create dengan N baris child | idem | +1 | +1 | +1 | 0/+1 | +N (education & training = 2 baris tiap item) | 0 | 0 |
| Create — NIP sudah ada / unit-jabatan nonaktif | 0 (guard menolak) atau 1 PENDING + dispatch gagal | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Edit skalar saja (sparse) | 1 | 0–1 UPDATE | 0–1 UPDATE | 0 | 0 | 0 | 0 | 0 |
| Edit dengan daftar child (FE selalu kirim semua) | 1 | UPDATE | UPDATE | 0 | 0 | insert baris tanpa `id`, update baris ber-`id`, **delete** baris yang tak dikirim | 0 | 0 |
| Edit ditolak (REJECTED) | 1 (REJECTED) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Nonaktifkan (individu bebas peran lain) | 0 | UPDATE `individustatus='N'` | UPDATE | 0 | 0 | 0 | +1 | 0 |
| Nonaktifkan (individu masih dipakai peran lain) | 0 | 0 | UPDATE | 0 | 0 | 0 | +1 | 0 |
| Aktifkan | 0 | UPDATE `'A'` | UPDATE | 0 | 0 | 0 | +1 | 0 |
| Foto (profil/ttd/paraf) | 0 | UPDATE `photo1|2|3` (+ file disk) | 0 | 0 | 0 | 0 | 0 | 0 |
| Tambah penempatan | 0 | 0 | UPDATE (`careerhistoryid`, `workunitid`, `positionid`) | +1 | 0 | 0 | 0 | 0 |
| Ubah tgl / hapus penempatan | 0 | 0 | 0 | UPDATE / DELETE | 0 | 0 | 0 | 0 |
| Tambah grade | 0 | 0 | UPDATE (`rankhistoryid`, `rank`) | 0 | +1 | 0 | 0 | 0 |
| Ubah tgl / hapus grade | 0 | 0 | 0 | 0 | UPDATE / DELETE | 0 | 0 | 0 |
| Tambah kontrak (status `K`) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | +1 |

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Form & payload create/edit | A2, A4 | `web-vue/src/modules/hr/views/employees/EmployeeFormView.vue:221-286` | – |
| BFF whitelist + save-and-submit | B1 | `bff-api/app/modules/hr/employees.py:78-122,176-208` | – |
| Canonicalize | B3(a) | `api-python/app/modules/hr/employees/authorization.py:104-147` | – |
| Validasi DB | B3(b) | `…/authorization.py:152-210` | B3.a–B3.f |
| Guard + hold | B4 | `…/authorization.py:213-261` | B4.a, B4.b |
| INSERT submission, → PENDING | B4 | `finance/monitoring/authorization/service.py:587-599,540-584`; `repo.py:9-23,67-78` | B4.c, B4.d |
| Dispatcher | B5 | `…/authorization.py:266-276`; `service.py:87-88` | B5.0 |
| INSERT individu | B5.1 | `…/authorization.py:286-294` | B5.1 |
| INSERT employee | B5.2 | `…/authorization.py:295-302` | B5.2 |
| INSERT careerhistory | B5.3 | `…/authorization.py:303-309` | B5.3 |
| INSERT rankhistory | B5.4 | `…/authorization.py:310-317` | B5.4 |
| UPDATE pointer employee | B5.5 | `…/authorization.py:318-321` | B5.5 |
| Child writers | B5.6 | `…/authorization.py:322-324,361-510` | B5.6 |
| Edit sparse | B5.8 | `…/authorization.py:328-356` | B5.8 |
| Aktivasi/nonaktivasi | B6 | `hr/employees/service.py:257-322` | B6.0–B6.7 |
| Foto | B7 | `hr/employees/service.py:341-418,429-` | B7.a, B7.b |
| Penempatan | B8.1 | `hr/career/service.py:93-150` | B8.1a–g |
| Grade | B8.2 | `hr/career/service.py:184-233` | B8.2a–d |
| Kontrak | B8.3 | `hr/career/service.py:252-278` | B8.3a, B8.3b |
| Tier PII | B10 | `hr/access.py:44-112`; `bff-api/app/modules/hr/_common.py:90-112` | – |

<a id="catatan-review"></a>
## Catatan review

Temuan berasal dari pembacaan kode (dan cek struktur tabel read-only di `mziss_laz_dev`); **belum** diuji E2E.

1. ⚠ **Tulis langsung tanpa maker-checker & pelaku tidak tersimpan.** Aktivasi/nonaktivasi (`service.py:279-313`), foto, penempatan, grade, kontrak (`career/service.py`) menulis ke `personalia.*` hanya dengan hak menu `edit`/`tambah`/`hapus` — tanpa submission, sedangkan perubahan profil wajib otorisasi. `updated_by` hanya divalidasi (`require_actor`), **tidak** ditulis ke tabel (tabel `employeeactivehistory`, `careerhistory`, `rankhistory`, `contracthistory` tak punya kolom aktor). Jejak pelaku hanya `isf_auth.audit_log` via `audit_hr`, yang kegagalannya ditelan (`bff-api/.../_common.py:45-53`).
2. ⚠ **Tier PII ditentukan dari nama role yang di-hardcode** (`_FULL_ROLES = ADM, ADMIN, GA, SPVGA`; `_common.py:90-103`), terpisah dari hak menu di `isf_auth.role_menu_permission`. Pra-cek `PUT /employees/{id}` memakai `pii_tier:"full"` hard-coded (`employees.py:197-200`) sehingga role *baru* yang diberi `hr.employees:edit` namun tidak ada di `_FULL_ROLES` tetap dapat mengajukan edit untuk karyawan mana pun dalam scope cabangnya, walau profilnya sendiri tampil `self`; gating FE `access_level === 'full'` hanya kosmetik. Saat ini seed hanya memberi `edit` ke ADM/ADMIN/GA/SPVGA (semuanya `_FULL_ROLES`).
3. ⚠ **Validasi kombinasi unit–jabatan tidak seragam.** Create karyawan mewajibkan kedua master `status='A'` (`authorization.py:162-168`), tetapi `create_placement` hanya mengecek pasangan ada di `workunitposition` (`career/service.py:97-102`) — penempatan ke unit/jabatan nonaktif lewat pasangan lama dimungkinkan.
4. ⚠ **Urutan kronologis riwayat bisa rusak.** `update_placement`/`update_grade` hanya membandingkan tanggal baru dengan entri ber-id **lebih kecil** (`careerhistoryid < $2`, `career/service.py:129-136,212-219`), tidak dengan entri berikutnya; tanggal entri aktif juga bisa dimajukan tanpa menyentuh `employee`. Tidak ada jalur menghapus/rollback entri aktif yang keliru (`ACTIVE_PLACEMENT`/`ACTIVE_GRADE`).
5. ⚠ **Edit menghapus child "by omission".** `gone = owned − keep` (`authorization.py:353-355`) menghapus baris yang tidak dikirim; FE selalu mengirim keenam daftar dari state form yang dimuat saat halaman dibuka. Form yang usang (dibuka sebelum edit lain disetujui) akan menimpa/menghapus perubahan tersebut. Hold guard hanya mencegah dua submission tertunda bersamaan, bukan data usang.
6. ⚠ **Payload PII penuh tersimpan apa adanya.** `identity_number`, `account_no`, `basic_salary`, dan baris keluarga berada di `otorisasi.submission.payload` (JSONB, `B4.c`) dan terlihat oleh pemegang `hr.approval.employee`/akses DB otorisasi; tidak ada masking/enkripsi di tingkat submission (sesuai ADR-0003 butir 8: tanpa PII di log/audit/summary — bukan di payload).
7. ⚠ **Siklus atasan** hanya dicegah untuk "diri sendiri" (`authorization.py:127-128,196-197`); A→B→A dapat terbentuk. Pemetaan visibilitas tier `supervisor` hanya 1 tingkat (`supervisorid`), sehingga siklus tidak menimbulkan loop, tetapi data hirarki menjadi tidak konsisten.
8. ⚠ **Inkonsistensi FE↔BE ringan.** (a) FE mewajibkan `basic_salary > 0` (`EmployeeFormView.vue:232`) sementara BE menerima `0 ≤ x ≤ 1e12` (`schema.py:293`). (b) `check-availability` dibatasi aksi `tambah` (`employees.py:159`) tetapi form **edit** juga memanggilnya untuk `attendance_id` (`EmployeeFormView.vue:145-158`) — role dengan `edit` tanpa `tambah` akan mendapat 403 (di seed semua role penuh memegang keduanya). (c) FE tidak memiliki jalur revisi submission `REJECTED`; setiap pengajuan ulang adalah submission baru.
9. ⚠ **Kolom tidak diisi oleh create.** `individu.individuno`, `individutype` (dev: 57 dari 57 baris NULL), `addressstate`, `addresssubdistrict`; `employee.salaryhistoryid` (dev: 10 dari 51 terisi, dikelola modul penggajian). `rank_effective_date` diabaikan bila `rank` kosong (`authorization.py:310-317`). Hasil dispatch `result_entity_id` = `individuid`, bukan NIP — penelusuran dari submission ke karyawan lewat `payload.employee_id`.
10. ⚠ **Nonaktivasi tidak memeriksa dampak hilir**: bawahan aktif (`supervisorid`), cuti/absensi berjalan, atau slip gaji; hanya `individustatus` yang bergantung pada peran eksternal (`_individu_in_external_use`). `activate` selalu menset `individustatus='A'`.
11. ⚠ **Tidak ada FK di DB dev** untuk tabel `personalia` yang ditulis (hanya PK; cek `pg_constraint`), sehingga integritas (mis. `employee.workunitid`, `careerhistory.employeeid`, child → `individuid`) sepenuhnya dijaga aplikasi. Penghapusan child memakai pembatas `individuid` pada setiap SQL (aman terhadap IDOR), tetapi tidak ada `ON DELETE` di DB.
12. ⚠ **Pertanyaan terbuka:** dispatcher tidak mencatat `employeeactivehistory` untuk karyawan baru (status awal aktif tanpa riwayat); belum jelas apakah riwayat awal memang tidak diharapkan oleh laporan/PA.
