# TSD Enterprise / Pengaturan Akses — Manajemen Cabang (`enterprise.cabang` · tulis langsung, tanpa otorisasi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Enterprise 03 · Manajemen Cabang (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | Daftar cabang (cari + filter status), input cabang baru, koreksi data cabang, aktifkan/nonaktifkan cabang, lookup cabang induk |
| Portal Zakat | Ya (DB bisnis dev `mziss_laz_dev`; prod `mziss_laz`). Modul ini **tidak** menulis DB auth |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `appadmin.branch.list` (GET daftar, detail, parents), `appadmin.branch.create` (POST), `appadmin.branch.edit` (PUT, PATCH activate/deactivate) — `web-vue/src/shared/constants/menu-keys.ts:64-66`. `appadmin.branch.detail` terdaftar (`:67`) tetapi **tidak dipakai** route/BFF |
| `entity_type` otorisasi | **Tidak ada** — tulis langsung. Tabel utama: `enterprise.cabang` |
| Kode transaksi | – |
| File acuan FE | `web-vue/src/modules/appadmin/{routes.ts,views/branches/BranchesView.vue,components/branches/{BranchFormModal,BranchStatusModal}.vue,components/branches/types.ts}` |
| File acuan BFF | `bff-api/app/modules/appadmin/admin.py:15-48,150-256` |
| File acuan api-python | `api-python/app/modules/appadmin/branch/{router,schema,service}.py` |

