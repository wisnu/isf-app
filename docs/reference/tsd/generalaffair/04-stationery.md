# TSD General Affair — Inventaris ATK / Stationery (Satuan · Master ATK · Penerimaan · Retur · Pemakaian · Hilang/Rusak · Stock Opname)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul General Affair · review DB & alur proses |
| Fungsi | Master satuan & barang ATK (global) + stok per cabang, lima transaksi mutasi stok (R/T/U/D/S), laporan — **direct write teraudit**, tanpa maker-checker, tanpa jurnal GL |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | Parameter: `generalaffair.parameter.stationery-unit`, `generalaffair.parameter.stationery-item`. Transaksi: `generalaffair.stationery.{receipt,return,usage,disposal,stock-opname}`. Laporan: `generalaffair.report.stationery-{receipt,return,usage,disposal,recap}` |
| entity_type | **Tidak ada** — tidak terdaftar di registry otorisasi (docstring `service.py:1-17`: "Direct write teraudit — tanpa otorisasi, tanpa posting GL") |
| Kode transaksi | `personalia.transaction.transactiontype = 'I'`; jenis lewat `inventorytransaction.invtranstype` ∈ `R` Penerimaan · `T` Retur · `U` Pemakaian · `D` Hilang/Rusak · `S` Stock Opname |
| Tabel utama | `personalia.inventoryunit`, `inventory` (`invtype='N'`), `inventorystock`, `transaction`, `transactionitem`, `inventorytransaction`, `inventorytransactionitem`; penomor `personalia.custom_idgen` |
| File acuan FE | `web-vue/src/modules/generalaffair/routes.ts:123-195`; `views/stationery/*.vue` (pembungkus 7 baris + `StationeryUnitListView`, `StationeryItemListView`, `StationeryRecapReportView`); `components/stationery/{StationeryTransactionPage,StationeryTxReportPage}.vue`, `components/stationery/stationery.ts` |
| File acuan BFF | `bff-api/app/modules/generalaffair/stationery.py` |
| File acuan api-python | `api-python/app/modules/generalaffair/stationery/{router,schema,service}.py`; `app/shared/actor.py`; `app/shared/scope.py` |
| File acuan report-api | `report-api/app/modules/generalaffair/stationery/{router,service,export}.py` (view `dwh.v_ga_atk_{receipt,return,usage,disposal,mutation}`) |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Struktur & notasi mengikuti
> [`../finance/README.md` §4](../finance/README.md#cara-membaca). Tanpa otorisasi → **Cell B4 = "Transaksi DB & urutan tulis"**;
> sub-cell B5.x dibagi per kelompok tabel.

Ringkasan:

1. **Master global, stok per cabang.** `inventory` (ATK) dan `inventoryunit` tidak punya kolom cabang; stok ada di `inventorystock (invid, branchcode, qty)`.
2. **Lima transaksi satu mesin.** Semua memakai `create_transaction(tx_type, …)` yang diparameterisasi `TX_KINDS` (arah `in` / `out` / `set`). Satu transaksi = 1 `transaction` + 1 `inventorytransaction` + N (`transactionitem` + `inventorytransactionitem`) + N `UPDATE inventorystock`.
3. **Atomik & anti-deadlock.** Satu `conn.transaction()`; baris stok dikunci `FOR UPDATE` terurut `invid ASC`; stok tidak boleh negatif (`INSUFFICIENT_STOCK`).
4. **Stock Opname menetapkan stok absolut** (`qty` = hasil hitung fisik) dan menyimpan `qtybefore`; opname **immutable**; transaksi lain bertanggal ≤ opname terakhir cabang **tidak bisa diedit**, dan transaksi baru bertanggal **sebelum** opname terakhir ditolak.
5. **Edit (PUT)** untuk R/T/U/D: hapus semua item lama → balik efek stok → terapkan item baru → UPDATE stok bersih (net).
6. **Tidak ada hapus transaksi** dan tidak ada hapus master (hanya aktif/nonaktif satuan).
7. Identitas (`inputuser`/`edituser`) dan `branch_code` selalu dari session (BFF) dan diwajibkan di service (`require_actor`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route + meta.menu_key"]
        A2["A2 Unit/Item list · StationeryTransactionPage"]
        A3["A3 Lookup satuan · ATK+stok · cabang"]
        A4["A4 Simpan (POST/PUT/PATCH)"]
        A5["A5 List · detail · edit"]
        A6["A6 Laporan Tampilkan/Export"]
    end
    subgraph BFF["BFF · bff-api  stationery.py"]
        B1["B1 require_menu(key, action) · _tx_gate<br/>session_json(identity, force_branch) · whitelist _pick · _audit"]
    end
    subgraph API["api-python  generalaffair/stationery"]
        B2["B2 UnitBody · ItemBody · TxBody/TxItem"]
        B3["B3 _validate_body · opname lock · stok cukup"]
        B4["B4 conn.transaction() + advisory lock + FOR UPDATE"]
        B5["B5 Tulis: inventoryunit · inventory · inventorystock · custom_idgen · transaction · inventorytransaction · transactionitem · inventorytransactionitem"]
    end
    subgraph RPT["report-api"]
        R["B7 SELECT dwh.v_ga_atk_*"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        T[("tabel personalia.*")]
        AU[("isf_auth.audit_log")]
    end
    A1 --> A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> B5 --> T
    B1 -. audit .-> AU
    A2 --> A5 -. GET .-> B1
    A2 --> A6 -. GET .-> R --> T
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload & error) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | List, detail, edit transaksi | FE | A1 | B1 |
| [A6](#cell-a6) | Laporan | FE | A1 | B1 → B7 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Tulis tabel (B5.1–B5.9) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Query baca & laporan | Referensi | A5, A6 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` | Baris |
|---|---|---|---|---|
| `/generalaffair/parameter/stationery-unit` | `generalaffair-stationery-unit` | `StationeryUnitListView.vue` | `generalaffair.parameter.stationery-unit` | `routes.ts:124-129` |
| `/generalaffair/parameter/stationery-item` | `generalaffair-stationery-item` | `StationeryItemListView.vue` | `generalaffair.parameter.stationery-item` | `:130-135` |
| `/generalaffair/stationery/receipt` | `generalaffair-stationery-receipt` | `StationeryReceiptView` → `<StationeryTransactionPage tx-type="receipts">` | `generalaffair.stationery.receipt` | `:136-141` |
| `/generalaffair/stationery/return` | `…-return` | `StationeryReturnView` (`returns`) | `…stationery.return` | `:142-147` |
| `/generalaffair/stationery/usage` | `…-usage` | `StationeryUsageView` (`usages`) | `…stationery.usage` | `:148-153` |
| `/generalaffair/stationery/disposal` | `…-disposal` | `StationeryDisposalView` (`disposals`) | `…stationery.disposal` | `:154-159` |
| `/generalaffair/stationery/stock-opname` | `…-stock-opname` | `StationeryStockOpnameView` (`stock-opnames`) | `…stationery.stock-opname` | `:160-165` |
| `/generalaffair/report/stationery-{receipt,return,usage,disposal}` | `generalaffair-report-stationery-*` | `Stationery*ReportView` → `<StationeryTxReportPage kind="…">` | `generalaffair.report.stationery-*` | `:166-189` |
| `/generalaffair/report/stationery-recap` | `generalaffair-report-stationery-recap` | `StationeryRecapReportView.vue` | `generalaffair.report.stationery-recap` | `:190-195` |

Menu key terdaftar di `shared/constants/menu-keys.ts:150-161`; sidebar `modules/generalaffair/menu.ts:20-21,43-51,62-66`. Route ATK memiliki `meta.title` tetapi tidak `meta.domain`.

Gating aksi per tombol (`usePermission(menuKey)` → `auth.menuActions[key]`): **Tambah** `v-if="canAdd"` (`StationeryTransactionPage.vue:251`), **Edit** hanya bila `detail.editable && !cfg.isOpname && canEdit` (`:378`); Unit/Item: `canAdd` (Tambah), `canEdit` (Ubah + toggle status). Tidak ada tombol hapus (ikon `Trash2` diimpor, tidak dipakai untuk aksi hapus).
Konfigurasi per jenis transaksi: `TX_CONFIG` (`components/stationery/stationery.ts:65-107`) — `menuKey`, judul, label qty, `isOpname`, `isReceipt`, `outgoing`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**A2.1 Satuan** (`StationeryUnitListView.vue`, modal; `save` `:95-118`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Satuan | `form.inv_unit_code` | string | ya | trim; kosong → "Kode dan nama satuan wajib diisi" | `Input` |
| Nama Satuan | `form.inv_unit_name` | string | ya | idem | `Input` |
| (filter) Status | `statusFilter` (`A`/`N`/`all`, default `all`) | select | – | – | `Select` |

Tombol toggle aktif/nonaktif per baris (`toggleStatus`, `:122-134`). Tanpa `maxlength` (batas DB: kode 10, nama 30).

**A2.2 Master ATK** (`StationeryItemListView.vue`, modal; `save` `:126-151`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode ATK | `form.inv_code` | string | ya | trim; "Kode dan nama ATK wajib diisi" | `Input` |
| Satuan | `form.inv_unit_id` | number | ya | "Satuan wajib dipilih" | `SearchSelect` (opsi dari lookup satuan) |
| Nama ATK | `form.inv_name` | string | ya | trim | `Input` |
| (filter) Cabang | `branchFilter` | string | – | tampil hanya bila `auth.user.branch_access === 'all'` | `BranchSelect` |

Kolom daftar: kode, nama, satuan, `stock_qty`, `branch_code || 'Semua'`.

**A2.3 Form transaksi** (`StationeryTransactionPage.vue`, satu komponen untuk 5 jenis)

| Label | v-model | Tipe | Wajib | Validasi FE (`submitForm :184-…`) | Komponen |
|---|---|---|---|---|---|
| Tanggal transaksi | `form.transaction_date` | ISO (default hari ini, `toIsoDate`) | ya | "Tanggal transaksi wajib diisi" | `DateField` |
| No. PO / Invoice | `form.po_number` | string | tidak | hanya jenis `receipts` | `Input` |
| Penerima | `form.receive_by` | string | ya (`receipts`) | "Penerima wajib diisi" | `Input` |
| Keterangan | `form.description` | string | tidak | – | `Input` |
| Item[] → ATK | `items[i].inv_id` | number | ya | `validateTxItems`: "Baris n: pilih ATK terlebih dahulu" | `SearchSelect` (label `kode — nama (stok: n unit)`) |
| Item[] → Qty | `items[i].qty` | string→number | ya | `parseQty` (koma→titik, hingga); `> 0` (opname `≥ 0`) | `Input` |
| Item[] → Keterangan | `items[i].description` | string | tidak | – | `Input` |

`validateTxItems` (`stationery.ts:130-…`): minimal 1 item; ATK tidak boleh duplikat; qty valid; pesan per baris. Validasi stok cukup hanya petunjuk — server otoritatif.
Nomor transaksi **tidak diinput** (dibangkitkan server, [B5.5](#cell-b5-5)).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan FE | Menu check BFF |
|---|---|---|---|---|
| `GET /api/generalaffair/stationery/items/lookup` | saat modal tambah/edit transaksi dibuka (`loadLookup`) & saat laporan dimuat | opsi ATK + `stock_qty` **cabang efektif user** | `StationeryTransactionPage.vue:141-150`, `StationeryTxReportPage.vue:128-132` | hanya login (`stationery.py:289-301`) |
| `GET /api/generalaffair/stationery/units/lookup` | saat form Master ATK dibuka (`loadUnits`) | opsi satuan aktif | `StationeryItemListView.vue:91-` | hanya login (`:207-212`) |
| `GET /api/generalaffair/stationery/branches/lookup` | mount (hanya user `branch_access='all'`) | opsi `BranchSelect` filter | `BranchSelect` (endpoint prop) | `require_any_menu(semua menu ATK, view)` (`:196-204`) → proxy `GET /api/generalaffair/assets/lookup/branches` |
| `GET /api/generalaffair/stationery/{tx_type}/{id}` | klik ikon detail (`openDetail`) | isi modal detail & prefilled edit; field `editable`/`not_editable_reason` | `StationeryTransactionPage.vue:93-117` | `view` per jenis |

Catatan: `items/lookup` dipanggil tanpa parameter `branch` ⇒ BFF `_concrete_branch` memutuskan cabang (single: `primary_branch`; all-access: `primary_branch` atau `'001'`).

<a id="cell-a4"></a>
### Cell A4 · Simpan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
# StationeryTransactionPage.vue:184-…  submitForm
if not transaction_date: formError = 'Tanggal transaksi wajib diisi'; return
if isReceipt and not receive_by.trim(): formError = 'Penerima wajib diisi'; return
if (err := validateTxItems(items, isOpname)): formError = err; return
payload = {transaction_date, description: trim or None,
           items: [{inv_id, qty: Number(qty.replace(',', '.')), description: trim or None}]}
if isReceipt: payload.po_number = trim or None; payload.receive_by = trim
formLoading = True
try:
    if create: await api.post(f'/api/generalaffair/stationery/{txType}', payload); toast.success(f'{title} berhasil disimpan')
    else:      await api.put(f'/api/generalaffair/stationery/{txType}/{editId}', payload); toast.success(f'{title} berhasil diperbarui')
    formOpen = False; await loadData()
except ApiError as e: formError = e.message or 'Gagal menyimpan transaksi'; toast.error(formError)
finally: formLoading = False
```

```json
// POST /api/generalaffair/stationery/receipts
{ "transaction_date": "2026-12-07", "description": "Pembelian bulanan", "po_number": "PO-0012",
  "receive_by": "Andi",
  "items": [ { "inv_id": 12, "qty": 10, "description": null }, { "inv_id": 15, "qty": 2.5, "description": "dus" } ] }
// POST …/usages | returns | disposals | stock-opnames  → tanpa po_number/receive_by
// Stock opname: qty = jumlah FISIK hasil hitung (≥ 0)
// Satuan: POST /units {"inv_unit_code":"PCS","inv_unit_name":"Pieces"} · PATCH /units/{id}/status {"status":"N"}
// Master ATK: POST /items {"inv_code":"BLPN","inv_name":"Bolpoin Hitam","inv_unit_id":3}
```

| Kondisi | Penanganan FE |
|---|---|
| 200/201 | toast sukses, tutup modal, `loadData()` |
| 401 | redirect login |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `formError` + toast |
| 404 `NOT_FOUND` (tx/ATK/satuan) | idem |
| 409 `OPNAME_LOCKED` / `DUPLICATE_CODE` / `IN_USE` / `IMMUTABLE` | pesan server ditampilkan di modal |
| 422 `VALIDATION_ERROR` / `INSUFFICIENT_STOCK` | idem ("Stok BLPN tidak mencukupi (tersedia 3, dibutuhkan 5)") |

<a id="cell-a5"></a>
### Cell A5 · List, detail, edit transaksi

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

- `loadData` (`StationeryTransactionPage.vue:60-82`): `GET /stationery/{txType}` dengan `page`, `page_size` (25), `search`, `date_from`, `date_to`, `branch` (hanya all-access). Filter berubah → `page=1`. Paginasi di atas tabel; tanggal via `dmy()`.
- Detail (modal): item, `qty_before` (opname), tombol **Ubah** muncul bila `editable`; bila tidak, ditampilkan `not_editable_reason`.
- Edit: `openEdit(src)` (`:164-180`) mengisi form dari detail; `PUT /stationery/{txType}/{id}`. Opname tidak punya tombol ubah.
- Tidak ada aksi hapus transaksi.

<a id="cell-a6"></a>
### Cell A6 · Laporan

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

`StationeryTxReportPage.vue` (empat laporan transaksi) dan `StationeryRecapReportView.vue` (rekap): filter periode (`DateField`), ATK (`inv_id`) / pencarian, cabang. **Tidak auto-load**: data hanya dimuat saat tombol Tampilkan (`show()`), Export aktif bila `hasData` (`:disabled="!hasData || exporting"`) lalu `api.downloadBlob('…/export.xlsx', 'laporan-atk-{kind}.xlsx')`. Laporan read-only (tidak menulis DB) — lihat [B7](#cell-b7).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/generalaffair/stationery.py` (prefix `/api/generalaffair`, basis api-python `/api/generalaffair/stationery`). Semua route memakai `require_menu(key, action=…)` eksplisit; lookup = login saja.

| Method + path BFF | Menu key | Aksi | Cabang | Yang ditimpa / disaring BFF | Baris |
|---|---|---|---|---|---|
| `GET /stationery/units` | `…parameter.stationery-unit` | view | – | default `status='A'` (FE kirim `all`) | `:181-193` |
| `GET /stationery/units/lookup` | – (login) | – | – | – | `:207-212` |
| `POST /stationery/units` | idem | tambah | – | whitelist `inv_unit_code, inv_unit_name`; `inputuser = session user` | `:215-228` |
| `PUT /stationery/units/{id}` | idem | edit | – | whitelist; `edituser = session user` | `:230-244` |
| `PATCH /stationery/units/{id}/status` | idem | edit | – | `status ∈ {A,N}` else 422; `edituser` | `:247-268` |
| `GET /stationery/items` | `…parameter.stationery-item` | view | `_branch_filter` | – | `:271-286` |
| `GET /stationery/items/lookup` | – (login) | – | `_concrete_branch` | – | `:289-301` |
| `GET /stationery/items/{id}` | idem | view | `_branch_filter` + `branch_scope` | – | `:304-315` |
| `POST /stationery/items` | idem | tambah | `session_json(identity=('inputuser',), force_branch=True)` → `branch_code` | whitelist `inv_code, inv_name, inv_unit_id` | `:318-336` |
| `PUT /stationery/items/{id}` | idem | edit | `params=branch_scope(request)` | whitelist; `edituser` | `:338-358` |
| `GET /stationery/{tx_type}` | `_TX_MENU[tx_type]` (`_tx_gate('view')`) | view | `_branch_filter`; `_validate_range` | tx_type tak dikenal → 404 | `:361-384` |
| `GET /stationery/{tx_type}/{id}` | idem | view | `branch_scope` | – | `:387-396` |
| `POST /stationery/{tx_type}` | idem | tambah | `force_branch=True` | `_tx_body` whitelist (`transaction_date, description[, po_number, receive_by], items[inv_id, qty, description]`); maks 500 item (422) | `:399-422` |
| `PUT /stationery/{tx_type}/{id}` | idem | edit | `branch_scope` | whitelist; `edituser` | `:425-453` |
| `GET /report/stationery-{receipt,return,usage,disposal,recap}` (+`/export.xlsx`) | `generalaffair.report.stationery-*` | view | `_branch_filter` | `_validate_range` | `:456-519` |

```python
# stationery.py:92-114
def _branch_filter(request, branch):               # list/laporan/export
    all_req = branch in ('', None) or branch.upper() == 'ALL'
    if session.branch_access == 'all': return None if all_req else branch
    if branch.upper() == 'ALL': raise 403 BRANCH_DENIED "Akses 'semua cabang' tidak diizinkan"
    return resolve_branch(request, branch or None)                  # single: terkunci primary_branch; cabang lain → 403
def _concrete_branch(request, branch):             # lookup stok
    ... return resolve_branch(request, branch or None)              # all-access tanpa pilihan → primary_branch atau '001'
```

`session_json(..., force_branch=True)` → `resolve_branch` (`session_ctx.py:56-79`): single = `primary_branch` (cabang lain → 403 `BRANCH_DENIED`); all-access = cabang yang dikirim, atau `primary_branch`, atau `'001'`. FE tidak mengirim `branch_code` ⇒ transaksi/ATK baru selalu di `primary_branch` user.
Audit (`_audit`, `:81-89`, best-effort ke `isf_auth.audit_log`): `ga_stationery_unit_{created,updated,status}`, `ga_stationery_item_{created,updated}`, `ga_stationery_tx_{created,updated}` (`payload`: id, `tx_type`, `branch_code`, `item_count` — tanpa isi body).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`api-python/.../stationery/schema.py`. Semua body mewarisi `_ActorMixin` (`inputuser`, `edituser`, `user_id`, `inputer_id` — masing-masing `max_length=50`; `branch_code` `max_length=10`; di-strip). Aktor create = `inputuser or user_id or inputer_id`; update = `edituser or user_id or inputer_id`.

**UnitBody** (`:43-50`) / **UnitStatusBody** (`:53-54`)

| Field | Tipe | Wajib | Constraint | Kolom DB |
|---|---|---|---|---|
| `inv_unit_code` | str | ya | `1..10`, strip | `inventoryunit.invunitcode` varchar(10) |
| `inv_unit_name` | str | ya | `1..30`, strip | `invunitname` varchar(30) |
| `status` (status body) | `Literal["A","N"]` | ya | – | `status` varchar(1), default `'A'` |

**ItemBody** (`:60-69`)

| Field | Tipe | Wajib | Constraint | Kolom DB |
|---|---|---|---|---|
| `inv_code` | str | ya | `1..10`, strip + **UPPER** | `inventory.invcode` varchar(10) |
| `inv_name` | str | ya | `1..100`, strip + **UPPER** | `invname` varchar(100) |
| `inv_unit_id` | int | ya | `> 0` | `invunitid` integer |

**TxItem** (`:77-87`) / **TxBody** (`:90-108`)

| Field | Tipe | Wajib | Constraint | Kolom DB |
|---|---|---|---|---|
| `items[].inv_id` | int | ya | `> 0` | `inventorytransactionitem.invid` integer |
| `items[].qty` | Decimal | ya | finite; `max_digits=14, decimal_places=2` | `qty` **numeric(10,2)** |
| `items[].description` | str? | tidak | `max_length=200`, kosong→None | `transactionitem.description` varchar(200) |
| `transaction_date` | date | ya | ISO | `transaction.transactiondate` timestamp |
| `description` | str? | tidak | `max_length=200` | `transaction.description` varchar(200) |
| `po_number` | str? | tidak | `max_length=50` | `inventorytransaction.ponumber` varchar(50) |
| `receive_by` | str? | wajib utk `R` (di service) | `max_length=100` | `receiveby` varchar(100) |
| `items` | list[TxItem] | ya | `min 1, max 500`; `inv_id` tidak boleh duplikat (model_validator) | – |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.py:216-231 (create) — pola sama semua endpoint tulis
if not await ping(): return 503 DB_UNAVAILABLE
try:
    actor = require_actor(body.create_actor_raw(), 'inputuser')      # kosong → MissingIdentityError → 400 VALIDATION_ERROR
    return ok(await service.create_transaction(tx_type, body, actor=actor, branch=body.branch_code or ''))
except StationeryError as e:      return JSONResponse(e.status, err(e.code, e.message))
except MissingIdentityError as e: return 400 …
# (exception lain tidak ditangkap router → handler global FastAPI/app.main)

# service.py:587-604 _validate_body(kind, body)
if not body.items:                          tolak(422, 'VALIDATION_ERROR', 'Item transaksi tidak boleh kosong')
for it in items:
    if it.inv_id in seen:                   tolak(422, …, 'Barang tidak boleh duplikat dalam satu transaksi')
    if not q.is_finite():                   tolak(422, …, 'Jumlah tidak valid')
    if kind.direction == 'set':  if q < 0:  tolak(422, …, 'Jumlah fisik stock opname tidak boleh negatif')
    elif q <= 0:                            tolak(422, …, 'Jumlah harus lebih besar dari 0')
if kind.trans_type == 'R' and not receive_by.strip(): tolak(422, …, 'Penerima wajib diisi')
if tx_type not in TX_KINDS:                 tolak(404, 'NOT_FOUND', 'Jenis transaksi tidak dikenal')     # get_kind :87-92
if not branch:                              tolak(422, …, 'Cabang wajib diisi')                            # _need_branch :138-142
```

```sql
-- B3.a  _load_atk  :570-584  semua inv_id harus ATK (invtype='N')  → 422 'ATK tidak ditemukan: <ids>'
SELECT invid, invcode, invname FROM personalia.inventory WHERE invtype = 'N' AND invid = ANY($1);

-- B3.b  _last_opname_date  :611-620  (tanggal opname terakhir cabang)
SELECT CAST(MAX(t.transactiondate) AS DATE)
FROM personalia.transaction t JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
WHERE t.transactiontype = 'I' AND it.invtranstype = 'S' AND t.branchcode = $1;
```

```python
# Aturan tanggal vs Stock Opname terakhir (service.py:631-659)
def _create_block_reason(kind, tx_date, last_opname):     # create (semua jenis, termasuk opname baru)
    if last_opname is not None and tx_date < last_opname:  # hari yang sama DIIZINKAN
        return '… tidak dapat dibuat karena sebelum Stock Opname terakhir tanggal …'      → 409 OPNAME_LOCKED
def _edit_block_reason(kind, tx_date, last_opname):       # PUT; diperiksa untuk tanggal LAMA dan BARU
    if kind.direction == 'set':                    return 'Stock Opname tidak dapat diubah — …'   → 409 IMMUTABLE
    if last_opname is not None and tx_date <= last_opname:   return '… sudah dilewati Stock Opname tanggal …'   → 409 OPNAME_LOCKED
# Stok tidak boleh negatif (service.py:776-785): new = cur + delta; if new < 0: 422 INSUFFICIENT_STOCK
#   'Stok {kode} tidak mencukupi (tersedia X, dibutuhkan Y)'
```

Validasi satuan/ATK: duplikat didefinisikan sebagai **kombinasi kode+nama** (case/trim-insensitive) — `_unit_code_taken` (`:221-235`), `_item_code_taken` (`:423-437`) → 409 `DUPLICATE_CODE`; satuan harus ada & aktif untuk ATK (`_require_active_unit` `:440-445` → 422 "Satuan tidak ditemukan"/"Satuan tidak aktif"); menonaktifkan satuan yang dipakai ATK → 409 `IN_USE` (`:295-302`).

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Tanpa otorisasi (bandingkan [../finance/00-authorization.md](../finance/00-authorization.md#cell-b3)). Satu `async with _db.transaction() as conn:` per operasi; rollback otomatis.

```python
# create_transaction  service.py:758-830   (urutan lock tetap: advisory stok → row lock invid ASC → txno → seq transaksi; komentar :555-560)
kind = get_kind(tx_type); actor = require_actor(...); branch = _need_branch(branch); _validate_body(kind, body)
async with transaction() as conn:
    atk    = _load_atk(conn, inv_ids)                       # B3.a
    stocks = _lock_stocks(conn, inv_ids, branch)            # B5.1: ① buat baris stok yang belum ada (terurut) ② FOR UPDATE terurut invid ASC
    if (reason := _create_block_reason(kind, tx_date, _last_opname_date(conn, branch))): tolak(409, 'OPNAME_LOCKED', reason)   # dicek SETELAH lock
    for it in items:
        cur = stocks[it.inv_id].qty;  qty_before[it.inv_id] = cur
        new = it.qty if kind.direction == 'set' else cur + _delta(kind, it.qty)       # in:+qty, out:-qty
        if new < 0: tolak(422, 'INSUFFICIENT_STOCK', …)
    tx_no = _next_transaction_no(conn, branch)              # B5.5
    tx_id = _next_seq_id(conn, LOCK_TRANSACTION, 'personalia.seq_transaction', …)    # B5.2
    sql("B5.3a")  # INSERT transaction
    sql("B5.4")   # INSERT inventorytransaction
    for it in items: item_id = nextval; sql("B5.6a"); sql("B5.7a")                    # transactionitem + inventorytransactionitem
    for inv_id in sorted(new_qty): sql("B5.8")              # UPDATE inventorystock
# commit; lalu get_transaction() di luar transaksi untuk respons
```

```python
# update_transaction  service.py:971-1063 (hanya R/T/U/D)
async with transaction() as conn:
    header = _fetch_header(conn, kind, tx_id, scope_branch, lock=True)    # SELECT … FOR UPDATE OF t; cocok invtranstype & scope cabang → else 404
    if kind.direction == 'set': tolak(409, 'IMMUTABLE', …)
    _validate_body(kind, body); branch = header.branch_code               # cabang dari DB, bukan body
    old_items = SELECT _ITEMS_SQL;  stocks = _lock_stocks(conn, old_ids | new_ids, branch)
    for d in (old_date, new_date): if _edit_block_reason(kind, d, last_opname): tolak(409, 'OPNAME_LOCKED', …)
    net[inv] = Σ(-delta(item lama)) + Σ(delta(item baru)); final = cur + net; if final < 0: tolak(422, 'INSUFFICIENT_STOCK', …)
    sql("B5.9a")  # DELETE inventorytransactionitem (item lama)
    sql("B5.9b")  # DELETE transactionitem (item lama)
    sql("B5.3b")  # UPDATE transaction (tanggal, editdate, edituser, description)
    if kind.trans_type == 'R': sql("B5.4b")      # UPDATE inventorytransaction (po/penerima)
    INSERT item baru (B5.6a, B5.7a) ;  for inv in sorted(final): if net[inv] != 0: sql("B5.8")
```

<a id="cell-b5"></a>
### Cell B5 · Tulis tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

Parameter jenis transaksi (`TX_KINDS`, `service.py:78-84`) yang menentukan nilai kolom:

| `tx_type` (path) | `trans_type` → `invtranstype` | arah | `item_type` → `invtransitemtype` | `in_sub` → `invintransitemtype` | `out_sub` → `invouttransitemtype` |
|---|---|---|---|---|---|
| `receipts` | `R` | in (+qty) | `I` | `R` | NULL |
| `returns` | `T` | out (−qty) | `O` | NULL | `R` |
| `usages` | `U` | out (−qty) | `O` | NULL | `U` |
| `disposals` | `D` | out (−qty) | `O` | NULL | `D` |
| `stock-opnames` | `S` | set (stok := qty) | `S` | NULL | NULL |

<a id="cell-b5-1"></a>
#### Cell B5.1 · Baris stok cabang (`personalia.inventorystock`) — buat & kunci

```python
# service.py:549-567 _lock_stocks ; :515-546 _ensure_stock_row
for inv in sorted(inv_ids): _ensure_stock_row(conn, inv, branch)       # fase 1 — sebelum lock baris apa pun (cegah deadlock 40P01)
    sql("B5.1a", f'atk-stock:{branch}:{inv}')                          # advisory lock per (cabang, ATK)
    if sql("B5.1b", inv, branch): continue
    stock_id = _next_seq_id(conn, LOCK_INVENTORYSTOCK, 'personalia.seq_inventorystock', 'personalia.inventorystock', 'invstockid')   # B5.2
    sql("B5.1c", stock_id, inv, branch)
for inv in sorted(inv_ids): row = sql("B5.1d", inv, branch)            # fase 2 — FOR UPDATE terurut
```

```sql
-- B5.1a  :522
SELECT pg_advisory_xact_lock(hashtextextended($1, 0));      -- $1 = 'atk-stock:{branch}:{inv_id}'
-- B5.1b  :524-528
SELECT 1 FROM personalia.inventorystock WHERE invid = $1 AND branchcode = $2 LIMIT 1;
-- B5.1c  :539-544
INSERT INTO personalia.inventorystock (invstockid, invid, branchcode, qty)
SELECT CAST($1 AS INTEGER), CAST($2 AS INTEGER), CAST($3 AS VARCHAR), 0
WHERE NOT EXISTS (SELECT 1 FROM personalia.inventorystock WHERE invid = CAST($2 AS INTEGER) AND branchcode = CAST($3 AS VARCHAR));
-- B5.1d  :509-512 (_LOCK_STOCK_SQL)
SELECT invstockid, qty FROM personalia.inventorystock WHERE invid = $1 AND branchcode = $2 ORDER BY invstockid LIMIT 1 FOR UPDATE;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `invstockid` | `_next_seq_id` (LOCK_INVENTORYSTOCK) | sequence `personalia.seq_inventorystock` |
| `invid` / `branchcode` | `inv_id` / `branch` | payload / BFF session |
| `qty` | `0` | konstanta |

Baris stok juga dibuat saat **create master ATK** untuk cabang pembuat ([B5.10](#cell-b5-10)). Di dev ada UNIQUE `uq_inventorystock_invid_branchcode (invid, branchcode)`; `NOT EXISTS` + advisory lock bekerja dengan maupun tanpa constraint itu (docstring `:515-521`).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Alokasi PK (`_next_seq_id`)

```python
# service.py:149-160 — sama pola dengan 03-external-relations.md#cell-b5-1
sql("B5.2a", lock_key); max_id = sql("B5.2b", pk_col, table); next_val = sql("B5.2c", seq_name)
if next_val <= max_id: next_val = max_id + 1; sql("B5.2d", seq_name, next_val)
```

```sql
SELECT pg_advisory_xact_lock($1);                                  -- B5.2a :151
SELECT COALESCE(MAX(transactionid), 0) FROM personalia.transaction;  -- B5.2b :152 ({pk_col}/{table} konstanta)
SELECT nextval('personalia.seq_transaction');                      -- B5.2c :153
SELECT setval('personalia.seq_transaction', $1, true);             -- B5.2d :156
```

| Entitas | `lock_key` | Sequence | PK |
|---|---|---|---|
| Satuan | `LOCK_INVENTORYUNIT` 90140601 | `seq_inventoryunit` | `inventoryunit.invunitid` |
| ATK | `LOCK_INVENTORY` 90140602 | `seq_inventory` | `inventory.invid` |
| Stok | `LOCK_INVENTORYSTOCK` 90140603 | `seq_inventorystock` | `inventorystock.invstockid` |
| Transaksi | `LOCK_TRANSACTION` 90140604 | `seq_transaction` | `transaction.transactionid` |
| Item transaksi | `LOCK_TRANSACTIONITEM` 90140605 | `seq_transactionitem` | `transactionitem.transactionitemid` |

<a id="cell-b5-3"></a>
#### Cell B5.3 · Header transaksi (`personalia.transaction`)

```sql
-- B5.3a  create_transaction  service.py:795-810
INSERT INTO personalia.transaction (transactionid, transactiondate, inputdate, inputuser, transactiontype, transactionno, description, branchcode)
VALUES ($1, $2, LOCALTIMESTAMP, $3, 'I', $4, $5, $6);
-- B5.3b  update_transaction  :1033-1041
UPDATE personalia.transaction SET transactiondate = $2, editdate = LOCALTIMESTAMP, edituser = $3, description = $4
WHERE transactionid = $1 AND transactiontype = 'I';
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `transactionid` ($1) | `_next_seq_id` | B5.2 |
| `transactiondate` ($2) | `datetime.combine(transaction_date, time.min)` | payload |
| `inputdate` | `LOCALTIMESTAMP` | jam server DB |
| `inputuser` ($3) | `actor` | BFF session (`require_actor`) |
| `transactiontype` | `'I'` (Inventory) | konstanta |
| `transactionno` ($4) | `{YYYY}{M}.{branch}.{seq:07d}` | B5.5 |
| `description` ($5) | `body.description` | payload |
| `branchcode` ($6) | `branch` | BFF `resolve_branch` |
| (update) `editdate`, `edituser` | `LOCALTIMESTAMP`, `actor` | server / BFF |
| tidak diisi | `referencenumber`, `core_transactionid`, `authuser`, `authdate` | – |

UPDATE tidak mengubah `branchcode`, `inputuser`, `transactionno`.

<a id="cell-b5-4"></a>
#### Cell B5.4 · Jenis mutasi (`personalia.inventorytransaction`)

```sql
-- B5.4a  create_transaction  :806-813
INSERT INTO personalia.inventorytransaction (transactionid, invtranstype, ponumber, receiveby) VALUES ($1, $2, $3, $4);
-- B5.4b  update_transaction (hanya trans_type 'R')  :1042-1048
UPDATE personalia.inventorytransaction SET ponumber = $2, receiveby = $3 WHERE transactionid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | id header | B5.2 |
| `invtranstype` | `kind.trans_type` (`R/T/U/D/S`) | `TX_KINDS` |
| `ponumber` / `receiveby` | `body.po_number` / `body.receive_by` **hanya bila `R`**, selain itu NULL | payload |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Nomor transaksi (`personalia.custom_idgen`)

```python
# service.py:662-693 _next_transaction_no
input_date = CAST(LOCALTIMESTAMP AS DATE)                     # jam server DB, bukan transaction_date
idcode = f'{input_date.year}{input_date.month}.{branch}'      # bulan TANPA nol: 20261.001 (Jan) · 202612.001 (Des)
sql("B5.5a", f'atk-txno:{idcode}')
row = sql("B5.5b", idcode)
if row: seq = row.last_id + 1; sql("B5.5c", seq, idcode)
else:   seq = 1;              sql("B5.5d", idcode)
return f'{idcode}.{seq:07d}'
```

```sql
-- B5.5a  :671
SELECT pg_advisory_xact_lock(hashtextextended($1, 0));      -- $1 = 'atk-txno:{idcode}'
-- B5.5b  :674-676
SELECT last_id FROM personalia.custom_idgen WHERE idname = 'TRANSACTION' AND idcode = $1 FOR UPDATE;
-- B5.5c  :680-684
UPDATE personalia.custom_idgen SET last_id = $2 WHERE idname = 'TRANSACTION' AND idcode = $1;
-- B5.5d  :688-692
INSERT INTO personalia.custom_idgen (idname, idcode, last_id, locked) VALUES ('TRANSACTION', $1, 1, 'F');
```

Data dev (read-only): `idname='TRANSACTION'` contoh `idcode` `202612.001` (`last_id` 7), `20261.001` (710), `20251.001` (694) — pencacah dipakai bersama semua jenis ATK per cabang per bulan input.

<a id="cell-b5-6"></a>
#### Cell B5.6 · Baris item generik (`personalia.transactionitem`)

```sql
-- B5.6a  _insert_items  service.py:714-722
INSERT INTO personalia.transactionitem (transactionitemid, transactionitemtype, branchcode, description, transactionid)
VALUES ($1, 'I', $2, $3, $4);
-- B5.9b  (update) hapus item lama  :1028-1032
DELETE FROM personalia.transactionitem WHERE transactionid = $1 AND transactionitemtype = 'I';
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionitemid` ($1) | `_next_seq_id` (LOCK_TRANSACTIONITEM), per item | B5.2 |
| `transactionitemtype` | `'I'` | konstanta |
| `branchcode` ($2) | `branch` | BFF / header |
| `description` ($3) | `it.description` | payload |
| `transactionid` ($4) | id header | B5.2 |
| tidak diisi | `amount` | – |

<a id="cell-b5-7"></a>
#### Cell B5.7 · Item mutasi stok (`personalia.inventorytransactionitem`)

```sql
-- B5.7a  _insert_items  service.py:724-735
INSERT INTO personalia.inventorytransactionitem
  (transactionitemid, qty, invtransitemtype, invid, invintransitemtype, invouttransitemtype, invstockid, qtybefore)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8);
-- B5.9a  (update) hapus item lama  :1022-1027
DELETE FROM personalia.inventorytransactionitem WHERE transactionitemid IN
  (SELECT transactionitemid FROM personalia.transactionitem WHERE transactionid = $1 AND transactionitemtype = 'I');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionitemid` ($1) | sama dengan B5.6a | B5.2 |
| `qty` ($2) | `it.qty` (Decimal) | payload |
| `invtransitemtype` ($3) | `kind.item_type` (`I`/`O`/`S`) | `TX_KINDS` |
| `invid` ($4) | `it.inv_id` | payload |
| `invintransitemtype` ($5) / `invouttransitemtype` ($6) | `kind.in_sub` / `kind.out_sub` | `TX_KINDS` |
| `invstockid` ($7) | `stocks[inv_id].id` | B5.1 |
| `qtybefore` ($8) | **hanya opname**: `int(round_half_up(stok sebelum))`; selain itu NULL | B5.1 (stok terkunci) |
| tidak diisi | `normalinvtitype`, `innormalinvtitype`, `outnormalinvtitype` | – |

<a id="cell-b5-8"></a>
#### Cell B5.8 · Saldo stok (`UPDATE personalia.inventorystock`)

```sql
-- B5.8  _write_stock  service.py:742-747 — dipanggil per ATK terurut invid ASC setelah semua item tertulis
UPDATE personalia.inventorystock SET qty = $2 WHERE invstockid = $1;      -- $2 = float(new_qty)
```

| Jenis | `new_qty` | Rujukan |
|---|---|---|
| `receipts` | `cur + qty` | `service.py:738-739` |
| `returns` / `usages` / `disposals` | `cur − qty` (harus ≥ 0 → `INSUFFICIENT_STOCK`) | idem |
| `stock-opnames` | `qty` (absolut; ATK yang tidak dicantumkan tidak berubah) | `service.py:773-775` |
| edit (PUT) | `cur + net` di mana `net = −efek item lama + efek item baru`; UPDATE hanya bila `net != 0` | `service.py:1004-1020,1050-1052` |

Satu-satunya tulis ke `inventorystock.qty` adalah B5.8 (dan INSERT awal B5.1c); `qty` bertipe `double precision` (lihat catatan).

<a id="cell-b5-9"></a>
#### Cell B5.9 · Penggantian item pada edit

Urutan pada `update_transaction`: B5.9a (DELETE `inventorytransactionitem`) → B5.9b (DELETE `transactionitem`) → B5.3b → [B5.4b] → INSERT item baru (B5.6a, B5.7a, ID baru) → B5.8. Item lama dibaca dulu (`_ITEMS_SQL`, `:922-936`) untuk menghitung `net`. `transactionitemid` berubah setiap edit.

<a id="cell-b5-10"></a>
#### Cell B5.10 · Master satuan & ATK

```sql
-- B5.10a  create_unit  service.py:254-257   (cek duplikat B3 + advisory lock LOCK_INVENTORYUNIT+1000 dulu)
INSERT INTO personalia.inventoryunit (invunitid, invunitcode, invunitname, status) VALUES ($1, $2, $3, 'A');
-- B5.10b  update_unit  :276-279
UPDATE personalia.inventoryunit SET invunitcode = $2, invunitname = $3 WHERE invunitid = $1;
-- B5.10c  set_unit_status  :303
UPDATE personalia.inventoryunit SET status = $2 WHERE invunitid = $1;
-- B5.10d  create_item  :465-473   (lalu _ensure_stock_row(inv_id, branch) = B5.1 untuk cabang pembuat)
INSERT INTO personalia.inventory (invid, invcode, invname, invtype, invunitid) VALUES ($1, $2, $3, 'N', $4);
-- B5.10e  update_item  :495-503  (didahului SELECT … FOR UPDATE :484-487)
UPDATE personalia.inventory SET invcode = $2, invname = $3, invunitid = $4 WHERE invid = $1 AND invtype = 'N';
```

| Kolom | Nilai | Asal |
|---|---|---|
| `invunitid` / `invid` | `_next_seq_id` | B5.2 |
| `invunitcode` | `body.inv_unit_code` strip + UPPER | payload |
| `invunitname` | `body.inv_unit_name` | payload |
| `status` | `'A'` saat create; `'A'`/`'N'` saat toggle | konstanta / payload |
| `invcode`, `invname` | `body.inv_code`, `body.inv_name` (UPPER) | payload |
| `invtype` | `'N'` (Normal/ATK) | konstanta |
| `invunitid` | `body.inv_unit_id` | payload |

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Create transaksi sukses | 201 | B5.1 (bila perlu) + B5.3a + B5.4a + B5.6a/B5.7a ×N + B5.8 ×N | detail transaksi (`get_transaction`): header, `items`, `editable`, `not_editable_reason` |
| Update sukses | 200 | B5.9 + B5.3b (+B5.4b) + item baru + B5.8 | detail |
| Stok kurang (out) | 422 `INSUFFICIENT_STOCK` | rollback | `Stok {kode} tidak mencukupi (tersedia X, dibutuhkan Y)` |
| Tanggal sebelum opname terakhir (create) / ≤ opname (edit) | 409 `OPNAME_LOCKED` | rollback | pesan tanggal opname |
| Edit Stock Opname | 409 `IMMUTABLE` | – | "Stock Opname tidak dapat diubah — koreksi dengan membuat Stock Opname baru" |
| `tx_type` tak dikenal | 404 `NOT_FOUND` (BFF `_tx_gate` / service `get_kind`) | – | "Jenis transaksi ATK tidak ditemukan" |
| Transaksi tidak ada / beda jenis / beda cabang (single) | 404 `NOT_FOUND` | – | `Transaksi tidak ditemukan` |
| Duplikat satuan/ATK (kode+nama) | 409 `DUPLICATE_CODE` | rollback | `Satuan 'X' dengan nama yang sama sudah ada` |
| Satuan dipakai ATK dinonaktifkan | 409 `IN_USE` | – | "Satuan masih dipakai oleh data ATK — tidak dapat dinonaktifkan" |
| Item/ATK/satuan tidak ada / satuan nonaktif | 422 `VALIDATION_ERROR` | rollback | `ATK tidak ditemukan: …` / `Satuan tidak aktif` |
| Identitas kosong | 400 `VALIDATION_ERROR` | – | "Identitas pengguna (inputuser) wajib diisi" |
| Pydantic (qty > 14 digit, items > 500, duplikat) | 422 | – | detail FastAPI |
| Kegagalan DB lain (mis. `qty` ≥ 10⁸ pada numeric(10,2)) | 500 (tidak ditangkap router) | rollback | ⚠ tanpa envelope khusus |
| `MENU_DENIED` / `BRANCH_DENIED` | 403 (BFF) | – | – |

<a id="cell-b7"></a>
### Cell B7 · Query baca & laporan

> 🧭 Tahap: Referensi · Dari: [A5](#cell-a5), [A6](#cell-a6)

```sql
-- B7.a  _item_select + _ITEM_GROUP  service.py:311-330 (stok = SUM per cabang bila filter cabang)
SELECT i.invid AS inv_id, i.invcode AS inv_code, i.invname AS inv_name, i.invunitid AS inv_unit_id,
       u.invunitcode AS unit_code, u.invunitname AS unit_name, COALESCE(SUM(s.qty), 0) AS stock_qty
FROM personalia.inventory i
LEFT JOIN personalia.inventoryunit u ON u.invunitid = i.invunitid
LEFT JOIN personalia.inventorystock s ON s.invid = i.invid [AND s.branchcode = $1]
WHERE i.invtype = 'N' … GROUP BY i.invid, i.invcode, i.invname, i.invunitid, u.invunitcode, u.invunitname;

-- B7.b  list_transactions  :837-905  (filter: invtranstype, scope/branch, tanggal, search nomor|PO|penerima|keterangan; item_count & total_qty via subquery)
-- B7.c  _HEADER_SELECT :826-835 ; _ITEMS_SQL :925-938 (join transactionitem × inventorytransactionitem × inventory × inventoryunit)
```

Laporan (report-api, read-only dari view DWH `dwh.v_ga_atk_{receipt,return,usage,disposal}` dan `dwh.v_ga_atk_mutation` untuk rekap):

```sql
-- report-api stationery/service.py:57-78 _tx_query  (filter: transaction_date >= $1 AND <= $2 [AND inv_id=] [AND branch_code=])
SELECT {kolom}, COUNT(*) OVER() AS _total FROM dwh.v_ga_atk_receipt WHERE … ;
-- rekap :212-240  filter periode + branch_code + ILIKE inv_code|inv_name; meta opname dari dwh.v_ga_atk_mutation WHERE inv_trans_type='S'
```

---

## Matriks skenario → data terbentuk

| Skenario | `inventoryunit` | `inventory` | `inventorystock` | `custom_idgen` | `transaction` | `inventorytransaction` | `transactionitem` | `inventorytransactionitem` |
|---|---|---|---|---|---|---|---|---|
| Tambah satuan | I 1 | – | – | – | – | – | – | – |
| Ubah / toggle satuan | U 1 | – | – | – | – | – | – | – |
| Tambah ATK | – | I 1 | I 1 (cabang pembuat) | – | – | – | – | – |
| Ubah ATK | – | U 1 | – | – | – | – | – | – |
| Penerimaan (N item, stok baris ada) | – | – | U N (`+qty`) | U/I 1 | I 1 | I 1 (`R`, `ponumber`,`receiveby`) | I N | I N (`I`/`R`) |
| Penerimaan (ATK belum punya baris stok cabang) | – | – | I k + U N | U/I 1 | I 1 | I 1 | I N | I N |
| Retur / Pemakaian / Hilang-Rusak (N item) | – | – | U N (`−qty`; ≥0) | U/I 1 | I 1 | I 1 (`T`/`U`/`D`; `ponumber`,`receiveby` NULL) | I N | I N (`O`; out_sub `R`/`U`/`D`) |
| Stock Opname (N item) | – | – | U N (`:= qty`) | U/I 1 | I 1 | I 1 (`S`) | I N | I N (`S`, `qtybefore` terisi) |
| Edit R/T/U/D (M item baru, N lama) | – | – | U sesuai `net != 0` | – | U 1 | U 1 (hanya `R`) | D N + I M | D N + I M |
| Edit Stock Opname | – | – | – | – | – | – | – | – (409 `IMMUTABLE`) |
| Out dengan stok kurang / tanggal sebelum opname | – | – | – | – | – | – | – | – (rollback 422/409; baris stok kosong yang sudah di-INSERT B5.1 ikut rollback) |
| Hapus transaksi / hapus master | tidak ada endpoint | | | | | | | |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Guard route & gating tombol | A1 | `routes.ts:123-195`, `StationeryTransactionPage.vue:251,378` | – |
| Submit form transaksi | A4 | `StationeryTransactionPage.vue:184-…` | – |
| BFF gate + whitelist + branch | B1 | `stationery.py:92-178,399-453` | – |
| Skema | B2 | `stationery/schema.py:20-108` | – |
| Validasi body | B3 | `service.py:587-604` | B3.a,b |
| Aturan opname & stok | B3 | `service.py:611-659,776-785` | B3.b |
| Buat/kunci baris stok | B5.1 | `service.py:515-567` | B5.1a–d |
| Alokasi PK | B5.2 | `service.py:149-160` | B5.2a–d |
| INSERT/UPDATE `transaction` | B5.3 | `service.py:795-810,1033-1041` | B5.3a,b |
| INSERT/UPDATE `inventorytransaction` | B5.4 | `service.py:806-813,1042-1048` | B5.4a,b |
| Nomor transaksi | B5.5 | `service.py:662-693` | B5.5a–d |
| INSERT `transactionitem` | B5.6 | `service.py:714-722` | B5.6a |
| INSERT `inventorytransactionitem` | B5.7 | `service.py:724-735` | B5.7a |
| UPDATE saldo stok | B5.8 | `service.py:742-747,1050-1052` | B5.8 |
| Penggantian item (edit) | B5.9 | `service.py:1022-1032` | B5.9a,b |
| Master satuan/ATK | B5.10 | `service.py:238-308,448-505` | B5.10a–e |
| Laporan | B7 | `report-api/.../stationery/service.py:57-240` | – |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode; **belum** diuji E2E. Skema dicek read-only di `mziss_laz_dev`.

| # | Temuan | Bukti |
|---|---|---|
| 1 | ⚠ **Ketidakcocokan tipe qty.** `TxItem.qty` mengizinkan `max_digits=14` (hingga 12 digit bulat), sedangkan `inventorytransactionitem.qty` = `numeric(10,2)` (maks 99.999.999,99) → nilai besar lolos validasi lalu gagal di DB (500, tidak ditangkap router). `qtybefore` bertipe `integer` sehingga stok pecahan sebelum opname dibulatkan (`ROUND_HALF_UP`) dan kehilangan presisi. | `schema.py:80`; DDL; `service.py:607-608,727` |
| 2 | ⚠ **`inventorystock.qty` bertipe `double precision`**; `_write_stock` menulis `float(new_qty)` dan `_dec()` membaca ulang via `Decimal(str(float))`. Akumulasi mutasi pecahan dapat menghasilkan sisa binari (mis. `0.30000000000000004`) yang memengaruhi uji `new < 0` dan tampilan stok. | DDL; `service.py:121-126,742-747` |
| 3 | ⚠ **Batas panjang kolom tidak sinkron dengan model.** `transaction.inputuser`/`edituser` = varchar(**30**) tetapi aktor boleh sampai 50 karakter; `inventorystock.branchcode` = varchar(**5**) padahal `branch_code` diizinkan 10 (`transaction.branchcode` varchar(10)). User/cabang panjang lolos Pydantic lalu gagal INSERT (500). | `schema.py:22-26`; DDL `transaction`, `inventorystock` |
| 4 | ⚠ **Router hanya menangkap `StationeryError` & `MissingIdentityError`**; error DB lain (poin 1 & 3, deadlock 40P01 bila terjadi) tidak dipetakan ke envelope `error` spesifik modul. | `router.py:65-104,144-171,216-249` |
| 5 | **Master ATK & satuan bersifat global**: user cabang manapun dengan aksi `edit` dapat mengubah kode/nama/satuan ATK yang dipakai semua cabang (`branch_scope` pada `PUT /items/{id}` hanya memengaruhi tampilan stok pada respons). Menonaktifkan satuan hanya dicek terhadap `inventory.invunitid`. | `service.py:479-505,287-308`; `stationery.py:338-358` |
| 6 | ⚠ **User all-access tidak dapat memilih cabang saat input.** FE tidak mengirim `branch_code`; `force_branch=True` + `resolve_branch` menjatuhkan ke `primary_branch`/`'001'`, dan lookup stok memakai `_concrete_branch` (cabang yang sama). `BranchSelect` hanya memfilter daftar. | `stationery.py:107-114,318-336,399-422`; `StationeryTransactionPage.vue:141-150` |
| 7 | **Aturan tanggal opname asimetris**: create mengizinkan `tx_date == opname terakhir` (`<` diblok), sedangkan edit memblok `tx_date <= opname` — transaksi yang sah dibuat di hari opname tidak dapat diubah kemudian. Disengaja (komentar `:644-651`) namun perlu diketahui operator. Opname hanya mengatur ATK yang dicantumkan (parsial). | `service.py:631-659` |
| 8 | **Nomor transaksi** memakai tanggal input server dengan bulan tanpa nol (`20261.001` vs `202611.001`) dan satu pencacah `idname='TRANSACTION'` per cabang-bulan untuk semua jenis; mengikuti parity legacy `GenerateTransactionNo` (docstring `:663-665`). Bukan bug, namun tidak sortable secara leksikal. | `service.py:662-693`; data dev `custom_idgen` |
| 9 | **Dependensi skema produksi**: penanganan `UniqueViolationError` & `NOT EXISTS` mengantisipasi UNIQUE `uq_inventorystock_invid_branchcode` (ada di dev; docstring menyebut migration 002). Perlu verifikasi bahwa constraint ini sudah diterapkan di produksi; tanpa itu unikum hanya dijaga advisory lock. Juga tidak ada UNIQUE pada satuan/ATK (duplikat hanya dijaga cek aplikasi + advisory lock). | `service.py:515-546`; DDL dev |
| 10 | Tidak ada hapus/void transaksi; koreksi dilakukan via edit (R/T/U/D) atau opname baru. Edit menghapus & membuat ulang `transactionitem`/`inventorytransactionitem` (ID berubah; tidak ada riwayat perubahan selain `editdate/edituser` dan audit BFF metadata). | `service.py:1022-1052`; `stationery.py:425-453` |
| 11 | BFF `GET /stationery/units` default `status='A'` sedangkan api-python default `'all'`; FE selalu mengirim `status` eksplisit sehingga tidak berdampak, tetapi pemanggil lain mendapat perilaku berbeda. | `stationery.py:181-193`; `router.py:46-55` |
