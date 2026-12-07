# TSD General Affair / Aset — Master Jenis Aset & Registrasi Aset Tetap (tabel `personalia.*` · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul General Affair / Aset · review DB & alur proses |
| Fungsi | (1) Parameter **Jenis Aset** + pemetaan **GL Interface** (akun penyusutan); (2) **Registrasi aset** baru; (3) **Ubah metadata non-finansial** aset; (4) baca: daftar, detail, lookup, laporan |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `generalaffair.parameter.asset-type` (jenis aset) · `generalaffair.asset.list` (daftar/registrasi/ubah) · `generalaffair.report.asset-list` (laporan, read-only) |
| entity_type | **tidak ada** — jalur ini menulis langsung (ADR-0004 O2: hybrid). Ubah nilai perolehan / hapus aset → `ga_asset_mutation` ([01b](01b-assets-depreciation-mutation.md)) |
| Tabel utama | `personalia.glinterfacecontainer`, `fixedassettype`, `glinterfacemember`, `depreciableasset`, `fixedasset` |
| File acuan FE | `web-vue/src/modules/generalaffair/views/assets/{AssetTypeView,FixedAssetListView,FixedAssetFormView,FixedAssetDetailView,AssetReportView}.vue`, `modules/generalaffair/routes.ts:29-65,118-122`, `menu.ts:19-61` |
| File acuan BFF | `bff-api/app/modules/generalaffair/assets.py` |
| File acuan api-python | `api-python/app/modules/generalaffair/assets/{router,schema,service,repo}.py`; scope cabang `app/modules/distribution/scope_guard.py:100-113` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. ADR terkait: `docs/adr/0004-otorisasi-generalaffair-asset.md`
> (O2 hybrid master), `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`. Mesin maker-checker dan Proses Depresiasi ada di
> [01b-assets-depreciation-mutation.md](01b-assets-depreciation-mutation.md) dan [../finance/00-authorization.md](../finance/00-authorization.md).

Ringkasan:

1. **Jenis Aset** (`/generalaffair/parameter/asset-type`) menulis `glinterfacecontainer` + `fixedassettype` + 9 baris `glinterfacemember`
   dalam satu transaksi DB. **Tanpa otorisasi, tanpa riwayat perubahan** (hanya audit metadata di BFF).
2. **Registrasi aset** (`POST /assets`) menulis 2 baris: `personalia.depreciableasset` (induk) + `personalia.fixedasset` (detail), jadwal depresiasi awal
   dihitung server (`compute_initial_schedule`). Langsung, tanpa otorisasi.
3. **Ubah aset** (`PUT /assets/{id}`) bercabang di api-python: bila `status='2'` (hapus) **atau** `init_value` berubah (atau aset sudah berstatus 2) →
   `save_and_submit(ga_asset_mutation)` HTTP 202 (dirinci di 01b); selain itu → `update_asset_direct` (dokumen ini, Cell B5.5).