**Ringkasan.**
1. Satu tabel ditulis: **`enterprise.cabang`** (INSERT saat tambah; UPDATE saat koreksi / aktif-nonaktif). **Tidak ada DELETE.** Tidak ada penulisan ke `isf_auth.*` dan **tidak ada `audit_log`** untuk perubahan cabang.
2. `status_cabang` (`B` = induk / `S` = sub) **diturunkan** dari `tipe_cabang`: `CU`/`PO` → `B` dan `kode_cabang_induk` dipaksa `NULL`; tipe lain → `S` dan induk memakai input (`branch/service.py:171-174,238-241`).
3. Kolom legacy tertentu diisi konstanta saat create: `status_aktif='T'`, `status_otorisasi='1'`, `status_akses='O'`, `terminal_input='isf-app'`.
4. Nonaktifkan cabang hanya mengubah `status_aktif='F'` — tidak ada pengecekan user/rekening/anak cabang yang masih memakai cabang itu.
5. Daftar cabang induk (`GET /branches/parents`) juga dipakai form **Manajemen User** sebagai satu-satunya sumber pilihan cabang ([01-user.md A2](01-user.md#cell-a2)).
6. BFF **tidak** memanggil `resolve_branch`/`branch_scope` (ini master cabang, bukan data bercabang) dan menambahkan `user_input` pada create; `user_updated` yang dikirim pada update/aktif-nonaktif **tidak dipakai** api-python.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue :5173"]
        F1["BranchesView<br/>cari · filter status · paging · aksi"]
        F2["BranchFormModal<br/>POST create / PUT edit"]
        F3["BranchStatusModal<br/>PATCH activate / deactivate"]
    end
    subgraph BFF["BFF · bff-api :7000 (admin.py)"]
        B1["require_menu(appadmin.branch.list | .create | .edit)<br/>BranchCodePath pola ^[A-Za-z0-9_-]{1,10}$ (path saja)"]
        B2["POST: inject user_input = aktor session<br/>PUT/PATCH: inject user_updated (tidak dipakai)"]
    end
    subgraph API["api-python :8000 (appadmin/branch)"]
        A1["router.py → require_actor(user_input) (create)"]
        A2["service.py<br/>create (1 TX) · update · activate/deactivate (autocommit)"]
    end
    subgraph DB["DB bisnis · mziss_laz"]
        D1[("enterprise.cabang<br/>I / U — tanpa D")]
    end
    F1 --> B1
    F2 --> B1
    F3 --> B1
    B1 --> B2 --> A1 --> A2 --> D1
```

Tidak ada fase sebelum/sesudah approve. Urutan tulis (create): ① guard BFF → ② `require_actor` → ③ TX DB: cek duplikat → INSERT `enterprise.cabang` → ④ SELECT detail (setelah commit).

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan: input & koreksi cabang | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain (aktif/nonaktif, cari, filter, paging) | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5.1 |
| [B5.1](#cell-b5-1) | `enterprise.cabang` — INSERT (create) | POSTING | B4 | B5.2 |
| [B5.2](#cell-b5-2) | `enterprise.cabang` — UPDATE (koreksi) | POSTING | B4 | B5.3 |
| [B5.3](#cell-b5-3) | `enterprise.cabang` — UPDATE status aktif | POSTING | B4 | B5.4 |
| [B5.4](#cell-b5-4) | Baca: list, parents, detail | READ | – | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Path / route name | `/appadmin/branches` / `appadmin-branches` | `routes.ts:16-21` |
| `meta.menu_key` | `appadmin.branch.list` (title "List Cabang") | `routes.ts:20` |
| Sidebar | grup "Manajemen Cabang" → "List Cabang" | `menu.ts:51-56` |
| Guard route | `beforeEach`: `meta.menu_key` tidak ada di `auth.hasMenu` → redirect `dashboard?denied=` | `app/router/guards.ts:25-28` |

```python
# Gating tombol memakai auth.menus.includes(key) — hanya KEBERADAAN key, bukan aksi (BranchesView.vue)
tombol "Tambah"            : 'appadmin.branch.create' in auth.menus   BranchesView.vue:144
ikon Edit                  : 'appadmin.branch.edit'   in auth.menus   BranchesView.vue:225
ikon Aktifkan/Nonaktifkan  : 'appadmin.branch.edit'   in auth.menus   BranchesView.vue:233
# Penegakan sebenarnya di BFF require_menu(key) + aksi dari HTTP method (GET view / POST tambah / PUT-PATCH edit)
```

> Output: layar terbuka bila `menus[]` sesi memuat `appadmin.branch.list`.

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

| Komponen | Fungsi | Rujukan |
|---|---|---|
| `views/branches/BranchesView.vue` | Satu kartu: toolbar (cari kode/nama, filter status Semua/Aktif/Tidak Aktif — default **Aktif**, tombol Tambah), bar paginasi di atas tabel ("X–Y dari Z data", 25/50/100) via `TablePagination`, tabel 6 kolom (Kode, Nama, Tipe, Cabang Induk, Status, Aksi) | `BranchesView.vue:30-170` |
| `components/branches/BranchFormModal.vue` | Form Tambah / Ubah | `BranchFormModal.vue:1-268` |
| `components/branches/BranchStatusModal.vue` | Konfirmasi aktifkan / nonaktifkan | `BranchStatusModal.vue:1-76` |
| `components/branches/types.ts` | Tipe + `BRANCH_TYPE_OPTIONS` | `types.ts:1-40` |
| Komponen shared | `Button`, `Input`, `Select`, `Modal`, `PageHeader`, `TablePagination` | – |

**Field `BranchFormModal`** (`BranchFormModal.vue:28-56` state, `:81-99` validasi):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Cabang | `formData.branch_code` | string | Ya | tidak kosong; `disabled` saat edit; **tanpa batas panjang/format**, tidak di-uppercase | `Input` |
| Nama Cabang | `formData.branch_name` | string | Ya | tidak kosong; tanpa batas panjang | `Input` |
| Tipe Cabang | `formData.branch_type` | `CP`\|`CU`\|`GM`\|`KS`\|`NO`\|`PO` (default `CU`) | Ya | tidak kosong | `Select` |
| Cabang Induk | `formData.parent_branch_code` | kode cabang \| null | Ya **bila** tipe ∈ {`CP`,`GM`,`KS`} (`requiresParentBranch`, `:58-60`; pesan "Cabang induk harus diisi untuk tipe cabang ini") | – | `Select` (opsi `GET /branches/parents`); field hanya tampil bila wajib |
| Nama Kantor | `office_name` | string | Tidak | – | `Input` |
| NPWP | `office_npwp` | string | Tidak | – | `Input` |
| Alamat | `office_address` | string | Tidak | – | `Input` |
| Kode Pos | `office_postal_code` | string | Tidak | – | `Input` |
| Telepon 1 / 2 / 3 | `office_phone1..3` | string | Tidak | – | `Input` |

Label tipe (`types.ts:33-40`): `CP` Cabang Pembantu, `CU` Cabang Umum, `GM` Gerai, `KS` Kantor Kas, `NO` Pusat Non Operasional, `PO` Pusat Operasional.

> Output: modal terisi; edit memuat detail dari `GET /branches/{code}` ([A3](#cell-a3)).

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| # | Kapan | Request (BFF) | Fungsi | Rujukan |
|---|---|---|---|---|
| 1 | mount (`onMounted(loadData)`) + tiap ganti halaman / ukuran / cari (debounce 300 ms) / filter status | `GET /api/appadmin/branches?page&limit[&keyword][&status_active=T\|F]` | isi tabel | `BranchesView.vue:47-70` |
| 2 | mount `BranchFormModal` | `GET /api/appadmin/branches/parents` | opsi Cabang Induk | `BranchFormModal.vue:62-79` |
| 3 | klik Edit | `GET /api/appadmin/branches/{branch_code}` | `BranchDetail` untuk mengisi form | `BranchesView.vue:88` |

Pemetaan filter: `statusFilter` `active`→`status_active=T`, `inactive`→`F`, `all`→ **parameter dihilangkan** (`BranchesView.vue:57-58`). Lihat [Catatan review 1](#catatan-review) — "Semua" berakibat hanya cabang aktif.

> Output: `rows`, `totalRec`, `totalPages` terisi.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan: input & koreksi cabang

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submitForm():                                         # BranchFormModal.vue:81-150
    if not (branch_code and branch_name and branch_type):
        toast.add(severity='warning', summary='Validasi', detail='Kode cabang, nama cabang, dan tipe cabang harus diisi'); return
    if requiresParentBranch() and not parent_branch_code:
        toast.add(severity='warning', summary='Validasi', detail='Cabang induk harus diisi untuk tipe cabang ini'); return
    formLoading = True
    try:
        if mode == 'create':
            POST /api/appadmin/branches            {branch_code, branch_name, branch_type, parent_branch_code|null, office_*…}
            toast.add(severity='success', detail='Cabang baru berhasil ditambahkan')
        else:
            PUT  /api/appadmin/branches/{branch_code} {branch_name, branch_type, parent_branch_code|null, office_*…}
            toast.add(severity='success', detail='Cabang berhasil diubah')
        emit('saved')                                      # tutup modal + loadData()
    except Error as e:
        toast.add(severity='error', summary='Error', detail=e.message)
    finally:
        formLoading = False
```

`parent_branch_code` dikirim `null` bila tipe bukan CP/GM/KS (`:109,128`). Payload create:

```json
{
  "branch_code": "BDG01",
  "branch_name": "Cabang Bandung",
  "branch_type": "CP",
  "parent_branch_code": "001",
  "office_name": "Kantor Cabang Bandung",
  "office_npwp": "01.234.567.8-901.000",
  "office_address": "Jl. Asia Afrika No. 1, Bandung",
  "office_postal_code": "40111",
  "office_phone1": "022123456",
  "office_phone2": "",
  "office_phone3": ""
}
```

Field kantor kosong dikirim sebagai string kosong `""` (bukan `null`) karena state awal `''` (create) — string kosong itulah yang masuk DB.

| Kondisi | Perilaku FE |
|---|---|
| 401 | handler global client.ts |
| 403 `MENU_DENIED` | toast error (pesan server) |
| 409 `DUPLICATE_CODE` | toast error "Kode cabang X sudah ada" |
| 422 (mis. kode path tak valid, field wajib kosong dari API) | toast error pesan generik |
| 404 `NOT_FOUND` (edit) | toast error "Cabang 'X' tidak ditemukan" |

> Output: sukses → modal tertutup, daftar dimuat ulang.

---

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Sub | Aksi | Request | Toast | Rujukan |
|---|---|---|---|---|
| A5.1 | Nonaktifkan | `PATCH /api/appadmin/branches/{code}/deactivate` body `{}` | "Cabang berhasil dinonaktifkan" / "Gagal menonaktifkan cabang" (atau `e.message`) | `BranchStatusModal.vue:17-45` |
| A5.2 | Aktifkan | `PATCH /api/appadmin/branches/{code}/activate` body `{}` | "Cabang berhasil diaktifkan" / "Gagal mengaktifkan cabang" | idem |
| A5.3 | Cari / filter / paging | `GET /branches` (A3 #1) | – | `BranchesView.vue:38-70` |

Tidak ada hapus cabang, export, atau halaman detail terpisah. Icon aksi pada baris: Edit dan (Aktifkan/Nonaktifkan sesuai `row.is_active`).

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/appadmin/admin.py`, prefix `/api/appadmin`. Tidak ada `resolve_branch`/`branch_scope`; tidak ada audit; tidak ada revoke sesi. Parameter path `branch_code` memakai `BranchCodePath = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,10}$")]` (`:15-16`) — di luar pola → 422 sebelum api-python.

| Method + path | `require_menu` (aksi) | Dikirim ke api-python | Baris |
|---|---|---|---|
| `GET /branches` | `appadmin.branch.list` (view) | `GET /api/appadmin/branches` `params={page, limit[, status_aktif ← status_active][, keyword]}` | 155-174 |
| `GET /branches/parents` | `appadmin.branch.list` (view) | `GET …/branches/parents` | 177-183 |
| `POST /branches` | `appadmin.branch.create` (tambah) | `POST …/branches` body = payload + **`"user_input": user_id`** | 186-197 |
| `GET /branches/{code}` | `appadmin.branch.list` (view) — bukan `.detail` | `GET …/branches/{seg(code)}` | 200-207 |
| `PUT /branches/{code}` | `appadmin.branch.edit` (edit) | `PUT` body = payload + `"user_updated"` (**tidak ada field itu di model api-python → diabaikan**) | 210-226 |
| `PATCH /branches/{code}/deactivate` | `appadmin.branch.edit` (edit) | `PATCH` body `{"user_updated": …}` (api-python tidak membaca body) | 229-241 |
| `PATCH /branches/{code}/activate` | `appadmin.branch.edit` (edit) | idem | 244-256 |

Perhatikan: `GET /branches` hanya meneruskan `status_aktif` bila `status_active is not None` (`:168-169`); bila tidak, api-python memakai default `"T"` ([Catatan review 1](#catatan-review)).

> Output: request lolos ke api-python; respons diteruskan apa adanya (status + JSON).

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**BFF** `BranchCreateIn` (`admin.py:24-35`) dan `BranchUpdateIn` (`:38-48`); **api-python** `branch/schema.py`:

| Field | Tipe | Wajib (create / update) | Default | Validator |
|---|---|---|---|---|
| `branch_code` | str | Ya / – (dari path) | – | tidak ada (`schema.py:30`) |
| `branch_name` | str | Ya / Ya | – | tidak ada |
| `branch_type` | str | Ya / Ya | – | tidak ada (nilai bebas, kolom `varchar(2)`) |
| `parent_branch_code` | str \| None | Tidak | `None` | tidak ada |
| `office_name`, `office_npwp`, `office_address`, `office_postal_code`, `office_phone1..3` | str \| None | Tidak | `None` | tidak ada |
| `user_input` (create saja, `schema.py:41`) | str \| None | Ya via `require_actor` | `None` | diisi BFF |
| `user_updated` (BFF update/PATCH) | – | – | – | **bukan field** `BranchUpdateRequest` (`schema.py:44-54`) |

Respons detail (`BranchDetail`, `schema.py:16-26`): `branch_code, branch_name, branch_type, branch_status, parent_branch_code, parent_branch_name, is_active, office_*, access_status, created_by, created_at`.

> Output: tipe valid; tidak ada validasi isi.

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# api-python router (branch/router.py)
create:  inputer_id = require_actor(payload.user_input, 'user_input')       # kosong → 400 VALIDATION_ERROR
         try: service.create_branch(payload, inputer_id)
         except ValueError as e: 409 DUPLICATE_CODE (pesan: safe_error(e))
put / patch activate|deactivate:
         existing = service.get_branch(branch_code)
         if existing is None: 404 NOT_FOUND "Cabang '{branch_code}' tidak ditemukan"

# service.create_branch (branch/service.py:157-231)
status_cabang     = 'B' if payload.branch_type in ('CU','PO') else 'S'
kode_cabang_induk = None if status_cabang == 'B' else payload.parent_branch_code
async with transaction() as conn:
    if sql("B3.a"): raise ValueError(f"Kode cabang {payload.branch_code} sudah ada")
    sql("B5.1.a")
# service.update_branch (:234-272): status_cabang & kode_cabang_induk dihitung dengan aturan yang sama
# TIDAK ada: format/panjang kode, uppercase, validasi branch_type ∈ daftar, validasi induk ada/aktif/bertipe induk,
#            larangan induk = diri sendiri / siklus, cek pemakaian saat nonaktif
```
```sql
-- B3.a  branch/service.py:178-183
SELECT kode_cabang FROM enterprise.cabang WHERE kode_cabang = $1;
```

> Output: lolos → [B4](#cell-b4); gagal → error tanpa penulisan.

---

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)

Tanpa otorisasi ([`../finance/00-authorization.md`](../finance/00-authorization.md) tidak dipakai).

| Operasi | Batas transaksi | Urutan | Lock / sequence | Rujukan |
|---|---|---|---|---|
| Create | `async with transaction() as conn` (1 koneksi, 1 TX) | cek duplikat → INSERT → (commit) → `get_branch` (SELECT di luar TX) | tanpa lock; **tidak ada sequence** (PK = `kode_cabang` dari input) | `branch/service.py:176-231` |
| Update | 1 statement `execute` (autocommit) | UPDATE → `get_branch` | – | `:243-272` |
| Activate / Deactivate | 1 statement autocommit | UPDATE `status_aktif` → `get_branch` | – | `:275-290` |

Idempotensi: create ulang kode yang sama → 409 (duplikat dicek dalam TX; dua request paralel yang lolos cek bersamaan berakhir pada PK `cabang_pkey` → error DB `500`, bukan 409). Update/activate/deactivate bersifat idempoten.

> Output: urutan eksekusi pada B5.x.

---

<a id="cell-b5-1"></a>
### Cell B5.1 · `enterprise.cabang` — INSERT (create)

> 🧭 Tahap: POSTING · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
status_cabang = 'B' if payload.branch_type in ('CU','PO') else 'S'
kode_cabang_induk = None if status_cabang == 'B' else payload.parent_branch_code
async with transaction() as conn:
    [cek duplikat B3.a]
    execute(B5.1.a, ..., conn=conn)
return get_branch(payload.branch_code)         # SELECT B5.4.c
```
```sql
-- B5.1.a  branch/service.py:187-228
INSERT INTO enterprise.cabang
 (kode_cabang, nama_cabang, tipe_cabang, status_cabang, kode_cabang_induk,
  status_aktif, status_otorisasi, status_akses,
  kantor_nama, kantor_npwp, kantor_alamat, kantor_kode_pos,
  kantor_telepon1, kantor_telepon2, kantor_telepon3,
  tanggal_input, user_input, terminal_input)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18);
```

| Tabel.kolom (tipe DB) | Nilai / ekspresi | Asal |
|---|---|---|
| `kode_cabang` (varchar **20**, PK) | `payload.branch_code` (apa adanya, tidak di-trim/uppercase) | payload |
| `nama_cabang` (varchar **30**) | `payload.branch_name` | payload |
| `tipe_cabang` (varchar 2) | `payload.branch_type` | payload |
| `status_cabang` (varchar 1) | `'B'` bila `branch_type ∈ {CU, PO}` else `'S'` | turunan |
| `kode_cabang_induk` (varchar 20) | `NULL` bila `status_cabang='B'`; else `payload.parent_branch_code` | turunan / payload |
| `status_aktif` | `'T'` | konstanta |
| `status_otorisasi` | `'1'` | konstanta |
| `status_akses` (char 1) | `'O'` | konstanta |
| `kantor_nama` (varchar 100) / `kantor_npwp` (30) / `kantor_alamat` (200) / `kantor_kode_pos` (**5**) | `payload.office_name / _npwp / _address / _postal_code` | payload |
| `kantor_telepon1..3` (varchar **15**) | `payload.office_phone1..3` | payload |
| `tanggal_input` | `datetime.now()` | waktu server |
| `user_input` | `inputer_id` = aktor session (`require_actor(payload.user_input)`) | BFF |
| `terminal_input` | `'isf-app'` | konstanta |
| **Tidak diisi (NULL)** | `sandi_bi`, `zona_waktu`, `user_otorisasi`, `tanggal_otorisasi`, `terminal_otorisasi`, `kode_wilayah`, `kode_kantor`, `branchid`, `kode_singkat`, `kode_lokasi`, `id_sandibi`, `id_sandilokasi`, `level_cabang`, `kode_wilayah_kliring`, `kantor_tipe` | – |

> Output: +1 baris `enterprise.cabang` (aktif, `status_otorisasi='1'`).

---

<a id="cell-b5-2"></a>
### Cell B5.2 · `enterprise.cabang` — UPDATE (koreksi)

> 🧭 Tahap: POSTING · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
status_cabang = 'B' if payload.branch_type in ('CU','PO') else 'S'
kode_cabang_induk = None if status_cabang == 'B' else payload.parent_branch_code
execute(B5.2.a, ..., branch_code)             # autocommit; 404 sudah dicek router lebih dulu
return get_branch(branch_code)
```
```sql
-- B5.2.a  branch/service.py:243-269
UPDATE enterprise.cabang SET
  nama_cabang = $1, tipe_cabang = $2, status_cabang = $3, kode_cabang_induk = $4,
  kantor_nama = $5, kantor_npwp = $6, kantor_alamat = $7, kantor_kode_pos = $8,
  kantor_telepon1 = $9, kantor_telepon2 = $10, kantor_telepon3 = $11
WHERE kode_cabang = $12;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `nama_cabang` | `payload.branch_name` | payload |
| `tipe_cabang` / `status_cabang` / `kode_cabang_induk` | `payload.branch_type` / turunan `B`\|`S` / `NULL` bila `B` else `payload.parent_branch_code` | payload / turunan |
| `kantor_*` | payload `office_*` (nilai `null`/`""` menimpa nilai lama) | payload |
| `kode_cabang` (WHERE) | path | path (`BranchCodePath`) |
| Tidak diubah | `status_aktif`, `status_otorisasi`, `status_akses`, `tanggal_input`, `user_input`, `terminal_input` | – |
| **Tidak ada kolom jejak ubah** | tabel tidak punya `user_perbarui`/`tanggal_perbarui`; `user_updated` dari BFF dibuang | – |

> Output: 1 baris diperbarui (tidak ada pengecekan jumlah baris; keberadaan dicek `get_branch` sebelumnya).

---

<a id="cell-b5-3"></a>
### Cell B5.3 · `enterprise.cabang` — UPDATE status aktif

> 🧭 Tahap: POSTING · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```sql
-- B5.3.a  deactivate  branch/service.py:277-280
UPDATE enterprise.cabang SET status_aktif = 'F' WHERE kode_cabang = $1;
-- B5.3.b  activate    branch/service.py:286-289
UPDATE enterprise.cabang SET status_aktif = 'T' WHERE kode_cabang = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `status_aktif` | `'F'` (nonaktif) / `'T'` (aktif) | konstanta per endpoint |
| `kode_cabang` (WHERE) | path | path |

Efek: hanya mengubah filter daftar (`status_aktif` default `'T'`) dan lookup cabang induk (`WHERE status_aktif='T'`, B5.4.b). Tidak ada cascade ke `enterprise.userapp.kode_cabang`, `listcabangdiizinkan`, `transaction.financialaccount.branchcode`, atau anak cabang; `identity.get_profile` tidak memfilter `status_aktif` ([01-user.md B5.9.e](01-user.md#cell-b5-9)).

> Output: 1 baris diperbarui.

---

<a id="cell-b5-4"></a>
### Cell B5.4 · Baca: list, parents, detail (read-only)

> 🧭 Tahap: READ · Dari: – · Lanjut: [B6](#cell-b6)

```sql
-- B5.4.a  list_branches  branch/service.py:17-92  (WHERE dinamis: c.status_aktif = $1 ; (kode ILIKE $n OR nama ILIKE $n))
SELECT c.kode_cabang, c.nama_cabang, c.tipe_cabang, c.status_cabang, c.kode_cabang_induk,
       ci.nama_cabang AS parent_branch_name, c.status_aktif
FROM enterprise.cabang c LEFT JOIN enterprise.cabang ci ON ci.kode_cabang = c.kode_cabang_induk
{WHERE} ORDER BY c.kode_cabang ASC LIMIT $x OFFSET $y;
SELECT COUNT(*) as cnt FROM enterprise.cabang c {WHERE};
-- B5.4.b  list_parent_branches  :95-104
SELECT kode_cabang, nama_cabang FROM enterprise.cabang
WHERE status_aktif = 'T' AND (status_cabang = 'B' OR tipe_cabang IN ('CU','PO','NO')) ORDER BY kode_cabang ASC;
-- B5.4.c  get_branch  :107-154
SELECT c.kode_cabang, c.nama_cabang, c.tipe_cabang, c.status_cabang, c.kode_cabang_induk, ci.nama_cabang AS parent_branch_name,
       c.status_aktif, c.status_akses, c.kantor_nama, c.kantor_npwp, c.kantor_alamat, c.kantor_kode_pos,
       c.kantor_telepon1, c.kantor_telepon2, c.kantor_telepon3, c.user_input, CAST(c.tanggal_input AS VARCHAR) AS tanggal_input
FROM enterprise.cabang c LEFT JOIN enterprise.cabang ci ON ci.kode_cabang = c.kode_cabang_induk WHERE c.kode_cabang = $1;
```

`status_aktif` filter router default `Query("T")` (`router.py:15-39`); service menganggap `None`/`""` = semua (`service.py:37`), tetapi BFF tidak pernah mengirim `""`.

> Output: data baca; tidak ada penulisan.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B5](#cell-b5-1)

| Kondisi | HTTP / kode | Data DB | Catatan |
|---|---|---|---|
| Menu/aksi tidak diizinkan | 403 `MENU_DENIED` | – (+ `audit_log: menu_denied`) | – |
| `branch_code` path di luar `^[A-Za-z0-9_-]{1,10}$` (GET/PUT/PATCH) | 422 `VALIDATION_ERROR` | – | – |
| Aktor (`user_input`) kosong | 400 `VALIDATION_ERROR` (`MissingIdentityError`) | – | – |
| Kode sudah ada | 409 `DUPLICATE_CODE` "Kode cabang X sudah ada" | – | – |
| Cabang tidak ditemukan (GET/PUT/PATCH) | 404 `NOT_FOUND` "Cabang 'X' tidak ditemukan" | – | – |
| Nilai melebihi panjang kolom (`nama_cabang` 30, `kantor_kode_pos` 5, `kantor_telepon*` 15, `kode_cabang` 20, `tipe_cabang` 2, …) | 500 `INTERNAL_ERROR` generik | TX create di-rollback; update: statement gagal | tidak ada validasi FE/BFF/pydantic |
| Sukses create/update/status | 200 `BranchDetail` | lihat Matriks | tanpa audit |

---

## Matriks skenario → data terbentuk

| # | Skenario | `enterprise.cabang` | `status_cabang` | `kode_cabang_induk` | `status_aktif` | `audit_log` |
|---|---|---|---|---|---|---|
| 1 | Tambah tipe `CU` (Cabang Umum) | +1 | `B` | `NULL` (dipaksa) | `T` | 0 |
| 2 | Tambah tipe `PO` (Pusat Operasional) | +1 | `B` | `NULL` | `T` | 0 |
| 3 | Tambah tipe `CP` / `GM` / `KS` + induk | +1 | `S` | `payload.parent_branch_code` | `T` | 0 |
| 4 | Tambah tipe `NO` (Pusat Non Operasional) | +1 | `S` (bukan `B`) | `NULL` (FE mengirim null) | `T` | 0 |
| 5 | Tambah — kode sudah ada | – (409) | – | – | – | 0 |
| 6 | Koreksi nama/kantor | U1 | tetap | tetap | tetap | 0 |
| 7 | Koreksi tipe `CP`→`CU` | U1 | `S`→`B` | → `NULL` | tetap | 0 |
| 8 | Koreksi tipe `CU`→`CP` + induk | U1 | `B`→`S` | → induk baru | tetap | 0 |
| 9 | Nonaktifkan | U1 | – | – | `T`→`F` | 0 |
| 10 | Aktifkan | U1 | – | – | `F`→`T` | 0 |
| 11 | List "Semua" (FE) | SELECT | – | – | **hanya `T`** (lihat temuan 1) | – |

---

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & gating FE | A1 | `web-vue/src/modules/appadmin/routes.ts:16-21`, `views/branches/BranchesView.vue:144,225,233`, `app/router/guards.ts:25-28` | – |
| Daftar / filter / paging | A3, A5.3 | `…/views/branches/BranchesView.vue:30-70` | B5.4.a |
| Form & payload | A2, A4 | `…/components/branches/BranchFormModal.vue:28-150` | – |
| Aktif/nonaktif | A5.1-2 | `…/components/branches/BranchStatusModal.vue:17-45` | B5.3 |
| BFF route & inject | B1 | `bff-api/app/modules/appadmin/admin.py:15-48,155-256` | – |
| Router api-python | B3 | `api-python/app/modules/appadmin/branch/router.py:15-115` | B3.a |
| Create | B5.1 | `api-python/app/modules/appadmin/branch/service.py:157-231` | B5.1.a |
| Update | B5.2 | `branch/service.py:234-272` | B5.2.a |
| Aktif/nonaktif | B5.3 | `branch/service.py:275-290` | B5.3.a-b |
| Baca | B5.4 | `branch/service.py:17-154` | B5.4.a-c |

---

<a id="catatan-review"></a>
## Catatan review

Struktur `enterprise.cabang` diverifikasi read-only (`\d`) ke `mziss_laz_dev` pada 2026-12-07. Belum diuji E2E.

1. ⚠ **Filter "Semua" di FE sebenarnya hanya menampilkan cabang aktif.** FE menghilangkan `status_active` untuk `all` (`BranchesView.vue:57-58`); BFF hanya meneruskan bila tidak `None` (`admin.py:168-169`); api-python memberi default `status_aktif = Query("T")` (`router.py:19`). Hasil: opsi "Semua" ≡ "Aktif"; cabang nonaktif hanya terlihat via filter "Tidak Aktif".
2. ⚠ **Tidak ada audit maupun jejak pengubah.** `enterprise.cabang` tidak memiliki `user_perbarui`/`tanggal_perbarui`; BFF tidak memanggil `_audit_admin` untuk cabang; `user_updated` dikirim BFF (`admin.py:219,235,250`) tetapi tidak ada field penerimanya (`BranchUpdateRequest`, router PATCH tanpa body). Siapa mengubah/menonaktifkan cabang **tidak tercatat** di mana pun.
3. ⚠ **Kode cabang tidak divalidasi di POST, tetapi dibatasi di path.** Path GET/PUT/PATCH dibatasi `^[A-Za-z0-9_-]{1,10}$` (`admin.py:16`), sedangkan body POST tidak dibatasi dan kolom DB `kode_cabang varchar(20)`. Kode 11–20 karakter atau berisi karakter lain bisa dibuat namun **tidak bisa diedit/diaktifkan/dinonaktifkan** (422) dan tidak dinormalisasi (`abc` ≠ `ABC` bisa ada bersamaan).
4. ⚠ **Panjang kolom tidak divalidasi.** `nama_cabang varchar(30)`, `kantor_kode_pos varchar(5)`, `kantor_telepon* varchar(15)`, `kantor_npwp varchar(30)`, `tipe_cabang varchar(2)`; FE/BFF/pydantic tanpa batas → `500 INTERNAL_ERROR` generik saat terlampaui.
5. ⚠ **`branch_type` dan cabang induk tidak divalidasi di server.** Tipe di luar enam nilai FE akan tersimpan dengan `status_cabang='S'`; `parent_branch_code` tidak dicek ada/aktif/bertipe induk, boleh sama dengan kode sendiri atau membentuk siklus (`service.py:171-174,238-241`).
6. ⚠ **Nonaktifkan cabang tanpa cek pemakaian** (user dengan `kode_cabang`/`listcabangdiizinkan` ke cabang itu, anak cabang, rekening `transaction.financialaccount.branchcode`). `identity.get_profile` tidak memfilter `status_aktif` sehingga user tetap berhak atas cabang nonaktif; efek nyata hanya pada daftar & lookup induk (B5.3).
7. ⚠ **Inkonsistensi `NO` (Pusat Non Operasional):** muncul di lookup induk (`tipe_cabang IN ('CU','PO','NO')`, `service.py:101`), tetapi saat dibuat `status_cabang='S'` (hanya `CU`/`PO` → `B`, `:171`). Docstring router menyebut "status_cabang='B' and status_aktif='T'" (`router.py:44`), tidak sama dengan SQL aktual.
8. ⚠ **Cabang non-induk tidak bisa dipakai di Manajemen User.** Form user mengambil opsi dari `/branches/parents` (`UsersView.vue:82`), sehingga cabang bertipe `CP`/`GM`/`KS` (status `S`) tidak dapat dipilih sebagai cabang utama maupun cabang diizinkan, walau aktif. Perlu konfirmasi apakah ini disengaja.
9. ⚠ **Kolom legacy tidak diisi saat create** (`branchid`, `kode_singkat`, `kode_wilayah`, `kode_kantor`, `sandi_bi`, `zona_waktu`, `level_cabang`, `kantor_tipe`, `user_otorisasi/tanggal_otorisasi`, dst.). Perlu dicek modul lain yang membaca kolom ini (terutama `branchid`, tipe integer) agar cabang baru tidak terlewat; `status_otorisasi='1'` ditulis konstan tanpa alur otorisasi cabang.
10. ⚠ **Race pada create:** cek duplikat dan INSERT dalam satu TX tanpa lock (`service.py:176-228`); dua request bersamaan dengan kode sama bisa menghasilkan `500` (PK) alih-alih `409`.
11. ⚠ **FE:** string kosong dikirim untuk field kantor yang tidak diisi, sehingga DB menyimpan `''` bukan `NULL` (`BranchFormModal.vue:28-56`); tombol Edit/Aktif-Nonaktif hanya diperiksa lewat keberadaan menu key (`auth.menus.includes`), bukan aksi — penolakan nyata tetap dari BFF (`403 MENU_DENIED`).
