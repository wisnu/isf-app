# TSD Fund / Penghimpunan — Donatur Individu & Korporat (donor_individual · donor_corporate · `fund.donor`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (kode `fundraising`) · review DB & alur proses |
| Fungsi | Master **Donatur Individu** (`fund.donor` + `fund.individualdonor`) dan **Donatur Korporat** (`fund.donor` + `fund.corporatedonor`), rekening bank & komitmen donasi. Tambah/ubah lewat maker-checker (`otorisasi.submission`); aktif/nonaktif, Generate NPWZ, dan Non Aktivasi massal **langsung**; Histori Transaksi read-only |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `fund` (+ `migration` untuk non aktivasi). Donor hanya ada di portal Zakat |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `fundraising.donor.individual`, `fundraising.donor.corporate` (maker; aksi `view`/`tambah`/`edit`), `fundraising.donor.history`, `fundraising.donor.inactivation`; approver: `fundraising.approval.master` (menu izin tanpa halaman) |
| entity_type | `donor_individual`, `donor_corporate` (FROZEN; `module='penghimpunan'`; `payload.action` = `create` \| `update`) |
| Kode transaksi | **Tidak ada** (`ENTITY_TRANSACTION_CODE` tidak memuat donor → limit 0 → selalu `PENDING`) |
| ADR | [`docs/adr/0002-otorisasi-fund-master-data.md`](../../../adr/0002-otorisasi-fund-master-data.md) |
| File acuan FE | `web-vue/src/modules/fundraising/{routes.ts:5-40,155-173, menu.ts, utils/donor-submission.ts, components/DonorRowExtras.vue, views/donor/*.vue}`; renderer otorisasi `web-vue/src/modules/finance/components/authorization/payload/DonorPayload.vue` |
| File acuan BFF | `bff-api/app/modules/fundraising/donors.py` (CRUD/pending/status), `donor_extras.py` (NPWZ, histori, non aktivasi); gate approver `bff-api/app/modules/finance/monitoring.py:60-63,166-220` |
| File acuan api-python | `api-python/app/modules/fundraising/donors/{authorization,router,service,schema,npwz_service,inactivation_service,history_service,extras_router}.py`; registry `finance/monitoring/authorization/service.py:68-72,104-123` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker umum
> (save-and-submit, approve, dispatcher, sweeper) ada di [../finance/00-authorization.md](../finance/00-authorization.md)
> ([#cell-b3](../finance/00-authorization.md#cell-b3) save-and-submit, [#cell-b5](../finance/00-authorization.md#cell-b5) approve,
> [#cell-b6](../finance/00-authorization.md#cell-b6) dispatch, [#cell-b10](../finance/00-authorization.md#cell-b10) registry) —
> di sini hanya bagian yang spesifik donor.

Ringkasan:

1. Operator (maker, mis. role ADM/PHP) mengisi form Donatur Individu/Korporat lalu **Simpan**. FE memanggil `POST`/`PUT /api/fundraising/donors/{individual|corporate}[/{id}]`;
   BFF **mengubahnya** menjadi `save-and-submit` (`entity_type` `donor_*`, `payload.action` `create`/`update`) dan membalas **HTTP 202** `{submission_id, status}`.
   **Tidak ada** penulisan ke `fund.*` pada tahap ini (ADR-0002: jalur POST/PUT langsung dihapus).
2. Saat submit, *submit guard* (`donors/authorization.py:156-188`) memvalidasi payload (422 sinkron) dan, untuk `update`, mengunci baris `fund.donor` + menolak 409 bila sudah ada
   submission `PENDING`/`PROCESSING` untuk donor itu ("satu perubahan tertunda per donatur"). Entity ber-hold **tidak pernah auto-authorize** → selalu `PENDING`.
3. Approver (**SPVPHP**, menu `fundraising.approval.master:edit`) menyetujui di layar Otorisasi → `PROCESSING` → dispatcher
   `create_individual_from_payload` / `create_corporate_from_payload` memvalidasi ulang lalu menulis `fund.donor`, `fund.individualdonor`/`fund.corporatedonor`,
   `fund.bankaccountlist`, `fund.donorbankaccount`, `fund.donorcommitment` (create: INSERT; update: UPDATE + hapus-lalu-isi-ulang anak).
   `input_user` = **maker** (`submitted_by`), cabang = cabang submission (bukan body).
4. Aktif/Nonaktif (`PATCH .../status`), Generate NPWZ, dan Non Aktivasi massal **menulis langsung** (tanpa otorisasi; parity legacy) dengan jejak `nonactivedate/nonactiveuser` + `audit_log` di BFF.
5. ⚠ Temuan utama ([Catatan review](#catatan-review)): di DB dev **73.245 donor individu legacy ber-`donortype='I'`**, sedangkan guard/dispatcher *update* mensyaratkan `donortype='P'` → ubah donor legacy ditolak 422.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/donors/{individual|corporate}[/create|/:id/edit]<br/>meta.menu_key"]
        A2["A2 Form IndividualDonorFormView / CorporateDonorFormView"]
        A3["A3 Lookup provinsi · negara · marketer · bidang pekerjaan · wilayah kerja"]
        A4["A4 Simpan → POST/PUT (toast 'menunggu otorisasi')"]
        A5["A5 Daftar + badge 'Menunggu otorisasi' (GET list + /pending)"]
        A6["A6-A8 Aktif/Nonaktif · NPWZ · Histori · Non Aktivasi"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(fundraising.donor.*) · session_json force_branch · _submit_donor<br/>→ POST api-python /api/finance/monitoring/authorization/save-and-submit/"]
    end
    subgraph API["api-python"]
        B2["B2 CreateUpdate{Individual|Corporate}Body"]
        B3["B3 _submit_guard: _validate + hold (FOR UPDATE + cek PENDING/PROCESSING)"]
        B4["B4 INSERT otorisasi.submission status PENDING (tanpa limit)"]
        B5["B5 dispatcher _dispatch → service.create_/update_{individual|corporate}"]
        B6["B6-B8 toggle_status · generate_npwz · process_inactivation (langsung)"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission / approval_log")]
        F[("fund.donor · individualdonor · corporatedonor<br/>bankaccountlist · donorbankaccount · donorcommitment")]
        G[("fund.custom_idgen · migration.uploadbatch · tmp_donorinactivated")]
    end
    subgraph F1["① SEBELUM APPROVE — fund.* belum disentuh"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> S
    end
    B4 --> Q(["Antrian Otorisasi — approve SPVPHP (00#cell-b5) → PROCESSING"])
    Q -. "BackgroundTask" .-> B5
    subgraph F2["② SESUDAH APPROVE — dispatcher"]
        B5 --> F
        B5 --> AU[("UPDATE submission AUTHORIZED<br/>result_entity_id = donor_id")]
        B5 -- "gagal" --> PE[("PENDING + dispatch_error")]
    end
    A6 -.-> B6 --> F
    B6 --> G
    A5 -. "GET (scope_branch)" .-> F
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, filter, paging, badge pending | FE | A1 | B1 (GET) |
| [A6](#cell-a6) | Aktif / Nonaktif | FE → LANGSUNG | A5 | [B6](#cell-b6) |
| [A7](#cell-a7) | Generate NPWZ | FE → LANGSUNG | A5 | [B7](#cell-b7) |
| [A8](#cell-a8) | Histori Transaksi & Non Aktivasi (halaman turunan) | FE | A1 | [B8](#cell-b8), [B9](#cell-b9) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN & DISPATCH | B1 | B3 |
| [B3](#cell-b3) | Validasi (submit guard & dispatcher) | SIMPAN & DISPATCH | B2 | B4 / B5 |
| [B4](#cell-b4) | Simpan submission & keputusan limit | SIMPAN | B3 | 00#cell-b5 |
| [B5](#cell-b5) | Dispatch (B5.1–B5.7) | DISPATCH | 00#cell-b6 | B10 |
| [B6](#cell-b6) | Aktif/Nonaktif (langsung) | LANGSUNG | A6 | – |
| [B7](#cell-b7) | Generate NPWZ (langsung) | LANGSUNG | A7 | – |
| [B8](#cell-b8) | Non Aktivasi massal (langsung) | LANGSUNG | A8 | – |
| [B9](#cell-b9) | Query baca (list/detail/lookup/pending/histori) | Referensi | A3, A5, A8 | – |
| [B10](#cell-b10) | Hasil & error | HASIL | B4, B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/donors/individual` | `fundraising-donor-individual-list` | `IndividualDonorView.vue` | `fundraising.donor.individual` |
| `/fundraising/donors/individual/create` | `fundraising-donor-individual-create` | `IndividualDonorFormView.vue` | idem |
| `/fundraising/donors/individual/:id/edit` | `fundraising-donor-individual-edit` | `IndividualDonorFormView.vue` (`:id` = `donor_id`) | idem |
| `/fundraising/donors/corporate` | `fundraising-donor-corporate-list` | `CorporateDonorView.vue` | `fundraising.donor.corporate` |
| `/fundraising/donors/corporate/create` | `fundraising-donor-corporate-create` | `CorporateDonorFormView.vue` | idem |
| `/fundraising/donors/corporate/:id/edit` | `fundraising-donor-corporate-edit` | `CorporateDonorFormView.vue` | idem |
| `/fundraising/donors/history` | `fundraising-donor-history` | `DonorTransactionHistoryView.vue` | `fundraising.donor.history` |
| `/fundraising/donors/inactivation` | `fundraising-donor-inactivation` | `DonorInactivationView.vue` | `fundraising.donor.inactivation` |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:5-40` (CRUD), `:163-173` (histori, non aktivasi); key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:109-110,126-130`;
sidebar: `modules/fundraising/menu.ts:17-18,24-25`.

```python
# app/router/guards.ts (beforeEach) — kosmetik; BFF tetap 403 MENU_DENIED
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})
```

- **Gating tombol**: `IndividualDonorView.vue`/`CorporateDonorView.vue` **tidak** memakai `usePermission` — tombol *Tambah*, *Ubah*, *Aktif/Nonaktif* tampil untuk siapa pun yang bisa membuka menu; penolakan datang dari BFF
  (`require_menu` menurunkan aksi dari method: GET→`view`, POST→`tambah`, PUT/PATCH→`edit`; `bff-api/app/services/auth.py:117-119,359-404`). Hanya `DonorRowExtras.vue` (NPWZ: `canEdit`, histori: `canView` menu histori) dan `DonorInactivationView.vue:154` (`perm.canEdit`) memakai `usePermission`.
- Tombol *Ubah* **dinonaktifkan** bila donor punya submission tertunda (`pendingByDonor`, `IndividualDonorView.vue:52-58,92-98`).
- Hak yang dibutuhkan di BFF: `view` (GET list/detail/pending/lookup), `tambah` (POST create), `edit` (PUT update, PATCH status, POST generate-npwz/inactivation), seluruh route memakai menu entity masing-masing.
- Approver (memutuskan submission): **bukan** di halaman ini, melainkan di `/finance/monitoring/authorization` — lihat [B4](#cell-b4) dan [../finance/00-authorization.md](../finance/00-authorization.md#cell-b5).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Komponen: `PageHeader`, `Button`, `Input`, `Select`, `DateField` (v-model ISO), `SearchSelect` (dropdown panjang), `Modal` (daftar). Banner biru di atas form:
"Data tidak langsung tersimpan: pengajuan akan menunggu otorisasi supervisor (SPVPHP)". Satu state `form` (`reactive`) per layar; mode edit bila `route.params.id` ada
(`IndividualDonorFormView.vue:33-35`). Pada edit, `loadData()` mengisi form dari `GET .../{id}` (`:167-229`).

**Donatur Individu** (`IndividualDonorFormView.vue:89-136`; validasi FE `submit()` `:233-237`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Key payload |
|---|---|---|---|---|---|---|
| Nama | `donor_name` | string | ya (`*`) | `!trim()` → "Nama wajib diisi" | `Input` (CSS uppercase) | `donor_name` |
| Nomor KTP | `identity_number` | string (max 20) | tidak | – | `Input` | `identity_number` |
| Jenis Kelamin | `gender` | `''`/`L`/`P` | tidak | – | `Select` | `gender` |
| Tanggal Bergabung | `join_date` | ISO | tidak | – | `DateField` | `join_date` |
| Tempat / Tanggal Lahir | `birth_place` / `birth_date` | string / ISO | tidak | – | `Input` / `DateField` | `birth_place`, `birth_date` |
| Agama | `religion` | `'1'..'6'` → `Number` | tidak | – | `Select` | `religion` (int/null) |
| NPWP / NPWZ | `npwp` (max 20) / `npwz` (max 30) | string | tidak | – | `Input` | `npwp`, `npwz` |
| Status | `status` (default `A`) | `A`/`N` | – | disabled saat edit | `Select` | `status` |
| Jenis Donatur | `is_internal_employee` | `F`/`T` | – | – | `Select` | `is_internal_employee` |
| NIP | `work_identity_number` | string (max 30) | ya bila `T` | "NIP wajib diisi untuk karyawan internal" | `Input` (tampil bila `T`) | `work_identity_number` |
| ZIS Account Manager | `marketer_id` | string → `Number` | tidak | – | `SearchSelect` | `marketer_id` |
| Kantor Wilayah / Asal | `work_area_id`, `work_area_id_initial` | → `Number` | tidak | tampil & aktif hanya bila `T`; direset saat bukan `T` (`:146-151`) | `SearchSelect` | idem |
| Unit Kerja / Posisi / Bidang Bisnis | `work_unit`, `work_position`, `work_business_area` (max 100) | string | tidak | idem | `Input` | idem |
| Bidang Pekerjaan | `fwork_id` | → `Number` | tidak | – | `SearchSelect` | `fwork_id` |
| Jenis Bidang Usaha | `economic_sector` | `'1'..'9'` | tidak | – | `Select` | `economic_sector` |
| Perusahaan / Jabatan | `corporate_name`, `job_position` (max 50) | string | tidak | – | `Input` | idem |
| Alamat tinggal | `id_negara`, `id_propinsi`, `address_city`, `address_postal_code`(max 10), `address_kecamatan`, `address_kelurahan`, `address_street` | – | tidak | **tanpa `maxlength`** untuk kota/kecamatan/kelurahan/jalan ⚠ | `SearchSelect` / `Input` | idem |
| Kontak | `phone_number`(20), `mobile_phone`(20), `email`(200), `fax`(20) | string | tidak | – | `Input` | idem |
| Kepemilikan Rumah | `status_rumah` | `1..4` | tidak | – | `Select` | `status_rumah` |
| Status Pernikahan / Pasangan / Anak | `marital_state` (`K`/`B`/`S`), `couple_name`, `child` | – | tidak | pasangan & anak disabled bila bukan `K` | `Select`/`Input` | idem |
| Alamat Kantor | `id_propinsi_office`, `office_city`, `office_kecamatan`, `office_kelurahan`, `office_address`, `office_phone_number`, `office_postal_code` | – | tidak | – | `SearchSelect`/`Input` | idem |
| Rekening Bank (baris dinamis) | `bank_accounts[]` {`bank_account_id`,`bank_account_no`,`bank_account_name`,`bank_code`} | array | tidak | – | `Input` + tombol tambah/hapus | `bank_accounts` |
| Komitmen Donasi (baris dinamis) | `commitments[]` {`commitment_id`,`account_no`,`commitment_amount`} | array | tidak | – | `Input` | `commitments` |

**Donatur Korporat** (`CorporateDonorFormView.vue:92-137`; validasi `submit()` `:187-190`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Key payload |
|---|---|---|---|---|---|---|
| Nama Perusahaan | `donor_name` | string | ya | "Nama perusahaan wajib diisi" | `Input` | `donor_name` |
| Tipe Korporat | `corporation` | `B`Bank `C`CV `D`PD `F`Firma `K`Koperasi `L`Lainnya `P`PT `Y`Yayasan (`:66-75`) | tidak | – | `Select` | `corporation` |
| Jenis Bidang Usaha | `economic_sector` | `'1'..'9'` | tidak | – | `Select` | `economic_sector` |
| SIUPP | `siupp` | string | tidak | – | `Input` | `siupp` |
| Tanggal Bergabung | `join_date` | ISO | tidak | – | `DateField` | `join_date` |
| NPWP / NPWZ | `npwp`(20) / `npwz`(30) | string | tidak | – | `Input` | `npwp`, `npwz` |
| Status | `status` | `A`/`N` | – | disabled saat edit | `Select` | `status` |
| ZIS Account Manager | `marketer_id` | → `Number` | tidak | – | `SearchSelect` | `marketer_id` |
| Alamat | `id_negara`, `id_propinsi`, `address_city`, `address_postal_code`(10), `address_kecamatan`, `address_kelurahan`, `address_street`, `phone_number`(20), `fax`(20) | – | tidak | tanpa `maxlength` untuk kota/kecamatan/kelurahan/jalan ⚠ | `SearchSelect`/`Input` | idem |
| Contact Person | `cp_name`, `cp_phone`(30), `cp_mobile`(30), `cp_email`(200) | string | tidak | – | `Input` | idem |
| Rekening Bank / Komitmen | `bank_accounts[]`, `commitments[]` | array | tidak | – | `Input` | idem |

Catatan FE: `donor_group` **tidak ada di form** (Individu) → tidak dikirim; `branch_code` tidak ada di form (diisi BFF); `donor_no`/`donor_id` tidak dikirim (di-generate saat dispatch).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Dipanggil `onMounted(() => { loadLookups(); loadData() })` (Individu `:266`, Korporat `:212`). Lookup gagal ditelan (`catch { /* non-critical */ }`).

| Endpoint BFF | Kapan | Dipakai untuk | api-python (SQL) |
|---|---|---|---|
| `GET /api/fundraising/donors/lookup/provinces` | mount | `SearchSelect` Provinsi (+ Provinsi Kantor) | `SELECT idpropinsi, propinsi FROM fund.propinsi ORDER BY propinsi` (`service.py:179-183`) |
| `GET .../lookup/countries` | mount | `SearchSelect` Negara | `SELECT idnegara, nama_negara FROM fund.negara ORDER BY nama_negara` (`:186-190`) |
| `GET .../lookup/marketers` | mount | `SearchSelect` ZIS Account Manager | `SELECT marketerid, marketercode, marketername FROM fund.marketer ORDER BY marketername` (`:193-204`) |
| `GET .../lookup/field-of-work` | mount (hanya Individu) | `SearchSelect` Bidang Pekerjaan | `SELECT fworkid, fworkcode, fworkname, fnpwzcode FROM fund.fieldofwork ORDER BY fworkname` (`:207-219`) |
| `GET .../lookup/work-areas` | mount (hanya Individu) | `SearchSelect` Kantor Wilayah | `SELECT workareaid, workareacode, workareaname FROM fund.workarea ORDER BY workareaname` (`:222-233`) |
| `GET /api/fundraising/donors/{individual\|corporate}/{id}` | mount bila edit | mengisi form | `get_individual` / `get_corporate` ([B9](#cell-b9)) |

Seluruh lookup tidak difilter cabang dan di BFF hanya `current_user_id_or_401` (tanpa `require_menu`) — `donors.py:107-149`.

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
# IndividualDonorFormView.vue:233-264 (Korporat serupa :187-210)
def submit():
    if not donor_name.strip():      formError = 'Nama wajib diisi'; return
    if is_internal_employee == 'T' and not work_identity_number.strip():
        formError = 'NIP wajib diisi untuk karyawan internal'; return     # hanya Individu
    submitting = True; formError = None
    try:
        payload = {**form, religion: Number|None, work_area_id: Number|None, work_area_id_initial: Number|None,
                   fwork_id: Number|None, id_negara: Number|None, id_propinsi: Number|None,
                   id_propinsi_office: Number|None, marketer_id: Number|None}   # '' → null
        if isEdit: res = PUT  /api/fundraising/donors/individual/{donorId}  payload   # toast 'Pengajuan perubahan donatur individu berhasil dikirim (Submission #N) dan menunggu otorisasi supervisor.'
        else:      res = POST /api/fundraising/donors/individual            payload   # toast '... donatur individu baru ...'
        router.push('fundraising-donor-individual-list')
    except ApiError as e: formError = e.message          # tampil di banner merah, TIDAK ada toast.error
    finally: submitting = False
```

Contoh payload **create Individu** (kunci `branch_code`, `action` ditambahkan BFF — lihat B1):

```json
{
  "donor_name": "AHMAD FAUZI", "identity_number": "3173010101010001", "gender": "L",
  "join_date": "2026-12-07", "birth_place": "JAKARTA", "birth_date": "1985-03-12",
  "religion": 1, "marital_state": "K", "mobile_phone": "081234567890", "phone_number": "",
  "fax": "", "email": "ahmad@example.com", "npwp": "", "npwz": "", "status": "A",
  "status_rumah": "1", "is_internal_employee": "T", "work_identity_number": "NIP-0012",
  "work_area_id": 3, "work_area_id_initial": null, "work_unit": "KEUANGAN", "work_position": "STAF",
  "work_business_area": "", "economic_sector": "8", "fwork_id": 4, "id_negara": 1, "id_propinsi": 31,
  "address_city": "JAKARTA", "address_postal_code": "12345", "address_kecamatan": "", "address_kelurahan": "",
  "address_street": "JL. MERDEKA 1", "id_propinsi_office": null, "office_address": "", "office_kelurahan": "",
  "office_kecamatan": "", "office_city": "", "office_phone_number": "", "office_postal_code": "",
  "corporate_name": "", "job_position": "", "couple_name": "SITI", "child": 2, "marketer_id": 12,
  "bank_accounts": [{"bank_account_id": null, "bank_account_no": "1234567890", "bank_account_name": "AHMAD FAUZI", "bank_code": "BSI"}],
  "commitments": [{"commitment_id": null, "account_no": "1010001", "commitment_amount": 500000}]
}
```

Contoh payload **create Korporat**:

```json
{
  "donor_name": "PT MAJU JAYA", "corporation": "P", "economic_sector": "6", "siupp": "SIUPP-123",
  "join_date": "2026-12-07", "npwp": "01.234.567.8-012.000", "npwz": "", "status": "A", "marketer_id": null,
  "id_negara": 1, "id_propinsi": 31, "address_city": "JAKARTA", "address_postal_code": "10110",
  "address_kecamatan": "", "address_kelurahan": "", "address_street": "JL. SUDIRMAN 10",
  "phone_number": "021123456", "fax": "", "cp_name": "BUDI", "cp_phone": "", "cp_mobile": "0811", "cp_email": "budi@majujaya.co.id",
  "bank_accounts": [], "commitments": []
}
```

Respons sukses (setelah `client.ts` membuka `data`): `{ "submission_id": 123, "status": "PENDING", "transaction_id": null, "bypassed_auth": false }` → `DonorSubmitResult` (`utils/donor-submission.ts:5-10`).
`donorSubmitMessage` menampilkan teks "Data … berhasil disimpan." hanya bila `status==='AUTHORIZED'` (tidak pernah terjadi untuk donor, lihat [B4](#cell-b4)).

| HTTP | Sumber | Perilaku FE |
|---|---|---|
| 202 | BFF `_submit_donor` | toast sukses + kembali ke daftar |
| 401 `UNAUTHORIZED` | BFF | `client.ts:apiError` memanggil handler global → logout/redirect login |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | BFF | banner merah `formError` (pesan server) |
| 404 `NOT_FOUND` (PUT, donor cabang lain) | BFF `_donor_branch` | banner merah |
| 409 | guard hold ("… masih memiliki perubahan yang menunggu otorisasi …") | banner merah |
| 422 | guard pre-validasi / `VALIDATION_ERROR` | banner merah (⚠ pesan generik untuk error pydantic — [Catatan review](#catatan-review) #5) |

<a id="cell-a5"></a>
### Cell A5 · Daftar, filter, paging, badge pending

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B9](#cell-b9)

`IndividualDonorView.vue` / `CorporateDonorView.vue` (struktur identik). `onMounted(loadData)`; `loadData()` memanggil **dua** GET: `loadPending()` (fire-and-forget; gagal → `pending=[]`) dan list.

| Elemen | Perilaku | Rujukan |
|---|---|---|
| Pencarian | debounce 300 ms → `page=1`, param `search` (kolom default: nama / no donor / HP) | `IndividualDonorView.vue:41-45` |
| Filter status | `''`/`A`/`N` → param `status` | `:48` |
| Paging | `page_size` default **25**; baris "X–Y dari Z donatur individu" + `TablePagination` **di atas** tabel | `:68-83` |
| Kolom | No. Donatur, Nama (+ badge amber "Menunggu otorisasi"), Tgl Bergabung (`join_date` apa adanya, belum lewat `dmy()` ⚠), Telepon, Status, Aksi | template |
| Banner | "N pengajuan donatur baru menunggu otorisasi (belum muncul di daftar sampai disetujui)" bila ada `action='create'` pending | `pendingNewCount` |
| Aksi baris | `DonorRowExtras` (NPWZ, Histori) · Ubah (disabled bila pending) · Nonaktifkan/Aktifkan | – |
| Revisi `REJECTED` | **Tidak ada di layar ini** — submission ditolak direvisi/diajukan ulang dari layar Otorisasi/Riwayat Submission (PUT `save-and-submit/{id}`), lihat [../finance/00-authorization.md](../finance/00-authorization.md#cell-a5) | – |
| Hapus donor | **Tidak ada** (tidak ada endpoint DELETE donor) | – |

<a id="cell-a6"></a>
### Cell A6 · Aktif / Nonaktif

> 🧭 Tahap: FE → LANGSUNG · Dari: [A5](#cell-a5) · Lanjut: [B6](#cell-b6)

Ikon *NonAktifkan* (bila `status==='A'`) / *Aktifkan* membuka `Modal` konfirmasi; `confirmStatus()` (`IndividualDonorView.vue:112-122`):
`modalLoading=true` → `PATCH /api/fundraising/donors/{individual|corporate}/{id}/status` body `{"status":"N"|"A"}` → toast "Donatur berhasil dinonaktifkan/diaktifkan." → `loadData()`;
error → `modalError`; `finally modalLoading=false`. **Tidak** diblokir oleh submission pending.

<a id="cell-a7"></a>
### Cell A7 · Generate NPWZ

> 🧭 Tahap: FE → LANGSUNG · Dari: [A5](#cell-a5) · Lanjut: [B7](#cell-b7)

`components/DonorRowExtras.vue`: tombol `#` tampil bila `usePermission(menu donor).canEdit`; modal → `POST /api/fundraising/donors/{kind}/{donorId}/generate-npwz` body `{"force": false|true}`.
Checkbox "force" (regenerate) hanya relevan bila `canForce` (role `SPVPHP`/`ADM`; BFF memeriksa lagi). Error `NPWZ_EXISTS` memunculkan opsi force. `toast.success('NPWZ berhasil dibuat: …')`, `emit('done')` → reload daftar.

<a id="cell-a8"></a>
### Cell A8 · Histori Transaksi & Non Aktivasi (halaman turunan)

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B8](#cell-b8), [B9](#cell-b9)

| Layar | Endpoint | Tulis DB? |
|---|---|---|
| `DonorTransactionHistoryView.vue` (`fundraising.donor.history`) | `GET .../lookup/search?q=`, `GET .../{id}/transactions?begin&end&page&page_size`, `GET .../{id}/transactions/export.xlsx` | Tidak (read-only, [B9](#cell-b9)) |
| `DonorInactivationView.vue` (`fundraising.donor.inactivation`) | `GET .../inactivation/candidates?cutoff_date&page&page_size`, `GET .../candidates/export.xlsx`, `POST .../inactivation/process` body `{cutoff_date, expected_count}` | **Ya** — `process` ([B8](#cell-b8)); konfirmasi dengan mengetik jumlah (`typedCount`); `COUNT_MISMATCH` → modal ditutup + reload (`:109-135`) |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/fundraising/donors.py` — tiga router: `/api/fundraising/donors/corporate`, `/individual`, `/` (lookup).

| Method + path | Gate | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /{kind}` | `require_menu(menu)` → `view` | `branch_scope` → `scope_branch` | `GET /api/fundraising/donors/{kind}` | `donors.py:154-175,239-260` |
| `GET /{kind}/pending` | idem | `branch_scope` | `GET .../{kind}/pending` | `:178-187,263-272` |
| `GET /{kind}/{id}` | idem | `branch_scope` | `GET .../{kind}/{id}` | `:190-200,275-285` |
| **`POST /{kind}`** (202) | `require_menu(menu)` → `tambah` | `session_json(force_branch=True)` → `resolve_branch` | **`POST /api/finance/monitoring/authorization/save-and-submit/`** | `:203-210,288-295` |
| **`PUT /{kind}/{id}`** (202) | `require_menu(menu)` → `edit` | cabang **dari DB donor** (`_donor_branch`) | idem | `:213-224,298-309` |
| `PATCH /{kind}/{id}/status` | `edit` | `branch_scope` + `user_id` | `PATCH .../{kind}/{id}/status` | `:227-234,312-319` |
| `GET /lookup/*` (5) | hanya `current_user_id_or_401` | – | `GET .../lookup/*` | `:107-149` |
| NPWZ / histori / non aktivasi | lihat [B7](#cell-b7)–[B9](#cell-b9) | – | – | `donor_extras.py` |

`menu` = `fundraising.donor.corporate` (`_CORP_MENU`) / `fundraising.donor.individual` (`_IND_MENU`) — `donors.py:11-12`.

```python
# donors.py:47-62 — _submit_donor
payload = {k: v for k, v in body.items() if k not in _RESERVED_KEYS}   # buang action, donor_id, before, entity_type, module,
                                                                       # user_id, inputer_id, input_user, submitted_by, created_by, updated_by
payload['action'] = action                      # 'create' | 'update'
payload['branch_code'] = branch_code            # create: resolve_branch(session); update: cabang donor dari DB
if donor_id is not None: payload['donor_id'] = donor_id
downstream = POST api_python '/api/finance/monitoring/authorization/save-and-submit/'
    json  = {'entity_type': 'donor_individual'|'donor_corporate', 'module': 'penghimpunan', 'payload': payload}
    query = {'user_id': session_user_id(request), 'branch_code': branch_code}      # maker = session, BUKAN body
return JSONResponse(202 if downstream.status_code == 200 else downstream.status_code, downstream.json())

# create:  body = session_json(request, force_branch=True)  → body['branch_code'] = resolve_branch(request, body.get('branch_code'))
#   single-access → primary_branch (permintaan cabang lain → 403 BRANCH_DENIED); all-access → body.branch_code, fallback primary_branch, fallback '001'
# update:  body = session_json(request, branch_field=None)
#   detail = GET api_python /api/fundraising/donors/{kind}/{id}?scope_branch=...   # donor cabang lain (single) → 404 (IDOR)
#   branch = resolve_branch(request, detail.data.branch_code or None)
```

Field yang di-inject/ditimpa BFF: `action`, `branch_code`, `donor_id` (dari path), query `user_id` & `branch_code`. Field identitas di body (`IDENTITY_FIELDS`, mis. `created_by`) ditimpa user session oleh `apply_session`
(`bff-api/app/services/session_ctx.py:28-43,88-110`) lalu `_RESERVED_KEYS` membuangnya. Request **tidak** melewati `monitoring.py:/save-and-submit/` BFF (dan `_ENTITY_MENU` di sana), melainkan langsung ke api-python — gate maker = `require_menu` di route donor.

Gate approver (BFF `finance/monitoring.py`): `_ENTITY_APPROVER_MENU['donor_*'] = 'fundraising.approval.master'` (`:60-63`); approve/reject/bulk dibolehkan untuk pemegang `fundraising.approval.master:edit` (SPVPHP) atau
`finance.monitoring.authorization:edit` **kecuali** untuk entity bergate (`deny_entity_type`); user non-finance memakai `allow_entity_type` (allow-list ketat) — `_decision_scope` `:166-177`, `_require_decider` `:180-190`, penyaringan daftar/detail `:199-220`.
Rincian di [../finance/00-authorization.md](../finance/00-authorization.md#cell-b1) dan ADR-0002 §4.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`SaveAndSubmitIn` (`finance/monitoring/authorization/schema.py:34-37`): `entity_type: str`, `module: str`, `payload: dict[str, Any]` — **payload bebas bentuk**; skema donor baru dipakai oleh `build_body()` di guard & dispatcher
(`donors/authorization.py:75-78`): `{k: v for k, v in payload.items() if k not in {'action','donor_id','before'}}` → `Model.model_validate(fields)` (field tak dikenal diabaikan, mis. `branch_code` ada di model tapi **ditimpa** dispatcher).

`CreateUpdateIndividualBody` (`donors/schema.py:173-221`):

| Field | Tipe | Wajib | Default |
|---|---|---|---|
| `donor_name` | `str` | **ya** | – |
| `identity_number`, `gender`, `join_date`, `birth_place`, `birth_date`, `marital_state`, `mobile_phone`, `phone_number`, `fax`, `email`, `npwp`, `npwz`, `status_rumah`, `work_identity_number`, `work_unit`, `work_position`, `work_business_area`, `economic_sector`, `donor_group`, `address_*` (city, postal_code, kecamatan, kelurahan, street), `office_*` (address, kelurahan, kecamatan, city, phone_number, postal_code), `corporate_name`, `job_position`, `couple_name`, `branch_code` | `str \| None` | tidak | `None` |
| `religion`, `work_area_id`, `work_area_id_initial`, `fwork_id`, `id_negara`, `id_propinsi`, `id_propinsi_office`, `child`, `marketer_id` | `int \| None` | tidak | `None` |
| `status` | `str \| None` | tidak | `'A'` |
| `is_internal_employee` | `str \| None` | tidak | `'F'` |
| `bank_accounts` | `list[BankAccountItem]` (`bank_account_id?`, `bank_account_no?`, `bank_account_name?`, `bank_code?`) | tidak | `[]` |
| `commitments` | `list[CommitmentItem]` (`commitment_id?`, `account_no?`, `commitment_amount: float?`) | tidak | `[]` |

`CreateUpdateCorporateBody` (`:145-170`): `donor_name` (wajib), `corporation`, `economic_sector`, `siupp`, `join_date`, `npwp`, `npwz`, `status='A'`, `marketer_id`, `id_negara`, `id_propinsi`, `address_*`, `phone_number`, `fax`, `cp_name`, `cp_phone`, `cp_mobile`, `cp_email`, `branch_code`, `bank_accounts=[]`, `commitments=[]`.
**Tidak ada validator pydantic** (panjang, enum `A/N`, format tanggal tidak dicek di model).

Payload `update` menyimpan: `action='update'`, `donor_id` (dikanonikkan ke `int` oleh guard `:162-164`), `branch_code`, plus field form. Kunci `before` dicadangkan (`_META_KEYS`) tetapi **tidak diisi oleh BFF/FE** (renderer membandingkan dengan data server saat ini, `DonorPayload.vue:9-10`).

<a id="cell-b3"></a>
### Cell B3 · Validasi (submit guard & dispatcher)

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) / [B5](#cell-b5)

Guard dipasang di **semua jalur submit** lewat `_HOLD_GUARD_PROVIDERS` (`finance/monitoring/authorization/service.py:104-123`): save-and-submit, submit DRAFT, revisi REJECTED.

```python
# donors/authorization.py:156-188 — _submit_guard(entity_type, payload, branch_code, exclude_submission_id)
try:
    action = payload_action(payload)                      # default 'create'; selain create/update → ValueError "payload.action harus 'create' atau 'update'"
    donor_id = payload_donor_id(payload) if action == 'update' else None   # ValueError 'payload.donor_id wajib berupa angka untuk action update' / 'payload.donor_id tidak valid'
    if donor_id is not None: payload['donor_id'] = donor_id               # kanonik int (cegah lolos hold via '05' / 5.0)
    await _validate(entity_type, payload, exclude_donor_id=donor_id)      # lihat bawah
except HTTPException: raise
except Exception as e: raise HTTPException(422, safe_error(e))            # ValueError → pesan asli; pydantic ValidationError → pesan GENERIK
if action == 'create':
    yield; return                                                         # tidak ada objek yang dikunci
async with transaction() as conn:                                         # update
    row = sql("B3.a", conn, lock=True)                                    # SELECT ... FOR UPDATE
    if not row: tolak(422, f'{label} {donor_id} tidak ditemukan di cabang submission')
    if sql("B3.b", conn):                                                 # ada submission lain PENDING/PROCESSING utk donor ini
        tolak(409, f'{label} ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
    yield                                                                 # INSERT submission terjadi DI DALAM lock (tx guard)

# _validate (authorization.py:81-87) — SAMA saat submit & saat dispatch
body = build_body(entity_type, payload)                                   # pydantic; donor_name wajib
if not (body.donor_name or '').strip(): raise ValueError('Nama donatur wajib diisi')
if entity_type == 'donor_individual':
    await service.check_individual_rules(body, exclude_donor_id)          # B3.c / B3.d

# service.check_individual_rules (service.py:817-842)
if body.is_internal_employee == 'T' and not body.work_identity_number: raise ValueError('NIP wajib diisi untuk karyawan internal')
if body.work_identity_number and body.is_internal_employee == 'T':
    if exclude_donor_id is None:  existing = sql("B3.c")  → bila ada: ValueError(f'NIP {nip} sudah terdaftar sebagai donatur')
    else:                         existing = sql("B3.d")  → bila ada: ValueError(f'NIP {nip} sudah terdaftar sebagai donatur lain')
```

```sql
-- B3.a  _load_donor(lock=True)  (authorization.py:90-100)  -- $1 donor_id, $2 donortype ('P' individu / 'C' korporat), $3 branch_code submission
SELECT donorid, status FROM fund.donor WHERE donorid = $1 AND donortype = $2 AND branchcode = $3 FOR UPDATE;

-- B3.b  _pending_for_donor (authorization.py:141-153)  -- $1 entity_type, $2 {'PENDING','PROCESSING'}, $3 str(donor_id), $4 exclude_submission_id (opsional)
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'donor_id' = $3
  [AND s.id <> $4] LIMIT 1;

-- B3.c  NIP unik (create)  (service.py:828-832)
SELECT donorid FROM fund.individualdonor WHERE isinternalemployee='T' AND workidentitynumber=$1;
-- B3.d  NIP unik (update)  (service.py:836-840)
SELECT donorid FROM fund.individualdonor WHERE isinternalemployee='T' AND workidentitynumber=$1 AND donorid<>$2;
```

Validasi **ulang saat dispatch** (`_dispatch`, `authorization.py:103-128`) — urutan:

```python
action = payload_action(payload)
if action == 'update':
    donor_id = payload_donor_id(payload)
    await _validate(entity_type, payload, exclude_donor_id=donor_id)                      # B3.c/d lagi (NIP bisa berubah sejak submit)
    row = _load_donor(None, donor_id, entity_type, branch_code, lock=False)               # B3.a TANPA FOR UPDATE, pakai pool (bukan conn tx)
    if not row: raise ValueError(f'{label} {donor_id} tidak ditemukan di cabang submission')
    body = build_body(entity_type, payload)
    body.status = row['status']                    # status aktif/nonaktif TIDAK ditimpa edit (diambil dari DB saat dispatch)
    body.branch_code = branch_code                 # cabang dari submission
    service.update_individual / update_corporate(donor_id, body)   # update_individual memanggil check_individual_rules LAGI (service.py:961)
    return donor_id
# create
await _validate(entity_type, payload, exclude_donor_id=None)
body = build_body(entity_type, payload); body.branch_code = branch_code
return service.create_individual(body, input_user=user_id) / create_corporate(...)   # create_individual memanggil check_individual_rules LAGI (service.py:850)
```

Pesan error asli ringkas: `'Nama donatur wajib diisi'`, `'NIP wajib diisi untuk karyawan internal'`, `'NIP … sudah terdaftar sebagai donatur[ lain]'`, `'Donatur Individu 123 tidak ditemukan di cabang submission'`,
`'Donatur Individu ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.'`, `'payload.action harus …'`. Nama korporat dan NIP **tidak** punya cek duplikasi nama; tidak ada cek panjang kolom (lihat Catatan review).

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [../finance/00-authorization.md#cell-b5](../finance/00-authorization.md#cell-b5) (approve)

Alur `save_and_submit` (`service.py:587-598`) — detail di [../finance/00-authorization.md#cell-b3](../finance/00-authorization.md#cell-b3):

```python
config = sql("SELECT ... FROM otorisasi.entity_config WHERE entity_type = ...")   # donor_individual/donor_corporate harus ada (seed-entity-config-donor.sql), kalau tidak 400 "entity_type '…' tidak dikenal"
nilai_limit = get_user_limit_for_entity(user_id, entity_type)   # ENTITY_TRANSACTION_CODE tak memuat donor → 0.0
async with _submit_guard(entity_type, payload, branch_code):    # B3 (update: baris donor terkunci selama blok ini)
    sub_id = INSERT otorisasi.submission (entity_type, module='penghimpunan', branch_code, payload JSONB, submitted_by=user_id)
    total = compute_total_amount(entity_type, payload)          # extractor default _sum_items_amount → payload tak punya 'items' → None
    bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit and entity_type not in HOLD_GUARDED_ENTITIES
                                                                 # → SELALU False (limit 0, total None, entity ber-hold)
    repo.submit_submission(sub_id)                              # status → PENDING
return {'submission_id': sub_id, 'status': 'PENDING', 'transaction_id': None, 'bypassed_auth': False}
```

- **Cara hitung total untuk limit**: tidak relevan — donor tidak punya nominal; tiga lapis memastikan tidak pernah auto-authorize (limit 0, total `None`/fail-closed, `HOLD_GUARDED_ENTITIES`). Diuji `tests/test_donor_authorization.py:69-90`.
- Tabel yang ditulis di tahap ini: `otorisasi.submission` (I; `payload` memuat **PII donor**: KTP, HP, email, NPWP). Tidak ada tulis ke `fund.*`.
- Approve (SPVPHP): `start_approve` mengunci submission `FOR UPDATE`, mengecek maker≠checker, cabang, dan gate `deny/allow_entity_types`, set `PROCESSING`, lalu BackgroundTask `execute_dispatch` ([00#cell-b5](../finance/00-authorization.md#cell-b5), [#cell-b6](../finance/00-authorization.md#cell-b6)).
- Registry: `register_dispatcher('donor_individual'|'donor_corporate', …)` `service.py:70-72`; guard `:107-108`; menu maker BFF `_ENTITY_MENU` `monitoring.py:26-27`; approver `:61-62`; seed `infra/db/migrations/seed/seed-entity-config-donor.sql` (`level_required=1`, `menu_key='finance.monitoring.authorization'`) dan `seed-menu-fund-otorisasi.sql` (SPVPHP: `fundraising.approval.master` view/edit/detail).

Query "badge pending" (dipakai FE [A5](#cell-a5)) — `list_pending` (`authorization.py:201-228`):

```sql
-- $1 entity_type, $2 {'PENDING','PROCESSING'}, $3 scope_branch (opsional)
SELECT s.id AS submission_id, s.status, s.payload->>'action' AS action, s.payload->>'donor_id' AS donor_id,
       CAST(s.submitted_at AS TEXT) AS submitted_at
FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) [AND s.branch_code = $3]
ORDER BY s.id DESC LIMIT 500
```

<a id="cell-b5"></a>
### Cell B5 · Dispatch (posting ke `fund.*`)

> 🧭 Tahap: DISPATCH · Dari: [00#cell-b6](../finance/00-authorization.md#cell-b6) · Lanjut: [B10](#cell-b10)

Pemanggil: `execute_dispatch` memanggil `dispatcher(payload=…, user_id=submitted_by, branch_code=submission.branch_code)` setelah klaim atomik `claim_dispatch`
(`service.py:292-330`). Hasil `donor_id` disimpan sebagai `result_entity_id`. **Batas transaksi**: `create_*`/`update_*` membuka koneksi **sendiri** (`get_pool().acquire()` + `conn.transaction()`,
`service.py:431-432, 502-503, 868-869, 977-978`) → seluruh penulisan `fund.*` atomik, **terpisah** dari transaksi submission (finalisasi `AUTHORIZED` terjadi sesudahnya; kegagalan di tengah → semua `fund.*` rollback).

Urutan eksekusi (create): `B3 validasi` → tx { B5.1 id & nomor → B5.2 `fund.donor` → B5.3 detail → B5.4 rekening → B5.5 komitmen } → `AUTHORIZED`.
Update: `B3` → tx { B5.6 UPDATE `fund.donor` + detail → B5.4 ganti rekening → B5.5 ganti komitmen }.

```python
# create_individual / create_corporate (service.py:847-949 / 421-483)
join_date = date.fromisoformat(body.join_date[:10]) if body.join_date else None     # format salah → ValueError ditelan → NULL (tanpa error)
birth_date = serupa                                                                 # individu saja
donor_group = body.donor_group or ('R' if body.is_internal_employee == 'T' else 'N')# individu saja
async with pool.acquire() as conn, conn.transaction():
    donor_id = sql("B5.1.a"); donor_no = _next_donor_no(conn, 'P' | 'C')            # B5.1
    sql("B5.2"); sql("B5.3")
    await _replace_bank_accounts(conn, donor_id, body.bank_accounts)                 # B5.4
    await _replace_commitments(conn, donor_id, body.commitments)                     # B5.5
    return donor_id
```

#### B5.1 Identitas: `donor_id` & `donor_no`

```python
donor_id = nextval('fund.seq_donor')                                   # _next_id_gen → _SEQ_MAP['DONOR'] (service.py:34-57)
prefix = 'P' if individu else 'C'
row = sql("B5.1.b")                                                    # lock baris counter
if row:  new_id = row.last_id + 1;  sql("B5.1.c")
else:    max = sql("B5.1.d"); new_id = max + 1; sql("B5.1.e")          # baris counter belum ada
donor_no = prefix + str(new_id).zfill(7)                               # mis. 'P0074296'
```

```sql
-- B5.1.a
SELECT nextval('fund.seq_donor');
-- B5.1.b  (_next_donor_no, service.py:60-82)  -- $1 prefix 'P'|'C'
SELECT last_id FROM fund.custom_idgen WHERE idname='DONOR' AND idcode=$1 FOR UPDATE;
-- B5.1.c
UPDATE fund.custom_idgen SET last_id=$1 WHERE idname='DONOR' AND idcode=$2;      -- $1 last_id+1
-- B5.1.d  (hanya bila baris counter belum ada)
SELECT COALESCE(MAX(CAST(SUBSTRING(donorno, 2) AS INTEGER)), 0) FROM fund.donor WHERE donorno LIKE $1;   -- $1 prefix||'%'
-- B5.1.e
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('DONOR',$1,$2,'F');
```

> Output: `fund.custom_idgen (DONOR, P|C)` U (atau I bila baru) · sequence `fund.seq_donor` maju (tidak ikut rollback). `fund.id_gen` baris `DONOR` **tidak dipakai** (kode `DONOR`,`BANKACCOUNTLIST`,`DONORCOMMITMENT` selalu lewat `_SEQ_MAP`).

#### B5.2 `fund.donor` — INSERT (create)

SQL identik untuk individu (`service.py:874-882`) dan korporat (`:437-445`); beda hanya literal `donortype`:

```sql
INSERT INTO fund.donor
    (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz,
     economicsector, phonenumber, fax, addressstreet, addresskelurahan,
     addresskecamatan, addresscity, addresspostalcode, addressstate,
     idpropinsi, idnegara, marketerid, donortype, input_user, input_date)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,'C'|'P',CAST($21 AS VARCHAR),
        CASE WHEN CAST($21 AS VARCHAR) IS NULL THEN NULL ELSE NOW() END)
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `donorid` | `nextval('fund.seq_donor')` | sequence (B5.1.a) |
| `donorno` | `'P'|'C' + zfill(7)` | `custom_idgen` (B5.1) |
| `donorname` | `body.donor_name.upper()` | `payload.donor_name` (di-UPPER di server) |
| `status` | `body.status or 'A'` | `payload.status` (create: FE boleh kirim `N`) |
| `branchcode` | `body.branch_code or ''` | **`submission.branch_code`** (ditimpa dispatcher `authorization.py:123`) |
| `joindate` | `date.fromisoformat(join_date[:10])` atau `NULL` | `payload.join_date` |
| `npwp`, `npwz` | `or ''` | `payload.npwp`, `payload.npwz` |
| `economicsector` | `body.economic_sector or ''` | `payload.economic_sector` (kolom `varchar(1)`) |
| `phonenumber`, `fax` | `or ''` | `payload.phone_number`, `payload.fax` |
| `addressstreet`, `addresskelurahan`, `addresskecamatan`, `addresscity`, `addresspostalcode` | `or ''` | `payload.address_street/kelurahan/kecamatan/city/postal_code` |
| `addressstate` | `''` | konstanta |
| `idpropinsi`, `idnegara`, `marketerid` | `body.id_propinsi`, `id_negara`, `marketer_id` (NULL bila kosong) | payload |
| `donortype` | `'P'` (individu) / `'C'` (korporat) | literal |
| `input_user` | `CAST($21 AS VARCHAR)` = `user_id` | **maker** (`submission.submitted_by`), bukan approver |
| `input_date` | `NOW()` bila `input_user` tidak NULL | server |
| *tidak diisi* | `addresssubdistrict`, `referenceby`, `donorlevelid`, `donorgroup` (di `fund.donor`), `nonactivedate`, `nonactiveuser` | default NULL |

Struktur dikonfirmasi dengan `\d fund.donor` (DB dev): hanya `pk_donor(donorid)` — **tanpa unique pada `donorno`**, tanpa FK.

> Output: 1 baris `fund.donor`.

#### B5.3 `fund.individualdonor` / `fund.corporatedonor` — INSERT (create)

```sql
-- Individu (service.py:905-915)
INSERT INTO fund.individualdonor
    (donorid, gender, birthplace, birthdate, identitytype, identitynumber,
     religion, maritalstate, email, mobilephone, statusrumah,
     isinternalemployee, workidentitynumber, workareaid, workareaidinitial,
     workunit, workposition, workbusinessarea, fworkid,
     donorgroup, idpropinsioffice, officeaddress, officekelurahan, officekecamatan,
     officecity, officephonenumber, officepostalcode,
     corporatename, jobposition, couplename, child)
VALUES ($1,$2,$3,$4,'K',$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27,$28,$29,$30);

-- Korporat (service.py:468-472)
INSERT INTO fund.corporatedonor (donorid, corporation, siupp, cpname, cpemail, cpphonenumber, cpmobilenumber)
VALUES ($1,$2,$3,$4,$5,$6,$7);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `individualdonor.donorid` / `corporatedonor.donorid` | `donor_id` | B5.1 |
| `individualdonor.gender` | `gender or ''` | `payload.gender` |
| `birthplace` / `birthdate` | `birth_place or ''` / `date` atau NULL | `payload.birth_place` / `birth_date` |
| `identitytype` | `'K'` | konstanta (KTP) |
| `identitynumber` | `identity_number or ''` | payload |
| `religion` | `body.religion` (int/NULL) | payload |
| `maritalstate` | `marital_state or ''` | payload |
| `email` | `email or ''` (**tidak di-lowercase** saat create) | payload |
| `mobilephone`, `statusrumah` | `or ''` | `mobile_phone`, `status_rumah` |
| `isinternalemployee` | `is_internal_employee or 'F'` | payload |
| `workidentitynumber` | `work_identity_number or ''` | payload (NIP) |
| `workareaid`, `workareaidinitial` | `work_area_id`, `work_area_id_initial` | payload |
| `workunit`, `workposition`, `workbusinessarea` | `or ''` | payload |
| `fworkid` | `body.fwork_id` | payload |
| `donorgroup` | `body.donor_group or ('R' if T else 'N')` | payload (FE tidak mengirim → `R`/`N`) |
| `idpropinsioffice` | `id_propinsi_office` | payload |
| `officeaddress`, `officekelurahan`, `officekecamatan`, `officecity`, `officephonenumber`, `officepostalcode` | `or ''` | `office_*` |
| `corporatename`, `jobposition`, `couplename` | `or ''` | payload |
| `child` | `body.child` | payload |
| `corporatedonor.corporation` | `corporation or ''` (kolom `varchar(1)`) | `payload.corporation` |
| `siupp` | `or ''` | payload |
| `cpname`, `cpemail`, `cpphonenumber`, `cpmobilenumber` | `cp_name`, `cp_email`, `cp_phone`, `cp_mobile` (`or ''`) | payload |
| *tidak diisi* | individu: `language`, `lastformaleducation`, `incomepermonth`, `expensepermonth`, `workunitid`, `workpositionid`, `workbusinessareaid`, `officesubdistrict`, `officestate`; korporat: `tdp`, `locationtype`, `ownertype`, `establisheddate`, `establishedplace`, `contactperson`, `patronagecompany` | NULL |

> Output: 1 baris `individualdonor` **atau** 1 baris `corporatedonor` (PK `donorid`).

#### B5.4 Rekening bank — `fund.bankaccountlist` + `fund.donorbankaccount`

```python
# _replace_bank_accounts(conn, donor_id, bank_accounts)  (service.py:131-159) — dipakai create & update
old_ids = [r.bankaccountid for r in sql("B5.4.a")]
if old_ids:                                   # create: selalu kosong; update: rekening lama
    sql("B5.4.b"); sql("B5.4.c")
for acc in bank_accounts:                     # SEMUA baris dikirim FE, termasuk baris kosong (tidak difilter)
    ba_id = nextval('fund.seq_bankaccountlist')
    sql("B5.4.d"); sql("B5.4.e")
```

```sql
-- B5.4.a
SELECT bankaccountid FROM fund.donorbankaccount WHERE donorid = $1;
-- B5.4.b
DELETE FROM fund.donorbankaccount WHERE donorid = $1;
-- B5.4.c
DELETE FROM fund.bankaccountlist WHERE bankaccountid = ANY($1);               -- $1 = old_ids
-- B5.4.d
INSERT INTO fund.bankaccountlist
    (bankaccountid, bankaccountno, bankaccountname, bankcode, isdefault, bankaccountlisttype)
VALUES ($1, $2, $3, $4, 'F', 'D');
-- B5.4.e
INSERT INTO fund.donorbankaccount (bankaccountid, donorid) VALUES ($1, $2);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `bankaccountlist.bankaccountid` | `nextval('fund.seq_bankaccountlist')` | sequence |
| `bankaccountno` / `bankaccountname` / `bankcode` | `acc.bank_account_no or ''` / `…name or ''` / `…bank_code or ''` | `payload.bank_accounts[i]` (kolom `varchar(20)`/`200`/`10`) |
| `isdefault` | `'F'` | konstanta |
| `bankaccountlisttype` | `'D'` | konstanta (donor) |
| `donorbankaccount.bankaccountid`, `donorid` | `ba_id`, `donor_id` | sequence / B5.1 |

> Output: N baris `bankaccountlist` + N baris `donorbankaccount` (N = `len(bank_accounts)`); `bank_account_id` dari payload **diabaikan** (id selalu baru).

#### B5.5 Komitmen — `fund.donorcommitment`

```sql
-- _replace_commitments (service.py:162-174)
DELETE FROM fund.donorcommitment WHERE donorid = $1;                                   -- B5.5.a
INSERT INTO fund.donorcommitment (commitmentid, donorid, accountno, commitmentamount)
VALUES ($1, $2, $3, $4);                                                               -- B5.5.b per baris
```

| Kolom | Nilai | Asal |
|---|---|---|
| `commitmentid` | `nextval('fund.seq_donorcommitment')` | sequence |
| `donorid` | `donor_id` | B5.1 |
| `accountno` | `c.account_no or ''` | `payload.commitments[i].account_no` (`varchar(30)`) |
| `commitmentamount` | `c.commitment_amount or 0` | `payload.commitments[i].commitment_amount` (`numeric(30,2)`) |

> Output: N baris `donorcommitment`; pada update baris lama dihapus total lalu diisi ulang (id berubah).

#### B5.6 UPDATE (action `update`)

Pra-syarat: B3 (validasi ulang + cek cabang/tipe). `update_individual` (`service.py:954-1084`) / `update_corporate` (`:488-565`):

```python
row = sql("SELECT donorid FROM fund.donor WHERE donorid=$1")            # service.py:957 / 491; tidak ada → ValueError('Donatur Individu|Korporat tidak ditemukan')
await check_individual_rules(body, exclude_donor_id=donor_id)           # individu
async with pool.acquire() as conn, conn.transaction():
    sql("B5.6.a")                                                       # UPDATE fund.donor
    sql("B5.6.b") | sql("B5.6.c")                                       # UPDATE individualdonor | UPSERT corporatedonor
    _replace_bank_accounts(...)                                         # B5.4
    _replace_commitments(...)                                           # B5.5
```

```sql
-- B5.6.a  UPDATE fund.donor (identik individu service.py:981-998 & korporat :506-523)
UPDATE fund.donor SET
    donorname = $1, status = $2, joindate = $3, npwp = $4, npwz = $5, economicsector = $6,
    phonenumber = $7, fax = $8, addressstreet = $9, addresskelurahan = $10, addresskecamatan = $11,
    addresscity = $12, addresspostalcode = $13, idpropinsi = $14, idnegara = $15, marketerid = $16
WHERE donorid = $17;

-- B5.6.b  UPDATE fund.individualdonor (service.py:1020-1050)
UPDATE fund.individualdonor SET
    gender=$1, birthplace=$2, birthdate=$3, identitynumber=$4, religion=$5, maritalstate=$6, email=$7,
    mobilephone=$8, statusrumah=$9, isinternalemployee=$10, workidentitynumber=$11, workareaid=$12,
    workareaidinitial=$13, workunit=$14, workposition=$15, workbusinessarea=$16, fworkid=$17,
    idpropinsioffice=$18, officeaddress=$19, officekelurahan=$20, officekecamatan=$21, officecity=$22,
    officephonenumber=$23, officepostalcode=$24, corporatename=$25, jobposition=$26, couplename=$27,
    child=$28, donorgroup=$29
WHERE donorid = $30;

-- B5.6.c  UPSERT fund.corporatedonor (service.py:545-555)
INSERT INTO fund.corporatedonor (donorid, corporation, siupp, cpname, cpemail, cpphonenumber, cpmobilenumber)
VALUES ($1,$2,$3,$4,$5,$6,$7)
ON CONFLICT (donorid) DO UPDATE SET corporation = EXCLUDED.corporation, siupp = EXCLUDED.siupp,
    cpname = EXCLUDED.cpname, cpemail = EXCLUDED.cpemail, cpphonenumber = EXCLUDED.cpphonenumber,
    cpmobilenumber = EXCLUDED.cpmobilenumber;
```

| Kolom | Nilai | Catatan |
|---|---|---|
| `donor.donorname` | `body.donor_name.upper()` | dari payload |
| `donor.status` | `body.status` = **status DB saat dispatch** (`authorization.py:119`) | bukan dari payload |
| `donor.joindate` … `marketerid` | sama seperti B5.2 (`or ''`) | **seluruh kolom ditimpa** dari payload (nilai kosong menimpa data lama) |
| `donor.branchcode`, `donortype`, `donorno`, `input_user`, `input_date`, `nonactive*`, `addressstate` | **tidak diubah** | – |
| `individualdonor.email` | `(body.email or '').lower()` | di-lowercase hanya saat update |
| `individualdonor.donorgroup` | `body.donor_group or ('R' if T else 'N')` | FE tidak kirim → selalu `R`/`N` (menimpa nilai lama, mis. NULL pada data legacy) |
| `individualdonor.identitytype` | **tidak diubah** | – |
| `corporatedonor` | UPSERT; kolom `tdp`, `locationtype`, dst. tidak disentuh | – |

Tidak ada kolom `update_user`/`update_date` di `fund.donor` — jejak perubah hanya di `otorisasi.submission.submitted_by` + `approval_log`.

#### B5.7 Pencatatan hasil

Setelah dispatcher return `donor_id`: `_finalize_after_dispatch` → `UPDATE otorisasi.submission SET status='AUTHORIZED', result_entity_id=donor_id, dispatched_at=COALESCE(dispatched_at, NOW()), dispatch_error=NULL`
(`repo.py:389-403`; [00#cell-b6](../finance/00-authorization.md#cell-b6)). Dispatcher gagal → `revert_processing(sub_id, 'PENDING', safe_error(exc)[:500])`. **Tidak ada** baris `transhistoryofchanges`/`audit_log` untuk create/update donor
(audit_log hanya untuk toggle status, NPWZ, non aktivasi — BFF).

**Idempotensi & lock**: klaim `claim_dispatch` (hanya sekali per submission, `dispatch_started_at`); sweeper menangani `PROCESSING` macet. Lock: `custom_idgen … FOR UPDATE` (serial per prefix di dalam tx donor);
dispatcher update **tidak** mengunci baris `fund.donor` (lock `FOR UPDATE` hanya di guard submit dan terlepas saat `save-and-submit` selesai).

<a id="cell-b6"></a>
### Cell B6 · Aktif / Nonaktif (langsung)

> 🧭 Tahap: LANGSUNG · Dari: [A6](#cell-a6)

BFF `_toggle_status` (`donors.py:92-102`): `session_json(request)` → `PATCH api-python .../{kind}/{id}/status` dengan `params={**branch_scope, 'user_id': session_user_id}`; bila 200 → `audit.log('donor_status_changed', payload={donor_type, donor_id, status})` (gagal audit ditelan).
api-python: `in_scope(DONOR, donor_id, scope_branch)` (`router.py:131-137,173-179`; SQL `SELECT 1 FROM fund.donor d WHERE d.donorid = $1 AND d.branchcode = $scope`) → `toggle_status` (`service.py:1089-1106`):

```python
if status not in ('A', 'N'): raise ValueError('Status harus A atau N')
result = sql("B6.a")
if not result: raise ValueError('Donatur tidak ditemukan')
```

```sql
-- B6.a  -- $1 status, $2 donor_id, $3 actor (query user_id dari BFF)
UPDATE fund.donor SET
    status        = $1,
    nonactivedate = CASE WHEN CAST($1 AS VARCHAR) = 'N' THEN NOW() ELSE NULL END,
    nonactiveuser = CASE WHEN CAST($1 AS VARCHAR) = 'N' THEN CAST($3 AS VARCHAR) ELSE NULL END
WHERE donorid = $2 RETURNING donorid
```

> Output: `fund.donor` U (1 baris): `status`, `nonactivedate`, `nonactiveuser` (kosong bila diaktifkan). Tidak memeriksa tipe donor (individu/korporat) maupun submission pending; satu statement (tanpa `conn.transaction()` — atomik per statement).
> Catatan: `ValueError` dari `toggle_status` tidak ditangkap di router → handler global (⚠ lihat Catatan review #8).

<a id="cell-b7"></a>
### Cell B7 · Generate NPWZ (langsung)

> 🧭 Tahap: LANGSUNG · Dari: [A7](#cell-a7)

BFF `_generate_npwz` (`donor_extras.py:50-73`): `force && !_is_privileged(session.roles ∩ {SPVPHP, ADM})` → 403 `FORCE_DENIED`; gate `require_menu(menu donor, action='edit')`; kirim `{'force', 'user_id': user_id}` + `branch_scope`;
bila 200 → `audit.log('donor_npwz_generated', {donor_id, donor_no, kind, force, npwz_old, npwz_new})`. api-python `extras_router.py:41-63` (`in_scope(DONOR…)`) → `npwz_service.generate_npwz` (`npwz_service.py:210-307`):

```python
actor = require_actor(actor_id)                                         # MissingIdentityError → 400
async with pool.acquire() as conn, conn.transaction():
    row = sql("B7.a")                                                   # FOR UPDATE OF d; + AND TRIM(d.branchcode)=$2 bila scope
    if not row: ServiceError(404, 'NOT_FOUND', 'Donatur tidak ditemukan')
    sector = (row.economicsector or '').strip(); npwp_clean = re.sub(r'[.\-\s]', '', row.npwp or '')
    if not sector or not npwp_clean or (individu and not row.fworkid):
        ServiceError(422, 'VALIDATION_ERROR', 'Donor harus melengkapi data Bidang Pekerjaan, Bidang Usaha Dan NPWP' | '... Bidang Usaha Dan NPWP')
    if len(npwp_clean) < 6: ServiceError(422, 'VALIDATION_ERROR', 'NPWP tidak valid (minimal 6 digit)')
    prefix = corporate: 'B2' if corporation in ('C','F') else 'B1' ; individu: fnpwzcode.strip().replace('0','B') (kosong → 422 'Kode NPWZ Bidang Pekerjaan donor belum diisi (…)')
    if old_npwz and not force: ServiceError(409, 'NPWZ_EXISTS', 'Donor sudah memiliki NPWZ')
    counter = sql("B7.b")
    if counter: seq = last_id + 1; sql("B7.c") else: seq = 1; sql("B7.d")
    npwz = f'{prefix}.{seq:06d}.{sector}.{npwp[-6:-3]}.{npwp[-3:]}'
    if sql("B7.e"): ServiceError(409, 'NPWZ_DUPLICATE', 'NPWZ yang dihasilkan sudah dipakai donor lain')   # rollback → counter tidak naik
    sql("B7.f")
```

```sql
-- B7.a (individu; korporat: JOIN fund.corporatedonor cd, cd.corporation)  -- $1 donor_id [, $2 scope_branch]
SELECT d.donorid, d.donorno, d.npwp, d.npwz, d.economicsector, NULL AS corporation, fw.fnpwzcode AS fnpwzcode, idn.fworkid AS fworkid
FROM fund.donor d JOIN fund.individualdonor idn ON idn.donorid = d.donorid
LEFT JOIN fund.fieldofwork fw ON fw.fworkid = idn.fworkid
WHERE d.donorid = $1 [AND TRIM(d.branchcode) = $2] FOR UPDATE OF d;
-- B7.b  -- $1 'DONOR.EconomicSector', $2 sector
SELECT last_id FROM fund.custom_idgen WHERE idname = $1 AND idcode = $2 FOR UPDATE;
-- B7.c
UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = $2 AND idcode = $3;
-- B7.d
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES($1,$2,$3,'F');
-- B7.e
SELECT 1 FROM fund.donor WHERE npwz = $1 AND donorid <> $2 LIMIT 1;
-- B7.f
UPDATE fund.donor SET npwz = $1 WHERE donorid = $2;
```

| Tabel | Kolom | Nilai | Asal |
|---|---|---|---|
| `fund.custom_idgen` (`DONOR.EconomicSector`, kode sektor) | `last_id` | `+1` atau baris baru `1`, `locked='F'` | counter per sektor |
| `fund.donor` | `npwz` | `{prefix}.{seq:06d}.{sector}.{npwp[-6:-3]}.{npwp[-3:]}` | `fieldofwork.fnpwzcode`/`corporation`, `economicsector`, `npwp` |

> Output: 1 `custom_idgen` (U/I) + 1 `fund.donor` (U) dalam satu transaksi. Baris `donor` dikunci `FOR UPDATE OF d`.

<a id="cell-b8"></a>
### Cell B8 · Non Aktivasi massal (langsung)

> 🧭 Tahap: LANGSUNG · Dari: [A8](#cell-a8)

BFF `inactivation_process` (`donor_extras.py:179-206`): `require_menu(INACTIVATION, 'edit')` + role `SPVPHP`/`ADM` (`ROLE_DENIED` 403) + validasi `cutoff_date` & `expected_count:int` (422) → api-python `process_inactivation`
(`inactivation_service.py:128-167`) → audit `donor_inactivation_processed`.

```python
actor = require_actor(actor_id); cutoff = parse_cutoff(cutoff_date)       # format salah / > hari ini → 422 VALIDATION_ERROR
async with pool.acquire() as conn, conn.transaction():
    batch_id = nextval('migration.seq_uploadbatch')                        # B8.a
    sql("B8.b")                                                            # INSERT migration.uploadbatch
    n_ins = sql("B8.c")                                                    # kandidat dihitung ULANG di server → INSERT ... SELECT
    if n_ins == 0:                    ServiceError(422, 'VALIDATION_ERROR', 'Tidak ada donatur yang memenuhi kriteria non aktivasi')
    if n_ins != expected_count:       ServiceError(409, 'COUNT_MISMATCH', 'Jumlah kandidat berubah sejak preview (…)')   # rollback penuh
    n_upd = sql("B8.d")
    if n_upd != n_ins:                ServiceError(409, 'COUNT_MISMATCH', 'Data berubah saat diproses, silakan ulangi')
return {'batch_id': batch_id, 'affected': n_upd}
```

```sql
-- B8.b
INSERT INTO migration.uploadbatch (id_batch, upload_date, user_input) VALUES ($1, $2, $3);   -- batch_id, datetime.now(), actor.upper()[:20]
-- B8.c  ({cte} = _CANDIDATE_CTE, inactivation_service.py:23-38; + AND TRIM(d.branchcode)=$2 bila user single-branch)
INSERT INTO migration.tmp_donorinactivated (id_batch, donorid, donorname, lasttrxdate)
SELECT CAST($n AS integer), donor_id, donor_name, last_transaction_date FROM ({cte}) c;
--   cte: transaction.transaction t JOIN transactionitem ti JOIN accounttransactionitem ati JOIN fund.individualdonor di (ati.donorid)
--        JOIN fund.donor d ON status 'A'  WHERE ati.donorid IS NOT NULL AND COALESCE(di.isinternalemployee,'F')='F'
--        AND ti.mutationtype='C' AND ati.donorid <> 1  GROUP BY donor HAVING CAST(MAX(t.actualdate) AS date) <= $1 (cutoff)
-- B8.d
UPDATE fund.donor d SET status = 'N', nonactivedate = $1, nonactiveuser = $2          -- now(), actor.upper()[:30]
WHERE COALESCE(d.status, 'A') = 'A'
  AND EXISTS (SELECT 1 FROM migration.tmp_donorinactivated x WHERE x.id_batch = $3 AND x.donorid = d.donorid);
```

> Output: `migration.uploadbatch` I (1), `migration.tmp_donorinactivated` I (N), `fund.donor` U (N, `status='N'`). Hanya donor **individu** non-karyawan yang pernah bertransaksi (kredit) dan transaksi terakhirnya ≤ cutoff. Semua atomik; `COUNT_MISMATCH` → rollback penuh.

<a id="cell-b9"></a>
### Cell B9 · Query baca (list, detail, lookup, histori)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5), [A8](#cell-a8)

| Fungsi | Rujukan | Ringkasan SQL |
|---|---|---|
| `list_individual` / `list_corporate` | `service.py:570-661` / `238-331` | `fund.donor d JOIN fund.individualdonor id` (atau `corporatedonor cd`) `WHERE [d.status=$ ('A'/'N')] [AND d.branchcode=$scope] [AND LOWER(COALESCE(kolom,'')) LIKE $]`; urut `d.donorid ASC` (individu) / `DESC` (korporat); `LIMIT/OFFSET`; `page_size` ≤ 500. Kolom `search_by`: `donor_no/address/phone/email/mobile/identity` (individu), `…/npwp/corporation/siupp/cp_name/cp_email` (korporat); default nama/no/HP |
| `get_individual` / `get_corporate` | `service.py:666-812` / `336-416` | join `donor` + detail + `propinsi`, `negara`, `marketer`, `workarea`, `fieldofwork`; + `_get_bank_accounts` (`donorbankaccount JOIN bankaccountlist`) + `_get_commitments` (`donorcommitment`) |
| `in_scope(DONOR…)` | `distribution/scope_guard.py:74-77,107-113` | `SELECT 1 FROM fund.donor d WHERE d.donorid = $1 AND d.branchcode = $scope` → bila tidak → 404 `NOT_FOUND` |
| Histori | `history_service.py` | `transaction.accounttransactionitem ati JOIN transactionitem ti JOIN transaction t WHERE ati.donorid=$1 AND t.actualdate BETWEEN …` (+ export XLSX); `lookup/search` `fund.donor WHERE donorno/donorname ILIKE` |
| Kandidat non aktivasi | `inactivation_service.py:58-95` | `_CANDIDATE_CTE` ([B8](#cell-b8)) |

Router api-python dilindungi autentikasi antar-service `X-Internal-Token` (`shared/internal_auth.py`, dipasang `main.py:153`) — dipanggil BFF saja; `ping()` DB → 503 `DB_UNAVAILABLE` bila down.

<a id="cell-b10"></a>
### Cell B10 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Submit valid (create/update) | `PENDING` | `otorisasi.submission` I; `fund.*` tidak berubah | **202** `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false}` |
| `donor_name` kosong / NIP wajib / NIP duplikat / `action` salah | tidak dibuat | – | **422** pesan asli (ValueError) |
| Body tidak lolos pydantic (mis. tipe `int` berisi teks) | tidak dibuat | – | **422** pesan **generik** ⚠ ("Terjadi kesalahan pada server…") |
| Update: donor tidak ada / beda cabang / **donortype ≠ P (individu) / ≠ C (korporat)** | tidak dibuat | – | **422** "… tidak ditemukan di cabang submission" |
| Update: ada submission lain `PENDING`/`PROCESSING` | tidak dibuat | – | **409** "… masih memiliki perubahan yang menunggu otorisasi …" |
| PUT donor cabang lain (user single) | – | – | **404** (BFF `_donor_branch`) |
| Cabang di body ≠ primary (single) | – | – | **403** `BRANCH_DENIED` |
| Menu tidak punya aksi | – | – | **403** `MENU_DENIED` |
| Approve oleh non-approver donor (SPVACC/SPVKEU/SPVGA) | tetap `PENDING` | – | **403** "Anda tidak berwenang mengotorisasi jenis submission ini" |
| Approve oleh maker yang sama | tetap `PENDING` | – | ditolak (maker≠checker, [00#cell-b5](../finance/00-authorization.md#cell-b5)) |
| Approve sukses + dispatcher OK | `PROCESSING` → `AUTHORIZED`, `result_entity_id=donor_id` | `fund.*` I/U (B5) | – |
| Dispatcher gagal (NIP duplikat baru, kolom > panjang, donor hilang, DB error) | kembali `PENDING` + `dispatch_error` (≤500 char; DB error → pesan generik) | `fund.*` rollback | approve tetap membalas `PROCESSING`; error terlihat di drawer |
| Dispatcher mulai, hasil tak diketahui (restart) | `PROCESSING` + `PERLU_CEK_MANUAL` | mungkin sebagian | sweeper — [00#cell-b8](../finance/00-authorization.md#cell-b8) |
| Reject supervisor | `REJECTED` | tidak ada tulis `fund.*` | maker revisi dari layar Otorisasi ([00#cell-a5](../finance/00-authorization.md#cell-a5)); hold donor lepas karena status bukan PENDING/PROCESSING |
| Toggle status donor tak ada | – | – | `ValueError('Donatur tidak ditemukan')` tak ditangkap router ⚠ |
| NPWZ: sudah ada & `force=false` | – | – | **409** `NPWZ_EXISTS` |
| Non aktivasi: jumlah beda | – | rollback penuh | **409** `COUNT_MISMATCH` |

---

## Matriks skenario → data terbentuk

I = INSERT, U = UPDATE, D = DELETE; angka = jumlah baris; N = jumlah rekening, M = jumlah komitmen.

| Skenario | `otorisasi.submission` | `donor` | `individualdonor` | `corporatedonor` | `bankaccountlist` / `donorbankaccount` | `donorcommitment` | `custom_idgen` | Lain |
|---|---|---|---|---|---|---|---|---|
| Submit **create** individu/korporat (tahap ①) | I 1 `PENDING` | – | – | – | – | – | – | – |
| Submit **update** (tahap ①) | I 1 `PENDING` (+ `FOR UPDATE` donor, tanpa perubahan data) | – | – | – | – | – | – | – |
| Submit update, ada pending lain | – (409) | – | – | – | – | – | – | – |
| Approve **create individu** (②) | U → `AUTHORIZED` | I 1 (`donortype='P'`) | I 1 | – | I N / I N | I M | U 1 (`DONOR`,`P`) | `seq_donor` +1 |
| Approve **create korporat** (②) | U → `AUTHORIZED` | I 1 (`donortype='C'`) | – | I 1 | I N / I N | I M | U 1 (`DONOR`,`C`) | – |
| Approve **update individu** (②) | U → `AUTHORIZED` | U 1 | U 1 | – | D (rek. lama) + I N / D + I N | D (lama) + I M | – | status DB dipertahankan |
| Approve **update korporat** (②) | U → `AUTHORIZED` | U 1 | – | U/I 1 (upsert) | D + I N / D + I N | D + I M | – | – |
| Create/update individu internal (`T`) tanpa NIP / NIP duplikat | tetap `PENDING` + `dispatch_error` | – (rollback) | – | – | – | – | – | – |
| Reject | `REJECTED` | – | – | – | – | – | – | – |
| Aktifkan / Nonaktifkan | – | U 1 (`status`, `nonactivedate`, `nonactiveuser`) | – | – | – | – | – | `audit_log donor_status_changed` (DB auth) |
| Generate NPWZ | – | U 1 (`npwz`) | – | – | – | – | U/I 1 (`DONOR.EconomicSector`, sektor) | `audit_log donor_npwz_generated` |
| Non aktivasi massal (K kandidat) | – | U K (`status='N'`) | – | – | – | – | – | `migration.uploadbatch` I 1; `tmp_donorinactivated` I K; `audit_log donor_inactivation_processed` |
| Histori / daftar / detail | – | – | – | – | – | – | – | read-only |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Route & menu | A1 | `web-vue/.../fundraising/routes.ts:5-40`, `menu-keys.ts:109-110` | – |
| Form & payload | A2, A4 | `IndividualDonorFormView.vue:89-136,233-264`; `CorporateDonorFormView.vue:92-137,187-210` | – |
| Lookup | A3 | `donors/service.py:179-233`; BFF `donors.py:107-149` | – |
| BFF → save-and-submit | B1 | `bff-api/.../donors.py:47-62,203-224,288-309` | – |
| Gate approver | B1/B4 | `bff-api/.../finance/monitoring.py:60-63,166-220` | – |
| Model | B2 | `donors/schema.py:145-221`; `authorization.py:75-78` | – |
| Submit guard | B3 | `donors/authorization.py:81-100,141-188`; `service.py:817-842` | B3.a–B3.d |
| Simpan submission | B4 | `finance/monitoring/authorization/service.py:587-598,495-545` | `otorisasi.submission` I |
| Dispatcher | B5 | `donors/authorization.py:103-138`; `service.py:292-330` | – |
| ID & nomor donor | B5.1 | `service.py:34-82` | B5.1.a–e |
| INSERT `fund.donor` | B5.2 | `service.py:436-466` / `873-903` | B5.2 |
| INSERT detail | B5.3 | `service.py:467-480` / `904-946` | B5.3 |
| Rekening / komitmen | B5.4, B5.5 | `service.py:131-174` | B5.4.a–e, B5.5.a–b |
| UPDATE | B5.6 | `service.py:504-565` / `979-1084` | B5.6.a–c |
| Finalisasi | B5.7 | `authorization/repo.py:389-403` | – |
| Aktif/Nonaktif | B6 | `donors.py:92-102`; `service.py:1089-1106` | B6.a |
| NPWZ | B7 | `donor_extras.py:50-87`; `npwz_service.py:210-307` | B7.a–f |
| Non aktivasi | B8 | `donor_extras.py:179-206`; `inactivation_service.py:128-167` | B8.a–d |
| Baca | B9 | `service.py:238-812`; `history_service.py` | – |

## Catatan review

Fakta dari kode & DB dev (read-only). ⚠ = potensi masalah / perlu keputusan.

1. ⚠ **Donor legacy tidak bisa diubah (`donortype`)**. `_DONOR_TYPE = {individual:'P', corporate:'C'}` (`authorization.py:41`) dan `_load_donor` memfilter `donortype = $2` (`:90-100`) di guard **dan** dispatcher.
   Di DB dev: `fund.donor` 73.247 baris → `donortype='I'` = **73.245** (semua donor individu hasil migrasi, ber-`individualdonor`), `P` = 1 (`P0074295`, input via UI), `C` = 1. Daftar/detail memakai `JOIN individualdonor` tanpa filter tipe, sehingga donor `'I'` tampil dan bisa dibuka,
   tetapi `PUT` → submission ditolak **422 "Donatur Individu {id} tidak ditemukan di cabang submission"**. Insert zis_multi_bank memakai `'P'` (`finance/upload/zis_multi_bank/commit.py:84`). Perlu keputusan: normalisasi `'I'`→`'P'` atau longgarkan filter (verifikasi apakah prod bernasib sama).
2. ⚠ **Edit memakai snapshot penuh → menimpa perubahan langsung**. `UPDATE fund.donor` menimpa `npwz`, `marketerid`, dst. dari payload (`or ''`). Hold hanya menahan *submission lain*, bukan jalur langsung: bila **Generate NPWZ** (B7) atau perubahan lain terjadi antara submit dan approve, approve menimpa `npwz` dengan nilai lama/kosong
   (FE mengirim `npwz` hasil load). Status aman (diambil dari DB saat dispatch, `authorization.py:119`), tetapi `npwz` tidak.
3. ⚠ **`donorgroup` individu berubah pada setiap edit**. FE tidak mengirim `donor_group`; `update_individual` selalu menulis `body.donor_group or ('R' if T else 'N')` (`service.py:1080`). Di DB dev `individualdonor.donorgroup` NULL untuk 73.245 baris legacy → baris yang diedit berubah NULL→`N`/`R`.
4. ⚠ **Tidak ada validasi panjang/enum di FE-BE**; DB menolak saat approve. Kolom `economicsector`, `corporation`, `gender`, `status`, `maritalstate`, `isinternalemployee` = `varchar(1)`; `addresscity`/`addresskecamatan` 50, `addresskelurahan` 100, `addressstreet` 200, `donorname` 200, `bankaccountno` 20 (`\d` DB dev).
   FE tanpa `maxlength` untuk kota/kecamatan/kelurahan/jalan/nama; guard tidak mengecek panjang → error DB baru muncul di dispatcher: submission kembali `PENDING` dengan `dispatch_error` **generik** (`safe_error` menyamarkan `PostgresError`), pengaju sudah menerima toast sukses.
5. ⚠ **Pesan 422 generik untuk error pydantic** pada submit: `PydanticValidationError` ada di `_NEVER_USER_FACING` (`shared/errors.py:47-54`) sehingga `safe_error` mengembalikan "Terjadi kesalahan pada server…" meski statusnya 422 (mis. `religion` bukan angka, `donor_name` hilang).
6. ⚠ **Nama/NIP tidak atomik terhadap submission lain**: cek NIP unik hanya terhadap `fund.individualdonor` yang sudah ada (ADR-0002 mengakui); dua submission create dengan NIP sama lolos submit, yang kedua gagal saat dispatch. Tidak ada unique index: `fund.donor.donorno` tanpa constraint dan DB dev sudah memuat **95 grup `donorno` ganda** (legacy).
   `_next_donor_no` bila baris counter belum ada memakai SELECT-lalu-INSERT tanpa lock (dua tx bersamaan bisa menduplikasi) — baris `P`/`C` saat ini sudah ada. Observasi: `custom_idgen (DONOR,'C').last_id = 2` sedangkan hanya `C0000001` yang ada (sebab tidak diverifikasi).
7. ⚠ **Inkonsistensi create vs update**: `email` di-lowercase hanya pada update (`service.py:1058`), tidak pada create (`:924`); `identitytype='K'` hanya di create; `join_date` kosong/invalid → `joindate` NULL tanpa error (create tidak mengisi default hari ini); `status` pada create bisa `N` (FE tidak men-disable saat tambah); baris rekening/komitmen kosong ikut tersimpan (FE tidak memfilter).
8. ⚠ **Toggle status**: `ValueError('Status harus A atau N')`/`'Donatur tidak ditemukan'` dilempar dari `toggle_status` tanpa `try/except` di router (`router.py:131-137,173-179`) → ditangani handler global (bukan 4xx bersih). Toggle tidak memeriksa tipe donor/submission pending dan memakai `donorid` lintas jenis (individu/korporat) pada path mana pun.
9. ⚠ **Gating FE**: tombol Tambah/Ubah/Aktif-Nonaktif tidak memakai `usePermission` (`IndividualDonorView.vue`, `CorporateDonorView.vue`); user hanya-`view` melihat tombol lalu menerima 403. Kolom `join_date` di daftar tidak lewat `dmy()` (aturan proyek: tampil `DD-MM-YYYY`). Error simpan tampil di banner (tanpa `toast.error`) — beda dari aturan "async feedback".
10. ⚠ **Cabang**: FE tidak punya pemilih cabang; user all-access membuat donor di `primary_branch` (fallback `'001'`) — `resolve_branch` (`session_ctx.py:55-76`). Pada update, bila `fund.donor.branchcode` NULL/kosong (`detail.branch_code` falsy) BFF memakai `primary_branch`/`'001'`, yang tak cocok dengan `branchcode = $3` → 422. DB dev: semua donor ber-`branchcode` 3 karakter.
11. ⚠ **Audit**: tidak ada `update_user/update_date` pada `fund.donor` dan tidak ada `transhistoryofchanges`/`audit_log` untuk create/update donor; jejak hanya `otorisasi.submission`/`approval_log` (payload berisi PII, dibatasi tampil via gate `view` approver — ADR-0002 §4). `fund.id_gen` baris `DONOR`/`BANKACCOUNTLIST`/`DONORCOMMITMENT` basi (tidak dipakai; sequence `fund.seq_*` otoritatif: `seq_donor.last_value` = `max(donorid)` = 90.945).
12. Tidak sempat diverifikasi: isi `isf_auth.role_menu` aktual di dev untuk `fundraising.approval.master`/`fundraising.donor.*` (DB auth tidak dibuka), dan perilaku sweeper khusus donor (generik, lihat 00).
