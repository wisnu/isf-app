# TSD Program — Proposal Bantuan Dana (`program.proposal`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Program 04 · Proposal Bantuan Dana (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | Daftar, catat, ubah, hapus proposal bantuan dana dari Mustahiq; penomoran otomatis per Jenis Program |
| Portal Zakat | Ya (DB dev `mziss_laz_dev`, prod `mziss_laz`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.proposal.list` (`web-vue/src/shared/constants/menu-keys.ts:77`); tanpa sub-key aksi |
| Tabel utama | `program.proposal` (I/U/D). Sequence `program.seq_proposal`. Dibaca: `program.mustahiq`, `program.customer`, `program.productgroup` |
| Otorisasi | **Tidak** memakai `otorisasi.submission` — tulis langsung (satu transaksi DB) |
| File acuan FE | `web-vue/src/modules/distribution/views/proposal/ProposalListView.vue`, `routes.ts:53-58`, `menu.ts:37` |
| File acuan BFF | `bff-api/app/modules/distribution/proposal.py`, `scope.py`, `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/proposal/{router,schema,service}.py`, `scope_guard.py` (`PROPOSAL`, `MUSTAHIQ`) |

**Ringkasan.**
1. Satu halaman `/distribution/proposal`: filter (tanggal terima, nama mustahiq, status) + tabel + modal Tambah/Ubah/Lihat/Hapus. Edit/Hapus hanya ditampilkan untuk status `B` (Baru).
2. Create: validasi Mustahiq & Jenis Program ada → buat nomor `{kode_jenis}/{urut:05d}/{MM}/{YY}` → INSERT `program.proposal` dengan `proposalstatus='B'`, semuanya dalam `conn.transaction()`.
3. Status `S` (Disetujui) **tidak pernah ditulis oleh kode modul ini** (lihat grep di catatan); proposal terhubung ke program lewat `program.mustahiqproduct.proposalid` ([05](05-program-regular-non-regular.md)).
4. Cabang: BFF mengunci `branch_code` saat create; user single-branch dibatasi (list lewat `branch_code`, by-id lewat `scope_branch`).
5. ⚠ **Verifikasi DB dev:** create gagal di pembuatan nomor (`FOR UPDATE` dengan agregat), update/filter tanggal gagal (string ke kolom `timestamp`), dan pencarian `search` gagal (jumlah argumen) — lihat [Catatan review](#catatan-review).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · ProposalListView.vue"]
        F1["Mount: default tanggal bulan berjalan<br/>GET lookup product-groups, lookup mustahiq, GET list"]
        F2["Modal Tambah/Ubah → validasi → POST / PUT"]
        F3["Pilih mustahiq → GET total-by-mustahiq"]
        F4["Hapus → DELETE (hanya status B di UI)"]
    end
    subgraph BFF["BFF · proposal.py"]
        B1["require_menu(distribution.proposal.list)"]
        B2["list: branch_code=primary (single)<br/>by-id: scope_branch<br/>POST: session_json(force_branch) → branch_code"]
    end
    subgraph API["api-python proposal/"]
        A1["router: in_scope(PROPOSAL/MUSTAHIQ)"]
        A2["service.create: transaction → cek mustahiq & group → _generate_proposal_no → nextval → INSERT"]
        A3["service.update: SELECT cek → UPDATE<br/>service.delete: guard status 'S' → DELETE"]
    end
    subgraph DB["PostgreSQL · program"]
        D1[("proposal")]
        D2[("mustahiq · customer · productgroup (baca)")]
    end
    F1 --> B1
    F2 --> B1
    F3 --> B1
    F4 --> B1
    B1 --> B2 --> A1 --> A2 --> D1
    A1 --> A3 --> D1
    A2 -. "SELECT" .-> D2
```

Tanpa fase approve. Satu request = satu perubahan permanen.

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain: list/filter, lihat, ubah, hapus | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & scope | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Batas transaksi & urutan tulis | SIMPAN | B3 | B5.1 |
| [B5.1](#cell-b5-1) | Nomor proposal | POSTING | B4 | B5.2 |
| [B5.2](#cell-b5-2) | INSERT `proposal` | POSTING | B5.1 | Bn |
| [B5.3](#cell-b5-3) | UPDATE `proposal` | POSTING | B3 | Bn |
| [B5.4](#cell-b5-4) | DELETE `proposal` | POSTING | B3 | Bn |
| [B5.5](#cell-b5-5) | Baca: list, detail, total, lookup | BACA | B3 | Bn |
| [Bn](#cell-bn) | Hasil & error | HASIL | B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 FE · lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Path / name | `/distribution/proposal` / `distribution-proposal-list` | `routes.ts:53-58` |
| `meta.menu_key` | `distribution.proposal.list` | `routes.ts:57` |
| Guard | `beforeEach`: `auth.hasMenu(menu_key)` → else dashboard `?denied=` | `guards.ts:25-29` |
| Sidebar | grup "Kegiatan" → "Proposal Bantuan Dana" | `menu.ts:37` |
| Gating tombol | `useAuthStore` diimpor (`:19`) tetapi **tidak dipakai** di template. Tombol Tambah selalu tampil. Tombol **Ubah/Hapus** `v-if="row.status === 'B'"` (gating status, bukan peran). Tombol Lihat selalu tampil | `ProposalListView.vue` (kolom Aksi) |
| Enforcement aksi | BFF `require_menu`: GET=`view`, POST=`tambah`, PUT=`edit`, DELETE=`hapus` | [B1](#cell-b1) |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 FE · dari: [A1](#cell-a1) · lanjut: [A3](#cell-a3)

Komponen: `PageHeader`, `Button`, `Input`, `Select`, `Modal`, `DateField`, `SearchSelect`, `TablePagination`. Pagination di atas tabel, default 25. Tanggal tampil `dmy()`; nominal `Intl.NumberFormat('id-ID')`.

**Filter** (state `:79-97`; debounce 300 ms → reset halaman → `loadData`):

| Label | v-model | Komponen | Default |
|---|---|---|---|
| Tgl Terima Dari | `dateFrom` | `DateField` (ISO) | tanggal 1 bulan berjalan (`initDefaultDates :332-337`) |
| Sampai | `dateTo` | `DateField` | hari ini |
| Cari mustahiq | `searchMustahiq` | `Input` | kosong |
| Status | `statusFilter` | `Select`: Semua / `B` Baru / `S` Disetujui | Semua |

Kolom tabel: No Proposal · Tgl Proposal · Tgl Terima · Mustahiq · Deskripsi (dipotong 60 karakter) · Nominal · Status (badge Baru kuning / Disetujui hijau) · Aksi (Lihat; Ubah & Hapus hanya status `B`).

**Form modal Tambah/Ubah** (`:511-626`; state `form :164-183`):

| Label | v-model | Tipe | Wajib | Validasi FE (`saveForm :275-281`) | Komponen |
|---|---|---|---|---|---|
| Jenis Program | `form.product_group_id` | number | Ya | "Jenis program wajib dipilih." | `SearchSelect` (opsi lookup) |
| Mustahiq | `form.mustahiq_id` | number | Ya | "Mustahiq wajib dipilih." | `SearchSelect` (opsi lookup; **tanpa handler `@search`**) |
| Tanggal Proposal | `form.proposal_date` | ISO `YYYY-MM-DD` | Ya | "Tanggal proposal wajib diisi." | `DateField` (default hari ini) |
| Tanggal Terima | `form.received_date` | ISO | Ya | "Tanggal terima wajib diisi." | `DateField` (default hari ini) |
| Deskripsi | `form.description` | string | Ya | `trim()` tak kosong → "Deskripsi wajib diisi."; **tanpa `maxlength`** | `textarea` |
| Nominal | `form.nominal` (`v-model.number`) | number | Ya | `> 0` → "Nominal harus lebih dari 0."; `type=number min=0` | `Input` |
| Diterima Oleh | `form.received_by` | string \| null | Tidak | – | `Input` |
| Referensi Oleh | `form.reference_by` | string \| null | Tidak | – | `Input` |
| Posisi Referensi | `form.reference_position` | 1–5 \| null | Tidak | – | `Select`: 1 Muzakki · 2 Non Muzakki · 3 Pengurus · 4 Pelaksana · 5 Dewan Syariah |

Info tambahan: setelah memilih Mustahiq tampil "Jumlah Proposal Sebelumnya: N proposal" (`totalProposalByMustahiq`). Modal Lihat (`:628-666`) menampilkan detail termasuk alamat Mustahiq; modal Hapus (`:667+`) menampilkan No, Mustahiq, Nominal, Tanggal Terima.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 FE · dari: [A2](#cell-a2) · lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` (`:339-344`) | `GET /api/distribution/proposal/lookup/product-groups` | Opsi Jenis Program (aktif) | `loadProductGroups :130-135` |
| `onMounted`, `openCreate`, `openEdit` | `GET /api/distribution/proposal/lookup/mustahiq` (tanpa `search`) | Opsi Mustahiq — maks **50** baris pertama urut nama | `loadMustahiqOptions :137-144` |
| `onMounted` + filter | `GET /api/distribution/proposal?page&page_size&date_from&date_to[&mustahiq_name][&status]` | Isi tabel | `loadData :99-118` |
| Pilih Mustahiq di form | `GET /api/distribution/proposal/total-by-mustahiq?mustahiq_id=` | Teks "Jumlah Proposal Sebelumnya" | `loadTotalByMustahiq :146-152` |
| Klik Ubah / Lihat | `GET /api/distribution/proposal/{id}` | Isi form / detail | `openEdit :231-247`, `openDetail :249-262` |

Kegagalan lookup ditelan (`catch { /* non-critical */ }`).

<a id="cell-a4"></a>
### Cell A4 · Simpan (payload)

> 🧭 FE → SIMPAN · dari: [A3](#cell-a3) · lanjut: [B1](#cell-b1)

```python
def saveForm():
    validasi 6 aturan (A2) → modalError=pesan; return
    modalLoading = True; modalError = None
    try:
        payload = {...}                                          # :287-297; field kosong → null
        if modalMode == 'create': api.post('/api/distribution/proposal', payload); toast.success('Proposal bantuan dana berhasil ditambahkan.')
        else:                     api.put(f'/api/distribution/proposal/{proposal_id}', payload); toast.success('Proposal bantuan dana berhasil diperbarui.')
        closeModal(); loadData()
    except ApiError as e: modalError = e.message                 # inline di modal
    finally: modalLoading = False
```

```json
// POST/PUT /api/distribution/proposal   (branch_code & nomor TIDAK dikirim FE)
{ "product_group_id": 3, "mustahiq_id": 1250,
  "proposal_date": "2026-12-07", "received_date": "2026-12-07",
  "description": "Bantuan biaya sekolah", "nominal": 2500000,
  "received_by": "Staf A", "reference_by": null, "reference_position": 1 }
```

| Respons / error | Penanganan FE |
|---|---|
| 201 / 200 | Toast sukses, modal tutup, `loadData()` |
| 400 `VALIDATION_ERROR` ("Mustahiq tidak ditemukan", "Jenis program tidak ditemukan", "Format tanggal penerimaan harus ISO YYYY-MM-DD") | `modalError` |
| 401 | `client.ts` → login |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `modalError` |
| 404 (PUT proposal cabang lain) | `modalError` "Proposal tidak ditemukan" |
| 422 | `modalError` |
| 500 `INTERNAL_ERROR` | `modalError` pesan generik — **kondisi saat ini untuk create/update** (lihat Catatan #1–#2) |

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 FE · dari: [A2](#cell-a2) · lanjut: [B1](#cell-b1)

| Aksi | Fungsi | Endpoint | Catatan |
|---|---|---|---|
| List / paging / filter | `loadData`, `prevPage/nextPage/changePageSize` | `GET /api/distribution/proposal` | ⚠ FE mengirim `mustahiq_name`, BFF **tidak menerima** param itu (diabaikan) — pencarian nama mustahiq di UI tidak berefek (Catatan #3) |
| Lihat | `openDetail` | `GET .../{id}` | |
| Ubah | `openEdit` → `saveForm` | `GET` lalu `PUT .../{id}` | tombol hanya status `B` |
| Hapus | `openDelete` → `confirmDelete` (`:314-330`) | `DELETE .../{id}`, toast "Proposal bantuan dana berhasil dihapus." | tombol hanya status `B`; BE menolak status `S` |
| Revisi / cetak / export | – | – | Tidak ada (laporan terpisah: `distribution.report.proposal-incoming`, read-only, di luar dokumen ini) |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 SIMPAN · dari: [A4](#cell-a4)/[A5](#cell-a5) · lanjut: [B2](#cell-b2)

File `bff-api/app/modules/distribution/proposal.py`; `_MENU = 'distribution.proposal.list'` (`:14`); semua handler `Depends(require_menu(_MENU))` (aksi dari method; lihat [01-parameter.md Cell B1](01-parameter.md#cell-b1)) + `current_user_id_or_401`.

| Method + path BFF | Baris | Perlakuan BFF | Target api-python |
|---|---|---|---|
| `GET .../lookup/product-groups` | `:27-36` | – | idem |
| `GET .../lookup/mustahiq?search` | `:39-52` | `params = branch_scope(request)` + `search` | idem |
| `GET .../total-by-mustahiq?mustahiq_id` | `:55-68` | `{**branch_scope, mustahiq_id}` | idem |
| `GET /api/distribution/proposal` | `:73-106` | `_resolve_branch` → `branch_code` (single); meneruskan `date_from,date_to,status,mustahiq_id,product_group_id,search,page,page_size` | `GET /api/distribution/proposal` |
| `GET .../{id}` | `:109-119` | `params=branch_scope(request)` | idem |
| `POST` | `:124-134` | `session_json(request, force_branch=True)` → `body['branch_code']=resolve_branch(...)` | `POST` |
| `PUT .../{id}` | `:137-152` | `session_json(request)`; `scoped_path` | `PUT` |
| `DELETE .../{id}` | `:155-169` | `scoped_path`; body `{}` | `DELETE` |

```python
# proposal.py:17-22
def _resolve_branch(request):
    if session.branch_access == 'all': return None            # tanpa filter
    return session.primary_branch or ''                        # single; '' bila tidak ada primary
# :95-96  if branch is not None: params['branch_code'] = branch   ('' tetap terkirim)
```

List memakai param `branch_code` (bukan `scope_branch`) ke api-python; by-id memakai `scope_branch`. Param FE `mustahiq_name` tidak dideklarasikan di handler → hilang.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 SIMPAN · dari: [B1](#cell-b1) · lanjut: [B3](#cell-b3)

`CreateProposalBody` (`proposal/schema.py:226-236`):

| Field | Tipe | Wajib | Default | Validator | Kolom DB (lebar) |
|---|---|---|---|---|---|
| `mustahiq_id` | `int` | Ya | – | cek ada (B3) | `mustahiqid` |
| `product_group_id` | `int` | Ya | – | cek ada (B3) | `productgroupid` |
| `proposal_date` | `str` | Ya | – | tidak ada (diharapkan ISO) | `proposaldate` **timestamp** |
| `received_date` | `str` | Ya | – | di `_generate_proposal_no`: `strptime('%Y-%m-%d')` | `proposalreceiveddate` **timestamp** |
| `description` | `str` | Ya | – | – | `proposaldescription` varchar(200) |
| `nominal` | `float` | Ya | – | tidak ada (tidak dicek > 0) | `proposalnominal` float8 |
| `received_by` | `str \| None` | Tidak | `None` | – | `proposalreceivedby` (200) |
| `reference_by` | `str \| None` | Tidak | `None` | – | `proposalreferenceby` (200) |
| `reference_position` | `int \| None` | Tidak | `None` | tidak dibatasi 1–5 | `proposalreferenceposition` int |
| `branch_code` | `str` | **Ya** | – | diisi BFF | `branchcode` varchar(10) |

`UpdateProposalBody` (`:239-248`): sama tanpa `branch_code`. Query list (`router.py:74-86`): `date_from/date_to` `max_length=10`, `branch_code` ≤10, `status` ≤1, `mustahiq_id`/`product_group_id` `gt=0`, `search` ≤100, `page ≥ 1`, `page_size` 1–500. `total-by-mustahiq`: `mustahiq_id` `gt=0`. Semua endpoint diawali `ping()` → 503.

<a id="cell-b3"></a>
### Cell B3 · Validasi & scope

> 🧭 SIMPAN · dari: [B2](#cell-b2) · lanjut: [B4](#cell-b4) (gagal → [Bn](#cell-bn))

```python
# router.py — by-id: GET (:104), PUT (:133), DELETE (:150)
if not await in_scope(PROPOSAL, proposal_id, scope_branch): return 404 NOT_FOUND 'Proposal tidak ditemukan'
# total-by-mustahiq (:57): in_scope(MUSTAHIQ, mustahiq_id, scope_branch) → 404 'Mustahiq tidak ditemukan'

# service.create_proposal (:261-312), di dalam conn.transaction()
if not sql("B3.a", mustahiq_id):        tolak(400, 'VALIDATION_ERROR', 'Mustahiq tidak ditemukan')
if not sql("B3.b", product_group_id):   tolak(400, 'VALIDATION_ERROR', 'Jenis program tidak ditemukan')
proposal_no = _generate_proposal_no(conn, product_group_id, received_date)    # B5.1 (dapat raise 'Format tanggal penerimaan harus ISO YYYY-MM-DD')

# service.update_proposal (:317-369), SELECT di luar transaksi
row = sql("B3.c", proposal_id);  if not row:  tolak(400, ..., 'Proposal tidak ditemukan')
if not sql("B3.a", body.mustahiq_id):       tolak(400, ..., 'Mustahiq tidak ditemukan')
if not sql("B3.b", body.product_group_id):  tolak(400, ..., 'Jenis program tidak ditemukan')
# TIDAK ada cek status; TIDAK ada cek apakah mustahiq baru berada di cabang scope

# service.delete_proposal (:374-392)
row = sql("B3.d", proposal_id);  if not row: tolak(400, ..., 'Proposal tidak ditemukan')
if row['proposalstatus'] == 'S': tolak(400, 'VALIDATION_ERROR', 'Proposal sudah disetujui, tidak dapat dihapus')
```

```sql
-- B3.a
SELECT mustahiqid FROM program.mustahiq WHERE mustahiqid = $1;
-- B3.b
SELECT productgroupid FROM program.productgroup WHERE productgroupid = $1;
-- B3.c
SELECT mustahiqid, productgroupid FROM program.proposal WHERE proposalid = $1;
-- B3.d
SELECT proposalstatus FROM program.proposal WHERE proposalid = $1;
-- in_scope PROPOSAL (scope_guard.py:37-41)
SELECT 1 FROM program.proposal p WHERE p.proposalid = $1 AND p.branchcode = $2;
-- in_scope MUSTAHIQ (scope_guard.py:31-36)
SELECT 1 FROM program.mustahiq m JOIN program.customer c ON c.customerid = m.customerid
WHERE m.mustahiqid = $1 AND c.branchcode = $2;
```

Pada create tidak ada pemeriksaan bahwa `mustahiq_id` berada di cabang user (hanya lookup UI yang memfilter) — Catatan #8.

<a id="cell-b4"></a>
### Cell B4 · Batas transaksi & urutan tulis (pengganti "simpan submission")

> 🧭 SIMPAN · dari: [B3](#cell-b3) · lanjut: [B5.1](#cell-b5-1)

Tanpa `otorisasi.submission` (rujukan maker-checker: [../finance/00-authorization.md](../finance/00-authorization.md) — tidak berlaku).

```python
# create_proposal
async with get_pool().acquire() as conn:
    async with conn.transaction():
        cek mustahiq (B3.a) ; cek product group (B3.b)
        proposal_no = _generate_proposal_no(conn, ...)          # B5.1: SELECT COUNT ... FOR UPDATE
        proposal_id = nextval('program.seq_proposal')
        INSERT program.proposal (...)                            # B5.2
# update : SELECT cek (di luar transaksi) → transaction: UPDATE (B5.3)
# delete : SELECT status → transaction: DELETE (B5.4)
```

| Aspek | Perilaku |
|---|---|
| Atomik | create/update/delete = 1 statement tulis dalam `conn.transaction()` |
| Lock | Create: `FOR UPDATE` pada query COUNT (dimaksudkan untuk mengunci penomoran) — **tidak valid di PostgreSQL** (Catatan #1). Update/Delete: tanpa lock |
| Idempotensi | Tidak ada; nomor berbasis `COUNT+1` |
| Riwayat | Tidak ada `transhistoryofchanges`/audit; tidak ada kolom user input |
| Status | Create selalu `'B'`; tidak ada transisi `B→S` di modul ini |

<a id="cell-b5-1"></a>
### Cell B5.1 · Nomor proposal (`_generate_proposal_no`, `service.py:33-71`)

> 🧭 POSTING · dari: [B4](#cell-b4) · lanjut: [B5.2](#cell-b5-2)

```python
pg_code = sql("B5.1.a", product_group_id)['productgroupcode']       # not found → 'Jenis program tidak ditemukan'
dt = strptime(received_date[:10], '%Y-%m-%d')                         # gagal → 'Format tanggal penerimaan harus ISO YYYY-MM-DD'
mm, yy = dt.strftime('%m'), dt.strftime('%y')                         # mm zero-padded '01'..'12'
cnt = sql("B5.1.b", product_group_id, mm, '20' + yy)['cnt']          # FOR UPDATE
seq = cnt + 1
return f'{pg_code}/{seq:05d}/{mm}/{yy}'                               # mis. BS/00001/12/26
```

```sql
-- B5.1.a
SELECT productgroupcode FROM program.productgroup WHERE productgroupid = $1;
-- B5.1.b  (service.py:54-62)
SELECT CAST(COUNT(*) AS INTEGER) AS cnt
FROM program.proposal
WHERE productgroupid = $1
  AND CAST(EXTRACT(MONTH FROM proposalreceiveddate) AS VARCHAR) = $2   -- $2 = '03' (zero-padded)
  AND CAST(EXTRACT(YEAR  FROM proposalreceiveddate) AS VARCHAR) = $3   -- $3 = '2026'
FOR UPDATE;
```

| Komponen nomor | Sumber |
|---|---|
| kode | `productgroup.productgroupcode` |
| urut | `COUNT(proposal sejenis bulan/tahun terima) + 1`, `:05d` |
| `MM`/`YY` | bulan/tahun dari `received_date` |

> ⚠ Hasil `prepare()` di DB dev: `FeatureNotSupportedError: FOR UPDATE is not allowed with aggregate functions`. Selain itu `CAST(EXTRACT(MONTH …) AS VARCHAR)` menghasilkan `'3'` (diuji: `'3'`,`'2026'`), sedangkan `$2` = `'03'` → untuk bulan 1–9 hitungan selalu 0.

<a id="cell-b5-2"></a>
### Cell B5.2 · INSERT `program.proposal`

> 🧭 POSTING · dari: [B5.1](#cell-b5-1) · lanjut: [Bn](#cell-bn)

```python
proposal_id = nextval('program.seq_proposal')
sql("B5.2.a", proposal_id, proposal_no, description or '', nominal, reference_by or '', 'B',
    mustahiq_id, proposal_date, received_date, received_by or '', reference_position,
    product_group_id, branch_code)
```

```sql
-- B5.2.a  (service.py:290-310)
INSERT INTO program.proposal
    (proposalid, proposalno, proposaldescription, proposalnominal,
     proposalreferenceby, proposalstatus, mustahiqid, proposaldate,
     proposalreceiveddate, proposalreceivedby, proposalreferenceposition,
     productgroupid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13);
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `proposalid` | `nextval('program.seq_proposal')` | sequence |
| `proposalno` | `{kode}/{urut}/{MM}/{YY}` | B5.1 |
| `proposaldescription` | `body.description or ''` | `payload.description` |
| `proposalnominal` | `body.nominal` | `payload.nominal` |
| `proposalreferenceby` | `body.reference_by or ''` | `payload.reference_by` |
| `proposalstatus` | `'B'` | konstanta |
| `mustahiqid` | `body.mustahiq_id` | `payload.mustahiq_id` |
| `proposaldate` | `body.proposal_date` (**string ISO**, kolom `timestamp`) | `payload.proposal_date` |
| `proposalreceiveddate` | `body.received_date` (**string ISO**) | `payload.received_date` |
| `proposalreceivedby` | `body.received_by or ''` | `payload.received_by` |
| `proposalreferenceposition` | `body.reference_position` | `payload.reference_position` |
| `productgroupid` | `body.product_group_id` | `payload.product_group_id` |
| `branchcode` | `body.branch_code` | BFF (`resolve_branch`) |
| `mustahiqproductid`, `productid` | **tidak diisi** (NULL) | kolom legacy |

> ⚠ `prepare()` INSERT di DB dev: `$8`,`$9` bertipe `timestamp`; asyncpg menolak `str` → `DataError … expected a datetime.date or datetime.datetime instance, got 'str'`. Kode tidak mengonversi (`_parse_date` hanya dipakai untuk output dan tidak dipanggil).

<a id="cell-b5-3"></a>
### Cell B5.3 · UPDATE `program.proposal`

> 🧭 POSTING · dari: [B3](#cell-b3) · lanjut: [Bn](#cell-bn)

```sql
-- B5.3.a  (service.py:347-357)
UPDATE program.proposal SET
    proposaldescription = $1, proposalnominal = $2, proposalreferenceby = $3,
    proposaldate = $4, proposalreceiveddate = $5, proposalreceivedby = $6,
    proposalreferenceposition = $7, mustahiqid = $8, productgroupid = $9
WHERE proposalid = $10;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `proposaldescription` | `body.description or ''` | payload |
| `proposalnominal` | `body.nominal` | payload |
| `proposalreferenceby` | `body.reference_by or ''` | payload |
| `proposaldate`, `proposalreceiveddate` | `body.proposal_date`, `body.received_date` (string ISO → timestamp, sama seperti B5.2 ⚠) | payload |
| `proposalreceivedby` | `body.received_by or ''` | payload |
| `proposalreferenceposition` | `body.reference_position` | payload |
| `mustahiqid`, `productgroupid` | payload | payload |
| `proposalno`, `proposalstatus`, `branchcode` | **tidak diubah** | – (nomor tidak dibuat ulang walau Jenis Program/tanggal berubah) |

<a id="cell-b5-4"></a>
### Cell B5.4 · DELETE `program.proposal`

> 🧭 POSTING · dari: [B3](#cell-b3) · lanjut: [Bn](#cell-bn)

```sql
-- B5.4.a  (service.py:389-392)
DELETE FROM program.proposal WHERE proposalid = $1;
```

Guard: hanya `proposalstatus = 'S'` ditolak. Tidak mengecek `program.mustahiqproduct.proposalid` (rujukan dari Program Rutin/Non Rutin, [05](05-program-regular-non-regular.md)).

<a id="cell-b5-5"></a>
### Cell B5.5 · Baca: list, detail, total, lookup

> 🧭 BACA

```sql
-- B5.5.a  list (service.py:76-197): where dinamis
--   $: CAST(p.proposalreceiveddate AS DATE) >= date_from ; <= date_to ; p.branchcode = branch_code ;
--      p.proposalstatus = status ; p.mustahiqid ; p.productgroupid ; (LOWER(proposalno) LIKE s OR LOWER(proposaldescription) LIKE s)
SELECT p.proposalid, p.proposalno, CAST(p.proposaldate AS VARCHAR) AS proposal_date,
       CAST(p.proposalreceiveddate AS VARCHAR) AS received_date, p.proposaldescription, p.proposalnominal,
       p.proposalreceivedby, p.proposalreferenceby, p.proposalreferenceposition, p.proposalstatus,
       p.mustahiqid, c.customername, p.productgroupid, pg.productgroupname, p.branchcode
FROM program.proposal p
JOIN program.mustahiq   m  ON m.mustahiqid = p.mustahiqid
JOIN program.customer   c  ON c.customerid = m.customerid
JOIN program.productgroup pg ON pg.productgroupid = p.productgroupid
WHERE ...  ORDER BY p.proposalreceiveddate DESC, p.proposalid DESC  LIMIT $n OFFSET $m;
-- B5.5.b  detail (:202-256): kolom sama + c.addressstreet/addresskelurahan/addresskecamatan, WHERE p.proposalid = $1
-- B5.5.c  total-by-mustahiq (:397-408)
SELECT COUNT(*) AS total FROM program.proposal WHERE mustahiqid = $1;
-- B5.5.d  lookup product group (:413-431)
SELECT productgroupid, productgroupcode, productgroupname FROM program.productgroup
WHERE COALESCE(statusaktif, '') = 'A' ORDER BY productgroupname;
-- B5.5.e  lookup mustahiq (:434-464): LIKE nama (opsional) + c.branchcode = scope (opsional), LIMIT 50
SELECT m.mustahiqid, c.customername FROM program.mustahiq m
JOIN program.customer c ON c.customerid = m.customerid WHERE ... ORDER BY c.customername LIMIT 50;
```

Tanggal output dipotong `[:10]` (ISO). Query list memakai `INNER JOIN` ke `mustahiq`, `customer`, `productgroup` — proposal tanpa salah satu induk tidak muncul dan tidak terhitung di `total`? (`COUNT` memakai `FROM program.proposal p` saja, **tanpa JOIN** → total dapat lebih besar dari baris yang tampil).

<a id="cell-bn"></a>
### Cell Bn · Hasil & error

> 🧭 HASIL

Sukses: create `201 {"data": {"proposal_id": n}}`; update/delete `200 {"data": {"proposal_id": n}}`; list `{"data": {"rows","pagination"}}`; lookup `{"data": {"data": [...]}}` (FE meng-unwrap dua tingkat); total `{"data": {"total": n}}`.

| Kondisi | HTTP | `error.code` | Data DB | Pesan |
|---|---|---|---|---|
| Menu/aksi tidak diizinkan | 403 | `MENU_DENIED` | – | BFF |
| Cabang tidak sesuai | 403 | `BRANCH_DENIED` | – | BFF |
| By-id di luar scope | 404 | `NOT_FOUND` | – | "Proposal tidak ditemukan" / "Mustahiq tidak ditemukan" |
| Mustahiq/Jenis Program tidak ada | 400 | `VALIDATION_ERROR` | rollback/tidak berubah | pesan B3 |
| Hapus status `S` | 400 | `VALIDATION_ERROR` | tidak dihapus | "Proposal sudah disetujui, tidak dapat dihapus" |
| Create (saat ini) | 500 | `INTERNAL_ERROR` | tidak berubah | `FOR UPDATE … aggregate` (generik di klien) |
| Update (saat ini) | 500 | `INTERNAL_ERROR` | tidak berubah | `DataError` tipe tanggal |
| List dengan `date_from`/`date_to` (saat ini) | 500 | `INTERNAL_ERROR`/error DB | – | `DataError` |
| List dengan `search` (saat ini) | 500 | – | – | `InterfaceError` jumlah argumen |
| `description` > 200 karakter | 500 | `INTERNAL_ERROR` | tidak berubah | value too long |

---

## Matriks skenario → data terbentuk

| Skenario | `program.proposal` |
|---|---|
| Tambah proposal (seharusnya) | I 1 (`status='B'`, nomor baru, cabang BFF) — **saat ini gagal 500** |
| Ubah proposal status `B` (seharusnya) | U 1 kolom data; nomor/status/cabang tetap — **saat ini gagal 500** |
| Ubah proposal status `S` via API langsung | U 1 (tidak ada guard; UI menyembunyikan tombol) |
| Hapus status `B` | D 1 |
| Hapus status `S` | 0 (400) |
| Hapus proposal yang dirujuk `mustahiqproduct.proposalid` | D 1 (tidak diblokir) |
| Mustahiq di luar cabang user (single) | create/update **tidak** diblokir; hanya lookup UI yang menyaring |

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route/guard | A1 | `web-vue/src/modules/distribution/routes.ts:53-58` | – |
| Mount + lookup | A3 | `ProposalListView.vue:130-152,339-344` → `proposal.py:27-68` → `proposal/service.py:397-464` | B5.5.c-e |
| List + filter | A5/B5.5 | `ProposalListView.vue:99-118` → `proposal.py:73-106` → `service.py:76-197` | B5.5.a |
| Detail | A5/B5.5 | `ProposalListView.vue:231-262` → `proposal.py:109-119` → `router.py:104-115`, `service.py:202-256` | B5.5.b |
| Simpan baru | A4→B5 | `ProposalListView.vue:275-312` → `proposal.py:124-134` → `router.py:118-130` → `service.py:261-312` | B3.a-b, B5.1.a-b, B5.2.a |
| Simpan ubah | A4→B5 | `proposal.py:137-152` → `router.py:133-147` → `service.py:317-369` | B3.a-c, B5.3.a |
| Hapus | A5→B5 | `ProposalListView.vue:314-330` → `proposal.py:155-169` → `router.py:150-162` → `service.py:374-392` | B3.d, B5.4.a |
| Scope branch | B1/B3 | `proposal.py:17-22`, `session_ctx.py:57-80,138-154`, `scope_guard.py:31-41,107-115` | in_scope |

<a id="catatan-review"></a>
## Catatan review

Butir **(DB dev)** diuji read-only di container `isf-zakat-api-python` (`mziss_laz_dev`, PostgreSQL 16.15): `prepare()` tanpa eksekusi tulis, `SELECT CAST($1 AS …)`, serta memanggil `service.list_proposals` (SELECT). Tidak ada data ditulis.

1. ⚠ **Create proposal selalu gagal** — `_generate_proposal_no` (`service.py:54-62`) memakai `SELECT COUNT(*) … FOR UPDATE`. PostgreSQL menolak: `FeatureNotSupportedError: FOR UPDATE is not allowed with aggregate functions` **(DB dev)**. Router mengembalikan 500 generik. Maksud penguncian penomoran tidak tercapai.
2. ⚠ **Tanggal dikirim sebagai string ke kolom `timestamp`.** `prepare()` INSERT: `$8`,`$9` = `timestamp`; asyncpg menolak `str` (`DataError … expected a datetime.date or datetime.datetime instance, got 'str'`) **(DB dev)**. Berlaku juga untuk UPDATE (`service.py:347-357`) dan filter `date_from/date_to` (`CAST(p.proposalreceiveddate AS DATE) >= $n`): `service.list_proposals(date_from='2026-12-01')` → `DataError` **(DB dev)**. Tanpa filter tanggal list normal (total 14350, dev).
3. ⚠ **Halaman list gagal saat dibuka:** `initDefaultDates` (`ProposalListView.vue:332-337`) selalu mengisi `date_from`/`date_to` sebelum `loadData()` pertama → request memuat filter tanggal → error pada #2. Selain itu FE mengirim `mustahiq_name` (`:106`) yang tidak ada di handler BFF (`proposal.py:73-85`) → pencarian nama mustahiq tidak berefek.
4. ⚠ **`search` di api-python rusak:** `service.py:119-126` memakai ekspresi `${len(params)-len(params)+len(params)}` (= indeks yang sama dengan LIKE pertama) lalu `params.append(search_pat)` kedua kali; klausa hanya mereferensikan 1 placeholder tetapi 2 argumen dikirim → `InterfaceError: the server expects 1 argument for this query, 2 were passed` **(DB dev)**. (FE saat ini tidak mengirim `search`, tetapi BFF meneruskannya.)
5. ⚠ **Rumus nomor salah untuk bulan 1–9:** `CAST(EXTRACT(MONTH …) AS VARCHAR)` = `'3'` sedangkan `mm` = `'03'` **(DB dev)** → hitungan 0 → urut `00001` berulang (nomor kembar) bila #1 diperbaiki tanpa menyentuh ini. Urut berbasis `COUNT+1` juga bisa bentrok setelah ada penghapusan/perubahan tanggal; `proposalno` tidak di-UNIQUE (hanya PK).
6. ⚠ **Update tanpa guard status** (`service.py:317-369`): UI menyembunyikan tombol untuk status `S`, tetapi API menerima PUT; nomor proposal tidak dibuat ulang saat Jenis Program/tanggal diubah.
7. ⚠ **Status `S` tidak pernah dihasilkan modul ini.** `grep proposalstatus` di `api-python/app` hanya menemukan modul proposal; tidak ada kode yang mengubah `B→S`. Data dev: 1.449 baris `B`, 12.901 `S` (kemungkinan data migrasi legacy). Program Rutin/Non Rutin menautkan proposal lewat `mustahiqproduct.proposalid` tanpa mengubah status.
8. ⚠ **Scope cabang tidak lengkap:** create/update tidak memeriksa bahwa `mustahiq_id` berada di cabang user (`in_scope(MUSTAHIQ…)` hanya di `total-by-mustahiq`); list memakai `branch_code` dari `_resolve_branch` yang bernilai `''` bila `primary_branch` kosong → `if branch_code:` (`service.py:103`) tidak memfilter (user single tanpa cabang utama melihat semua; route by-id akan 403 untuk user yang sama).
9. ⚠ **Hapus Jenis Program meninggalkan proposal yatim** ([01-parameter.md](01-parameter.md#catatan-review) #4): list/detail `INNER JOIN productgroup`. Sebaliknya `COUNT` total list tanpa JOIN → total dapat melebihi baris yang bisa ditampilkan.
10. ⚠ **Lookup Mustahiq dibatasi 50 baris** (`service.py:456`) dan SearchSelect FE tidak memiliki handler `@search` → hanya 50 mustahiq pertama (urut nama) yang bisa dipilih; saat Ubah, mustahiq di luar 50 itu tidak memiliki label di dropdown.
11. ⚠ **Validasi:** `nominal` > 0 hanya di FE; `description` tanpa `maxlength` di FE padahal `varchar(200)`; `reference_position` tidak dibatasi 1–5 di BE; `mustahiqproductid`/`productid` tidak diisi. Lookup Jenis Program proposal memakai `COALESCE(statusaktif,'')='A'` (NULL dianggap non-aktif), berbeda dari lookup parameter.
12. Pelanggaran CLAUDE.md minor: error simpan/hapus tampil inline (bukan toast); `useAuthStore` diimpor tetapi tidak dipakai; tombol Tambah tidak digating per aksi.
