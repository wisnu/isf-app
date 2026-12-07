# TSD Program — Mitra (`program.customer` + `program.partner`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Program 03 · Mitra / Partner (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | CRUD Mitra: data lembaga (tabel `customer`, `customertype='PT'`) + kontak person (tabel `partner`) |
| Portal Zakat | Ya (DB dev `mziss_laz_dev`, prod `mziss_laz`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.partner.list` (`web-vue/src/shared/constants/menu-keys.ts:78`); tanpa sub-key aksi |
| Tabel utama | `program.customer` (I/U/D) · `program.partner` (I/U/D). Sequence `program.seq_customer`, `program.seq_partner` |
| Otorisasi | **Tidak** memakai `otorisasi.submission` — tulis langsung dalam satu transaksi DB |
| File acuan FE | `web-vue/src/modules/distribution/views/partner/PartnerView.vue`, `routes.ts:59-64`, `menu.ts:38` |
| File acuan BFF | `bff-api/app/modules/distribution/partner.py`, `scope.py` (`scoped_path`), `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/partner/{router,schema,service}.py`, `scope_guard.py` (`PARTNER`, `in_scope`) |

**Ringkasan.**
1. Satu halaman `/distribution/partner`: tabel + modal Tambah/Ubah/Lihat/Hapus.
2. Satu Mitra = **dua baris**: `program.customer` (identitas/alamat/telepon/email, `customertype='PT'`, `customerstatus='A'`) dan `program.partner` (nama + kontak person), dihubungkan `partner.customerid`.
3. Create/Update/Delete berjalan dalam `conn.transaction()` — dua tabel konsisten atau rollback.
4. Cabang: BFF mengunci `branch_code` saat create (`force_branch=True`); user single-branch hanya melihat/mengubah/menghapus Mitra cabangnya (`scope_branch`, 404 untuk cabang lain).
5. ⚠ Hapus tidak mengecek pemakaian Mitra di Realisasi/Piutang; nama > 50 karakter gagal di DB (500) — lihat [Catatan review](#catatan-review).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · PartnerView.vue"]
        F1["Mount: GET list"]
        F2["Tambah/Ubah: validasi nama → POST / PUT"]
        F3["Lihat / Ubah / Hapus: GET detail"]
        F4["Hapus: DELETE"]
    end
    subgraph BFF["BFF · partner.py"]
        B1["require_menu(distribution.partner.list)<br/>aksi dari method"]
        B2["GET: branch_scope → ?scope_branch<br/>POST: session_json(force_branch=True) → branch_code<br/>PUT/DELETE: scoped_path(?scope_branch)"]
    end
    subgraph API["api-python partner/"]
        A1["router: in_scope(PARTNER) untuk by-id"]
        A2["service: SELECT cek → conn.transaction()"]
    end
    subgraph DB["PostgreSQL · program"]
        D1[("customer")]
        D2[("partner")]
    end
    F1 --> B1
    F2 --> B1
    F3 --> B1
    F4 --> B1
    B1 --> B2 --> A1 --> A2
    A2 -- "INSERT nextval(seq_customer) lalu seq_partner" --> D1
    A2 --> D2
    D1 -. "partner.customerid" .-> D2
```

Tanpa fase approve. Satu request = satu perubahan permanen.

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain: list, lihat, ubah, hapus | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & scope | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Batas transaksi & urutan tulis | SIMPAN | B3 | B5.1 |
| [B5.1](#cell-b5-1) | `program.customer` (I/U/D) | POSTING | B4 | B5.2 |
| [B5.2](#cell-b5-2) | `program.partner` (I/U/D) | POSTING | B5.1 | Bn |
| [Bn](#cell-bn) | Hasil & error | HASIL | B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 FE · lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Path / name | `/distribution/partner` / `distribution-partner-list` | `routes.ts:59-64` |
| `meta.menu_key` | `distribution.partner.list` | `routes.ts:63` |
| Guard | `beforeEach`: `auth.hasMenu(menu_key)` (hanya keberadaan key) → else redirect dashboard `?denied=` | `app/router/guards.ts:25-29` |
| Sidebar | grup "Kegiatan", item "Mitra" | `menu.ts:38` |
| Tombol Tambah | `v-if="auth.hasMenu('distribution.partner.list')"` — selalu benar di halaman ini (route sudah mensyaratkan key yang sama), jadi **bukan** gating aksi | `PartnerView.vue:264` |
| Tombol Lihat/Ubah/Hapus per baris | selalu tampil | `PartnerView.vue` (kolom Aksi) |
| Enforcement aksi | BFF `require_menu` menurunkan aksi dari method: GET=`view`, POST=`tambah`, PUT=`edit`, DELETE=`hapus` | [B1](#cell-b1) |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 FE · dari: [A1](#cell-a1) · lanjut: [A3](#cell-a3)

Komponen: `PageHeader`, `Button`, `Input`, `Modal`, `TablePagination`, `api/ApiError`, `useToast`, `useAuthStore`. Pagination di atas tabel, default 25/halaman, teks "`X–Y dari Z data`".

Kolom tabel: Nama Mitra · Alamat · Telepon · Aksi (Lihat / Ubah / Hapus). Status Mitra tidak ditampilkan.

Form modal Tambah/Ubah (`PartnerView.vue:359-436`; state `form` `:104-119`):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Nama Mitra | `form.name` | string | Ya | `!form.name?.trim()` → "Nama mitra wajib diisi." (`:207`); **tanpa `maxlength`** | `Input` |
| Alamat Jalan | `form.address` | string \| null | Tidak | – | `Input` |
| Kelurahan | `form.address_kelurahan` | string \| null | Tidak | – | `Input` |
| Kecamatan | `form.address_kecamatan` | string \| null | Tidak | – | `Input` |
| Kota / Kab | `form.address_city` | string \| null | Tidak | – | `Input` |
| No Telepon | `form.phone_number` | string \| null | Tidak | – | `Input` |
| E-Mail | `form.email` | string \| null | Tidak | `type="email"` (validasi browser) | `Input` |
| Nama CP | `form.cp_name` | string \| null | Tidak | – | `Input` |
| Nomor HP CP | `form.cp_mobile_phone` | string \| null | Tidak | – | `Input` |
| Alamat CP | `form.cp_address` | string \| null | Tidak | – | `Input` |
| Email CP | `form.cp_email` | string \| null | Tidak | `type="email"` | `Input` |

Modal Lihat (`:438-468`) menampilkan detail read-only; modal Hapus (`:470+`) menampilkan nama + Contact Person dari detail.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 FE · dari: [A2](#cell-a2) · lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted`, ganti halaman/ukuran/cari (debounce 300 ms) | `GET /api/distribution/partner?page&page_size[&search]` | Isi tabel | `loadData()` `:74-90`, `onMounted :256` |
| Klik Ubah | `GET /api/distribution/partner/{partner_id}` | Isi form (`fillForm`) | `openEdit :156-171` |
| Klik Lihat | idem | Modal detail | `openDetail :173-186` |
| Klik Hapus | idem (dipanggil tanpa `await`, error ditelan) | Teks konfirmasi | `openDelete :188-201` |

Tidak ada lookup referensi lain (tidak ada dropdown).

<a id="cell-a4"></a>
### Cell A4 · Simpan (payload)

> 🧭 FE → SIMPAN · dari: [A3](#cell-a3) · lanjut: [B1](#cell-b1)

```python
def saveForm():
    if not form.name.strip(): modalError = 'Nama mitra wajib diisi.'; return
    modalLoading = True; modalError = None
    try:
        payload = {k: (form[k] or None) for k in kolom}       # string kosong → null; name di-trim
        if modalMode == 'create': api.post('/api/distribution/partner', payload); toast.success('Mitra berhasil ditambahkan.')
        else:                     api.put(f'/api/distribution/partner/{partner_id}', payload); toast.success('Mitra berhasil diperbarui.')
        closeModal(); loadData()
    except ApiError as e: modalError = e.message           # inline di modal
    finally: modalLoading = False
```

```json
// POST /api/distribution/partner  (PartnerView.vue:211-222) — branch_code TIDAK dikirim FE; diisi BFF
{ "name": "Yayasan Contoh", "address": "Jl. Mawar 1", "address_kelurahan": "Cideng",
  "address_kecamatan": "Gambir", "address_city": "Jakarta Pusat", "phone_number": "021123456",
  "email": "info@contoh.org", "cp_name": "Budi", "cp_address": null,
  "cp_mobile_phone": "0812xxxx", "cp_email": null }
```

| Respons / error | Penanganan FE |
|---|---|
| 201 / 200 | Toast sukses, modal tutup, reload |
| 400 `VALIDATION_ERROR` | `modalError` (inline) |
| 401 `UNAUTHORIZED` | `client.ts` → login |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `modalError` |
| 404 (PUT ke Mitra cabang lain) | `modalError` "Mitra tidak ditemukan" |
| 422 | `modalError` |
| 500 | `modalError` pesan generik |

Tidak ada 409.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 FE · dari: [A2](#cell-a2)

| Aksi | Fungsi | Endpoint | Catatan |
|---|---|---|---|
| List / paging / cari | `loadData`, `prevPage/nextPage/changePageSize` | `GET /api/distribution/partner` | Cari: nama, alamat jalan, telepon (BE) |
| Lihat | `openDetail` | `GET .../{id}` | read-only |
| Ubah | `openEdit` → `saveForm` | `GET` lalu `PUT .../{id}` | |
| Hapus | `openDelete` → `confirmDelete` | `DELETE .../{id}`, toast "Mitra berhasil dihapus." | error inline |
| Export / cetak | – | – | Tidak ada |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 SIMPAN · dari: [A4](#cell-a4)/[A5](#cell-a5) · lanjut: [B2](#cell-b2)

File `bff-api/app/modules/distribution/partner.py`; `_MENU = 'distribution.partner.list'` (`:13`); semua handler `Depends(require_menu(_MENU))` (aksi dari method — lihat [01-parameter.md Cell B1](01-parameter.md#cell-b1)) + `current_user_id_or_401`.

| Method + path BFF | Baris | Perlakuan BFF | Target api-python |
|---|---|---|---|
| `GET /api/distribution/partner` | `:16-31` | `params = {**branch_scope(request), page, page_size[, search]}` | `GET /api/distribution/partner` |
| `GET /api/distribution/partner/{id}` | `:34-44` | `params=branch_scope(request)` | `GET .../{id}` |
| `POST /api/distribution/partner` | `:47-57` | `session_json(request, force_branch=True)` → `body['branch_code'] = resolve_branch(...)` | `POST` |
| `PUT /api/distribution/partner/{id}` | `:60-75` | `session_json(request)`; path `scoped_path(request, …)` (+`?scope_branch=`) | `PUT .../{id}` |
| `DELETE /api/distribution/partner/{id}` | `:78-92` | path `scoped_path`; body `{}` | `DELETE .../{id}` |

```python
# session_ctx.resolve_branch(request, requested)  (session_ctx.py:57-80)
if session.branch_access == 'all':  return requested or primary_branch or '001'
if not primary_branch:              raise 403 BRANCH_DENIED 'User tidak memiliki cabang utama'
if requested and requested != primary_branch: raise 403 BRANCH_DENIED
return primary_branch                                   # user single dikunci

# branch_scope(request) (session_ctx.py:138-154)
return {} if branch_access == 'all' else {'scope_branch': primary_branch}   # 403 bila primary kosong
```

FE tidak mengirim `branch_code` → pada create nilai = `primary_branch` (single) atau `primary_branch`/`'001'` (all-access). Pada PUT, `branch_code` hanya di-resolve bila ada di body, dan api-python mengabaikannya (lihat B5).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 SIMPAN · dari: [B1](#cell-b1) · lanjut: [B3](#cell-b3)

`CreateUpdatePartnerBody` (`partner/schema.py:23-35`), dipakai POST dan PUT:

| Field | Tipe | Wajib | Default | Validator | Kolom DB tujuan (lebar) |
|---|---|---|---|---|---|
| `name` | `str` | Ya | – | tidak ada (panjang tidak dicek) | `customer.customername` varchar(**50**) & `partner.partnername` varchar(100) |
| `address` | `str \| None` | Tidak | `None` | – | `customer.addressstreet` (200) |
| `address_kelurahan` | `str \| None` | Tidak | `None` | – | `addresskelurahan` (50) |
| `address_kecamatan` | `str \| None` | Tidak | `None` | – | `addresskecamatan` (50) |
| `address_city` | `str \| None` | Tidak | `None` | – | `addresscity` (50) |
| `phone_number` | `str \| None` | Tidak | `None` | – | `customer.phonenumber` (60) |
| `email` | `str \| None` | Tidak | `None` | – | `customer.email` (60) |
| `cp_name` | `str \| None` | Tidak | `None` | – | `partner.partnercpname` (200) |
| `cp_address` | `str \| None` | Tidak | `None` | – | `partnercpaddress` (200) |
| `cp_mobile_phone` | `str \| None` | Tidak | `None` | – | `partnercpmobilephone` (**20**) |
| `cp_email` | `str \| None` | Tidak | `None` | – | `partnercpemail` (150) |
| `branch_code` | `str \| None` | Tidak | `None` | diisi BFF saat create; diabaikan saat update | `customer.branchcode` varchar(**5**), `partner.branchcode` varchar(10) |

Query list: `search` `max_length=100`, `page ≥ 1`, `page_size` 1–500, `scope_branch` (`ScopeBranch`, `app/shared/scope.py`). Setiap endpoint diawali `ping()` → 503 `DB_UNAVAILABLE`.

<a id="cell-b3"></a>
### Cell B3 · Validasi & scope

> 🧭 SIMPAN · dari: [B2](#cell-b2) · lanjut: [B4](#cell-b4) (gagal → [Bn](#cell-bn))

```python
# router.py — GET/PUT/DELETE by id (:40-49, :65-77, :80-92)
if not await in_scope(PARTNER, partner_id, scope_branch):
    return 404 NOT_FOUND 'Mitra tidak ditemukan'           # tanpa membocorkan keberadaan

# in_scope (scope_guard.py:107-115)
if not scope_branch: return True                           # all-access: tanpa query
sql("B3.a", id=partner_id) + " AND p.branchcode = $2"      # single: baris NULL/cabang lain → tidak ditemukan

# service.update_partner / delete_partner
row = sql("B3.b", id=partner_id)
if not row: tolak(400, 'VALIDATION_ERROR', 'Mitra tidak ditemukan')

# service.create_partner — TIDAK ada validasi bisnis (tidak ada cek duplikat nama/telepon)
```

```sql
-- B3.a  in_scope PARTNER (scope_guard.py:58-62)
SELECT 1 FROM program.partner p WHERE p.partnerid = $1 AND p.branchcode = $2;
-- B3.b  service update/delete (service.py:178-181, 229-232)
SELECT customerid FROM program.partner WHERE partnerid = $1;
```

Pencarian/scope list (`_build_search_where`, `service.py:13-34`):

```sql
-- B3.c  list (count + page), $1 = scope_branch (opsional), $n = '%search%' lowercase
SELECT p.partnerid, c.customername AS name, c.addressstreet AS address,
       c.phonenumber AS phone_number, c.customerstatus AS status
FROM program.partner p
JOIN program.customer c ON c.customerid = p.customerid
WHERE p.branchcode = $1                                   -- hanya bila scope_branch
  AND (LOWER(COALESCE(c.customername,'')) LIKE $2
    OR LOWER(COALESCE(c.addressstreet,'')) LIKE $2
    OR LOWER(COALESCE(c.phonenumber,'')) LIKE $2)         -- hanya bila search
ORDER BY c.customername
LIMIT $x OFFSET $y;
```

Detail (`get_partner`, `:93-133`) = JOIN yang sama dengan semua kolom alamat + `partnercp*` + `c.customerstatus AS status`, `WHERE p.partnerid = $1`; tidak ada → 404 `HTTPException`.

<a id="cell-b4"></a>
### Cell B4 · Batas transaksi & urutan tulis (pengganti "simpan submission")

> 🧭 SIMPAN · dari: [B3](#cell-b3) · lanjut: [B5.1](#cell-b5-1)

Tidak ada `otorisasi.submission` (rujukan maker-checker: [../finance/00-authorization.md](../finance/00-authorization.md) — tidak berlaku). Urutan tulis:

```python
# create_partner (service.py:136-174)
async with get_pool().acquire() as conn:
    async with conn.transaction():                     # BEGIN ... COMMIT / ROLLBACK
        customer_id = nextval('program.seq_customer')
        INSERT program.customer (...)                  # B5.1.a
        partner_id  = nextval('program.seq_partner')
        INSERT program.partner  (...)                  # B5.2.a
        return partner_id

# update_partner (:177-225): validasi (di luar transaksi) → transaction: UPDATE customer ; UPDATE partner
# delete_partner (:228-240): validasi → transaction: DELETE partner ; DELETE customer
```

| Aspek | Perilaku |
|---|---|
| Atomik | customer + partner satu transaksi; kegagalan salah satu → rollback keduanya (nomor sequence tetap terpakai) |
| Lock | Tanpa `FOR UPDATE`; SELECT cek baris di luar transaksi (koneksi lain) |
| Idempotensi | Tidak ada; POST ulang membuat Mitra kembar (tidak ada cek duplikat) |
| Riwayat | Tidak ada `transhistoryofchanges`/audit tabel; tidak ada kolom user/tanggal input |
| Urutan hapus | `partner` dulu, baru `customer` (FK tidak ada di DB; urutan konvensional) |

<a id="cell-b5-1"></a>
### Cell B5.1 · `program.customer`

> 🧭 POSTING · dari: [B4](#cell-b4) · lanjut: [B5.2](#cell-b5-2)

```python
def create(body):  customer_id = nextval('program.seq_customer'); sql("B5.1.a", ...)
def update(body):  sql("B5.1.b", ..., customer_id=row['customerid'])        # customerstatus & branchcode TIDAK diubah
def delete(...):   sql("B5.1.c", customer_id)                               # setelah DELETE partner
```

```sql
-- B5.1.a  INSERT  (service.py:142-146)
INSERT INTO program.customer
    (customerid, customername, addressstreet, addresskelurahan, addresskecamatan,
     addresscity, phonenumber, email, customertype, customerstatus, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'PT', 'A', $9);
-- B5.1.b  UPDATE  (:190-203)
UPDATE program.customer SET
    customername = $1, addressstreet = $2, addresskelurahan = $3, addresskecamatan = $4,
    addresscity = $5, phonenumber = $6, email = $7
WHERE customerid = $8;
-- B5.1.c  DELETE  (:240)
DELETE FROM program.customer WHERE customerid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `customerid` | `nextval('program.seq_customer')` | sequence |
| `customername` | `body.name` | `payload.name` (apa adanya, varchar(50)) |
| `addressstreet` | `body.address or ''` | `payload.address` |
| `addresskelurahan` | `body.address_kelurahan or ''` | `payload.address_kelurahan` |
| `addresskecamatan` | `body.address_kecamatan or ''` | `payload.address_kecamatan` |
| `addresscity` | `body.address_city or ''` | `payload.address_city` |
| `phonenumber` | `body.phone_number or ''` | `payload.phone_number` |
| `email` | `body.email or ''` | `payload.email` |
| `customertype` | `'PT'` | konstanta (hanya INSERT) |
| `customerstatus` | `'A'` | konstanta (hanya INSERT; tak pernah diubah modul ini) |
| `branchcode` | `body.branch_code` | diisi BFF (`resolve_branch`), hanya INSERT |
| `customerno`, `addresspostalcode`, `addressstate`, `addresssubdistrict`, `idpropinsi`, `idnegara`, `fax` | **tidak diisi** (NULL) | – |

> Output: 1 baris `customer` per Mitra.

<a id="cell-b5-2"></a>
### Cell B5.2 · `program.partner`

> 🧭 POSTING · dari: [B5.1](#cell-b5-1) · lanjut: [Bn](#cell-bn)

```sql
-- B5.2.a  INSERT  (service.py:160-165)
INSERT INTO program.partner
    (partnerid, customerid, partnername, partnercpname, partnercpaddress,
     partnercpmobilephone, partnercpemail, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8);
-- B5.2.b  UPDATE  (:211-223)
UPDATE program.partner SET
    partnername = $1, partnercpname = $2, partnercpaddress = $3,
    partnercpmobilephone = $4, partnercpemail = $5
WHERE partnerid = $6;
-- B5.2.c  DELETE  (:239)
DELETE FROM program.partner WHERE partnerid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `partnerid` | `nextval('program.seq_partner')` | sequence |
| `customerid` | `customer_id` | hasil B5.1.a (sequence `seq_customer`) |
| `partnername` | `body.name` | `payload.name` |
| `partnercpname` | `body.cp_name or ''` | `payload.cp_name` |
| `partnercpaddress` | `body.cp_address or ''` | `payload.cp_address` |
| `partnercpmobilephone` | `body.cp_mobile_phone or ''` | `payload.cp_mobile_phone` (varchar(20)) |
| `partnercpemail` | `body.cp_email or ''` | `payload.cp_email` |
| `branchcode` | `body.branch_code` | diisi BFF; tidak diubah saat UPDATE |
| `partnertype` | **tidak diisi** (NULL) | – |

> Output: 1 baris `partner` per Mitra, terhubung ke `customer` lewat `customerid`.

<a id="cell-bn"></a>
### Cell Bn · Hasil & error

> 🧭 HASIL

Sukses: create `201 {"data": {"partner_id": n}}`; update/delete `200 {"data": {"partner_id": n}}`; list `{"data": {"rows", "pagination"}}`.

| Kondisi | HTTP | `error.code` | Data DB | Pesan |
|---|---|---|---|---|
| Menu/aksi tidak diizinkan | 403 | `MENU_DENIED` | – | dari BFF |
| Single-branch tanpa `primary_branch`, atau minta cabang lain | 403 | `BRANCH_DENIED` | – | BFF |
| `GET/PUT/DELETE` Mitra cabang lain atau `branchcode IS NULL` (single) | 404 | `NOT_FOUND` | – | "Mitra tidak ditemukan" |
| PUT/DELETE id tidak ada (all-access) | 400 | `VALIDATION_ERROR` | – | "Mitra tidak ditemukan" |
| `name` > 50 karakter / `cp_mobile_phone` > 20 | 500 | `INTERNAL_ERROR` | rollback, tidak berubah | pesan generik |
| `name` kosong dari klien non-FE | 200/201 | – | baris dengan nama `''` (Pydantic hanya mensyaratkan `str`) | – |
| DB tidak siap | 503 | `DB_UNAVAILABLE` | – | – |

---

## Matriks skenario → data terbentuk

| Skenario | `customer` | `partner` |
|---|---|---|
| Tambah Mitra (nama ≤ 50) | I 1 (`PT`,`A`,cabang) | I 1 (`customerid` → customer) |
| Tambah Mitra nama > 50 | 0 (rollback, 500) | 0 |
| Ubah Mitra (cabang sendiri) | U 1 (7 kolom) | U 1 (5 kolom) |
| Ubah Mitra cabang lain (single) | 0 (404) | 0 |
| Hapus Mitra (cabang sendiri / all-access) | D 1 | D 1 |
| Hapus Mitra yang dipakai Realisasi | D 1 | D 1 — **tidak diblokir** ⚠ |
| User all-access tambah | cabang = `primary_branch` atau `'001'` | idem |

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route/guard | A1 | `web-vue/src/modules/distribution/routes.ts:59-64` | – |
| List | A3→B3 | `PartnerView.vue:74-90` → `partner.py:16-31` → `partner/service.py:37-90` | B3.c |
| Detail | A3→B3 | `PartnerView.vue:156-201` → `partner.py:34-44` → `router.py:40-49`, `service.py:93-133` | B3.a |
| Simpan baru | A4→B5 | `PartnerView.vue:206-238` → `partner.py:47-57` → `service.py:136-174` | B5.1.a, B5.2.a |
| Simpan ubah | A4→B5 | `partner.py:60-75` → `router.py:65-77` → `service.py:177-225` | B3.a-b, B5.1.b, B5.2.b |
| Hapus | A5→B5 | `PartnerView.vue:240-254` → `partner.py:78-92` → `service.py:228-240` | B3.a-b, B5.2.c, B5.1.c |
| Scope branch | B1/B3 | `bff-api/.../scope.py:21-27`, `session_ctx.py:57-80,138-154`, `api-python/.../scope_guard.py:58-62,107-115` | B3.a |

<a id="catatan-review"></a>
## Catatan review

Butir bertanda **(DB dev)** diuji read-only (`\d`, SELECT/`prepare()`) di `mziss_laz_dev`.

1. ⚠ **Lebar kolom tidak seimbang:** `customer.customername` varchar(50) sedangkan `partner.partnername` varchar(100); FE tidak punya `maxlength` pada Nama Mitra dan Pydantic tidak membatasi → nama 51–100 karakter gagal di INSERT `customer` (500 generik, rollback). Juga `partnercpmobilephone` varchar(20) vs `phonenumber` varchar(60); `customer.branchcode` varchar(5) vs `partner.branchcode` varchar(10).
2. ⚠ **Hapus tanpa guard pemakaian.** `delete_partner` (`service.py:228-240`) tidak mengecek `program.realization.partnerid`, `program.realizationpartner.partnerid`, `program.realizationtransactionitem.partnerid`, `transaction.accountreceivable.partnerid` — semua kolom itu ada (hasil `information_schema`). Mitra yang sudah dipakai bisa terhapus → rujukan yatim (tanpa FK DB). Realisasi sendiri menulis `realizationpartner` ([07](07-realization.md)).
3. ⚠ **Data yatim di DB dev (DB dev):** 20 baris `partner`, 7 di antaranya tanpa baris `customer` induk dan `branchcode IS NULL` (mis. `partnerid` 1, 2, 8). Karena list/detail memakai `JOIN program.customer`, 7 Mitra itu **tidak tampil** di UI; user single-branch juga tidak melihat baris `branchcode IS NULL` (komentar `service.py:20-22`).
4. ⚠ **`customerstatus` tidak dapat diubah.** INSERT selalu `'A'`; UPDATE tidak menyentuhnya; UI tidak menampilkan status. Tidak ada mekanisme menonaktifkan Mitra (selain hapus).
5. ⚠ **Tanpa cek duplikat** nama/telepon; tidak ada UNIQUE di DB → Mitra kembar bisa dibuat (POST ulang / klik ganda sebelum `modalLoading` aktif sangat kecil kemungkinannya, tetapi tidak ada pengaman server).
6. ⚠ **Validasi `name` hanya di FE.** `name: str` menerima `''`/spasi dari pemanggil langsung (BFF → api-python tidak memeriksa).
7. ⚠ **Tombol Tambah "dijaga" `auth.hasMenu('distribution.partner.list')`** (`PartnerView.vue:264`) yang selalu benar pada route ini — tidak memisahkan hak `tambah`. Tombol Ubah/Hapus selalu tampil; penolakan baru terjadi di BFF (403) dan ditampilkan inline di modal (bukan toast).
8. ⚠ **Cek-lalu-tulis tak atomik pada update/delete:** `SELECT customerid` dilakukan di koneksi terpisah sebelum transaksi dan tanpa `FOR UPDATE`; Mitra yang dihapus bersamaan menghasilkan UPDATE 0 baris tanpa error (respons 200).
9. Catatan: tidak ada data yang ditulis ke tabel lain (tidak ada audit/riwayat); `customerno`, `partnertype`, kolom alamat tambahan tidak diisi (legacy).