4. Laporan Daftar Aset (`/report/assets`) read-only via report-api (`dwh.v_ga_fixed_asset`) — hanya dicatat di [Cell A5](#cell-a5).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route & akses"]
        A2["A2 Layar: AssetTypeView · FixedAssetFormView"]
        A3["A3 Lookup: jenis aset · COA · cabang"]
        A4["A4 Simpan: POST/PUT asset-types · POST/PUT assets"]
        A5["A5 Daftar · detail · laporan"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(key, action) · _strip_reserved · session_json · audit"]
    end
    subgraph API["api-python"]
        B2["B2 AssetTypeBody · FixedAssetCreate · FixedAssetUpdate"]
        B3["B3 Validasi (domain + DB lookup)"]
        B4["B4 conn.transaction() + urutan tulis"]
        B5["B5.1–B5.5 INSERT/UPDATE personalia.*"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        T1[("glinterfacecontainer · fixedassettype · glinterfacemember")]
        T2[("depreciableasset · fixedasset")]
    end
    A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> B5
    B5 --> T1
    B5 --> T2
    B3 -- "PUT assets: status=2 / init_value berubah" --> X(["→ 01b: ga_asset_mutation (otorisasi)"])
    A5 -. GET .-> B1
```

> Tidak ada fase ①/② (tidak ada maker-checker) pada dokumen ini: semua tulis terjadi sinkron di request.

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (jenis aset, registrasi, ubah) | FE → SIMPAN | A2, A3 | B1 |
| [A5](#cell-a5) | Daftar, detail, laporan | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Tulis per tabel (B5.1–B5.5) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Query baca | Referensi | A3, A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/generalaffair/parameter/asset-type` | `generalaffair-asset-type` | `AssetTypeView.vue` (modal create/edit/view) | `generalaffair.parameter.asset-type` |
| `/generalaffair/asset/list` | `generalaffair-asset-list` | `FixedAssetListView.vue` | `generalaffair.asset.list` |
| `/generalaffair/asset/list/new` | `generalaffair-asset-create` | `FixedAssetFormView.vue` (mode tambah) | `generalaffair.asset.list` |
| `/generalaffair/asset/list/:id` | `generalaffair-asset-detail` | `FixedAssetDetailView.vue` | `generalaffair.asset.list` |
| `/generalaffair/asset/list/:id/edit` | `generalaffair-asset-edit` | `FixedAssetFormView.vue` (mode ubah, `:id` = `deprassetid`) | `generalaffair.asset.list` |
| `/generalaffair/report/asset-list` | `generalaffair-report-asset-list` | `AssetReportView.vue` | `generalaffair.report.asset-list` |

Rujukan: `web-vue/src/modules/generalaffair/routes.ts:29-65,118-122`; menu sidebar `menu.ts:19,29,61`; key terdaftar `web-vue/src/shared/constants/menu-keys.ts:104-107`.

```python
# guard navigasi (app/router/guards.ts)
if to.meta.menu_key and not auth.hasMenu(to.meta.menu_key): redirect('dashboard', denied=key)   # kosmetik; BFF tetap 403
# gating tombol (usePermission(menu_key)):
AssetTypeView   : canAdd  → tombol Tambah ; canEdit → ikon Ubah ; canDetail → ikon Lihat
FixedAssetList  : canAdd  → tombol Tambah ; canDetail → ikon Lihat ; canEdit → ikon Ubah
FixedAssetDetail: canEdit → tombol "Ubah Asset"
```

- Aksi menu yang dipakai BFF: `view`, `detail`, `tambah`, `edit` (tidak ada `hapus` — tidak ada DELETE aset/jenis aset).
- Tab/kolom **cabang** (`BranchSelect`) hanya tampil bila `auth.user.branch_access === 'all'` (`FixedAssetListView.vue:162`, `FixedAssetFormView.vue:308`).
- Role seed (ADR-0004): `GA`/`ADM` = `view, detail, tambah, edit` pada menu aset; `SPVGA` = `view, detail`; `QAC` = `view` laporan. Sumber: `infra/db/migrations/seed/seed-menu-ga-fixed-asset.sql`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**A2.1 — `AssetTypeView.vue`** (modal; komponen `Modal`, `Input`, `Select`, `SearchSelect`, `TablePagination`, `Button`)

| Label | v-model (`form.*`) | Tipe | Wajib | Validasi FE (`save()`) | Masuk payload |
|---|---|---|---|---|---|
| Nama Jenis Aset | `name` | string | ya | kosong → "Nama jenis aset wajib diisi" | `name` |
| Kode | `code` | string | tidak | – | `code` (`'' → null`) |
| Deskripsi | `description` | string | tidak | – | `description` (`'' → null`) |
| Grup Aset | `parent_type_id` | number | ya | kosong → "Grup aset wajib dipilih" | `parent_type_id` |
| Disusutkan? | `is_depreciable` (`T`/`F`; `F` → `depreciation_months = 0`) | `'T'|'F'` | – | – | `is_depreciable` |
| Masa manfaat (bulan) | `depreciation_months` (default 48 saat tambah) | number | ya bila `T` | `T` dan ≤ 0 → "Masa manfaat harus > 0 bulan…" | `depreciation_months` |
| 9 baris GL Interface | `gl_interfaces[i].account_code` via `SearchSelect` (remote COA) | string \| null | tidak | – | `gl_interfaces[]` `{code, description, account_code, account_name}` |

Sembilan kode GL Interface tetap (`AssetTypeView.vue` `DEFAULT_GLI` = `schema.py:9-19` `DEFAULT_GLI_MEMBERS`): `ASSET_T`, `DEPR_T`, `COST_T`, `ASSET_K`, `DEPR_K`, `COST_K_ZA`, `COST_K_IFT`, `COST_K_IFTT`, `COST_K_WA`.

**A2.2 — `FixedAssetFormView.vue`** (mode tambah/ubah; `DateField`, `AmountInput`, `SearchSelect`, `BranchSelect`; `<input>`/`<select>` native)

| Label | v-model (`form.*`) | Tipe | Wajib | Validasi FE (`validate()` :125-142) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Nomor Register | `register_number` (maxlength 20) | string | ya | kosong → "Nomor register aset wajib diisi" | `<input>` | `register_number` (trim) |
| Jenis Asset | `asset_type_id` | number | ya | kosong → "Jenis aset wajib dipilih" | `SearchSelect` | `asset_type_id` |
| Nama Asset | `name` (max 100) | string | ya | kosong → "Nama aset wajib diisi" | `<input>` | `name` |
| Model / Merk | `model` | string | tidak | – | `<input>` | `model` (`'' → null`) |
| Kategori | `category` `T`/`K` | `'T'|'K'` | ya | – | `<select>` | `category` |
| Jenis Dana | `fund_entity` (tampil bila `K`) | 1–4 | ya bila `K` | "Jenis dana wajib dipilih untuk Aset Kelolaan" | `<select>` | `fund_entity` (`K` saja, else `null`) |
| Cabang | `branch_code` (tampil bila tambah & all-access) | string | – | – | `BranchSelect` | `branch_code` (hanya all-access) |
| Deskripsi | `description` (max 300) | string | tidak | – | `<textarea>` | `description` |
| Tgl Perolehan | `register_date` (default `todayIso()`) | ISO date | ya | "Tanggal perolehan wajib diisi" | `DateField` | `register_date` |
| Nilai Perolehan | `init_value` | number | ya | `!init_value \|\| ≤ 0` → "Nilai perolehan harus lebih dari 0" | `AmountInput` | `init_value` |
| Status Asuransi | `is_insured` `T`/`F` | `'T'|'F'` | – | – | `<select>` | `is_insured` |
| Jatuh Tempo Asuransi | `insurance_due_date` (bila `T`) | ISO date | ya bila `T` | "Tanggal jatuh tempo asuransi wajib diisi" | `DateField` | `insurance_due_date` (else `null`) |
| STNK | `stnk_due_date` (tampil bila `isVehicle` = `parent_type_code === '03'`) | ISO date | tidak | – | `DateField` | `stnk_due_date` |
| Status / Penghapusan (mode ubah) | `status`, `retire_date`, `retire_reason`, `retire_description` | – | – | lihat [01b Cell A2](01b-assets-depreciation-mutation.md#cell-a2) | – | hanya dikirim saat ubah |

`needsAuthorization` (`FixedAssetFormView.vue:74-81`): `true` bila mode ubah dan (`status==='2'` atau `init_value` ≠ nilai awal) → tombol berlabel "Ajukan Otorisasi" dan muncul `Alert` — alurnya di 01b.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Layar | Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|---|
| AssetType | mount | `GET /api/generalaffair/asset-types/groups` | opsi Grup Aset (`isdetail='F'`) |
| AssetType | mount, cari, ganti halaman | `GET /api/generalaffair/asset-types?search&parent_type_id&page&page_size` | daftar (paging 25) |
| AssetType | buka modal / ketik di combobox COA | `GET /api/generalaffair/asset-types/lookup/coa?search&limit=50` | opsi akun GL (`transaction.account`, `is_detail='T'`) |
| AssetType | buka Ubah/Lihat | `GET /api/generalaffair/asset-types/{id}` | detail + 9 baris GL |
| FixedAssetForm | mount (`loadTypes`) | `GET /api/generalaffair/assets/lookup/types` | opsi Jenis Asset + masa manfaat + `parent_type_code` |
| FixedAssetForm | mount mode ubah (`loadExisting`) | `GET /api/generalaffair/assets/{id}` | isi awal form; gagal → toast + kembali ke daftar |
| FixedAssetForm | komponen `BranchSelect` | `GET /api/generalaffair/assets/lookup/branches` | opsi cabang (all-access) |
| FixedAssetList | mount | `GET .../assets/lookup/types`, `GET .../assets/pending`, `GET .../assets` (paralel) | filter jenis; badge "Menunggu Otorisasi"; tabel |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

**A4.1 — Simpan Jenis Aset** (`AssetTypeView.vue` `save()`): `saving=true` → POST (tambah) / PUT `/{id}` (ubah) → toast sukses → tutup modal → reload daftar; `catch` → `toast.error(e.message)`; `finally saving=false`.

```json
POST /api/generalaffair/asset-types
{ "name": "KENDARAAN RODA EMPAT", "code": null, "description": null, "parent_type_id": 3,
  "depreciation_months": 96, "is_depreciable": "T",
  "gl_interfaces": [
    {"code":"ASSET_T","description":"GL ASSET TETAP","account_code":"150101","account_name":"Kendaraan"},
    {"code":"DEPR_T","description":"GL AKUMULASI PENYUSUTAN ASSET TETAP","account_code":"150201","account_name":"Akum. Peny. Kendaraan"},
    {"code":"COST_T","description":"GL BIAYA PENYUSUTAN ASSET TETAP","account_code":"610101","account_name":"Biaya Peny. Kendaraan"},
    {"code":"ASSET_K","description":"GL ASSET KELOLAAN","account_code":null,"account_name":null}
    /* … 9 kode; yang belum diisi → null */ ] }
```
> Nilai akun pada contoh adalah ilustrasi bentuk payload, bukan data aktual.

**A4.2 — Registrasi aset** (`FixedAssetFormView.vue` `submitForm()` :144-198): `validate()` → bila gagal tampil `Alert`, tidak ada request. `saving=true` → `POST /api/generalaffair/assets` → toast "Aset tetap berhasil ditambahkan" → `router.push(generalaffair-asset-list)`.

```json
POST /api/generalaffair/assets
{ "register_number": "INV-2026-001", "asset_type_id": 12, "name": "Laptop Dell Latitude", "model": "5440",
  "category": "T", "fund_entity": null, "description": null, "register_date": "2026-12-01",
  "init_value": 18000000, "is_insured": "F", "insurance_due_date": null, "stnk_due_date": null,
  "branch_code": "001" }
```
`branch_code` hanya disertakan bila `branch_access==='all'`; untuk single-branch BFF yang memaksa ([B1](#cell-b1)).

**A4.3 — Ubah aset** (`PUT /api/generalaffair/assets/{id}`): payload sama + `status`, `retire_date`, `retire_reason`, `retire_description`. Respons `requires_approval: true` → toast "…diajukan untuk otorisasi SPVGA"; `false` → toast "Data aset berhasil diperbarui". Semua `catch` → `formError` + `toast.error(e.message)`; `finally saving=false`. Penanganan status: pesan dari `ApiError` (401 → sesi habis, ditangani `client.ts`; 403 `MENU_DENIED`/`BRANCH_DENIED`; 400/422 `VALIDATION_ERROR` pesan server; 409 hanya pada jalur otorisasi — 01b).

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, laporan

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET) · Referensi: [B7](#cell-b7)

| Aksi | Layar | Endpoint | Catatan |
|---|---|---|---|
| Daftar aset | `FixedAssetListView` | `GET /assets` | Filter: search, jenis, kategori (`T`/`K`), status (`1`/`2`), cabang (all-access). Paginator di atas, 25 baris. Nilai `dmy()` untuk tanggal |
| Badge "Menunggu Otorisasi" | idem | `GET /assets/pending` | `pendingMap[asset_id]`; hanya submission `ga_asset_mutation` yang punya `asset_id` |
| Detail + riwayat depresiasi | `FixedAssetDetailView` | `GET /assets/{id}` | Tab Data & Depresiasi (`depreciation_history`) |
| Laporan Daftar Aset | `AssetReportView` | `GET /report/assets`, `GET /report/assets/export.xlsx` | BFF → report-api (`/api/generalaffair/report/assets`); read-only, tidak menulis DB. Di luar cakupan tulis |
| Hapus aset / jenis aset | – | – | **Tidak ada** (tidak ada endpoint DELETE) |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

File: `bff-api/app/modules/generalaffair/assets.py` (prefix `/api/generalaffair`; target `api-python` `/api/generalaffair/...`).

| Method + path BFF | `require_menu` (key, action) | Cabang | Yang di-inject/ditimpa BFF | Target api-python | Rujukan |
|---|---|---|---|---|---|
| `GET /asset-types/groups` | `generalaffair.parameter.asset-type`, `view` | – | – | `GET /asset-types/groups` | `assets.py:85-91` |
| `GET /asset-types/lookup/coa` | idem, `view` | – | – | `GET /asset-types/lookup/coa` | `:94-105` |
| `GET /asset-types` | idem, `view` | – | – | `GET /asset-types` | `:108-123` |
| `GET /asset-types/{id}` | idem, `detail` | – | – | `GET /asset-types/{id}` | `:126-133` |
| `POST /asset-types` | idem, `tambah` | – | body: `session_json(branch_field=None)` + `_strip_reserved`; audit `ga_asset_type_created` | `POST /asset-types` | `:136-146` |
| `PUT /asset-types/{id}` | idem, `edit` | – | idem; audit `ga_asset_type_updated` | `PUT /asset-types/{id}` | `:149-163` |
| `GET /assets/lookup/types` | `require_any_menu(asset.list, report.asset-list)`, `view` | – | – | `GET /assets/lookup/types` | `:168-174` |
| `GET /assets/lookup/branches` | any(`asset.list`, `asset.depreciation`, `report.asset-list`), `view` | – | – | `GET /assets/lookup/branches` | `:177-183` |
| `GET /assets` | `generalaffair.asset.list`, `view` | `_resolve_optional_branch`: all-access → param `branch` (kosong/`ALL` = semua); single → dikunci `primary_branch`, cabang lain → 403 `BRANCH_DENIED` | param `branch_code` | `GET /assets` | `:279-304` |
| `GET /assets/pending` | `asset.list`, `view` | `branch_scope(request)` → `scope_branch` (single) | – | `GET /assets/pending` | `:268-274` |
| `GET /assets/{id}` | any(`asset.list`, `approval.asset`), `detail` | `branch_scope` | – | `GET /assets/{id}` | `:327-334` |
| `POST /assets` | `asset.list`, `tambah` | `session_json(identity=('user_id',), force_branch=True)` → `branch_code` dipaksa sesuai sesi | `_strip_reserved(body)`; `user_id = session_user_id`; `branch_code = body['branch_code']`; audit `ga_asset_created` | `POST /assets` | `:307-324` |
| `PUT /assets/{id}` | `asset.list`, `edit` | `branch_scope`; `branch_field=None` (branch tidak diterima dari client) | `_strip_reserved`; `user_id` dari sesi; audit `ga_asset_updated` | `PUT /assets/{id}?scope_branch=` | `:337-364` |

`_RESERVED_KEYS` (`assets.py:35-52`) dibuang dari body client: `action, asset_id, before, entity_type, module, user_id, inputer_id, input_user, submitted_by, created_by, updated_by, rows, total_amount, summary, items, preview_rows`.
Audit (`_audit`, `assets.py:68-76`) menulis metadata saja lewat `request.app.state.audit` (DB auth `isf_auth.audit_log`), kegagalan ditelan (`except Exception: pass`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**`AssetTypeBody`** (`schema.py:74-111`) · `extra='ignore'`

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `name` | str 1–100 | ya | – | strip + **UPPER**; kosong → "Nama jenis aset wajib diisi" |
| `code` | str ≤10 \| None | tidak | None | strip; UPPER bila ada |
| `description` | str ≤100 \| None | tidak | None | strip |
| `parent_type_id` | int > 0 | ya | – | – |
| `depreciation_months` | int 0–1200 | tidak | 0 | – |
| `is_depreciable` | str \| None | tidak | None → `'T'` bila bulan > 0 else `'F'` | harus `T`/`F`; `T` dengan bulan ≤ 0 → "Masa manfaat (bulan) harus > 0…" |
| `gl_interfaces` | list[`GLInterfaceItemIn`] | tidak | `[]` | `code` ∈ 9 kode (UPPER), selain itu "Kode GL Interface tidak dikenal" |

**`FixedAssetCreate`** (`schema.py:114-189`) · `extra='ignore'`

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `register_number` | str 1–20 | ya | – | strip + UPPER; kosong → error |
| `asset_type_id` | int > 0 | ya | – | – |
| `name` | str 1–100 | ya | – | strip + UPPER |
| `model` | str ≤100 \| None | tidak | None | UPPER |
| `category` | str | tidak | `'T'` | UPPER ∈ {`T`,`K`} |
| `fund_entity` | int \| None | wajib bila `K` | None | `K`: ∈ {1,2,3,4}; `T`: dipaksa `None` |
| `description` | str ≤300 \| None | tidak | None | strip |
| `register_date` | date | ya | – | – |
| `init_value` | Decimal | ya | – | bukan NaN/Inf; > 0 |
| `is_insured` | str \| bool | tidak | `'F'` | `T`/`F` (bool dipetakan); `T` → `insurance_due_date` wajib; `F` → `insurance_due_date=None` |
| `insurance_due_date`, `stnk_due_date` | date \| None | – | None | – |
| `branch_code` | str ≤10 \| None | – | None | UPPER |
| `user_id` | str \| None | – | None | strip (diisi BFF) |

**`FixedAssetUpdate(FixedAssetCreate)`** (`schema.py:192-219`): tambah `status` (default `'1'`, ∈ {`1`,`2`}), `retire_date`, `retire_reason` (∈ {`1`,`2`,`3`,`4`}), `retire_description` (≤200). `status='2'` → `retire_date` & `retire_reason` wajib; `status='1'` → ketiga field retire dikosongkan.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# --- POST /asset-types (service.create_asset_type, service.py:189-213) — di dalam conn.transaction()
parent = sql("B3.a", get_parent_asset_type(parent_type_id))        # isdetail='F'
if not parent:                         tolak(400, 'VALIDATION_ERROR', 'Grup aset induk tidak ditemukan')
dup = sql("B3.b", get_asset_type_by_name(name))                    # UPPER(fatypename) = $1 AND isdetail='T'
if dup:                                tolak(400, 'VALIDATION_ERROR', f"Jenis aset '{name}' sudah terdaftar")
coa_map = sql("B3.c", get_valid_coa_map(kode_akun_terisi))         # transaction.account is_detail='T'
for code in 9_kode_default:            # _normalize_gli_list (service.py:119-139)
    if account_code.upper() == 'NA':   tolak(400, "Kode akun untuk '{code}' tidak boleh 'NA'; kosongkan jika belum diisi")
    if account_code and account_code not in coa_map:
                                       tolak(400, "Kode akun GL '{acct}' ({code}) tidak ditemukan di COA detail aktif")
    account_name = coa_map[account_code] if account_code else ''   # nama dari DB, bukan dari client

# --- PUT /asset-types/{id} (service.py:216-245): sama + existing = get_asset_type(id) → None → 404 'Jenis aset tidak ditemukan'
#     duplikat nama memakai exclude_id → "Jenis aset '{name}' sudah digunakan jenis aset lain"

# --- POST /assets (service.create_asset, service.py:296-331; router.py:227-239)
actor = require_actor(body.user_id, 'user_id')
branch = (body.branch_code or '').upper()
if not branch:                         tolak(422, 'VALIDATION_ERROR', 'branch_code wajib diisi')
if exists_register_number(register_number):   # UPPER(deprassetregnumber) = $1 AND deprassettype='F'
                                       tolak(400, 'VALIDATION_ERROR', f"Nomor register '{n}' sudah digunakan")
asset_type = get_asset_type(asset_type_id)
if not asset_type:                     tolak(400, 'VALIDATION_ERROR', 'Jenis aset tidak ditemukan')
depr_state, monthly, next_depr = compute_initial_schedule(register_date, init_value, type.depreciation_months, type.is_depreciable)
    # is_depreciable != 'T'           → ('N', 0.00, None)
    # months <= 0 (dan 'T')           → ValueError 'Masa manfaat jenis aset harus > 0 bulan untuk aset yang disusutkan'
    # else monthly = ROUND_HALF_UP(init_value / months, 2)
    #      next = tgl 15 bulan berikutnya bila register_date.day > 15 else tgl 15 bulan yang sama; state 'A'

# --- PUT /assets/{id} (router.py:254-298)
if not in_scope(FIXED_ASSET, asset_id, scope_branch):  404 'Aset tetap tidak ditemukan'   # scope_guard.py:100-113
existing = get_asset_detail(...)
if requires_authorization_for_update(existing, body):   # service.py:334-340
    → jalur otorisasi (01b)            # status baru '2'  ATAU  status lama '2'  ATAU  init_value (2 desimal) berubah
else: update_asset_direct(...)         # B5.5
```

Rujukan SQL lookup: `repo.py:155-173` (parent/nama), `:200-213` (COA), `:562-577` (nomor register), `:111-152` (jenis aset).

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Fitur ini **menulis langsung tanpa otorisasi** (tidak ada `otorisasi.submission`). Tiap operasi = **satu** `async with transaction() as conn:` (rollback otomatis bila exception):

| Operasi | Urutan tulis di dalam transaksi | Lock |
|---|---|---|
| Tambah jenis aset (`service.py:189-213`) | `nextval(seq_glinterfacecontainer)` → `nextval(seq_fixedassettype)` → INSERT `glinterfacecontainer` → INSERT `fixedassettype` → loop 9 kode: INSERT `glinterfacemember` | tidak ada |
| Ubah jenis aset (`:216-245`) | (bila `glicontainerid` kosong: `nextval` + INSERT container) → UPDATE `fixedassettype` → loop 9 kode: UPDATE/INSERT `glinterfacemember` | tidak ada |
| Registrasi aset (`:296-331`) | `nextval(seq_depreciableasset)` → INSERT `depreciableasset` → INSERT `fixedasset` | **tidak ada** (cek nomor register tanpa lock) |
| Ubah metadata (`:343-409`) | `SELECT … FOR UPDATE OF d, f` (`get_asset_by_id(for_update=True)`) → UPDATE `depreciableasset` → UPDATE `fixedasset` | `FOR UPDATE OF d, f` |

Idempotensi: tidak ada. Pengiriman ulang POST registrasi → ditolak oleh cek nomor register (bukan oleh constraint DB — lihat [Catatan review](#catatan-review) #1).

<a id="cell-b5"></a>
### Cell B5 · Tulis per tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

#### B5.1 · `personalia.glinterfacecontainer` (INSERT) — `repo.py:216-238`

```python
container_id = nextval('personalia.seq_glinterfacecontainer')
type_id      = nextval('personalia.seq_fixedassettype')
resolved_code = code or f"FA{type_id:04d}"[:10]
sql("B5.1", INSERT ...)
```

```sql
INSERT INTO personalia.glinterfacecontainer (glicontainerid, glicontainercode, glicontainername)
VALUES ($1, $2, $3);
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `glicontainerid` | `$1` | sequence `personalia.seq_glinterfacecontainer` |
| `glicontainercode` | `$2` = `resolved_code` | `payload.code` atau `FA` + `type_id` 4 digit (maks 10 char) |
| `glicontainername` | `$3` = `name[:50]` | `payload.name` (UPPER, dipotong 50) |

Pada **ubah** jenis aset, INSERT yang sama hanya jalan bila jenis aset belum punya container (`repo.py:272-283`; kode = `code` atau `FA{type_id:04d}`).

#### B5.2 · `personalia.fixedassettype` (INSERT / UPDATE) — `repo.py:239-256`, `:284-305`

```sql
-- INSERT (tambah)
INSERT INTO personalia.fixedassettype (
    fatypeid, fatypecode, fatypename, fatypedescription,
    parenttypeid, isdetail, isdepreciable, fatypedepreciationtime, glicontainerid)
VALUES ($1, $2, $3, $4, $5, 'T', $6, $7, $8);

-- UPDATE (ubah)
UPDATE personalia.fixedassettype
SET fatypecode = COALESCE($2, fatypecode), fatypename = $3, fatypedescription = $4,
    parenttypeid = $5, isdepreciable = $6, fatypedepreciationtime = $7, glicontainerid = $8
WHERE fatypeid = $1 AND isdetail = 'T';
```

| Kolom | Nilai | Asal |
|---|---|---|
| `fatypeid` | `$1` | `seq_fixedassettype` (INSERT) / `type_id` path (UPDATE) |
| `fatypecode` | `$2` | `resolved_code` (INSERT) / `payload.code` — `NULL` berarti tidak diubah (UPDATE) |
| `fatypename` | `$3` | `payload.name` (UPPER) |
| `fatypedescription` | `$4` | `payload.description or payload.name` |
| `parenttypeid` | `$5` | `payload.parent_type_id` (sudah dicek `isdetail='F'`) |
| `isdetail` | `'T'` | konstanta |
| `isdepreciable` | `$6` | `payload.is_depreciable` (default turunan dari bulan) |
| `fatypedepreciationtime` | `$7` | `payload.depreciation_months` |
| `glicontainerid` | `$8` | `container_id` (B5.1 / yang sudah ada) |

#### B5.3 · `personalia.glinterfacemember` (INSERT / UPDATE × 9) — `repo.py:309-354`

```python
existing = sql("B5.3.sel", "SELECT glimemberid, glimembercode FROM personalia.glinterfacemember WHERE glicontainerid = $1")
by_code = {glimembercode: glimemberid}
for m in 9_kode_ternormalisasi:
    if m.code in by_code:  sql("B5.3.upd", UPDATE ...)       # selalu 9 baris, termasuk yang akunnya ''
    else:                  member_id = nextval('personalia.seq_glinterfacemember'); sql("B5.3.ins", INSERT ...)
```

```sql
UPDATE personalia.glinterfacemember
SET description = $2, accountcode = $3, accountname = $4 WHERE glimemberid = $1;

INSERT INTO personalia.glinterfacemember (glimemberid, glicontainerid, glimembercode, description, accountcode, accountname)
VALUES ($1, $2, $3, $4, $5, $6);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `glimemberid` | `$1` | `seq_glinterfacemember` (INSERT) / id existing (UPDATE) |
| `glicontainerid` | `$2` | `container_id` |
| `glimembercode` | `$3` | salah satu 9 kode tetap |
| `description` | `$2`/`$4` | `item.description` atau default `DEFAULT_GLI_MEMBERS`, `[:100]` |
| `accountcode` | `$3`/`$5` | `payload.gl_interfaces[].account_code` ('' bila kosong) |
| `accountname` | `$4`/`$6` | **nama dari `transaction.account`** (`coa_map`), bukan dari client; `[:100]` |

#### B5.4 · Registrasi aset: `personalia.depreciableasset` + `personalia.fixedasset` (INSERT) — `repo.py:580-648`

```python
asset_id = nextval('personalia.seq_depreciableasset')       # dipakai juga sebagai fixedasset.deprassetid
sql("B5.4.a", INSERT depreciableasset)
sql("B5.4.b", INSERT fixedasset)                            # status awal '1' (Tersedia), isparent 'F'
```

```sql
INSERT INTO personalia.depreciableasset (
    deprassetid, deprassetregnumber, registerdate, inputdate, inputuser,
    deprassettype, deprassetname, branchcode, depreciationsequence,
    deprassetstate, depreciationaccumvalue)
VALUES ($1, $2, $3, $4, $5, 'F', $6, $7, 0, $8, 0);

INSERT INTO personalia.fixedasset (
    deprassetid, isparent, parentid, fatypeid, bookvalue, initvalue,
    depreciationvalue, model, description, lastdeprdate, nextdeprdate,
    isinsured, insuranceduedate, stnkduedate, fixedassetcategory,
    fundentity, fixedassetstatus)
VALUES ($1, 'F', NULL, $2, $3, $4, $5, $6, $7, NULL, $8, $9, $10, $11, $12, $13, '1');
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `depreciableasset.deprassetid` | `$1` | `seq_depreciableasset` |
| `deprassetregnumber` | `$2` | `payload.register_number` (UPPER; kolom `varchar(20)`) |
| `registerdate` | `$3` | `payload.register_date` |
| `inputdate` | `$4` | `datetime.utcnow()` (naive, **UTC**) |
| `inputuser` | `$5` | `session_user_id` (BFF → `body.user_id`) |
| `deprassettype` | `'F'` | konstanta (F = fixed asset; seluruh query baca memfilter `'F'`) |
| `deprassetname` | `$6` | `payload.name` (UPPER) |
| `branchcode` | `$7` | `branch_code` hasil BFF (kolom `varchar(5)`) |
| `depreciationsequence` | `0` | konstanta |
| `deprassetstate` | `$8` | `compute_initial_schedule` → `'A'` (disusutkan) / `'N'` |
| `depreciationaccumvalue` | `0` | konstanta |
| `fixedasset.deprassetid` | `$1` | sama dengan induk |
| `isparent` / `parentid` | `'F'` / `NULL` | konstanta |
| `fatypeid` | `$2` | `payload.asset_type_id` |
| `bookvalue` | `$3` | `payload.init_value` (awal = nilai perolehan) |
| `initvalue` | `$4` | `payload.init_value` |
| `depreciationvalue` | `$5` | `monthly` = `ROUND_HALF_UP(init_value / depreciation_months, 2)` atau `0.00` |
| `model`, `description` | `$6`, `$7` | payload (`model` UPPER) |
| `lastdeprdate` | `NULL` | konstanta |
| `nextdeprdate` | `$8` | `next_depr_date` (tgl 15; `NULL` bila tidak disusutkan) |
| `isinsured` | `$9` | `str(payload.is_insured)` |
| `insuranceduedate`, `stnkduedate` | `$10`, `$11` | payload |
| `fixedassetcategory` | `$12` | `payload.category` (`T`/`K`) |
| `fundentity` | `$13` | `payload.fund_entity` (hanya `K`) |
| `fixedassetstatus` | `'1'` | konstanta |

#### B5.5 · Ubah metadata langsung: `UPDATE depreciableasset` + `UPDATE fixedasset` — `service.py:343-409`, `repo.py:651-734`

```python
existing = sql("B5.5.sel", get_asset_by_id(asset_id, scope_branch, for_update=True))   # FOR UPDATE OF d, f
if not existing:                                  return None                            # → 404
if requires_authorization_for_update(existing, body):
                                                  tolak(400, 'Perubahan nilai perolehan atau penghapusan aset wajib melalui otorisasi')
if exists_register_number(body.register_number, exclude_asset_id=asset_id):
                                                  tolak(400, "Nomor register '{n}' sudah digunakan")
if not get_asset_type(body.asset_type_id):        tolak(400, 'Jenis aset tidak ditemukan')

seq = existing.depreciation_sequence
# nilai finansial TIDAK diambil dari body — dipakai nilai existing:
init_val, book_val, depr_val, depr_state, last_depr, next_depr = existing.*
if seq == 0 and (body.asset_type_id != existing.asset_type_id or body.register_date != existing.register_date):
    depr_state, depr_val, next_depr = compute_initial_schedule(body.register_date, init_val, type.months, type.is_depreciable)
    last_depr = None
sql("B5.5.a", UPDATE depreciableasset);  sql("B5.5.b", UPDATE fixedasset)
```

```sql
UPDATE personalia.depreciableasset
SET deprassetregnumber = $2, registerdate = $3, deprassetname = $4, deprassetstate = $5
WHERE deprassetid = $1 AND deprassettype = 'F';

UPDATE personalia.fixedasset
SET fatypeid = $2, bookvalue = $3, initvalue = $4, depreciationvalue = $5, model = $6, description = $7,
    lastdeprdate = $8, nextdeprdate = $9, isinsured = $10, insuranceduedate = $11, stnkduedate = $12,
    fixedassetcategory = $13, fundentity = $14, fixedassetstatus = $15,
    retiredate = $16, retirereason = $17, retiredescription = $18
WHERE deprassetid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `deprassetregnumber`, `registerdate`, `deprassetname` | `$2..$4` | `body` |
| `deprassetstate` | `$5` | `existing` atau hasil `compute_initial_schedule` (hanya bila `seq==0` dan jenis/tgl berubah) |
| `fatypeid`, `model`, `description`, `isinsured`, `insuranceduedate`, `stnkduedate`, `fixedassetcategory`, `fundentity` | `body` | payload (langsung) |
| `bookvalue`, `initvalue`, `depreciationvalue` | existing | `existing.*` (tidak berubah di jalur ini) |
| `lastdeprdate`, `nextdeprdate` | existing / dihitung ulang | seperti `deprassetstate` |
| `fixedassetstatus`, `retiredate`, `retirereason`, `retiredescription` | existing | `existing.*` (status tidak dapat berubah di jalur ini) |
| `branchcode` | – | **tidak diubah** (tidak ada dalam UPDATE) |

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | Data DB | Respons / HTTP |
|---|---|---|
| Jenis aset tersimpan | 1 container + 1 type + 9 member (INSERT) | 201 `ok({asset_type_id})` |
| Ubah jenis aset sukses | UPDATE type, 9 member (UPDATE/INSERT) | 200 `ok({asset_type_id})` |
| Jenis aset tidak ada (PUT) | tidak ada | 404 `NOT_FOUND` "Jenis aset tidak ditemukan" |
| `ValueError` domain (grup induk, nama dobel, akun GL, nomor register dobel, jenis aset tidak ada, masa manfaat) | rollback | **400** `VALIDATION_ERROR` + pesan (`safe_error`) |
| Validasi pydantic gagal (field wajib, enum) | tidak ada | 422 (format FastAPI; ⚠ bentuk body ditentukan handler global, tidak diverifikasi di dokumen ini) |
| `branch_code` kosong (POST aset) | tidak ada | 422 `VALIDATION_ERROR` "branch_code wajib diisi" |
| DB belum siap (`ping()` gagal) | tidak ada | 503 `DB_UNAVAILABLE` |
| Registrasi sukses | 1 `depreciableasset` + 1 `fixedasset` | 201 `ok({asset_id})` |
| Ubah aset tanpa perubahan finansial | 1 UPDATE `depreciableasset` + 1 UPDATE `fixedasset` | 200 `ok({asset_id, requires_approval:false})` |
| Ubah aset dengan perubahan nilai/hapus | `otorisasi.submission` (01b), aset belum berubah | 202 `{…, requires_approval:true}` |
| Aset di luar cabang user single-branch | tidak ada | 404 `NOT_FOUND` "Aset tetap tidak ditemukan" (tidak membocorkan keberadaan) |
| Menu/cabang tidak berhak (BFF) | tidak ada | 403 `MENU_DENIED` / `BRANCH_DENIED` |

<a id="cell-b7"></a>
### Cell B7 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

| Endpoint | Tabel dibaca | Filter penting | Rujukan |
|---|---|---|---|
| `GET /asset-types` | `fixedassettype` (self-join parent) | `isdetail='T'`, `search` (LIKE ter-escape), `parenttypeid`; `ORDER BY fatypename, fatypeid` | `repo.py:53-108` |
| `GET /asset-types/{id}` | `fixedassettype` + `glinterfacemember` | `isdetail='T'`; di-normalisasi ke 9 kode (`service.py:171-186`) | `repo.py:111-152` |
| `GET /asset-types/lookup/coa` | `transaction.account` | `is_detail='T'`, limit ≤ 50 | `repo.py:176-197` |
| `GET /assets/lookup/types` | `fixedassettype` | `isdetail='T'` | `repo.py:359-376` |
| `GET /assets/lookup/branches` | `transaction.branchlocation` | – (semua cabang) | `repo.py:379-386` |
| `GET /assets` | `depreciableasset` ⋈ `fixedasset` | `deprassettype='F'`, `branchcode`, search nama/nomor register, jenis, kategori, status; `ORDER BY deprassetid DESC` | `repo.py:389-473` |
| `GET /assets/{id}` | idem + `branchlocation` | `deprassettype='F'` + `scope_branch` | `repo.py:476-535` |
| depreciation_history (di detail) | `assettransactionitem` ⋈ `transactionitem` ⋈ `personalia.transaction` | `deprassetid=$1 AND assettransitemtype='D'` | `repo.py:538-559` |

---

## Matriks skenario → data terbentuk

| Skenario | `glinterfacecontainer` | `fixedassettype` | `glinterfacemember` | `depreciableasset` | `fixedasset` | Catatan |
|---|---|---|---|---|---|---|
| Tambah jenis aset | +1 | +1 | +9 | – | – | 9 baris selalu dibuat (akun boleh `''`) |
| Ubah jenis aset (punya container) | – | U1 | U9 | – | – | member existing di-UPDATE; yang belum ada di-INSERT |
| Ubah jenis aset (container kosong) | +1 | U1 | +9 | – | – | `glicontainerid` diisi |
| Registrasi aset disusutkan, tgl ≤ 15 | – | – | – | +1 (`state 'A'`) | +1 (`nextdeprdate` = tgl 15 bulan sama) | `depreciationvalue` = nilai/bulan |
| Registrasi aset disusutkan, tgl > 15 | – | – | – | +1 (`'A'`) | +1 (`nextdeprdate` = tgl 15 bulan berikut) | O4 fix (ADR-0004) |
| Registrasi aset tidak disusutkan (mis. tanah) | – | – | – | +1 (`'N'`) | +1 (`nextdeprdate NULL`, `depreciationvalue 0.00`) | tidak pernah masuk jadwal depresiasi |
| Registrasi Aset Kelolaan (`K`) | – | – | – | +1 | +1 (`fundentity` 1–4) | GL biaya per jenis dana (lihat 01b) |
| Ubah metadata, `seq=0`, jenis/tgl berubah | – | – | – | U1 (state dihitung ulang) | U1 (`depreciationvalue`, `nextdeprdate`, `lastdeprdate=NULL` dihitung ulang) | |
| Ubah metadata, `seq>0` atau jenis/tgl tetap | – | – | – | U1 | U1 (nilai finansial tetap) | |
| Ubah nilai perolehan / hapus | – | – | – | – | – | → `otorisasi.submission` ([01b](01b-assets-depreciation-mutation.md)); aset belum berubah |

## Keterlacakan

| Langkah | Cell | `file:baris` | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `web-vue/.../generalaffair/routes.ts:29-65` | – |
| Form jenis aset / `save()` | A2.1, A4.1 | `views/assets/AssetTypeView.vue` (`save`) | – |
| Form aset / `submitForm()` | A2.2, A4.2–A4.3 | `views/assets/FixedAssetFormView.vue:144-198` | – |
| BFF POST/PUT jenis aset | B1 | `bff-api/.../assets.py:136-163` | – |
| BFF POST/PUT aset | B1 | `bff-api/.../assets.py:307-364` | – |
| Endpoint api-python | B1–B3 | `api-python/.../assets/router.py:77-100,227-298` | – |
| Validasi jenis aset | B3 | `service.py:119-139,189-245` | B3.a–c |
| Hitung jadwal awal | B3 | `service.py:40-66` | – |
| INSERT container | B5.1 | `repo.py:216-238` | B5.1 |
| INSERT/UPDATE jenis aset | B5.2 | `repo.py:239-256,284-305` | B5.2 |
| UPSERT 9 member | B5.3 | `repo.py:309-354` | B5.3.sel/upd/ins |
| INSERT aset (2 tabel) | B5.4 | `repo.py:580-648` | B5.4.a/b |
| UPDATE aset (2 tabel) | B5.5 | `service.py:343-409`, `repo.py:651-734` | B5.5.a/b |

## Catatan review

1. ⚠ **Nomor register hanya dijaga di aplikasi.** `exists_register_number` (`repo.py:562-577`) dicek tanpa lock sebelum INSERT (`service.py:298`), dan hasil `pg_indexes` DB dev hanya menunjukkan PK `*_pkey` untuk `depreciableasset`/`fixedasset` — **tidak ada unique index** pada `deprassetregnumber`. Dua request bersamaan dapat menyimpan nomor yang sama. (Berbeda dengan anti-ganda depresiasi yang punya unique index `uq_asset_tx_item_depr_period`, lihat 01b.)
2. ⚠ **Tidak ada FK/constraint di tabel `personalia.*` aset** (query `pg_constraint` DB dev: hanya PK). Referensial `fatypeid`, `glicontainerid`, `parenttypeid` dijaga kode saja.
3. ⚠ **Panjang kolom vs schema.** `depreciableasset.branchcode` = `varchar(5)` sedangkan `FixedAssetCreate.branch_code`/`DepreciationSubmitBody.branch_code` boleh 10 karakter (`schema.py`); `personalia.transaction.branchcode` = `varchar(10)`. Cabang >5 karakter akan gagal INSERT dengan error DB.
4. ⚠ **Ubah jenis aset tidak mengunci/menahan aset yang sudah berjalan.** `depreciation_months`, `is_depreciable` dan pemetaan GL pada `fixedassettype`/`glinterfacemember` dibaca **langsung saat hitung depresiasi** (`repo.py:783-831`), sedangkan `fixedasset.depreciationvalue` (nilai/bulan) dibekukan saat registrasi. Mengubah masa manfaat setelah ada depresiasi membuat nilai bulan terakhir (`init − (lifetime−1)×value`) menyimpang.
5. ⚠ **Ubah metadata langsung (`update_asset_direct`) mengizinkan perubahan `asset_type_id`/`category`/`fund_entity` kapan saja** (hanya `seq==0` yang memicu hitung ulang jadwal, `service.py:372-382`). Untuk aset yang sudah berdepresiasi (`seq>0`), perubahan jenis/kategori mengganti pemetaan GL pada periode berikutnya tanpa otorisasi dan tanpa jejak perubahan.
6. ⚠ **Tidak ada riwayat perubahan** (`transhistoryofchanges`/audit tabel) untuk master jenis aset maupun ubah metadata; hanya audit metadata BFF yang gagalnya ditelan (`assets.py:73-76`).
7. ⚠ **Race ubah-langsung vs mutasi tertunda.** `update_asset_direct` tidak memeriksa submission `ga_asset_mutation` yang sedang `PENDING` untuk aset yang sama (hold guard hanya melarang *mutasi* ganda, lihat 01b). Payload mutasi memuat snapshot **seluruh** field metadata; saat disetujui, field itu menimpa perubahan langsung yang terjadi di antaranya.
8. ⚠ `inputdate` diisi `datetime.utcnow()` (naive UTC) sedangkan tanggal bisnis lain memakai `date.today()` lokal — selisih hari dapat terjadi di sekitar tengah malam WIB.
9. ℹ `AssetTypeBody.name` dan `FixedAssetCreate.name/register_number` di-**UPPER**-kan server; tampilan di FE akan berbeda dari yang diketik.
