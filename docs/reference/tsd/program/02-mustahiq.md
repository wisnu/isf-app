# TSD Program — Mustahiq Lembaga & Individu (`distribution.mustahiq.*` · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · untuk review DB & alur proses |
| Fungsi | Data Mustahiq — **Lembaga** (corporate, `mustahiqtype='MC'`, `customertype='CC'`) dan **Individu** (personal, `mustahiqtype='MP'`, `customertype='CP'`): daftar, detail, tambah, ubah, hapus, aktif/nonaktif, rekening bank |
| Portal | Zakat (`apps_zakat/*`, DB dev `mziss_laz_dev`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.mustahiq.corporate` · `distribution.mustahiq.personal` (aksi `view` / `tambah` / `edit` / `hapus` diturunkan dari HTTP method — [Cell B1](#cell-b1)) |
| Tabel utama | `program.customer`, `customercorporate`, `customerpersonal`, `mustahiq`, `mustahiqcorporate`, `mustahiqpersonal`, `bankaccountlist`, `mustahiqbankaccount` |
| Mekanisme tulis | **Langsung** dalam satu `conn.transaction()` — **tidak** memakai `otorisasi.submission` (tidak ada maker-checker, tidak ada jurnal). Lihat [Cell B4](#cell-b4) |
| File acuan FE | `web-vue/src/modules/distribution/views/mustahiq/` (`MustahiqCorporateView.vue`, `MustahiqCorporateFormView.vue`, `MustahiqCorporateDetailView.vue`, `MustahiqPersonalView.vue`, `MustahiqPersonalFormView.vue`, `MustahiqPersonalDetailView.vue`), `routes.ts`, `menu.ts` |
| File acuan BFF | `bff-api/app/modules/distribution/mustahiq.py`, `scope.py`, `app/services/session_ctx.py`, `app/services/auth.py` (`require_menu`) |
| File acuan api-python | `api-python/app/modules/distribution/mustahiq/{router,schema,service}.py`, `distribution/scope_guard.py`, `app/shared/scope.py`, `app/shared/errors.py` |

> Semua `file:baris` relatif ke `apps_zakat/`. Struktur kolom tabel diverifikasi ke DB dev secara **read-only** (`\d program.<tabel>`,
> `information_schema`, `pg_indexes`) pada 2026-12-07. Tidak ada endpoint tulis yang dijalankan untuk menyusun dokumen ini.

Ringkasan:

- Mustahiq adalah **dua lapis entitas**: `program.customer` (data identitas/alamat bersama, `customerid`) dan `program.mustahiq` (peran penerima manfaat, `mustahiqid`, menunjuk `customerid`). Masing-masing punya tabel anak per jenis (`*corporate` / `*personal`), sehingga **data kontak person (lembaga) dan data diri (individu) disimpan ganda** — di sisi `customer*` dan sisi `mustahiq*`.
- Satu kali Simpan = 1 `customer` + 1 anak customer + 1 `mustahiq` + 1 anak mustahiq + N pasang (`bankaccountlist`, `mustahiqbankaccount`) dalam satu transaksi.
- **Ubah** = UPDATE `customer` & `mustahiq`, UPSERT kedua anak, lalu **hapus semua rekening bank lama dan sisipkan ulang** (ID rekening baru tiap kali ubah).
- **Hapus** = cek 18 tabel referensi (tanpa FK di DB) → hapus berurutan dari rekening bank sampai `customer`. **Nonaktifkan** (`customerstatus` `A`↔`N`) adalah jalur yang dianjurkan untuk data yang sudah terpakai.
- Cabang pemilik = `program.customer.branchcode`, diisi BFF dari session saat tambah; dipakai untuk membatasi user single-branch pada list & by-id.
- **Tidak ada pembangkitan nomor mustahiq** (`customer.customerno` tidak pernah diisi oleh kode) dan **tidak ada cek duplikat** — lihat [Catatan review](#catatan-review).

---

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        L["List (MustahiqCorporateView / MustahiqPersonalView)<br/>GET list · PUT status · DELETE"]
        F["Form (…FormView)<br/>GET lookup provinsi+bank · GET detail (edit)<br/>POST / PUT simpan"]
        D["Detail (…DetailView) GET by id"]
    end
    subgraph BFF["BFF · bff-api :7000"]
        R["require_menu(key) — aksi dari HTTP method"]
        BS["branch_scope() → scope_branch (GET/PUT/DELETE)<br/>session_json(force_branch=True) → branch_code (POST)"]
    end
    subgraph API["api-python :8000"]
        RT["router.py · ping() · in_scope(MUSTAHIQ,…)"]
        SV["service.py · async with conn.transaction()"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema program"]
        T1[("customer · customercorporate / customerpersonal")]
        T2[("mustahiq · mustahiqcorporate / mustahiqpersonal")]
        T3[("bankaccountlist · mustahiqbankaccount")]
        T4[("transaction.propinsi · transaction.bank (lookup, read-only)")]
    end
    L --> R
    F --> R
    D --> R
    R --> BS --> RT --> SV
    SV -- "POST: INSERT (nextval seq_customer / seq_mustahiq / seq_bankaccountlist)" --> T1
    SV --> T2
    SV --> T3
    SV -- "PUT: UPDATE + UPSERT, lalu DELETE+INSERT rekening" --> T1
    SV -- "DELETE: cek referensi → DELETE berurutan" --> T3
    SV -. "GET lookup" .-> T4
```

Tidak ada fase "sebelum/sesudah approve": setiap request yang sukses langsung mengubah tabel final. Urutan tulis & batas transaksi dirinci di [Cell B4](#cell-b4).

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | menu sidebar | A2 / A5 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (tambah / ubah) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | List, paging, pencarian | FE | A1 | B1, B10 |
| [A6](#cell-a6) | Detail | FE | A5 | B1, B10 |
| [A7](#cell-a7) | Aktifkan / NonAktifkan | FE | A5 | B1, B8 |
| [A8](#cell-a8) | Hapus | FE | A5 | B1, B7 |
| [B1](#cell-b1) | BFF route | BE | A4–A8 | B2 |
| [B2](#cell-b2) | Model input | BE | B1 | B3 |
| [B3](#cell-b3) | Validasi | BE | B2 | B4 |
| [B4](#cell-b4) | Urutan tulis & batas transaksi (pengganti otorisasi) | BE | B3 | B5 / B6 |
| [B5](#cell-b5) (B5.1–B5.5) | Tambah (POST) — `customer`, anak customer, `mustahiq`, anak mustahiq, rekening | BE | B4 | B11 |
| [B6](#cell-b6) (B6.1–B6.3) | Ubah (PUT) | BE | B4 | B11 |
| [B7](#cell-b7) (B7.1–B7.3) | Hapus (DELETE) + guard referensi | BE | B4 | B11 |
| [B8](#cell-b8) | Ubah status (PUT …/status) | BE | B4 | B11 |
| [B9](#cell-b9) | Lookup provinsi & bank | BE | A3 | – |
| [B10](#cell-b10) | Query baca (list & detail) | BE | A5, A6 | – |
| [B11](#cell-b11) | Hasil & error | HASIL | B3–B8 | FE |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 FE · dari: menu sidebar "Data Mustahiq" · lanjut ke: [A2](#cell-a2) / [A5](#cell-a5)

Rujukan: `web-vue/src/modules/distribution/routes.ts:4-52`, `menu.ts:24-29`, `shared/constants/menu-keys.ts:75-76`, `app/router/guards.ts:25-27`.

| Path | Route name | View | `meta.menu_key` | Fungsi |
|---|---|---|---|---|
| `/distribution/mustahiq/corporate` | `distribution-mustahiq-corporate` | `MustahiqCorporateView.vue` | `distribution.mustahiq.corporate` | List Lembaga |
| `/distribution/mustahiq/corporate/create` | `distribution-mustahiq-corporate-create` | `MustahiqCorporateFormView.vue` | `distribution.mustahiq.corporate` | Tambah |
| `/distribution/mustahiq/corporate/:id` | `distribution-mustahiq-corporate-detail` | `MustahiqCorporateDetailView.vue` | `distribution.mustahiq.corporate` | Detail |
| `/distribution/mustahiq/corporate/:id/edit` | `distribution-mustahiq-corporate-edit` | `MustahiqCorporateFormView.vue` | `distribution.mustahiq.corporate` | Ubah |
| `/distribution/mustahiq/personal` | `distribution-mustahiq-personal` | `MustahiqPersonalView.vue` | `distribution.mustahiq.personal` | List Individu |
| `/distribution/mustahiq/personal/create` | `distribution-mustahiq-personal-create` | `MustahiqPersonalFormView.vue` | `distribution.mustahiq.personal` | Tambah |
| `/distribution/mustahiq/personal/:id` | `distribution-mustahiq-personal-detail` | `MustahiqPersonalDetailView.vue` | `distribution.mustahiq.personal` | Detail |
| `/distribution/mustahiq/personal/:id/edit` | `distribution-mustahiq-personal-edit` | `MustahiqPersonalFormView.vue` | `distribution.mustahiq.personal` | Ubah |

```python
# guards.ts:25-27 (router.beforeEach)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})
# hasMenu() hanya memeriksa KEBERADAAN menu_key di user.menus (auth.store.ts:55-57), bukan aksinya.
```

- Mode form ditentukan dari `route.params.id`: ada → **ubah** (`isEdit`), tidak ada → **tambah** (`MustahiqCorporateFormView.vue:32-34`, `MustahiqPersonalFormView.vue:32-33`).
- **Tidak ada `v-if` per aksi** (tambah/ubah/hapus/nonaktifkan) di view mana pun — tombol selalu tampil; penegakan aksi `tambah`/`edit`/`hapus` hanya di BFF ([Cell B1](#cell-b1)). User yang hanya punya `view` akan melihat tombol lalu menerima 403 `MENU_DENIED` saat menekan.
- Aksi pada list: Tambah, Detail, Ubah, Aktifkan/NonAktifkan, Hapus. Aksi pada detail: Kembali, Ubah.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 FE · dari: [A1](#cell-a1) · lanjut ke: [A3](#cell-a3)

Komponen bersama: `Button`, `Input`, `PageHeader`, `SearchSelect`, `Modal`, `TablePagination`, `Select`; `DateField` (hanya form Individu). Validasi FE hanya satu: **nama wajib** (`MustahiqCorporateFormView.vue:129`, `MustahiqPersonalFormView.vue:146`). Tidak ada `maxlength` / pola pada `Input`.

**Form Lembaga** (`MustahiqCorporateFormView.vue:63-76`, template 198-311)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Nama Lembaga | `form.name` | string | ✔ | `trim()` tidak kosong | `Input` |
| Alamat | `form.address` | string | – | – | `Input` |
| Kelurahan | `form.address_kelurahan` | string | – | – | `Input` |
| Kecamatan | `form.address_kecamatan` | string | – | – | `Input` |
| Provinsi | `form.province_id` | number \| null | – | – | `SearchSelect` (opsi dari `lookup/provinces`) |
| Kode Pos | `form.postal_code` | string | – | – | `Input` |
| Telepon | `form.phone_number` | string | – | – | `Input` |
| Referensi | `form.reference_by` | string | – | – | `Input` |
| Nama Kontak | `form.cp_name` | string | – | – | `Input` |
| Telepon Kontak | `form.cp_phone_number` | string | – | – | `Input` |
| HP Kontak | `form.cp_mobile_number` | string | – | – | `Input` |
| Rekening: No. Rekening / Nama Rekening | `ba.account_no` / `ba.account_name` | string | – | – | `Input` |
| Rekening: Bank | `ba.bank_code` | string | – | – | `SearchSelect` (opsi dari `lookup/banks`) |
| Rekening: Default | `ba.is_default` (`'T'`/`'F'`) | checkbox | – | `setDefaultBank(i)`: hanya satu baris `'T'` (FE) | `<input type=checkbox>` |

**Form Individu** (`MustahiqPersonalFormView.vue:72-94`, template 225-381) — semua field Lembaga di atas **kecuali** kontak person (`cp_*`), ditambah:

| Label | v-model | Tipe | Opsi (nilai → label) | Komponen |
|---|---|---|---|---|
| Jenis Kelamin | `form.gender` | string | `L` Laki-Laki · `P` Perempuan | `SearchSelect` |
| Ashnaf | `form.ashnaf` | string | `F` Fakir · `M` Miskin · `U` Mualaf · `H` Hamba Sahaya · `G` Gharimin · `S` Fisabilillah · `I` Ibnu Sabil · `A` Amil | `SearchSelect` |
| Tempat Lahir | `form.birth_place` | string | – | `Input` |
| Tanggal Lahir | `form.birth_date` | ISO `YYYY-MM-DD` | – | **`DateField`** |
| Jenis Identitas | `form.identity_type` | string | `K` KTP · `S` SIM · `F` Kartu Keluarga · `P` Passport | `SearchSelect` |
| No. Identitas | `form.identity_number` | string | – | `Input` |
| Agama | `form.religion` | number | `1` Islam · `2` Katolik · `3` Protestan · `4` Hindu · `5` Budha · `6` Aliran Kepercayaan | `SearchSelect` (`Number($event)`) |
| Status Pernikahan | `form.marital` | string | `K` Menikah · `B` Belum Menikah · `S` Duda/Janda | `SearchSelect` |
| Pendidikan | `form.formal_education` | **string** `'0'..'6'` | `0` Tdk Sekolah Formal · `1` SD · `2` SMP · `3` SMU/Sederajat · `4` S1 · `5` S2 · `6` S3 | `SearchSelect` |
| Bidang Pekerjaan | `form.work_sector` | string `'1'..'9'` | 9 sektor (Pertanian … Jasa Sosial) | `SearchSelect` |
| Jumlah Keluarga | `form.total_family` | number | – | `Input type=number min=0` |
| Pendapatan / Bulan (Rp) | `form.income` | number | – | `Input type=number min=0` |

Layar list (A5) dan detail (A6) memakai tabel & modal biasa (bukan PrimeVue DataTable) dengan `TablePagination`.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 FE · dari: [A2](#cell-a2) · lanjut ke: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `onMounted` form (tambah & ubah) | `GET /api/distribution/mustahiq/lookup/provinces` | opsi `SearchSelect` Provinsi (`province_id` / `province_name`) | `…CorporateFormView.vue:48-59,168-171`; `…PersonalFormView.vue:57-68,194-197` |
| `onMounted` form (tambah & ubah) | `GET /api/distribution/mustahiq/lookup/banks` | opsi `SearchSelect` Bank (`bank_code` / `bank_short_name` / `bank_name`) | idem |
| `onMounted` form (hanya ubah, **setelah** lookup selesai) | `GET /api/distribution/mustahiq/{corporate\|personal}/{id}` | mengisi `form.*` & `form.bank_accounts` | `loadDetail()` `…CorporateFormView.vue:82-110`; `…PersonalFormView.vue:102-133` |

```ts
// kedua lookup dibungkus try/catch kosong — kegagalan (mis. 403) TIDAK ditampilkan
try { const [prov, bank] = await Promise.all([...]) ; ... } catch { /* non-critical */ }
```

Enum Individu (gender, ashnaf, dst.) **hard-coded di FE** (`MustahiqPersonalFormView.vue:37-50`), bukan lookup DB.

<a id="cell-a4"></a>
### Cell A4 · Simpan (tambah / ubah)

> 🧭 FE · tahap SIMPAN · dari: [A3](#cell-a3) · lanjut ke: [B1](#cell-b1) · hasil: [B11](#cell-b11)

```python
# submit() / save()
if not form.name.strip():
    formError = 'Nama lembaga wajib diisi.'   # Individu: 'Nama mustahiq wajib diisi.'
    return                                    # tidak ada request
submitting = True; formError = None
try:
    payload = {...}                           # string kosong '' → null (kecuali is_default)
    if isEdit:
        api.put(f'/api/distribution/mustahiq/{corporate|personal}/{id}', payload)
        toast.success('Mustahiq lembaga berhasil diperbarui.')          # Individu: 'Data mustahiq individu berhasil diperbarui.'
    else:
        api.post('/api/distribution/mustahiq/{corporate|personal}', payload)
        toast.success('Mustahiq lembaga berhasil ditambahkan.')         # Individu: 'Mustahiq individu berhasil ditambahkan.'
    router.push(name='distribution-mustahiq-{corporate|personal}')
except e:
    formError = e.message if ApiError else 'Gagal menyimpan data.'      # ditampilkan sebagai banner merah; TIDAK ada toast.error
finally:
    submitting = False
```

Contoh payload **Lembaga** (`MustahiqCorporateFormView.vue:133-152`) — `branch_code` **tidak** dikirim FE (diisi BFF saat tambah):

```json
{
  "name": "Yayasan Contoh Peduli",
  "address": "Jl. Melati No. 5",
  "address_kelurahan": "Cibadak",
  "address_kecamatan": "Astana Anyar",
  "province_id": 32,
  "postal_code": "40241",
  "phone_number": "022-1234567",
  "reference_by": "Mitra Binaan",
  "cp_name": "Budi",
  "cp_phone_number": "022-7654321",
  "cp_mobile_number": "081234567890",
  "bank_accounts": [
    { "bank_account_id": null, "account_no": "1234567890", "account_name": "Yayasan Contoh Peduli", "bank_code": "002", "is_default": "T" }
  ]
}
```

Contoh payload **Individu** (`MustahiqPersonalFormView.vue:150-178`):

```json
{
  "name": "Siti Aminah",
  "address": "Gg. Mawar 3", "address_kelurahan": "Sukajadi", "address_kecamatan": "Sukasari",
  "province_id": 32, "postal_code": "40162", "reference_by": null, "phone_number": "08561234567",
  "gender": "P", "ashnaf": "M",
  "birth_place": "Bandung", "birth_date": "1985-04-12",
  "identity_type": "K", "identity_number": "3273xxxxxxxxxxxx",
  "religion": 1, "total_family": 4, "formal_education": "2", "income": 1500000,
  "marital": "K", "work_sector": "6",
  "bank_accounts": [
    { "bank_account_id": null, "account_no": "0987654321", "account_name": "Siti Aminah", "bank_code": "002", "is_default": "T" }
  ]
}
```

Respons sukses (`201` untuk POST — dibungkus `ok()`; `api.post` mengambil `.data`): `{"data": {"mustahiq_id": 9697}, "meta": {...}}`.

Penanganan error (`ApiError` dari `shared/api/client.ts`): `401 UNAUTHORIZED` → handler global logout (`client.ts:40`); `403 MENU_DENIED` / `BRANCH_DENIED` → pesan BFF tampil di banner; `422 VALIDATION_ERROR` (body tidak valid) → banner; `400 VALIDATION_ERROR` (pesan bisnis api-python) → banner; `500 INTERNAL_ERROR` → banner pesan generik. **Tidak ada penanganan 409** (tidak ada konflik/duplikat yang dideteksi).

<a id="cell-a5"></a>
### Cell A5 · List, paging, pencarian

> 🧭 FE · dari: [A1](#cell-a1) · lanjut ke: [B1](#cell-b1) → [B10](#cell-b10)

Rujukan: `MustahiqCorporateView.vue:27-94`, `MustahiqPersonalView.vue:36-110`.

```python
onMounted(loadData)
watch(searchInput, debounce 300ms: page=1; loadData())
# Lembaga saja: watch(criteria, lambda: page=1; loadData() if searchInput.strip())

def loadData():
    loading = True
    params = {'page': page, 'page_size': pageSize}              # default 25
    if searchInput.strip():
        params['search'] = searchInput.strip()
        params['criteria'] = criteria                           # HANYA Lembaga; Individu tidak mengirim criteria
    res = api.get(f'/api/distribution/mustahiq/{corporate|personal}?{params}')
    rows, totalPages, totalRec = res.rows, res.pagination.total_pages or 1, res.pagination.total
```

| Fitur | Lembaga | Individu |
|---|---|---|
| Kriteria pencarian | `Select`: `all` Semua kolom · `id` ID Mustahiq · `name` Nama Mustahiq · `address` Alamat · `city` Kota/Kab · `cp_name` Nama CP · `cp_phone` No. HP CP | tidak ada (selalu `all`) |
| Kolom tabel | ID, No. Mustahiq, Nama Lembaga, Alamat, Kota/Kab, Nama CP, No. HP CP, Status, Aksi | No. Mustahiq, Nama, Alamat, Telepon, Status, Aksi (tanpa kolom ID) — `MustahiqPersonalView.vue:161-166` |
| Pagination | `TablePagination` di atas tabel; teks "X–Y dari Z mustahiq lembaga" | idem |
| Status badge | `status === 'A'` → "Aktif", selain itu "NonAktif" | idem |

Tanpa export/cetak pada modul ini (laporan daftar mustahiq ada di `/distribution/report/mustahiq-list`, read-only, di luar dokumen ini).

<a id="cell-a6"></a>
### Cell A6 · Detail

> 🧭 FE · dari: [A5](#cell-a5) · lanjut ke: [B10](#cell-b10)

`onMounted` → `GET /api/distribution/mustahiq/{corporate|personal}/{id}` (`MustahiqCorporateDetailView.vue:51-59`, `MustahiqPersonalDetailView.vue:76-87`). Menampilkan data identitas/alamat, kontak person (Lembaga; `hasCP()` → "Tidak ada kontak person." bila kosong), data diri (Individu; `income` diformat `Intl.NumberFormat('id-ID')`), dan tabel rekening bank ("Tidak ada rekening bank." bila kosong). Tombol "Ubah" → route edit. Tidak menulis data.

<a id="cell-a7"></a>
### Cell A7 · Aktifkan / NonAktifkan

> 🧭 FE · dari: [A5](#cell-a5) · lanjut ke: [B1](#cell-b1) → [B8](#cell-b8)

```python
# tombol XCircle (status 'A') → openStatus(row,'N');  tombol CheckCircle2 (status ≠ 'A') → openStatus(row,'A')
# modal konfirmasi → confirmStatus()
modalLoading = True
try:
    api.put(f'/api/distribution/mustahiq/{corporate|personal}/{id}/status', {'status': pendingStatus})   # 'A' | 'N'
    toast.success(f"Mustahiq berhasil {'diaktifkan' if pendingStatus == 'A' else 'dinonaktifkan'}.")
    closeModal(); loadData()
except e:
    modalError = e.message or 'Gagal mengubah status.'; toast.error(modalError)     # Individu: tanpa toast.error
finally:
    modalLoading = False
```

Rujukan: `MustahiqCorporateView.vue:128-139`; Individu `MustahiqPersonalView.vue:104-115`.

<a id="cell-a8"></a>
### Cell A8 · Hapus

> 🧭 FE · dari: [A5](#cell-a5) · lanjut ke: [B1](#cell-b1) → [B7](#cell-b7)

Modal konfirmasi menjelaskan: data dihapus permanen termasuk rekening bank; mustahiq yang sudah dipakai di transaksi, proposal, atau program tidak dapat dihapus → disarankan nonaktifkan (`MustahiqCorporateView.vue:237`).

```python
modalLoading = True
try:
    api.delete(f'/api/distribution/mustahiq/{corporate|personal}/{id}')
    toast.success('Mustahiq lembaga berhasil dihapus.')      # Individu: 'Mustahiq individu berhasil dihapus.'
    closeModal(); loadData()
except e:
    modalError = e.message or 'Gagal menghapus data.'        # pesan 400 dari api-python (daftar referensi) tampil di modal
    toast.error(modalError)                                  # Individu: hanya modalError, tanpa toast.error
finally:
    modalLoading = False
```

Rujukan: `MustahiqCorporateView.vue:115-126`; Individu `MustahiqPersonalView.vue:92-103`.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 BE · dari: [A4–A8](#cell-a4) · lanjut ke: [B2](#cell-b2)

Rujukan: `bff-api/app/modules/distribution/mustahiq.py`, `scope.py:21-27`, `app/services/session_ctx.py:56-154`, `app/services/auth.py:100-119,359-405`.

`require_menu(menu_key)` dipanggil **tanpa `action=`** → aksi diturunkan dari method: `GET→view`, `POST→tambah`, `PUT→edit`, `DELETE→hapus` (`METHOD_ACTION`, `auth.py:105-114`). Gagal → `403 MENU_DENIED` + `audit.log('menu_denied')`.

| Method + path BFF | Menu key | Aksi | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|---|
| `GET /api/distribution/mustahiq/corporate` | `…corporate` | view | `branch_scope()` → `scope_branch` (single) | `GET /api/distribution/mustahiq/corporate` + `page,page_size,criteria,search` | `mustahiq.py:21-37` |
| `GET …/corporate/{id}` | `…corporate` | view | `branch_scope()` | `GET …/corporate/{id}?scope_branch=` | `:40-50` |
| `POST …/corporate` | `…corporate` | tambah | `session_json(force_branch=True)` → `body.branch_code` | `POST …/corporate` | `:53-63` |
| `PUT …/corporate/{id}` | `…corporate` | edit | `scoped_path()` → `?scope_branch=` | `PUT …/corporate/{id}` | `:66-81` |
| `DELETE …/corporate/{id}` | `…corporate` | hapus | `scoped_path()` | `DELETE …/corporate/{id}` (body `{}`) | `:84-98` |
| `PUT …/corporate/{id}/status` | `…corporate` | edit | `scoped_path()` | `PUT …/corporate/{id}/status` | `:101-116` |
| `GET/POST/PUT/DELETE …/personal…` | `…personal` | idem | idem | idem (tanpa `criteria` pada list) | `:121-222` |
| `GET …/lookup/provinces` | **`distribution.mustahiq.corporate`** | view | – | `GET …/lookup/provinces` | `:233-242` |
| `GET …/lookup/banks` | **`distribution.mustahiq.corporate`** | view | – | `GET …/lookup/banks` | `:245-254` |

Penimpaan oleh BFF:

```python
# session_json(request, force_branch=True)  — POST (tambah)           session_ctx.py:112-130 → apply_session 82-109
body = await request.json()                      # JSON tidak valid → 422 VALIDATION_ERROR 'Body JSON tidak valid'
for key in IDENTITY_FIELDS:                      # created_by, updated_by, user_id, inputer_id, … (jika ada di body) → user_id session
    if key in body: body[key] = session.user_id
body['branch_code'] = resolve_branch(request, body.get('branch_code'))
#   branch_access == 'all'  → body.branch_code or primary_branch or '001'
#   single:  primary kosong → 403 BRANCH_DENIED 'User tidak memiliki cabang utama'
#            body.branch_code ≠ primary → 403 BRANCH_DENIED "Akses ke cabang '…' tidak diizinkan"
#            else primary_branch

# session_json(request) tanpa force_branch — PUT (ubah) & PUT status
#   branch_code hanya di-resolve bila ADA di body; FE tidak mengirimnya. api-python juga mengabaikan branch_code saat update.

# branch_scope(request) — GET list/detail, dan scoped_path() untuk PUT/DELETE        session_ctx.py:138-154
if branch_access == 'all': {}                    # tanpa filter
elif primary kosong: 403 BRANCH_DENIED
else: {'scope_branch': primary_branch}           # api-python filter c.branchcode = scope_branch; di luar scope → 404
```

Semua route juga memanggil `current_user_id_or_401(request)` (401 `UNAUTHORIZED` bila session tidak valid). Respons downstream diteruskan apa adanya (`JSONResponse(status_code=downstream.status_code, content=downstream.json())`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 BE · dari: [B1](#cell-b1) · lanjut ke: [B3](#cell-b3)

`api-python/app/modules/distribution/mustahiq/schema.py`

`BankAccountItem` (`schema.py:6-11`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `bank_account_id` | `int \| None` | – | `None` | – (**diabaikan** oleh service; ID selalu dibangkitkan baru) |
| `account_no` | `str \| None` | – | `None` | – |
| `account_name` | `str \| None` | – | `None` | – |
| `bank_code` | `str \| None` | – | `None` | – |
| `is_default` | `str` | – | `'F'` | – (tidak dibatasi `T`/`F`) |

`CreateUpdateCorporateBody` (`schema.py:92-106`)

| Field | Tipe | Wajib | Default |
|---|---|---|---|
| `name` | `str` | ✔ | – |
| `address`, `address_kelurahan`, `address_kecamatan`, `postal_code`, `reference_by`, `phone_number` | `str \| None` | – | `None` |
| `province_id` | `int \| None` | – | `None` |
| `cp_name`, `cp_phone_number`, `cp_mobile_number` | `str \| None` | – | `None` |
| `bank_accounts` | `list[BankAccountItem]` | – | `[]` |
| `branch_code` | `str \| None` | – | `None` (diisi BFF saat tambah; **tidak dipakai saat ubah**) |

`CreateUpdatePersonalBody` (`schema.py:109-132`) — sama dengan Lembaga tanpa `cp_*`, ditambah:

| Field | Tipe | Catatan |
|---|---|---|
| `gender`, `ashnaf`, `birth_place`, `identity_number`, `identity_type`, `marital`, `work_sector` | `str \| None` | – |
| `birth_date` | `str \| None` | ISO `YYYY-MM-DD`; di-parse manual (lihat B3) |
| `religion`, `total_family`, `income` | `int \| None` | – |
| `formal_education` | `str \| None` | komentar skema: `varchar(1): '0'..'6'` ⚠ lihat Catatan review #1 |

`ToggleStatusBody` (`schema.py:135-136`): `status: str` (`'A'` / `'N'`).

Query list (`router.py:63-69,151-157`): `search` (max 100), `criteria` ∈ `all|id|name|address|city|cp_name|cp_phone` (hanya Lembaga; di luar itu → 422 oleh FastAPI/BFF regex), `page ≥ 1`, `page_size` 1–500 (default 25), `scope_branch`.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 BE · dari: [B2](#cell-b2) · lanjut ke: [B4](#cell-b4) (gagal → [B11](#cell-b11))

Validasi di modul ini **minim** dan tersebar di router/service. Tidak ada cek duplikat, cek panjang, atau cek eksistensi `province_id` / `bank_code`.

```python
# router.py — setiap endpoint
if not await ping(): return 503 DB_UNAVAILABLE 'Database not ready'
# pydantic: body.name tidak ada / bukan str → 422 VALIDATION_ERROR (handler global errors.py)

# by-id (GET/PUT/DELETE/status) — router.py:83,108,123,138,168,193,208,223
if not await in_scope(MUSTAHIQ, mustahiq_id, scope_branch):
    return 404 NOT_FOUND 'Mustahiq Lembaga tidak ditemukan'      # Individu: 'Mustahiq Individu tidak ditemukan'
```

```sql
-- B3.a  scope_guard.py:31-36 + app/shared/scope.py add_branch_filter  (hanya bila scope_branch terisi)
SELECT 1 FROM program.mustahiq m
JOIN program.customer c ON c.customerid = m.customerid
WHERE m.mustahiqid = $1 AND c.branchcode = $2      -- $1 = mustahiq_id (path), $2 = scope_branch (query)
```

> Output: baris ditemukan → lanjut; tidak → `404 NOT_FOUND` (tidak membocorkan keberadaan data cabang lain). `scope_branch` kosong (all-access) → **tidak ada query**, selalu lolos.

Validasi di service:

```python
# service.py
update_corporate / update_personal:                                    # :560-565, :631-636
    row = sql("B3.b", mustahiq_id, 'MC' | 'MP')
    if not row: raise ValueError('Mustahiq Lembaga tidak ditemukan' | 'Mustahiq Individu tidak ditemukan')   # → 400

create_personal / update_personal:                                     # :468-474, :639-644
    if body.birth_date:
        try: birth_date = date.fromisoformat(body.birth_date[:10])
        except (ValueError, TypeError): birth_date = None              # TIDAK error — tanggal tak valid diam-diam jadi NULL

delete_mustahiq:                                                       # :792-813
    row = sql("B3.c")
    if not row: raise ValueError('Mustahiq tidak ditemukan')
    # lalu dalam transaksi: kunci baris + _find_references (Cell B7.1)
    if used_in: raise ValueError('Mustahiq tidak dapat dihapus karena sudah digunakan pada: <label, …>. Nonaktifkan mustahiq sebagai gantinya.')

toggle_status:                                                         # :866-887
    if new_status not in ('A', 'N'): raise ValueError("Status harus 'A' (Aktif) atau 'N' (NonAktif)")
    row = sql("B3.d")
    if not row: raise ValueError('Mustahiq tidak ditemukan')
    if (row.customerstatus or '').strip() == new_status:
        raise ValueError('Mustahiq sudah berstatus aktif' | 'Mustahiq sudah berstatus non-aktif')
```

```sql
-- B3.b  update_*: ambil customerid milik mustahiq (service.py:560-563 / 631-634)   -- $1 = mustahiq_id
SELECT customerid FROM program.mustahiq WHERE mustahiqid = $1 AND mustahiqtype = 'MC'   -- 'MP' untuk Individu

-- B3.c  delete_mustahiq (service.py:792-796)   -- $1 = mustahiq_id, $2 = 'MC' | 'MP'
SELECT customerid FROM program.mustahiq WHERE mustahiqid = $1 AND mustahiqtype = $2

-- B3.d  toggle_status (service.py:870-877)   -- $1 = mustahiq_id, $2 = 'MC' | 'MP'
SELECT c.customerstatus, c.customerid
FROM program.mustahiq m JOIN program.customer c ON c.customerid = m.customerid
WHERE m.mustahiqid = $1 AND m.mustahiqtype = $2 LIMIT 1
```

Semua `ValueError` diteruskan sebagai `400 VALIDATION_ERROR` dengan pesan apa adanya (`safe_error` meneruskan `ValueError`; exception DB diganti pesan generik — `app/shared/errors.py`).

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis & batas transaksi (modul ini tidak memakai otorisasi)

> 🧭 BE · dari: [B3](#cell-b3) · lanjut ke: [B5](#cell-b5) / [B6](#cell-b6) / [B7](#cell-b7) / [B8](#cell-b8)

Modul Mustahiq **tidak** menulis `otorisasi.submission`, `otorisasi.approval_log`, jurnal, maupun `transaction.transhistoryofchanges`; mekanisme maker-checker pada [Finance 00-authorization](../finance/00-authorization.md) tidak berlaku. Data langsung final saat request sukses. Satu-satunya keterkaitan ke Finance: `transaction.accounttransactionitem.mustahiqid` dipakai sebagai **penjaga hapus** ([Cell B7.1](#cell-b7)); posting keuangan atas penyaluran ke mustahiq ada di [Finance 02 · Penyaluran Dana](../finance/02-fund-distribution.md).

| Operasi | Batas transaksi | Urutan tulis | Lock | Idempotensi |
|---|---|---|---|---|
| Tambah | `async with pool.acquire() as conn: async with conn.transaction()` — satu transaksi, rollback otomatis bila exception | `customer` → anak customer → `mustahiq` → anak mustahiq → (bank: `bankaccountlist` → `mustahiqbankaccount`)×N | tidak ada | **Tidak idempoten** — setiap request membuat `customerid`/`mustahiqid` baru (sequence), tanpa cek duplikat |
| Ubah | SELECT `customerid` di **luar** transaksi (`fetch_one`), lalu satu transaksi untuk seluruh tulis | UPDATE `customer` → UPSERT anak customer → UPDATE `mustahiq` → UPSERT anak mustahiq → DELETE rekening lama → INSERT rekening baru | tidak ada | Idempoten terhadap data master (nilai sama), tetapi **ID rekening berganti** tiap kali |
| Hapus | satu transaksi; `SELECT … FOR UPDATE` pada baris `program.mustahiq` | cek referensi → rekening → anak mustahiq → `mustahiq` → anak customer → `customer` | `FOR UPDATE` (`service.py:804-806`) | Pemanggilan ulang → `ValueError('Mustahiq tidak ditemukan')` (400) |
| Ubah status | SELECT di luar transaksi; satu `UPDATE` dalam transaksi | `UPDATE customer SET customerstatus` | tidak ada | Pemanggilan ulang pada status sama → `ValueError('Mustahiq sudah berstatus …')` |

Sequence yang dipakai (`pg_sequences`, schema `program`): `seq_customer`, `seq_mustahiq`, `seq_bankaccountlist`. Berbeda dengan fundraising (donor memakai `custom_idgen`), modul ini memakai `nextval()` langsung.

<a id="cell-b5"></a>
### Cell B5 · Tambah (POST) — `create_corporate` / `create_personal`

> 🧭 BE · tahap SIMPAN · dari: [B4](#cell-b4) · lanjut ke: [B11](#cell-b11)

```python
# service.py:409-464 (Lembaga) · 467-554 (Individu)
async with pool.acquire() as conn, conn.transaction():
    customer_id = sql("B5.1.a")                         # nextval('program.seq_customer')
    sql("B5.1.b", customer_id, body, type='CC'|'CP')    # INSERT program.customer
    if Lembaga: sql("B5.2.a", customer_id, body)        # INSERT customercorporate
    else:       sql("B5.2.b", customer_id, birth_date)  # INSERT customerpersonal
    mustahiq_id = sql("B5.3.a")                         # nextval('program.seq_mustahiq')
    sql("B5.3.b"|"B5.3.c", mustahiq_id, customer_id)    # INSERT program.mustahiq  ('MC' | 'MP')
    if Lembaga: sql("B5.4.a")                           # INSERT mustahiqcorporate
    else:       sql("B5.4.b", birth_date)               # INSERT mustahiqpersonal
    await _replace_bank_accounts(conn, mustahiq_id, body.bank_accounts)   # B5.5 (DELETE no-op, lalu INSERT ×N)
    return mustahiq_id
```

#### B5.1 · `program.customer`

```sql
-- B5.1.a   service.py:412 / 478
SELECT nextval('program.seq_customer')

-- B5.1.b   service.py:415-419 (Lembaga, 'CC')  ·  481-485 (Individu, 'CP')
INSERT INTO program.customer
    (customerid, customername, addressstreet, addresskelurahan, addresskecamatan,
     idpropinsi, addresspostalcode, phonenumber, customertype, customerstatus, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'CC', 'A', $9)      -- Individu: 'CP'
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `customerid` | `$1` | sequence `program.seq_customer` |
| `customername` | `body.name` | payload.name (**varchar(50)**) |
| `addressstreet` | `body.address or ''` | payload.address (varchar(200)) |
| `addresskelurahan` | `body.address_kelurahan or ''` | payload (varchar(50)) |
| `addresskecamatan` | `body.address_kecamatan or ''` | payload (varchar(50)) |
| `idpropinsi` | `body.province_id` (boleh NULL) | payload.province_id — tidak divalidasi ke `transaction.propinsi` |
| `addresspostalcode` | `body.postal_code or ''` | payload (varchar(10)) |
| `phonenumber` | `body.phone_number or ''` | payload (varchar(60)) |
| `customertype` | `'CC'` / `'CP'` | konstanta |
| `customerstatus` | `'A'` | konstanta (aktif) |
| `branchcode` | `$9` = `body.branch_code` | diisi BFF dari session (`resolve_branch`) — varchar(5); bila `None` kolom NULL ⚠ |
| `customerno`, `addresscity`, `addressstate`, `addresssubdistrict`, `idnegara`, `fax`, `email` | **tidak diisi** (NULL) | – ⚠ `customerno` = "No. Mustahiq" di UI → NULL |

> Output: 1 baris `program.customer` (`customertype` CC/CP, `customerstatus='A'`).

#### B5.2 · Anak customer

```sql
-- B5.2.a   Lembaga   service.py:431-440
INSERT INTO program.customercorporate (customerid, cpname, cpphonenumber, cpmobilenumber)
VALUES ($1, $2, $3, $4)

-- B5.2.b   Individu  service.py:497-515
INSERT INTO program.customerpersonal
    (customerid, gender, birthplace, birthdate, identitynumber, identitytype,
     religion, totalfamily, formaleducation, marital, worksector)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
```

| Tabel | Kolom | Nilai | Asal |
|---|---|---|---|
| `customercorporate` | `customerid` | `customer_id` | B5.1.a |
| | `cpname` | `body.cp_name or ''` | payload (varchar(150)) |
| | `cpphonenumber` | `body.cp_phone_number or ''` | payload (varchar(**60**)) |
| | `cpmobilenumber` | `body.cp_mobile_number or ''` | payload (varchar(60)) |
| | `corporationnumber`, `corporationdate`, `cctype` | tidak diisi | – |
| `customerpersonal` | `customerid` | `customer_id` | B5.1.a |
| | `gender` | `body.gender or ''` | payload (varchar(1)) |
| | `birthplace` | `body.birth_place or ''` | payload (varchar(50)) |
| | `birthdate` | `birth_date` (`date` → kolom `timestamp`, 00:00:00; tak valid → NULL) | payload.birth_date |
| | `identitynumber` | `body.identity_number or ''` | payload (varchar(30)) |
| | `identitytype` | `body.identity_type or ''` | payload (varchar(1)) |
| | `religion` | `body.religion` | payload (integer) |
| | `totalfamily` | `body.total_family` | payload (integer) |
| | `formaleducation` | `body.formal_education or ''` | payload (varchar(1)) ✔ tipe cocok |
| | `marital` | `body.marital or ''` | payload (varchar(1)) |
| | `worksector` | `body.work_sector or ''` | payload (varchar(1)) |
| | `customerpersonaltype`, `workid` | tidak diisi | – |

#### B5.3 · `program.mustahiq`

```sql
-- B5.3.a   service.py:442 / 517
SELECT nextval('program.seq_mustahiq')

-- B5.3.b   Lembaga   service.py:443-447
INSERT INTO program.mustahiq (mustahiqid, mustahiqtype, customerid, mustahiqreferenceby)
VALUES ($1, 'MC', $2, $3)

-- B5.3.c   Individu  service.py:518-523
INSERT INTO program.mustahiq (mustahiqid, mustahiqtype, customerid, ashnaf, mustahiqreferenceby)
VALUES ($1, 'MP', $2, $3, $4)
```

| Kolom | Nilai | Asal |
|---|---|---|
| `mustahiqid` | `$1` | sequence `program.seq_mustahiq` |
| `mustahiqtype` | `'MC'` / `'MP'` | konstanta |
| `customerid` | `customer_id` | B5.1.a |
| `ashnaf` | `body.ashnaf or ''` (hanya Individu; Lembaga NULL) | payload.ashnaf |
| `mustahiqreferenceby` | `body.reference_by or ''` | payload.reference_by (varchar(150)) |
| `mustahiqgroupid`, `companionid` | tidak diisi | – |

#### B5.4 · Anak mustahiq

```sql
-- B5.4.a   Lembaga   service.py:452-456
INSERT INTO program.mustahiqcorporate (mustahiqid, cpname, cpphonenumber, cpmobilenumber)
VALUES ($1, $2, $3, $4)

-- B5.4.b   Individu  service.py:529-537
INSERT INTO program.mustahiqpersonal
    (mustahiqid, mustahiqgender, mustahiqbirthplace, mustahiqbirthdate,
     mustahiqidentitynumber, mustahiqidentitytype, mustahiqreligion,
     mustahiqtotalfamily, mustahiqformaleducation, mustahiqmarital,
     mustahiqworksector, mustahiqashnaf, mustahiqincome)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
```

| Tabel | Kolom | Nilai | Asal |
|---|---|---|---|
| `mustahiqcorporate` | `mustahiqid` | `mustahiq_id` | B5.3.a |
| | `cpname` / `cpphonenumber` / `cpmobilenumber` | `body.cp_* or ''` | payload — **`cpphonenumber`/`cpmobilenumber` varchar(30)** (di `customercorporate` 60) ⚠ |
| `mustahiqpersonal` | `mustahiqid` | `mustahiq_id` | B5.3.a |
| | `mustahiqgender` | `body.gender or ''` | payload |
| | `mustahiqbirthplace` | `body.birth_place or ''` | payload (varchar(150)) |
| | `mustahiqbirthdate` | `birth_date` | payload (timestamp) |
| | `mustahiqidentitynumber` / `mustahiqidentitytype` | `body.identity_* or ''` | payload |
| | `mustahiqreligion` / `mustahiqtotalfamily` | `body.religion` / `body.total_family` | payload (integer) |
| | **`mustahiqformaleducation`** | **`body.formal_education or ''`** | payload — kolom **integer**, nilai str ⚠ **Catatan review #1** |
| | `mustahiqmarital` / `mustahiqworksector` | `body.marital or ''` / `body.work_sector or ''` | payload |
| | `mustahiqashnaf` | `body.ashnaf or ''` | payload |
| | `mustahiqincome` | `body.income` | payload (integer) |
| | `programtype`, `mustahiqpersonaltype`, `mustahiqtargetcapital`, `workid` | tidak diisi | – |

#### B5.5 · Rekening bank — `_replace_bank_accounts` (dipakai juga oleh ubah)

```python
# service.py:124-159
existing = sql("B5.5.a", mustahiq_id)
old_ids = [r.bankaccountid for r in existing]
if old_ids:                                   # pada TAMBAH: selalu kosong → blok ini tidak jalan
    sql("B5.5.b", mustahiq_id)                # DELETE mustahiqbankaccount
    sql("B5.5.c", old_ids)                    # DELETE bankaccountlist
for acc in bank_accounts:                     # SEMUA baris dari payload, termasuk baris kosong (tidak difilter)
    ba_id = sql("B5.5.d")                     # nextval('program.seq_bankaccountlist')
    sql("B5.5.e", ba_id, acc)                 # INSERT bankaccountlist   (bankaccountlisttype = 'M')
    sql("B5.5.f", ba_id, mustahiq_id)         # INSERT mustahiqbankaccount
```

```sql
-- B5.5.a  service.py:125-128
SELECT bankaccountid FROM program.mustahiqbankaccount WHERE mustahiqid = $1
-- B5.5.b  service.py:132-135
DELETE FROM program.mustahiqbankaccount WHERE mustahiqid = $1
-- B5.5.c  service.py:136-139
DELETE FROM program.bankaccountlist WHERE bankaccountid = ANY($1)        -- $1 = old_ids
-- B5.5.d  service.py:142
SELECT nextval('program.seq_bankaccountlist')
-- B5.5.e  service.py:144-154
INSERT INTO program.bankaccountlist
    (bankaccountid, bankaccountno, bankaccountname, bankcode, isdefault, bankaccountlisttype)
VALUES ($1, $2, $3, $4, $5, 'M')
-- B5.5.f  service.py:155-159
INSERT INTO program.mustahiqbankaccount (bankaccountid, mustahiqid) VALUES ($1, $2)
```

| Tabel | Kolom | Nilai | Asal |
|---|---|---|---|
| `bankaccountlist` | `bankaccountid` | `ba_id` | `seq_bankaccountlist` |
| | `bankaccountno` | `acc.account_no or ''` | payload (**varchar(20)**) |
| | `bankaccountname` | `acc.account_name or ''` | payload (varchar(200)) |
| | `bankcode` | `acc.bank_code or ''` | payload (varchar(10)); tidak divalidasi ke `transaction.bank` |
| | `isdefault` | `acc.is_default or 'F'` | payload (`'T'`/`'F'`; tidak divalidasi, tidak dipaksa tunggal di server) |
| | `bankaccountlisttype` | `'M'` | konstanta |
| `mustahiqbankaccount` | `bankaccountid` | `ba_id` | B5.5.d |
| | `mustahiqid` | `mustahiq_id` | B5.3.a |
| | `accountusagetype`, `productid`, `statusaccount`, `activedate`, `nonactivedate`, `description`, `bankstatus`, `mustahiqproductid` | tidak diisi | – |

> Output (tambah, N rekening): +1 `customer`, +1 anak customer, +1 `mustahiq`, +1 anak mustahiq, +N `bankaccountlist`, +N `mustahiqbankaccount`. Mengembalikan `mustahiq_id` → `201 {"data":{"mustahiq_id":…}}`.

<a id="cell-b6"></a>
### Cell B6 · Ubah (PUT) — `update_corporate` / `update_personal`

> 🧭 BE · dari: [B4](#cell-b4) · lanjut ke: [B11](#cell-b11)

```python
# service.py:559-626 (Lembaga) · 629-741 (Individu)
row = sql("B3.b")                                 # di luar transaksi
if not row: raise ValueError('… tidak ditemukan')
customer_id = row.customerid                      # customerid diambil dari DB, bukan dari client
async with pool.acquire() as conn, conn.transaction():
    sql("B6.1.a", ...)        # UPDATE customer  (TIDAK menyentuh customerstatus, branchcode, customertype, customerno)
    sql("B6.2.a"|"B6.2.b")    # UPSERT customercorporate / customerpersonal   ON CONFLICT (customerid)
    sql("B6.3.a"|"B6.3.b")    # UPDATE mustahiq
    sql("B6.3.c"|"B6.3.d")    # UPSERT mustahiqcorporate / mustahiqpersonal   ON CONFLICT (mustahiqid)
    await _replace_bank_accounts(conn, mustahiq_id, body.bank_accounts)   # B5.5: DELETE semua lama, INSERT baru
```

#### B6.1 · `program.customer`

```sql
-- B6.1.a   service.py:571-580 (Lembaga) · 649-658 (Individu) — SQL sama
UPDATE program.customer SET
    customername = $1, addressstreet = $2, addresskelurahan = $3, addresskecamatan = $4,
    idpropinsi = $5, addresspostalcode = $6, phonenumber = $7
WHERE customerid = $8
```
Nilai `$1…$7` sama dengan B5.1.b (`body.name`, `address or ''`, …, `phone_number or ''`); `$8 = customer_id` dari B3.b. `branchcode` & `customerstatus` **tidak diubah**.

#### B6.2 · Anak customer (UPSERT)

```sql
-- B6.2.a   Lembaga   service.py:592-599
INSERT INTO program.customercorporate (customerid, cpname, cpphonenumber, cpmobilenumber)
VALUES ($1, $2, $3, $4)
ON CONFLICT (customerid) DO UPDATE SET
    cpname = EXCLUDED.cpname, cpphonenumber = EXCLUDED.cpphonenumber, cpmobilenumber = EXCLUDED.cpmobilenumber

-- B6.2.b   Individu  service.py:670-686
INSERT INTO program.customerpersonal
    (customerid, gender, birthplace, birthdate, identitynumber, identitytype,
     religion, totalfamily, formaleducation, marital, worksector)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
ON CONFLICT (customerid) DO UPDATE SET
    gender = EXCLUDED.gender, birthplace = EXCLUDED.birthplace, birthdate = EXCLUDED.birthdate,
    identitynumber = EXCLUDED.identitynumber, identitytype = EXCLUDED.identitytype, religion = EXCLUDED.religion,
    totalfamily = EXCLUDED.totalfamily, formaleducation = EXCLUDED.formaleducation,
    marital = EXCLUDED.marital, worksector = EXCLUDED.worksector
```
Nilai bind sama dengan B5.2. Bila baris anak belum ada (data legacy), UPSERT membuatnya.

#### B6.3 · `mustahiq` & anaknya

```sql
-- B6.3.a   Lembaga   service.py:606-608
UPDATE program.mustahiq SET mustahiqreferenceby = $1 WHERE mustahiqid = $2
-- B6.3.b   Individu  service.py:700
UPDATE program.mustahiq SET ashnaf = $1, mustahiqreferenceby = $2 WHERE mustahiqid = $3

-- B6.3.c   Lembaga   service.py:613-620
INSERT INTO program.mustahiqcorporate (mustahiqid, cpname, cpphonenumber, cpmobilenumber)
VALUES ($1, $2, $3, $4)
ON CONFLICT (mustahiqid) DO UPDATE SET
    cpname = EXCLUDED.cpname, cpphonenumber = EXCLUDED.cpphonenumber, cpmobilenumber = EXCLUDED.cpmobilenumber

-- B6.3.d   Individu  service.py:706-726
INSERT INTO program.mustahiqpersonal
    (mustahiqid, mustahiqgender, mustahiqbirthplace, mustahiqbirthdate, mustahiqidentitynumber,
     mustahiqidentitytype, mustahiqreligion, mustahiqtotalfamily, mustahiqformaleducation,
     mustahiqmarital, mustahiqworksector, mustahiqashnaf, mustahiqincome)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
ON CONFLICT (mustahiqid) DO UPDATE SET
    mustahiqgender = EXCLUDED.mustahiqgender, mustahiqbirthplace = EXCLUDED.mustahiqbirthplace,
    mustahiqbirthdate = EXCLUDED.mustahiqbirthdate, mustahiqidentitynumber = EXCLUDED.mustahiqidentitynumber,
    mustahiqidentitytype = EXCLUDED.mustahiqidentitytype, mustahiqreligion = EXCLUDED.mustahiqreligion,
    mustahiqtotalfamily = EXCLUDED.mustahiqtotalfamily, mustahiqformaleducation = EXCLUDED.mustahiqformaleducation,
    mustahiqmarital = EXCLUDED.mustahiqmarital, mustahiqworksector = EXCLUDED.mustahiqworksector,
    mustahiqashnaf = EXCLUDED.mustahiqashnaf, mustahiqincome = EXCLUDED.mustahiqincome
```
Nilai bind sama dengan B5.3 / B5.4. Rekening: [B5.5](#cell-b5) dipanggil dengan `old_ids` terisi → DELETE `mustahiqbankaccount` + `bankaccountlist` lalu INSERT ulang dari payload. Konsekuensi: **`bankaccountid` berubah tiap Simpan**; `bank_account_id` di payload tidak dipakai; kolom lain di `mustahiqbankaccount` (mis. `mustahiqproductid`, `statusaccount`) ikut terhapus — ditulis modul lain? Pencarian `mustahiqbankaccount`/`bankaccountlist` di `api-python/app` hanya menemukan modul ini dan fundraising donors (tabel `fund.*`), jadi tidak ada penulis lain di api-python.

> Output (ubah): UPDATE 1 `customer`, 1 `mustahiq`; UPSERT 2 anak; DELETE seluruh rekening lama; INSERT N rekening baru. Respons `200 {"data":{"mustahiq_id":id}}`.

<a id="cell-b7"></a>
### Cell B7 · Hapus (DELETE) — `delete_mustahiq`

> 🧭 BE · dari: [B4](#cell-b4) · lanjut ke: [B11](#cell-b11)

```python
# service.py:791-861
row = sql("B3.c")                                   # di luar transaksi
if not row: raise ValueError('Mustahiq tidak ditemukan')
customer_id = row.customerid
async with pool.acquire() as conn, conn.transaction():
    sql("B7.1.a", mustahiq_id)                      # SELECT 1 … FOR UPDATE (kunci baris mustahiq)
    used_in = await _find_references(conn, mustahiq_id)      # B7.1.b + B7.1.c
    if used_in:
        raise ValueError('Mustahiq tidak dapat dihapus karena sudah digunakan pada: ' + ', '.join(used_in)
                         + '. Nonaktifkan mustahiq sebagai gantinya.')       # rollback, tidak ada DELETE
    old_ba_ids = sql("B7.2.a")
    if old_ba_ids:
        sql("B7.2.b"); sql("B7.2.c")                # rekening
    if type == 'MC': sql("B7.3.a")                  # DELETE mustahiqcorporate
    else:            sql("B7.3.b")                  # DELETE mustahiqpersonal
    sql("B7.3.c")                                   # DELETE mustahiq
    if type == 'MC': sql("B7.3.d")                  # DELETE customercorporate
    else:            sql("B7.3.e")                  # DELETE customerpersonal
    sql("B7.3.f")                                   # DELETE customer
```

#### B7.1 · Guard referensi (tanpa FK di DB)

Padanan legacy `CheckForDelete()`. Daftar tabel (`_MUSTAHIQ_REFERENCES`, `service.py:750-769`) → label pada pesan error:

| Tabel | Label |
|---|---|
| `transaction.accounttransactionitem` | transaksi keuangan |
| `program.proposal` | proposal |
| `program.mustahiqproduct` | program penyaluran |
| `program.financingaccount` | rekening pembiayaan |
| `program.mustahiqliabilityaccount` | rekening kewajiban |
| `program.visit` | kunjungan |
| `program.companionvisit` | kunjungan pendamping |
| `program.mustahiqqurban` | qurban |
| `program.mustahiqaqh` | aqiqah |
| `program.aqhpropose` | pengajuan aqiqah |
| `program.mustahiqproject` | proyek |
| `program.mustahiqappraisal` | penilaian mustahiq |
| `program.activityappraisal` | penilaian kegiatan |
| `program.activityappraisalitemtemplate` | template penilaian kegiatan |
| `program.agenda` | agenda |
| `program.eventplanattendance` | kehadiran kegiatan |
| `program.itemuploadedstatement` | data upload |
| `program.mustahiqkum3` | KUM3 |

```sql
-- B7.1.a  service.py:804-806
SELECT 1 FROM program.mustahiq WHERE mustahiqid = $1 FOR UPDATE

-- B7.1.b  service.py:774-777  — tabel yang tidak ada di DB dilewati
SELECT t FROM unnest($1::text[]) AS t WHERE to_regclass(t) IS NOT NULL     -- $1 = nama tabel di atas

-- B7.1.c  service.py:782-787  — satu query UNION ALL dari tabel yang ada (nama tabel = konstanta kode)
SELECT CAST('transaksi keuangan' AS TEXT) AS label
  WHERE EXISTS (SELECT 1 FROM transaction.accounttransactionitem WHERE mustahiqid = $1)
UNION ALL
SELECT CAST('proposal' AS TEXT) AS label
  WHERE EXISTS (SELECT 1 FROM program.proposal WHERE mustahiqid = $1)
UNION ALL …                                                                -- $1 = mustahiq_id
```

#### B7.2 · Rekening bank

```sql
-- B7.2.a  service.py:815-818
SELECT bankaccountid FROM program.mustahiqbankaccount WHERE mustahiqid = $1
-- B7.2.b  service.py:822-825  (hanya bila ada)
DELETE FROM program.mustahiqbankaccount WHERE mustahiqid = $1
-- B7.2.c  service.py:826-829
DELETE FROM program.bankaccountlist WHERE bankaccountid = ANY($1)          -- $1 = old_ba_ids
```

#### B7.3 · Mustahiq & customer

```sql
-- B7.3.a  service.py:832-835   (type 'MC')
DELETE FROM program.mustahiqcorporate WHERE mustahiqid = $1
-- B7.3.b  service.py:837-840   (type 'MP')
DELETE FROM program.mustahiqpersonal WHERE mustahiqid = $1
-- B7.3.c  service.py:842-845
DELETE FROM program.mustahiq WHERE mustahiqid = $1
-- B7.3.d  service.py:848-851   (type 'MC')
DELETE FROM program.customercorporate WHERE customerid = $1                -- $1 = customer_id (dari B3.c)
-- B7.3.e  service.py:853-856   (type 'MP')
DELETE FROM program.customerpersonal WHERE customerid = $1
-- B7.3.f  service.py:858-861
DELETE FROM program.customer WHERE customerid = $1
```

> Output: bila ada referensi → rollback, `400 VALIDATION_ERROR` (pesan menyebut label tabel); bila bersih → 1 baris dihapus dari masing-masing tabel di atas + semua rekening bank. Tidak ada riwayat/log perubahan di DB bisnis.

<a id="cell-b8"></a>
### Cell B8 · Ubah status (PUT …/status) — `toggle_status`

> 🧭 BE · dari: [B4](#cell-b4) · lanjut ke: [B11](#cell-b11)

Validasi lihat [B3](#cell-b3) (`A`/`N`, ditemukan, bukan status yang sama). Satu-satunya tulis:

```sql
-- B8.a   service.py:892-896   $1 = new_status ('A' | 'N'), $2 = customer_id (dari B3.d)
UPDATE program.customer SET customerstatus = $1 WHERE customerid = $2
```

> Output: 1 baris `program.customer.customerstatus` berubah. Respons `200 {"data":{"mustahiq_id":id,"status":"N"}}`. Tidak ada pengecekan ke program/transaksi yang masih aktif, dan tidak ada kolom tanggal nonaktif (`mustahiqbankaccount.nonactivedate` tidak disentuh).

<a id="cell-b9"></a>
### Cell B9 · Lookup provinsi & bank

> 🧭 BE · dari: [A3](#cell-a3)

```sql
-- B9.a  service.py:902-904   (router.py:42-47)
SELECT idpropinsi, propinsi FROM transaction.propinsi ORDER BY propinsi
-- B9.b  service.py:912-914   (router.py:50-55)
SELECT bankcode, bankshortname, bankname FROM transaction.bank ORDER BY bankshortname
```

Output → `[{province_id, province_name}]` dan `[{bank_code, bank_short_name, bank_name}]`. Cek `ping()` → `503 DB_UNAVAILABLE`. **Di BFF kedua lookup dijaga `require_menu('distribution.mustahiq.corporate')`** (`mustahiq.py:236,248`) — termasuk saat dipanggil dari form Individu.

<a id="cell-b10"></a>
### Cell B10 · Query baca (list & detail)

> 🧭 BE · dari: [A5](#cell-a5), [A6](#cell-a6)

**Filter pencarian** — `_build_search_where` (`service.py:30-64`):

```python
conds = ['m.mustahiqtype = $1']; params = ['MC' | 'MP']
if scope_branch: params.append(scope_branch); conds.append('c.branchcode = $n')      # baris branchcode NULL tidak terlihat
if search.strip():
    if criteria == 'id':
        if term.isdigit(): conds.append('m.mustahiqid = $n')   # int(term)
        else:              conds.append('FALSE')               # non-angka → tidak ada hasil
    else:
        exprs = _SEARCH_EXPRS[type].get(criteria)              # allowlist kode, bukan input user
        if exprs is None: raise ValueError('Kriteria pencarian tidak dikenal: …')
        conds.append("(" + " OR ".join(f"LOWER(COALESCE({e}, '')) LIKE $n" for e in exprs) + ")")   # %term.lower()%
```

Ekspresi per kriteria (`service.py:70-86`): `all` Lembaga = `c.customername, c.customerno, c.addressstreet, c.phonenumber, c.addresscity, COALESCE(cc.cpname, mc.cpname)`; `all` Individu = 4 kolom pertama; `name`=`c.customername`; `address`=`c.addressstreet`; `city`=`c.addresscity`; `cp_name`=`COALESCE(cc.cpname, mc.cpname)`; `cp_phone`=`COALESCE(cc.cpmobilenumber, mc.cpmobilenumber)`, `COALESCE(cc.cpphonenumber, mc.cpphonenumber)`.

```sql
-- B10.a  list Lembaga (service.py:175-183 count, 188-205 page)   $… = params dari filter di atas
SELECT CAST(COUNT(DISTINCT m.mustahiqid) AS INTEGER) AS c
FROM program.mustahiq m
JOIN program.customer c ON c.customerid = m.customerid
LEFT JOIN program.customercorporate cc ON cc.customerid = m.customerid
LEFT JOIN program.mustahiqcorporate mc ON mc.mustahiqid = m.mustahiqid
{where};

SELECT DISTINCT ON (m.mustahiqid)
    m.mustahiqid, c.customerno AS no_mustahiq, c.customername AS name, c.addressstreet AS address,
    c.addresscity AS city, c.phonenumber AS phone_number,
    COALESCE(cc.cpname, mc.cpname) AS cp_name, COALESCE(cc.cpmobilenumber, mc.cpmobilenumber) AS cp_mobile_number,
    c.customerstatus AS status
FROM program.mustahiq m {_CORPORATE_JOINS} {where}
ORDER BY m.mustahiqid LIMIT $lp OFFSET $op;                 -- LIMIT = page_size, OFFSET = (page-1)*page_size

-- B10.b  list Individu (service.py:239-247, 252-266)  — sama tanpa join corporate; kolom: mustahiqid, no_mustahiq, name, address, phone_number, status
-- B10.c  detail Lembaga (service.py:290-313): SELECT … FROM program.mustahiq m JOIN customer c LEFT JOIN customercorporate cc LEFT JOIN mustahiqcorporate mc
--        WHERE m.mustahiqid = $1 AND m.mustahiqtype = 'MC' LIMIT 1       -- cp_* = COALESCE(cc.*, mc.*)
-- B10.d  detail Individu (service.py:342-372): kolom customerpersonal (cp.gender, birthplace, birthdate, identitynumber, identitytype, religion, totalfamily, formaleducation, marital, worksector)
--        + m.ashnaf + mp.mustahiqincome (mustahiqpersonal)                 -- tabel `mustahiqpersonal` hanya dipakai untuk income
-- B10.e  rekening (service.py:99-109)
SELECT ba.bankaccountid, ba.bankaccountno, ba.bankaccountname, ba.bankcode, ba.isdefault
FROM program.mustahiqbankaccount mba JOIN program.bankaccountlist ba ON ba.bankaccountid = mba.bankaccountid
WHERE mba.mustahiqid = $1 ORDER BY ba.bankaccountid
```

Respons list: `{"rows":[…], "pagination":{page,page_size,total,total_pages}}` (di dalam `data`). `page_size` di-clamp 1–500 di service. Detail tidak ditemukan → `404 NOT_FOUND`.

<a id="cell-b11"></a>
### Cell B11 · Hasil & error

> 🧭 HASIL · dari: [B3](#cell-b3)–[B8](#cell-b8) · lanjut ke: FE ([A4](#cell-a4)/[A7](#cell-a7)/[A8](#cell-a8))

| Kondisi | Lapisan | HTTP / kode | Data DB | Pesan ke FE |
|---|---|---|---|---|
| Belum login / session kedaluwarsa | BFF | 401 `UNAUTHORIZED` | – | handler logout global |
| Role tanpa aksi (`view`/`tambah`/`edit`/`hapus`) | BFF | 403 `MENU_DENIED` | – | `Menu '<key>' (aksi '<aksi>') tidak diizinkan` |
| Single-branch minta cabang lain / tanpa `primary_branch` | BFF | 403 `BRANCH_DENIED` | – | `Akses ke cabang '…' tidak diizinkan` / `User tidak memiliki cabang utama` |
| Body JSON tidak valid | BFF | 422 `VALIDATION_ERROR` | – | `Body JSON tidak valid` |
| `name` kosong/tidak ada di body | api-python | 422 `VALIDATION_ERROR` | – | `Data yang dikirim tidak valid` (`errors.py`) |
| `criteria` di luar allowlist (list Lembaga) | BFF/api | 422 | – | validasi FastAPI |
| DB tidak siap | api-python | 503 `DB_UNAVAILABLE` | – | `Database not ready` |
| Data di luar cabang user / id tidak ada | api-python | 404 `NOT_FOUND` | – | `Mustahiq Lembaga|Individu tidak ditemukan` |
| `ValueError` bisnis (tidak ditemukan, status sama, referensi, kriteria) | api-python | 400 `VALIDATION_ERROR` | rollback (bila dalam transaksi) | pesan `ValueError` apa adanya |
| Exception DB (mis. nilai melebihi panjang kolom, tipe tidak cocok) | api-python | 500 `INTERNAL_ERROR` | rollback seluruh transaksi | pesan generik: "Terjadi kesalahan pada server. Silakan coba lagi atau hubungi administrator." |
| Sukses tambah | api-python | 201 | baris baru (matriks di bawah) | toast sukses → kembali ke list |
| Sukses ubah / hapus / status | api-python | 200 | lihat B6 / B7 / B8 | toast sukses |

---

## Matriks skenario → data terbentuk

I = INSERT, U = UPDATE, D = DELETE. Angka = jumlah baris per request (N = jumlah baris `bank_accounts` di payload; M = jumlah rekening lama).

| Skenario | `customer` | `customercorporate` | `customerpersonal` | `mustahiq` | `mustahiqcorporate` | `mustahiqpersonal` | `bankaccountlist` | `mustahiqbankaccount` |
|---|---|---|---|---|---|---|---|---|
| Tambah **Lembaga** (`CC`/`MC`), N rekening | I 1 (`customertype='CC'`, status `A`) | I 1 | – | I 1 (`MC`) | I 1 | – | I N (`type 'M'`) | I N |
| Tambah **Individu** (`CP`/`MP`), N rekening | I 1 (`'CP'`, status `A`) | – | I 1 | I 1 (`MP`, `ashnaf`) | – | I 1 | I N | I N |
| Tambah dengan 0 rekening | idem | idem | idem | idem | idem | idem | 0 | 0 |
| Ubah Lembaga | U 1 | UPSERT 1 | – | U 1 (`mustahiqreferenceby`) | UPSERT 1 | – | D M, I N | D M, I N |
| Ubah Individu | U 1 | – | UPSERT 1 | U 1 (`ashnaf`, `mustahiqreferenceby`) | – | UPSERT 1 | D M, I N | D M, I N |
| Ubah dengan `bank_accounts: []` | idem | idem | idem | idem | idem | idem | D M, I 0 (semua rekening hilang) | D M |
| Hapus Lembaga, tak terpakai | D 1 | D 1 | – | D 1 | D 1 | – | D M | D M |
| Hapus Individu, tak terpakai | D 1 | – | D 1 | D 1 | – | D 1 | D M | D M |
| Hapus, terpakai di ≥1 tabel referensi | tidak ada perubahan (rollback) · `400` + daftar label | | | | | | | |
| Ubah status A→N / N→A | U 1 (`customerstatus`) | – | – | – | – | – | – | – |
| Ubah status ke nilai yang sama | tidak ada perubahan · `400 'Mustahiq sudah berstatus …'` | | | | | | | |
| Perbandingan Lembaga vs Individu | tabel anak customer: kontak person (`cpname`,`cpphonenumber`,`cpmobilenumber`) | | tabel anak customer: data diri (10 kolom) | `ashnaf` NULL | kontak person **diduplikasi** | data diri + `ashnaf` + `income` **diduplikasi** | sama | sama |
| User single-branch | semua operasi by-id/list difilter `customer.branchcode = primary_branch`; tambah dikunci `branchcode = primary_branch` | | | | | | | |

---

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Route & guard menu FE | A1 | `web-vue/src/modules/distribution/routes.ts:4-52`; `app/router/guards.ts:25-27` | – |
| Form tambah/ubah, payload | A2, A4 | `…/MustahiqCorporateFormView.vue:128-166`; `…/MustahiqPersonalFormView.vue:145-192` | – |
| Lookup provinsi/bank | A3, B9 | `…FormView.vue:48-59 / 57-68`; `bff …/mustahiq.py:233-254`; `service.py:901-922` | B9.a, B9.b |
| List/paging/cari | A5, B10 | `…MustahiqCorporateView.vue:63-82`; `service.py:30-86,164-284` | B10.a, B10.b |
| Detail | A6, B10 | `service.py:289-404, 96-121` | B10.c, B10.d, B10.e |
| Ubah status | A7, B8 | `…CorporateView.vue:128-139`; `service.py:866-896` | B3.d, B8.a |
| Hapus | A8, B7 | `…CorporateView.vue:115-126`; `service.py:750-861` | B3.c, B7.1.a–c, B7.2.a–c, B7.3.a–f |
| Kontrol akses BFF | B1 | `bff …/mustahiq.py:18-254`; `session_ctx.py:56-154`; `auth.py:105-114,359-405` | – |
| Scope cabang | B3 | `scope_guard.py:31-36,107-113`; `app/shared/scope.py` | B3.a |
| Tambah Lembaga / Individu | B5.1–B5.5 | `service.py:409-464 / 467-554` | B5.1.a–b, B5.2.a–b, B5.3.a–c, B5.4.a–b, B5.5.a–f |
| Rekening bank (replace) | B5.5 | `service.py:124-159` | B5.5.a–f |
| Ubah Lembaga / Individu | B6.1–B6.3 | `service.py:559-626 / 629-741` | B3.b, B6.1.a, B6.2.a–b, B6.3.a–d |
| Model input | B2 | `schema.py:6-136` | – |
| Penanganan error | B11 | `router.py:91-231`; `app/shared/errors.py` | – |

---

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode (dan `\d` DB dev 2026-12-07); belum ada yang diuji dengan menulis data.

1. ⚠ **Tipe kolom `mustahiqpersonal.mustahiqformaleducation` tidak cocok dengan nilai yang di-bind.** Kolom bertipe `integer` (DB dev), sedangkan `service.py:546` (INSERT) dan `service.py:735` (UPSERT) mengikat `body.formal_education or ''` — string (`'0'..'6'` dari FE, atau `''` bila kosong). asyncpg tidak mengonversi `str` → `int4`, sehingga diperkirakan `DataError` → `500 INTERNAL_ERROR` pada **setiap** Tambah/Ubah Mustahiq Individu (termasuk saat Pendidikan dikosongkan). Sisi `customerpersonal.formaleducation` bertipe `varchar(1)` sehingga sisi itu benar. Hanya ada E2E untuk Lembaga (`testing/api-e2e/e2e-mustahiq-corporate.sh`); tidak ada E2E/pytest tulis untuk Individu. **Perlu dikonfirmasi** dengan uji tulis di dev.
2. ⚠ **Nomor Mustahiq (`customer.customerno`) tidak pernah dibangkitkan.** Kode tidak mengisi kolom itu (tidak ada trigger di 8 tabel; kolom nullable tanpa default; `grep customerno` di `api-python/app` kosong). Mustahiq baru tampil "—" di kolom "No. Mustahiq" dan modal hapus/status; pencarian `all` ikut mencari `customerno` sehingga tidak berguna untuk data baru. ID berasal dari `seq_customer` / `seq_mustahiq` saja.
3. ⚠ **Tidak ada pengecekan duplikat.** Tidak ada unique index selain PK pada 8 tabel (`pg_indexes`), dan service tidak memeriksa nama/`identity_number`/`bankaccountno` yang sudah ada. Klik ganda "Simpan" atau input ulang menghasilkan mustahiq kembar (tombol hanya `:disabled="submitting"`).
4. ⚠ **Pembatasan panjang kolom tidak divalidasi** (FE tanpa `maxlength`, pydantic tanpa `max_length`): `customername` varchar(50), `addresspostalcode` varchar(10), `bankaccountno` varchar(20), `bankcode` varchar(10), `mustahiqcorporate.cpphonenumber/cpmobilenumber` varchar(**30**) padahal `customercorporate.*` varchar(60). Input melebihi batas → exception DB → `500` dengan pesan generik; karena `customer` sudah di-INSERT lebih dulu dalam transaksi yang sama, seluruhnya di-rollback, tetapi pengguna tidak tahu kolom mana yang bermasalah.
5. ⚠ **Rekening bank dibuat ulang tiap Ubah** (`_replace_bank_accounts`): `bankaccountid` baru setiap Simpan (menghabiskan `seq_bankaccountlist`), `bank_account_id` payload diabaikan, dan kolom lain `mustahiqbankaccount` (`mustahiqproductid`, `statusaccount`, `activedate`, …) ikut terhapus. Baris rekening kosong dari FE (tidak difilter) ikut disisipkan dengan nilai `''`. `isdefault` tidak dipaksa tunggal di server. `bankcode` / `province_id` tidak divalidasi ke `transaction.bank` / `transaction.propinsi`.
6. ⚠ **Lookup provinsi/bank dijaga menu key Lembaga** (`bff …/mustahiq.py:236,248`) dan FE menelan error lookup (`catch { /* non-critical */ }`). Role yang hanya punya `distribution.mustahiq.personal` akan mendapat 403 diam-diam → dropdown Provinsi & Bank kosong di form Individu.
7. ⚠ **Penegakan aksi hanya di BFF; FE tidak menyembunyikan tombol** (tidak ada `v-if` terkait `menuActions`). `guards.ts` hanya memeriksa keberadaan `menu_key`, bukan aksi `tambah/edit/hapus`.
8. ⚠ **Data ganda antara sisi `customer*` dan `mustahiq*`**: kontak person (Lembaga) dan data diri (Individu) disimpan di dua tabel. Baca Lembaga memakai `COALESCE(cc.*, mc.*)`, tetapi baca Individu mengambil data diri **hanya** dari `customerpersonal` (+ `mustahiqpersonal.mustahiqincome`) — data legacy yang hanya ada di `mustahiqpersonal` tidak akan tampil. Tidak ada mekanisme menjaga kedua sisi tetap sinkron selain tulis serentak oleh modul ini.
9. ⚠ **Guard hapus tidak mencakup semua referensi.** `program.mustahiqadditionalinfo` punya kolom `mustahiqid` tetapi tidak ada di `_MUSTAHIQ_REFERENCES` (akan yatim bila ada isinya). Sisi `customerid` juga tidak dicek sebelum `DELETE program.customer` (ada 20+ tabel ber-`customerid`, mis. `partner`, `donormember`, `customerorphan`, `mustahiqcandidate`) — relevan bila `customer` dipakai bersama data legacy.
10. ⚠ **Tanpa kunci pada ubah & ubah status.** `SELECT customerid` (B3.b/B3.d) dilakukan di luar transaksi tanpa `FOR UPDATE`; Ubah dan Ubah-status bisa bertabrakan dengan Hapus bersamaan, dan dua Ubah paralel dapat menyisipkan rekening ganda (DELETE lama lalu INSERT baru tidak diserialisasi). Hanya Hapus yang mengunci baris `mustahiq`.
11. ⚠ **`birth_date` tidak valid diubah diam-diam menjadi NULL** (`service.py:472-474, 642-644`) tanpa error ke pengguna.
12. ⚠ **`branchcode` bisa NULL.** Bila `branch_code` tidak ada pada body (mis. api-python dipanggil tanpa BFF), `customer.branchcode` NULL → baris tidak terlihat oleh user single-branch (`c.branchcode = $n`) tetapi terlihat oleh all-access. Lewat BFF, `force_branch=True` selalu mengisi.
13. ⚠ **Tidak ada jejak audit di DB bisnis** (tidak ada kolom `inputer`/`updated_at` pada tabel-tabel ini; tidak menulis `transhistoryofchanges`). Satu-satunya jejak adalah `audit.log('menu_denied')` pada penolakan akses di BFF.
14. Catatan kecil: pencarian Individu tidak punya kriteria (BFF & api-python `list_personal` tidak menerima `criteria`); urutan list `ORDER BY m.mustahiqid` ascending (data terlama dulu); toast error tidak konsisten (Individu hanya menampilkan `modalError`/banner, Lembaga juga `toast.error` pada hapus & status), dan form simpan di kedua jenis memakai banner, bukan toast, untuk error — berbeda dari aturan "error toast" CLAUDE.md §9.
