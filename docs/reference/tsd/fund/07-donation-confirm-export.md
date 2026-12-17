# TSD Fund / Penghimpunan — Konfirmasi Donasi, Kwitansi & Export Excel (donation-confirm · export-penghimpunan-website · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | (1) **Konfirmasi Transaksi Donasi**: daftar, detail, hapus, ganti donatur, cetak kwitansi, (placeholder) posting jurnal atas transaksi donasi `SD001`/`SD002`. (2) **Export Excel penghimpunan website**: per HC Batch (9 kolom) dan per rentang tanggal (pivot produk). Export = read-only |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `fundraising.donation.confirm` (aksi `view`/`hapus`/`tambah`/`edit`/`detail`) — `menu-keys.ts:111`; `fundraising.report.export-penghimpunan-website-hc-batch`, `fundraising.report.export-penghimpunan-website-new` (aksi `view`) — `menu-keys.ts:113-114` |
| entity_type | – (**tanpa otorisasi**; tulis langsung ke `transaction.*` / `fund.donortotalfund`). Lihat ADR [0002](../../../adr/0002-otorisasi-fund-master-data.md) untuk batas: ADR itu hanya mengatur master Fund (donor/AM/target), **bukan** transaksi donasi |
| Kode transaksi | `SD001`, `SD002` (diskriminator `_DONATION_CODES`, `donation_confirm_service.py:18`) |
| Tabel yang ditulis | `transaction.transaction` (U/D), `transaction.transactionitem` (D), `transaction.accounttransactionitem` (U/D), `transaction.transhistoryofchanges` (I), `fund.donortotalfund` (U). Export: tidak menulis apa pun |
| File acuan FE | `web-vue/src/modules/fundraising/views/{DonationConfirmPage,DonationReceiptPage}.vue`, `views/reports/{ExportPenghimpunanHcBatchPage,ExportPenghimpunanWebsiteNewPage}.vue`, `routes.ts:57-59,86,92,157-160` |
| File acuan BFF | `bff-api/app/modules/fundraising/{donation_confirm,export}.py` |
| File acuan api-python | `api-python/app/modules/fundraising/{donation_confirm_router,donation_confirm_service,donation_confirm_schema,export_router,export_service,export_schema}.py`; view DWH `infra/db/migrations/dwh/v_export_penghimpunan_hc_batch.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/` kecuali disebut lain. Dokumen **tidak untuk dieksekusi**.
> Modul ini **tidak** lewat maker-checker ([../finance/00-authorization.md](../finance/00-authorization.md) tidak berlaku, tidak ada
> `otorisasi.submission`); Cell B4 = "Transaksi DB & urutan tulis". Transaksi donasi yang dikelola layar ini dibuat oleh modul
> finance ([../finance/01-fund-collection.md](../finance/01-fund-collection.md), upload ZIS, dst.); layar ini hanya mengubah/menghapus
> **sebelum** transaksi diotorisasi (`authstatus='F'`) — lihat ⚠ catatan R1 tentang ketidakcocokan dengan nilai `authstatus` aktual.

**Ringkasan.** Layar Konfirmasi Donasi menampilkan transaksi donasi (join `accounttransactionitem` → `transactionitem` → `transaction`),
dengan filter tanggal/cabang/donatur/nominal/keterangan. Dari sana user dapat membuka detail, mencetak kwitansi (JSON → `window.print`),
mengganti donatur pada satu item, atau menghapus transaksi. Hapus dan ganti donatur berjalan dalam **satu transaksi DB** dengan
`SELECT … FOR UPDATE` pada header, hanya untuk transaksi `authstatus='F'` & `isposted<>'T'`, memelihara `fund.donortotalfund`, dan mencatat
`transaction.transhistoryofchanges` (`'D'`/`'E'`). Posting jurnal masih placeholder (HTTP 501). Dua halaman export menghasilkan `.xlsx`
dari `dwh.v_export_penghimpunan_hc_batch` (per batch) dan dari query langsung pivot produk (per rentang tanggal).

## Peta alur

```mermaid
flowchart LR
  subgraph FE[Front End · web-vue]
    A1[A1 Route & akses]
    A2[A2 Layar daftar + dialog]
    A3[A3 Lookup donatur]
    A4[A4 Ganti donatur / Hapus]
    A5[A5 Detail & Kwitansi]
    A6[A6 Export Excel x2]
  end
  subgraph BFF[bff-api]
    B1[B1 Route BFF]
  end
  subgraph API[api-python]
    B2[B2 Model input]
    B3[B3 Validasi & guard]
    B4[B4 Transaksi DB & urutan tulis]
    B5[B5.x Tulis tabel]
    B6[B6 Read: daftar/detail/kwitansi]
    B7[B7 Export xlsx]
    B8[B8 Hasil & error]
  end
  subgraph DB[(PostgreSQL mziss_laz)]
    T[(transaction.transaction / transactionitem / accounttransactionitem)]
    H[(transhistoryofchanges)]
    D[(fund.donortotalfund)]
    V[(dwh.v_export_penghimpunan_hc_batch)]
  end
  A1 --> A2
  A2 --> B1
  A3 --> B1
  A4 --> B1
  A5 --> B1
  A6 --> B1
  B1 --> B2 --> B3 --> B4 --> B5
  B1 --> B6
  B1 --> B7
  B5 --> T
  B5 --> H
  B5 --> D
  B6 --> T
  B7 --> V
  B7 --> T
  B5 --> B8
  B6 --> B8
  B7 --> B8
```

### Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2, A6 |
| [A2](#cell-a2) | Layar daftar, filter & dialog | FE | A1 | A3, A4, A5, B1 |
| [A3](#cell-a3) | Lookup donatur (dialog Ganti Donatur) | FE | A2 | B1 |
| [A4](#cell-a4) | Ganti donatur / Hapus / Posting jurnal | FE | A2, A3 | B1 |
| [A5](#cell-a5) | Detail & Kwitansi | FE | A2 | B1 |
| [A6](#cell-a6) | Halaman Export Excel | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | BFF | A2–A6 | B2, B6, B7 |
| [B2](#cell-b2) | Model input | api-python | B1 | B3 |
| [B3](#cell-b3) | Validasi & guard | api-python | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | api-python | B3 | B5.a–B5.f |
| [B5](#cell-b5) | Tulis tabel (B5.a–B5.f) | DB | B4 | B8 |
| [B6](#cell-b6) | Baca: daftar, detail, kwitansi | api-python | B1 | B8 |
| [B7](#cell-b7) | Export xlsx (HC batch & date-range) | api-python | B1 | B8 |
| [B8](#cell-b8) | Hasil & error | api-python/BFF | B5–B7 | FE |

---

# Bagian A — Front End

<a id="cell-a1"></a>
## A1 · Route & akses

> 🧭 Dari: – · Lanjut: [A2](#cell-a2), [A6](#cell-a6)

| Route (name) | Komponen | `meta.menu_key` | Sumber |
|---|---|---|---|
| `/fundraising/donation-confirm` (`fundraising-donation-confirm`) | `DonationConfirmPage.vue` | `fundraising.donation.confirm` | `web-vue/src/modules/fundraising/routes.ts:57-59` |
| `/fundraising/donation-confirm/:id/receipt` (`fundraising-donation-receipt`) | `DonationReceiptPage.vue` | `fundraising.donation.confirm` | `routes.ts:157-160` |
| route name `fundraising-report-export-hc-batch` | `ExportPenghimpunanHcBatchPage.vue` | `fundraising.report.export-penghimpunan-website-hc-batch` | `routes.ts:86` |
| route name `fundraising-report-export-website-new` | `ExportPenghimpunanWebsiteNewPage.vue` | `fundraising.report.export-penghimpunan-website-new` | `routes.ts:92` |

Redirect lama `/fundraising/report/export-penghimpunan-website-{hc-batch,new}` → route di atas (`routes.ts:281-282`).

**Seed hak akses** (`infra/db/migrations/seed/menu-fundraising-donation-confirm.sql`, baris 15–19 komentar, 44–65 INSERT):

| Role | Aksi pada `fundraising.donation.confirm` |
|---|---|
| ADM | `view` |
| PHP | `view`, `hapus`, `edit`, `detail` |
| SPVPHP | `view`, `hapus`, `tambah`, `edit`, `detail` |

Export (`seed-menu-export-penghimpunan-website.sql:66-75`): ADM, PHP, SPVPHP masing-masing `view` untuk kedua key.

Komentar seed menyebut "PHP: own-branch" dan "SPVPHP: all branch" — itu **tidak** dipaksakan oleh role; cakupan cabang ditentukan
`branch_access` session (lihat [B1](#cell-b1)). ⚠ R9.

<a id="cell-a2"></a>
## A2 · Layar daftar, filter & dialog

> 🧭 Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4), [A5](#cell-a5), [B1](#cell-b1)

`DonationConfirmPage.vue` (768 baris):

| Elemen | Perilaku | Baris |
|---|---|---|
| Filter | `begin_date`, `end_date` (`DateField`, ISO), `branch_code` (dikunci bila `branch_access='single'`), checkbox semua cabang (hanya `all`), kategori cari (1 = no donatur, 2 = nama), teks cari, `amount_from/to`, `description` | 350–370, `onMounted` 327–331 |
| Paginasi | `limit` default 25, `Paginator`/`TablePagination` **di atas** tabel, "X–Y dari Z" | 59, 447–487 |
| Load | `api.get('/api/fundraising/donation-confirm?…')` → `rows`, `pagination` | 91–110 |
| Badge | `auth_status` `T` = "Terotorisasi", selain itu "Belum Otorisasi"; `is_posted` `T` = "Terposting" | 537–550 |
| Kunci baris | `isLocked(row)` = `auth_status !== 'F' \|\| is_posted === 'T'` | 258 |
| Tombol per baris | Detail (`canDetail`), Hapus (`canDelete && !isLocked`), Post jurnal (`canAdd && auth_status==='T' && is_posted==='F'`), Kwitansi (`canDetail`), Ganti donatur (`canEdit && !isLocked`) | 556–588 |

> ⚠ Halaman ini **auto-load saat mount** (`onMounted` memanggil load, 327–331). Aturan proyek #7 (tanpa auto-load) hanya untuk halaman laporan; ini
> halaman transaksi, jadi dapat diterima — dicatat saja.

<a id="cell-a3"></a>
## A3 · Lookup donatur (dialog "Ganti Donatur")

> 🧭 Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

`SearchSelect` memanggil `GET /api/fundraising/donation-confirm/donor-lookup?q=<teks>` (`DonationConfirmPage.vue:292`, `q.trim()`),
hasil `{ rows: DonorOption[] }`. BFF meneruskan ke `GET /api/fundraising/donors/lookup/search` dengan `scope_branch` (B1).
Tombol "Simpan" nonaktif selama `newDonorId === null` (714).

<a id="cell-a4"></a>
## A4 · Ganti donatur / Hapus / Posting jurnal

> 🧭 Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

| Aksi | Panggilan FE | Payload | Toast | Baris |
|---|---|---|---|---|
| Ganti donatur | `api.put('/api/fundraising/donation-confirm/items/{transaction_item_id}/donor', { new_donor_id })` | `{ "new_donor_id": 123 }` (`user_id` **tidak** dikirim FE; BFF mengisi dari session) | sukses "Donatur berhasil diubah."; gagal `toast.error(msg)` | 306–321 |
| Hapus | `api.delete('/api/fundraising/donation-confirm/{transaction_id}')` | – | sukses "Transaksi berhasil dihapus." | 162–173 |
| Posting jurnal | `api.post('/api/fundraising/donation-confirm/{transaction_id}/post-journal', {})` | `{}` | sukses "Jurnal berhasil diposting." (tidak pernah tercapai, lihat B8) | 196–207 |

Loading: tiap aksi punya flag (`editDonorLoading`, `deleteLoading`, `postLoading`) yang dipakai `:disabled` tombol (647, 674, 714).

<a id="cell-a5"></a>
## A5 · Detail & Kwitansi

> 🧭 Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

- **Detail**: `api.get('/api/fundraising/donation-confirm/{id}')` (247) → header, donor, `items[]`; error → `toast.error(e.message || 'Gagal memuat detail transaksi.')` (250). Pesan penjelasan terkunci tampil bila `auth_status !== 'F' || is_posted === 'T'` (759).
- **Kwitansi**: tombol → `router.push({ name:'fundraising-donation-receipt', params:{ id } })` (215). `DonationReceiptPage.vue:53` memanggil `GET …/{id}/receipt` saat `onMounted(load)` (66); tombol cetak memakai `window.print()` (63). Bila `auth_status !== 'T'` ditambah label "(Belum diotorisasi)" (90); footer "Dicetak oleh {printed_by} · {printed_at}" (131).

<a id="cell-a6"></a>
## A6 · Halaman Export Excel

> 🧭 Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

| Halaman | Perilaku | Baris |
|---|---|---|
| `ExportPenghimpunanHcBatchPage.vue` | `onMounted(loadBatches)` memuat dropdown batch (`SearchSelect`); tombol Export nonaktif bila `exporting \|\| loading \|\| selectedBatchId === null`; `api.downloadBlob('/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=…', filename)` | 47–58, 76–88 |
| `ExportPenghimpunanWebsiteNewPage.vue` | 2 × `DateField`; tombol nonaktif bila `exporting \|\| !dateFrom \|\| !dateTo`; nama file `DonorTransactionList_{from}_{to}.xlsx`; `downloadBlob('/api/fundraising/export-penghimpunan-website/date-range?date_from=…&date_to=…')` | 25–35, 60–71 |

Kedua halaman memenuhi aturan laporan #7 versi export: **data tidak dimuat saat mount** (halaman HC batch hanya memuat dropdown), export baru jalan saat tombol ditekan.
⚠ Halaman date-range tidak memvalidasi `dateFrom <= dateTo` di FE; validasi hanya di api-python (B7), respons `422`.

---

# Bagian B — Back End

<a id="cell-b1"></a>
## B1 · BFF route

> 🧭 Dari: A2–A6 · Lanjut: [B2](#cell-b2), [B6](#cell-b6), [B7](#cell-b7)

Aksi RBAC diturunkan dari metode HTTP bila tidak disebut (`METHOD_ACTION`, `bff-api/app/services/auth.py:106-114`: GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus).

| Method & path BFF | Guard | Diteruskan ke api-python | Cabang | File:baris |
|---|---|---|---|---|
| `GET /api/fundraising/donation-confirm` | `require_menu(_MENU)` = `view` | `GET /api/fundraising/donation-confirm` | `branch_scope(request)` → `scope_branch` (single-access); all-access: `branch_code` opsional dari client | `donation_confirm.py:34-80` |
| `DELETE /api/fundraising/donation-confirm/{transaction_id}` | `require_menu(_MENU)` = `hapus` (turunan DELETE) | `DELETE …/{id}?user_branch_access&user_id&user_branch_code&user_roles&scope_branch` | `_resolve_branch` + `branch_scope` | `donation_confirm.py:85-113` |
| `POST …/{transaction_id}/post-journal` | `require_menu(_MENU, action='edit')` ⚠ R7 | `POST …/{id}/post-journal` (`scoped_path`) | `scoped_path` | `donation_confirm.py:118-135` |
| `GET …/{transaction_id}/receipt` | `require_menu(_MENU, action='detail')` | `GET …/{id}/receipt?printed_by=<user_id>&scope_branch` | `branch_scope` | `donation_confirm.py:140-155` |
| `GET …/donor-lookup` | `require_menu(_MENU, action='edit')` | `GET /api/fundraising/donors/lookup/search?q&scope_branch` | `branch_scope` | `donation_confirm.py:160-172` |
| `GET …/{transaction_id}` | `require_menu(_MENU, action='detail')` | `GET …/{id}?scope_branch` | `branch_scope` | `donation_confirm.py:177-190` |
| `PUT …/items/{transaction_item_id}/donor` | `require_menu(_MENU, action='edit')` | `PUT …/items/{id}/donor` body + `user_id` dari session | `scoped_path` | `donation_confirm.py:195-211` |
| `GET /api/fundraising/export-penghimpunan-website/hc-batches` | `require_menu(_HC_BATCH_MENU)` | `GET /api/fundraising/export/hc-batches` | **tidak ada** ⚠ R5 | `export.py:21-35` |
| `GET …/export-penghimpunan-website/hc-batch?batch_id` | `require_menu(_HC_BATCH_MENU)` | `GET /api/fundraising/export/hc-batch` (stream) | **tidak ada** ⚠ R5 | `export.py:40-75` |
| `GET …/export-penghimpunan-website/date-range?date_from&date_to` | `require_menu(_DATE_RANGE_MENU)` | `GET /api/fundraising/export/date-range` (stream) | **tidak ada** ⚠ R5 | `export.py:80-118` |

Catatan penting:

- Urutan deklarasi: `/donor-lookup` (160) dideklarasikan **sebelum** `GET /{transaction_id}` (177), sehingga tidak tertelan parameter path. `GET /{transaction_id}/receipt` (140) punya dua segmen, tidak bentrok.
- Identitas pelaku: `DELETE` mengirim `user_id` dari `current_user_id_or_401` sebagai query; `PUT donor` memakai `session_json(request, identity=('user_id',))` yang menimpa `user_id` body dari session (`session_ctx.py:112`). FE tidak dipercaya.
- Mengapa DELETE lewat `post_api_python(..., method='DELETE', json_body={})`: gaya BFF proyek; tidak ada body yang dipakai api-python.
- Export: BFF meneruskan `Content-Disposition` dari api-python; bila 200 → `Response(content=…)` seluruh file dimuat ke memori (bukan streaming murni) (`export.py:67-75`).
- Router api-python didaftarkan `prefix="/api"` (`api-python/app/main.py:248,250`) → `/api/fundraising/donation-confirm`, `/api/fundraising/export`.

<a id="cell-b2"></a>
## B2 · Model input

> 🧭 Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

```python
# donation_confirm_schema.py:36-40
class UpdateDonorBody(BaseModel):
    new_donor_id: int            # fund.donor.donorid (BUKAN donor_no)
    user_id: str | None = None   # diisi BFF dari session

# export_schema.py:30-38 (didefinisikan, TIDAK dipakai router; router memakai Query langsung)
class ExportHCBatchParams: batch_id: int  (gt=0)
class ExportWebsiteNewParams: date_from: date; date_to: date
```

Query list (`donation_confirm_router.py:32-46`): `begin_date`, `end_date` (wajib, string ISO), `branch_code`, `is_all_branch` (bool), `search_category` (int; 1/2), `search_text`, `amount_from/to` (float), `description`, `limit` (1–500, default 25), `page` (≥ 1), `scope_branch`.

⚠ Di BFF `search_category` bertipe `str` (`donation_confirm.py:42`) sedangkan api-python `int | None` — FastAPI mengonversi `"1"`/`"2"`; nilai non-numerik → 422 dari api-python.

<a id="cell-b3"></a>
## B3 · Validasi & guard

> 🧭 Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# Router (donation_confirm_router.py)
if not ping(): tolak(503, "DB_UNAVAILABLE", "Database not ready")                       # tiap endpoint
if not in_scope(TRANSACTION, transaction_id, scope_branch): tolak(404, ..., "Transaksi tidak ditemukan")   # :88,117,163,188
if not in_scope(TRANSACTION_ITEM, transaction_item_id, scope_branch): tolak(404, ..., "Item transaksi tidak ditemukan")  # :138

# Service delete_transaction (donation_confirm_service.py:194-234)
actor = require_actor(user_id, "user_id")                       # MissingIdentityError → 400 VALIDATION_ERROR
branch_filter = scope_branch.strip() or None
if branch_filter is None and user_branch_access != "all":
    branch_filter = user_branch_code.strip() or None
    if branch_filter is None: tolak(403, "Cabang pengguna tidak diketahui")
row = sql("B5.a")                                                # FOR UPDATE OF t
if not row: tolak(404, "Transaksi tidak ditemukan")
if (row.authstatus or "F") != "F" or (row.isposted or "F") == "T":
    tolak(409, "Transaksi sudah diotorisasi/diposting. Gunakan menu Histori Transaksi (Keuangan) untuk pembatalan")

# Service update_donor (donation_confirm_service.py:402-460)
actor = require_actor(user_id, "user_id")
row = sql("B5.d")                                                # FOR UPDATE OF t
if not row: tolak(404, "Item transaksi tidak ditemukan")
if (row.authstatus or "F") != "F" or (row.isposted or "F") == "T":
    tolak(409, "Transaksi sudah diotorisasi/diposting, donatur tidak dapat diganti di layar ini. Ajukan perubahan lewat Histori Transaksi")
donor = SELECT donorid, donorno, donorname, status FROM fund.donor WHERE donorid=$1 [AND TRIM(branchcode)=$2 bila scope_branch]
if not donor:                tolak(404, "Donatur baru tidak ditemukan")
if donor.status != 'A':      tolak(422, "Donatur baru tidak aktif")           # (status or 'A')
if donor.donorid == 1:       tolak(422, "Donatur anonim (Hamba Allah) tidak dapat dipilih sebagai donatur baru")
if row.old_donor_id == donor.donorid:
                             tolak(422, "Donor Transaksi Baru tidak boleh sama dengan Donor Transaksi Lama")
```

Catatan: kolom `branchcode` dibandingkan dengan `TRIM(...)`, sedangkan `list_transactions` memakai `a.branchcode = $n` tanpa `TRIM` (`:67`) — ⚠ R10.

<a id="cell-b4"></a>
## B4 · Transaksi DB & urutan tulis

> 🧭 Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5) · Cross-link: tidak lewat [save-and-submit](../finance/00-authorization.md#cell-b3)/[approve](../finance/00-authorization.md#cell-b5)/[dispatch](../finance/00-authorization.md#cell-b6)/[registry](../finance/00-authorization.md#cell-b10) — **tulis langsung**.

Kedua alur tulis memakai `async with get_pool().acquire() as conn: async with conn.transaction():` — satu transaksi, rollback utuh pada exception (termasuk `HTTPException` guard).

**Hapus (`delete_transaction`, baris 172–275)**

| # | Langkah | Cell | Tabel | Op |
|---|---|---|---|---|
| 1 | Kunci & baca header | B5.a | `transaction.transaction` | SELECT … FOR UPDATE |
| 2 | Baca item kredit donor | B5.b | `transactionitem` ⋈ `accounttransactionitem` | SELECT |
| 3 | Kurangi `donortotalfund` tiap item | B5.c | `fund.donortotalfund` | U (bersyarat) |
| 4 | Hapus anak → induk | B5.e | `accounttransactionitem` → `transactionitem` → `transaction` | D, D, D |
| 5 | Catat riwayat | B5.f | `transaction.transhistoryofchanges` | I (`'D'`) |

**Ganti donatur (`update_donor`, baris 385–491)**

| # | Langkah | Cell | Tabel | Op |
|---|---|---|---|---|
| 1 | Kunci & baca item+header | B5.d | `transactionitem` ⋈ `transaction` ⟕ `accounttransactionitem` | SELECT … FOR UPDATE OF t |
| 2 | Ganti donor di item | B5.g | `accounttransactionitem` | U (`donorid`) |
| 3 | Ganti donor di header | B5.h | `transaction` | U (`donorid`, `donorno`, `donorname`, `updatedate`) |
| 4 | Geser `donortotalfund` | B5.c | `fund.donortotalfund` | U (bersyarat) |
| 5 | Catat riwayat | B5.f | `transhistoryofchanges` | I (`'E'`) |

<a id="cell-b5"></a>
## B5 · Tulis tabel

> 🧭 Dari: [B4](#cell-b4) · Lanjut: [B8](#cell-b8)

<a id="cell-b5a"></a>
### B5.a · Kunci & baca header (hapus) — `donation_confirm_service.py:209-225`

```sql
-- sql("B5.a")
SELECT t.transactionid, t.transactionno, t.branchcode, t.authstatus, t.isposted
FROM transaction.transaction t
WHERE t.transactionid = $1
  AND t.transactioncode IN ('SD001', 'SD002')
  AND EXISTS (SELECT 1 FROM transaction.transactionitem d2
              WHERE d2.transactionid = t.transactionid AND d2.mutationtype = 'C')
  [AND TRIM(t.branchcode) = $2]        -- bila branch_filter
FOR UPDATE OF t
```

<a id="cell-b5b"></a>
### B5.b · Baca item kredit donor — `:237-245`

```sql
-- sql("B5.b")
SELECT ati.donorid, ati.fundentity, CAST(ti.amount AS float) AS amount
FROM transaction.transactionitem ti
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1 AND ti.mutationtype = 'C' AND ati.donorid IS NOT NULL
```

<a id="cell-b5c"></a>
### B5.c · `fund.donortotalfund` — `_shift_donor_total`, `:359-382`

```python
# _shift_donor_total(conn, old_donor_id, new_donor_id, fund_entity, amount)
entities = [0] + ([fund_entity] if fund_entity else [])
for fe in entities:
    for donor_id, sign in ((old_donor_id, -1), (new_donor_id, +1)):
        if not donor_id: continue
        existing = sql("B5.c1")
        if existing: sql("B5.c2")        # baris TIDAK dibuat bila belum ada
```

```sql
-- sql("B5.c1")
SELECT totalfundid FROM fund.donortotalfund
WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1
-- sql("B5.c2")
UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount,0) + $1 WHERE totalfundid = $2
```

| Argumen | Hapus | Ganti donatur |
|---|---|---|
| `old_donor_id` | `c.donorid` (tiap item kredit) | `row.old_donor_id` (dari `accounttransactionitem`) |
| `new_donor_id` | `None` → hanya pengurangan | `donor.donorid` |
| `fund_entity` | `c.fundentity` | `row.fundentity` |
| `amount` | `c.amount` (nilai item) | `row.amount` |
| Tanda | −amount pada donor lama (entitas 0 dan entitas efektif) | −amount donor lama, +amount donor baru (entitas 0 dan efektif) |

<a id="cell-b5d"></a>
### B5.d · Kunci & baca item+header (ganti donatur) — `:410-426`

```sql
-- sql("B5.d")
SELECT t.transactionid, t.transactionno, t.authstatus, t.isposted,
       ati.donorid AS old_donor_id, ati.fundentity, CAST(ti.amount AS float) AS amount
FROM transaction.transactionitem ti
JOIN transaction.transaction t ON t.transactionid = ti.transactionid
LEFT JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionitemid = $1 AND ti.mutationtype = 'C'
  AND t.transactioncode IN ('SD001', 'SD002')
  [AND TRIM(t.branchcode) = $2]
FOR UPDATE OF t
```

<a id="cell-b5e"></a>
### B5.e · DELETE anak → induk — `:248-265`

```sql
-- sql("B5.e1")
DELETE FROM transaction.accounttransactionitem
WHERE transactionitemid IN (SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid = $1)
-- sql("B5.e2")
DELETE FROM transaction.transactionitem WHERE transactionid = $1
-- sql("B5.e3")
DELETE FROM transaction.transaction WHERE transactionid = $1
```

Hanya item `mutationtype='C'` yang dicari di B5.a/B5.b, tetapi B5.e **menghapus semua** item transaksi tersebut (termasuk sisi debit kas/bank, bila ada). Tidak ada `DELETE` ke tabel jurnal/saldo (alasan guard `isposted<>'T'`). ⚠ R3 (tabel lain yang mungkin merujuk `transactionid`).

<a id="cell-b5f"></a>
### B5.f · Riwayat perubahan — `:266-275`, `:477-486`

```sql
-- sql("B5.f")  hist_id := SELECT nextval('transaction.seq_transhistoryofchanges')
INSERT INTO transaction.transhistoryofchanges
  (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'D')      -- hapus; 'E' pada ganti donatur
```

| Kolom | Sumber |
|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` |
| `transactionid`, `transactionno` | header yang dikunci (B5.a / B5.d) |
| `userid` | `actor.upper()` dari `require_actor(user_id)` (user_id dari session BFF) |
| `processtime` | `datetime.now(timezone.utc)` |
| `changetype` | `'D'` (hapus) / `'E'` (ganti donatur) |

Setelah hapus, baris riwayat merujuk `transactionid` yang sudah tidak ada (tanpa FK) — itu disengaja sebagai jejak audit.
⚠ Kolom detail (donor lama/baru, nominal) **tidak** disimpan; riwayat 'E' tidak mencatat donor mana yang diganti.

<a id="cell-b5g"></a>
### B5.g · UPDATE donor di item — `:462-466`

```sql
-- sql("B5.g")
UPDATE transaction.accounttransactionitem SET donorid = $1 WHERE transactionitemid = $2
```

| Kolom | Nilai |
|---|---|
| `donorid` | `int(donor.donorid)` — hasil lookup `fund.donor` (B3) |
| kunci | `transactionitemid` = path param |

<a id="cell-b5h"></a>
### B5.h · UPDATE donor di header — `:467-472`

```sql
-- sql("B5.h")
UPDATE transaction.transaction
SET donorid = $1, donorno = $2, donorname = $3, updatedate = $4
WHERE transactionid = $5
```

| Kolom | Nilai |
|---|---|
| `donorid`/`donorno`/`donorname` | dari `fund.donor` baru |
| `updatedate` | `datetime.now()` (waktu lokal server, bukan UTC) |

⚠ R4: header `transaction.donorid` ikut berubah walau transaksi punya **beberapa** item kredit dengan donor berbeda; hanya satu item yang diganti.

<a id="cell-b6"></a>
## B6 · Baca: daftar, detail, kwitansi

> 🧭 Dari: [B1](#cell-b1) · Lanjut: [B8](#cell-b8)

**Daftar** (`list_transactions`, `:23-167`):

```sql
-- sql("B6.a")  hitung
SELECT CAST(COUNT(*) AS INTEGER) AS c
FROM transaction.accounttransactionitem ati
JOIN transaction.transactionitem d2 ON ati.transactionitemid = d2.transactionitemid
JOIN transaction.transaction a ON d2.transactionid = a.transactionid
LEFT JOIN fund.donor d ON ati.donorid = d.donorid
WHERE d2.mutationtype = 'C' AND a.transactioncode IN ('SD001','SD002')
  AND CAST(a.actualdate AS DATE) BETWEEN $1 AND $2
  [AND a.branchcode = $n] [AND d.donorno|d.donorname ILIKE $n] [AND d2.amount >= $n] [AND d2.amount <= $n] [AND a.description ILIKE $n]
-- sql("B6.b")  baris: SELECT a.transactionid, a.transactionno, actual_date, d.donorno, d.donorname, d2.amount,
--   a.description, a.branchcode, c.nama_cabang, fa_ch.accountname (channel), a.channelaccountno, fa_pr.accountname (produk),
--   a.authstatus, a.isposted, d2.transactionitemid
--   ... LEFT JOIN transaction.financialaccount fa_ch ON a.channelaccountno = fa_ch.accountno
--       LEFT JOIN transaction.financialaccount fa_pr ON ati.accountno = fa_pr.accountno
--       LEFT JOIN enterprise.cabang c ON a.branchcode = c.kode_cabang
--   ORDER BY a.actualdate DESC, a.transactionid DESC  LIMIT $x OFFSET $y
```

Cabang efektif: `scope_branch or (None if is_all_branch else branch_code)` (`:64`); `scope_branch` menang atas input client.
Satu baris = satu item kredit (`transactionitem` C), jadi transaksi multi-item muncul beberapa kali.
Tanggal tampil: `CAST(a.actualdate AS TEXT)[:10]` (ISO).

**Detail** (`get_detail`, `:280-354`): header (`transaction` ⟕ `financialaccount` ⟕ `enterprise.cabang`; kolom `authuser`, `authdate`, `journalno`, `referenceno`, `donorid/no/name`) + item kredit (`transactionitem` ⟕ `accounttransactionitem` ⟕ `financialaccount`), `amount` = jumlah item. `None` ⇒ 404.

**Kwitansi** (`get_receipt`, `:513-570`): memakai `get_detail` + `fund.donor` (alamat: `addressstreet, addresskelurahan, addresskecamatan, addresscity` digabung `CONCAT_WS(', ', NULLIF(..,''))`, dipecah per 50 karakter × 2 baris) + `transaction.parameterglobal` (`kode_parameter='COMPNAME'` → `nilai_parameter_string`) + `terbilang(total)`; waktu cetak `Asia/Jakarta`; `printed_by` = `user_id` BFF, `.upper()`.

<a id="cell-b7"></a>
## B7 · Export xlsx

> 🧭 Dari: [B1](#cell-b1) · Lanjut: [B8](#cell-b8)

Semua sel dibungkus `safe_cell(...)` (`app/shared/xlsx.py`) untuk menetralkan formula-injection.

**B7.a · Dropdown batch** (`list_hc_batches`, `export_service.py:24-45`)

```sql
SELECT batchid AS id, COALESCE(batchperioddesc, description, 'Batch') AS name,
       CAST(transactiondate AS DATE) AS batch_date
FROM transaction.humancapitalbatch
ORDER BY transactiondate DESC, batchid DESC
LIMIT 1000
```

Docstring menyebut tabel `fund.humancapitalbatch`; SQL sebenarnya `transaction.humancapitalbatch` (SQL yang benar).

**B7.b · Export HC batch** (`export_hc_batch`, `:51-133`; router `export_router.py:51-80`)

1. `SELECT batchid FROM transaction.humancapitalbatch WHERE batchid = CAST($1 AS INTEGER)` → tidak ada ⇒ `HTTPException(404, "Batch not found")` ⇒ router membungkus `err("NOT_FOUND", …)` (`export_router.py:75-76`).
2. Data dari view:

```sql
SELECT batch_id, batch_name, batch_date, donor_number, donor_name, product_code, product_name, donation_amount, donation_date
FROM dwh.v_export_penghimpunan_hc_batch
WHERE batch_id = CAST($1 AS INTEGER)
ORDER BY donation_date, donor_number
```

Isi view (`v_export_penghimpunan_hc_batch.sql`): `transaction.humancapitalbatchitem` ⟕ `humancapitalbatch` ⟕ `fund.donor`; `donor_number = COALESCE(d.donorno, CAST(hbi.donorid AS VARCHAR))`, `donor_name = COALESCE(d.donorname, hbi.name)`, **`product_code` dan `product_name` dikunci `''`**, `donation_amount = amountzakat + amountinfaq + amountanakasuh + amountanakyatim + amountqurban + amountwakaf` (COALESCE 0), `donation_date = CAST(COALESCE(hbi.smslog_time, hb.transactiondate) AS DATE)`.

Output: sheet "Donation List", 9 kolom (Batch ID … Donation Date), file `DonationList_BATCH_{batch_id:03d}.xlsx`.

**B7.c · Export date-range** (`export_website_new`, `:139-368`; router `:86-118`)

- `date_from > date_to` ⇒ `ValueError("date_from must be <= date_to")` ⇒ router **422** `VALIDATION_ERROR`. Tanggal tidak valid (`date.fromisoformat`) ⇒ `ValueError` juga ⇒ 422.
- Query tunggal: `transaction.transaction` ⋈ `transactionitem` ⋈ `accounttransactionitem` ⋈ `transaction.productaccount` (`pa.accountno = ati.accountno`) ⋈ `transaction.product` (`p.productid = pa.productid`) ⋈ `fund.donor` (`t.donorid`) ⟕ `fund.individualdonor` (`d.donorid`), `WHERE CAST(t.actualdate AS DATE) BETWEEN $1 AND $2`, `GROUP BY` donor, `ORDER BY d.donorno`.
- Pivot produk per `p.productcode`: ZIS `('0101','0103')`, Fitrah `'0102'`, Infaq `'02021'`, Anak Asuh `'02011'`, Anak Yatim `'02012'`, DPU `'02014'`, Wakaf `'0301'`, Qurban `('02013','0401')`; tiap produk menghasilkan SUM nominal + COUNT.
- Output: sheet "Donation Transactions", **15 kolom tetap + 16 kolom pivot = 31 kolom** (header list `:240-280`; docstring/komentar menyebut "32 kolom"/"14 tetap", tidak cocok dengan kode — ⚠ R6). File `DonorTransactionList_{from}_{to}.xlsx`.

> Filter yang **tidak ada** di query ini: `mutationtype`, `transactioncode`, `authstatus`/`isposted`, cabang. Artinya seluruh transaksi berdonor (termasuk non-donasi, transaksi belum diotorisasi, semua cabang) ikut dijumlahkan — ⚠ R5, R6.

<a id="cell-b8"></a>
## B8 · Hasil & error

> 🧭 Dari: B5–B7 · Lanjut: FE

Bentuk respons: `ok(data)` → `{data, meta}`; `err(code, message)` (`app.shared.response`). Export sukses = bytes `.xlsx` (bukan JSON).

| Kondisi | HTTP | Kode | Pesan (sumber) |
|---|---|---|---|
| DB tidak siap | 503 | `DB_UNAVAILABLE` | "Database not ready" |
| Di luar cabang / bukan donasi | 404 | (`not_found`) | "Transaksi tidak ditemukan" / "Item transaksi tidak ditemukan" |
| Identitas pelaku kosong | 400 | `VALIDATION_ERROR` | pesan `MissingIdentityError` |
| `ValueError` pada daftar (mis. `date.fromisoformat`) | 400 | `VALIDATION_ERROR` | `safe_error(e)` |
| Cabang pengguna tidak diketahui (hapus) | 403 | `HTTP_ERROR` | "Cabang pengguna tidak diketahui" |
| Transaksi terkunci (`authstatus<>'F'` / `isposted='T'`) | 409 | `HTTP_ERROR` | lihat B3 |
| Donatur baru tidak ada / tidak aktif / anonim / sama dengan lama | 404 / 422 | `HTTP_ERROR` | lihat B3 |
| `post-journal` | 501 | `NOT_IMPLEMENTED` | "Fitur post_journal belum diimplementasi" (`router:170-173`) |
| Batch export tidak ada | 404 | `NOT_FOUND` | "Batch not found" |
| `date_from > date_to` | 422 | `VALIDATION_ERROR` | "date_from must be <= date_to" |
| RBAC BFF | 403 | `MENU_DENIED` | dari `require_menu` |
| Lainnya | 500 | `INTERNAL_ERROR` | `safe_error(e)` |

Hasil sukses: hapus → `{"status":"deleted","transaction_id":N}`; ganti donatur → `{"transaction_item_id","transaction_id","donor_id"}`.

---

# Matriks skenario

| # | Skenario | Hasil | DB berubah |
|---|---|---|---|
| S1 | Daftar donasi rentang tanggal, user single-branch | Hanya cabang sendiri (`scope_branch` menang) | – |
| S2 | Hapus transaksi `authstatus='F'`, `isposted='F'`, donatur punya baris `donortotalfund` | 200 `deleted` | `transaction` D, `transactionitem` D, `accounttransactionitem` D, `donortotalfund` U (−), `transhistoryofchanges` I `'D'` |
| S3 | Hapus transaksi `authstatus='T'` atau `'P'` | 409 | – (rollback) |
| S4 | Hapus transaksi cabang lain (single) | 404 | – |
| S5 | Hapus oleh user `all` tanpa `scope_branch` | berjalan lintas cabang (`branch_filter=None`) | seperti S2 |
| S6 | Ganti donatur ke donor aktif, cabang sama, `authstatus='F'` | 200 | `accounttransactionitem` U, `transaction` U, `donortotalfund` U (±), `transhistoryofchanges` I `'E'` |
| S7 | Ganti ke donor nonaktif / anonim (id 1) / sama | 422 | – |
| S8 | Ganti donatur pada transaksi `'T'`/`'P'` | 409 | – |
| S9 | Posting jurnal | 501 `NOT_IMPLEMENTED` | – |
| S10 | Kwitansi transaksi donasi | JSON kwitansi; FE `window.print` | – |
| S11 | Export HC batch id tidak ada | 404 | – |
| S12 | Export date-range `from > to` | 422 | – |
| S13 | Export date-range valid | xlsx 31 kolom, semua cabang | – |

# Keterlacakan

| Langkah | Cell | file:baris | SQL |
|---|---|---|---|
| Rute list/detail/hapus/ganti/kwitansi | B1 | `bff-api/app/modules/fundraising/donation_confirm.py:34-211` | – |
| Router api-python | B1/B3 | `api-python/app/modules/fundraising/donation_confirm_router.py:32-196` | – |
| Guard `in_scope` | B3 | `api-python/app/modules/distribution/scope_guard.py:107-113` | – |
| Daftar | B6 | `donation_confirm_service.py:23-167` | B6.a, B6.b |
| Hapus | B4/B5 | `donation_confirm_service.py:172-275` | B5.a, B5.b, B5.c, B5.e, B5.f |
| `donortotalfund` | B5.c | `donation_confirm_service.py:359-382` | B5.c1, B5.c2 |
| Ganti donatur | B4/B5 | `donation_confirm_service.py:385-491` | B5.d, B5.g, B5.h, B5.c, B5.f |
| Detail | B6 | `donation_confirm_service.py:280-354` | – |
| Kwitansi | B6 | `donation_confirm_service.py:513-570` | – |
| Post jurnal | B8 | `donation_confirm_service.py:496-501`, `router:159-175` | – |
| Export batch | B7 | `export_service.py:24-133`, `export_router.py:32-80` | B7.a, B7.b |
| Export date-range | B7 | `export_service.py:139-368`, `export_router.py:86-118` | B7.c |
| View DWH | B7 | `infra/db/migrations/dwh/v_export_penghimpunan_hc_batch.sql` | – |
| BFF export | B1 | `bff-api/app/modules/fundraising/export.py:21-118` | – |
| Seed hak akses | A1 | `infra/db/migrations/seed/menu-fundraising-donation-confirm.sql`, `seed-menu-export-penghimpunan-website.sql` | – |
| E2E | – | `testing/api-e2e/e2e-fund-donor-extras.sh:42-50` (detail, receipt, scope, ganti donatur) | – |

# Catatan review

- **⚠ R1 — `authstatus` donasi aktual 'T', alur baru 'P', layar mengunci hanya 'F'.** Guard hapus/ganti donatur hanya menerima `authstatus='F'` (`donation_confirm_service.py:229,430`); skema list menyebut `'F' or 'T'` (`donation_confirm_schema.py:19`). Alur finance fund_collection baru menyisipkan `authstatus='P'` ([../finance/01-fund-collection.md](../finance/01-fund-collection.md)), jadi transaksi baru dan yang sudah diotorisasi (`'T'`) **keduanya terkunci** dan tombol Hapus/Ganti donatur tidak pernah muncul untuk mereka. Agregat baca-saja di `mziss_laz` (dev): 109.080 transaksi `SD001/SD002`, seluruhnya `authstatus='T'`; tidak ada `'F'` atau `'P'`. Jadi fitur hapus/ganti donatur praktis tak terjangkau oleh data yang ada.
- **⚠ R2 — Dropdown/hapus tanpa pemulihan `donortotalfund` konsisten.** `_shift_donor_total` hanya mengubah baris yang sudah ada (docstring "D6"). Bila donor belum punya baris `donortotalfund` (tabel ini hanya ditulis oleh `transaction_history/delete.py` dan `zis_multi_bank/commit.py` menurut grep), pengurangan/penambahan hilang diam-diam sehingga total donor bisa menyimpang dari transaksi. Layar ini juga **tidak menambah** total saat transaksi dibuat (modul pembuat yang menentukan); jadi hapus di sini dapat mengurangi total yang tidak pernah ditambah.
- **⚠ R3 — Hapus tidak membersihkan tabel lain.** B5.e hanya menghapus tiga tabel. Jika ada tabel yang merujuk `transactionid` (mis. relasi batch upload, `transhistoryofchanges` lama, jurnal) tidak ada FK/ cascade yang diverifikasi di dokumen ini; guard `isposted<>'T'` dimaksudkan mencegah jurnal yatim. Tidak diverifikasi lewat `pg_constraint`.
- **⚠ R4 — Header `transaction.donorid` mengikuti satu item.** `update_donor` meng-update header (B5.h) berdasarkan satu item; pada transaksi dengan beberapa item kredit berbeda donor, header menunjukkan donor item yang terakhir diganti.
- **⚠ R5 — Export date-range & dropdown batch tanpa cakupan cabang.** BFF `export.py` tidak memanggil `branch_scope`, dan query B7.c tidak memfilter cabang. User single-branch dengan menu export `view` mengunduh data donor seluruh cabang (termasuk alamat, telepon, email). Seed memberi `view` ke ADM/PHP/SPVPHP.
- **⚠ R6 — Export date-range tanpa diskriminator donasi/otorisasi, dan 31 vs 32 kolom.** Query B7.c menjumlah semua `transactionitem` berdonor tanpa `mutationtype='C'`, `transactioncode IN ('SD001','SD002')` atau `authstatus`; item debit (sisi kas) bisa ikut terhitung dan `COUNT(CASE …)` menghitung baris item, bukan transaksi. Komentar/docstring menyebut 32 kolom (14 tetap + 16), kode menghasilkan 31 (15 + 16) — dokumentasi tidak cocok dengan kode.
- **⚠ R7 — Posting jurnal: RBAC tidak selaras.** Seed menaruh aksi `tambah` ("post jurnal, SPVPHP saja"), tetapi BFF memakai `require_menu(_MENU, action='edit')` (`donation_confirm.py:122`); PHP (punya `edit`) lolos guard BFF, hanya gagal 501 karena placeholder. FE menampilkan tombol dengan `canAdd` (572), jadi hanya SPVPHP melihatnya. Saat diimplementasi, selaraskan ke `tambah`.
- **⚠ R8 — Pencarian dengan `search_category` kosong/0 tetap menambah param.** Di `list_transactions` (`:70-79`) parameter `$n` ditambahkan **sebelum** cek kategori; bila `search_text` diisi tetapi `search_category` bukan 1/2, parameter terpasang tanpa `WHERE` yang memakainya, sehingga asyncpg melaporkan "could not determine data type"/jumlah parameter berlebih → 500. Hanya dibaca dari kode, **tidak dijalankan**.
- **⚠ R9 — Cakupan cabang bukan dari role.** Komentar seed ("PHP own-branch", "SPVPHP all") tidak diwujudkan oleh role; yang berlaku `branch_access` session. Tidak ada cek role SPVFUND lagi (docstring `:192`).
- **⚠ R10 — Perbandingan cabang tak seragam.** List memakai `a.branchcode = $n` (tanpa `TRIM`), detail/hapus/ganti memakai `TRIM(t.branchcode) = $2`. Bila `branchcode` ber-padding spasi, baris bisa tampil di daftar tetapi detail/hapus 404 atau sebaliknya.
- **⚠ R11 — Riwayat tidak menyimpan detail perubahan.** `transhistoryofchanges` hanya `historyid, transactionid, transactionno, userid, processtime, changetype`; donor lama/baru tidak tercatat. Tidak ada `audit_log` di BFF untuk aksi ini (berbeda dengan modul parameter).
- **⚠ R12 — `updatedate` memakai waktu lokal, riwayat memakai UTC.** `datetime.now()` vs `datetime.now(timezone.utc)` dalam transaksi yang sama (`:471`, `:485`).
- **⚠ R13 — View HC batch: produk kosong & jumlah gabungan.** `product_code`/`product_name` selalu `''` dan `donation_amount` = jumlah 6 kolom; kolom lain di `humancapitalbatchitem` (bila ada) tidak ikut. Komentar view menyebut dipakai "report-api"; kode memakai api-python (`export_service.py:64`). Batch tanpa item menghasilkan sheet berisi header saja (bukan 404).
- **⚠ R14 — Export dimuat penuh ke memori.** BFF dan api-python membangun seluruh workbook di memori (`io.BytesIO`), tanpa batas baris. Rentang tanggal besar berisiko memori/waktu.
- **Catatan ADR.** ADR 0002 hanya mengatur master Fund (donor/AM/target); transaksi donasi tidak lewat otorisasi, konsisten dengan dokumen ini.
