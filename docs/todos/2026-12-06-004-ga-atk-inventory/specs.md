# Specs: Inventaris Alat Tulis Kantor (ATK) & 5 Laporan ATK

**Portal**: `zakat` (`mziss_laz` / `isf_auth_zakat`) — *TIDAK diterapkan ke wakaf*
**Domain**: `generalaffair`
**Tipe**: Master + Transaksi Mutasi Stok + Report (5 Laporan)
**Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/parameter/{QInventoryUnit,fInventoryUnit,QATK,fInventory}`, `dialogs/ATK/*`, `dialogs/Laporan/fLap*ATK`, `script_modules/InventoryScp.py`, `personalia.mdt`)
**Tanggal**: 2026-12-06

---

## 1. Konteks

Menggantikan seluruh modul Inventaris Alat Tulis Kantor (ATK) di aplikasi desktop `personalia` menjadi modul web modern pada domain `generalaffair`. Cakupannya meliputi 2 master parameter (Satuan Unit ATK dan Master ATK + saldo stok per cabang), 5 alur transaksi inventaris (Penerimaan, Retur, Pemakaian, Hilang/Rusak, dan Stock Opname) dengan mutasi stok cabang yang atomik dan terisolasi per cabang, serta 5 laporan operasional/rekap ATK berbasis `dwh` views dan `report-api` (preview tabel paged + export `.xlsx`).

---

## 2. Alur Data & Arsitektur

```mermaid
sequenceDiagram
  actor Operator as Operator GA / ADM / SPVGA
  actor Auditor as QAC / SPVGA
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant RPT as report-api (:8010)
  participant DB as mziss_laz (personalia + dwh)

  Note over Vue,BFF: Semua mutasi ATK wajib lewat BFF (require_menu + session_json + resolve_branch)
  Operator->>Vue: Submit transaksi ATK (Penerimaan / Retur / Pemakaian / Rusak / Opname)
  Vue->>BFF: POST /api/generalaffair/stationery/{type}
  Note over BFF: Cek require_menu(key, "tambah")<br/>Inject inputer_id & branch_code dari session (abaikan body client)
  BFF->>API: proxy POST /api/generalaffair/stationery/{type}
  API->>DB: BEGIN TRANSACTION
  API->>DB: SELECT qty FROM personalia.inventorystock WHERE invid=$1 AND branchcode=$2 FOR UPDATE
  API->>DB: Validasi qty > 0 & stok cukup (untuk keluar)
  API->>DB: INSERT personalia.transaction (type='I') + inventorytransaction + items + UPDATE inventorystock
  DB-->>API: COMMIT + transaction_id & transaction_no
  API-->>BFF: 201 {data: detail}
  BFF-->>Vue: 201 {data: detail}

  Note over Auditor,RPT: Laporan ATK (no auto-load; fetch saat klik Tampilkan)
  Auditor->>Vue: Pilih rentang tanggal (& cabang jika all-access) → klik Tampilkan
  Vue->>BFF: GET /api/generalaffair/report/stationery-{name}?date_from=...&date_to=...&page=1&page_size=25
  Note over BFF: require_menu(report_key, "view") + _resolve_branch(request, branch)
  BFF->>RPT: proxy GET /api/generalaffair/report/stationery-{name}
  RPT->>DB: SELECT FROM dwh.v_ga_atk_{name} WHERE branch_code = $1 AND ... LIMIT/OFFSET
  DB-->>RPT: rows + total
  RPT-->>BFF: {rows, pagination}
  BFF-->>Vue: {data: {rows, pagination}}

  Auditor->>Vue: Klik Export Excel
  Vue->>BFF: GET /api/generalaffair/report/stationery-{name}/export.xlsx
  BFF->>RPT: stream_report_export(...)
  RPT-->>Vue: .xlsx (semua sel teks via safe_cell())
```

---

## 3. Endpoint Contract

### 3.1 Master Parameter — Satuan Unit ATK (`generalaffair.parameter.stationery-unit`)

| Method | BFF & api-python Path | Menu Action | Keterangan |
|---|---|---|---|
| `GET` | `/api/generalaffair/stationery/units` | `view` | List paged (`page`, `page_size`, `search`, `status=A\|N\|all`). |
| `GET` | `/api/generalaffair/stationery/units/lookup` | `current_user_id_or_401` *(login only)* | Daftar unit aktif (`status='A'`) untuk dropdown form Master ATK. |
| `POST` | `/api/generalaffair/stationery/units` | `tambah` | Buat satuan baru (`inv_unit_code`, `inv_unit_name`, default `status='A'`). Tolak kode duplikat (409). |
| `PUT` | `/api/generalaffair/stationery/units/{unit_id}` | `edit` | Ubah `inv_unit_code`, `inv_unit_name`. |
| `PATCH` | `/api/generalaffair/stationery/units/{unit_id}/status` | `edit` | Aktifkan/Nonaktifkan (`status: 'A' \| 'N'`). Tolak `'N'` (409) jika masih dipakai di `personalia.inventory`. |

### 3.2 Master Parameter — Alat Tulis Kantor & Stok Cabang (`generalaffair.parameter.stationery-item`)

| Method | BFF & api-python Path | Menu Action | Keterangan |
|---|---|---|---|
| `GET` | `/api/generalaffair/stationery/items` | `view` | List ATK (`invtype='N'`) join `inventoryunit` + stok cabang (`inventorystock` di-filter `resolve_branch`, atau akumulasi/cabang terpilih untuk `branch_access='all'`). Query: `search`, `branch`, `page`, `page_size`. |
| `GET` | `/api/generalaffair/stationery/items/lookup` | `current_user_id_or_401` *(login only)* | Lookup ATK aktif (`invtype='N'`) beserta `stock_qty` pada `branch_code` hasil `resolve_branch` untuk grid input transaksi. |
| `GET` | `/api/generalaffair/stationery/items/{inv_id}` | `view` | Detail ATK + stok pada cabang scope. |
| `POST` | `/api/generalaffair/stationery/items` | `tambah` | Buat ATK (`inv_code`, `inv_name`, `inv_unit_id`, `invtype='N'`) + buat row awal `inventorystock` (`qty=0`, `branchcode=branch_code` dari `resolve_branch` — memperbaiki bug `Branch_Code` legacy). |
| `PUT` | `/api/generalaffair/stationery/items/{inv_id}` | `edit` | Ubah `inv_code`, `inv_name`, `inv_unit_id` (hanya untuk `invtype='N'`). |

### 3.3 Transaksi ATK (5 Modul)

Kelima modul transaksi mengikuti pola kontrak seragam dengan pembeda tipe pada `{tx_type}`:
- `receipts` (`invtranstype='R'`, menu: `generalaffair.stationery.receipt`) — stok **bertambah**; field header tambahan: `po_number` (opsional), `receive_by` (wajib).
- `returns` (`invtranstype='T'`, menu: `generalaffair.stationery.return`) — stok **berkurang**.
- `usages` (`invtranstype='U'`, menu: `generalaffair.stationery.usage`) — stok **berkurang**.
- `disposals` (`invtranstype='D'`, menu: `generalaffair.stationery.disposal`) — stok **berkurang**.
- `stock-opnames` (`invtranstype='S'`, menu: `generalaffair.stationery.stock-opname`) — stok **di-set** ke `qty` fisik (`qty >= 0`) dengan mencatat `qty_before`.

| Method | BFF & api-python Path | Menu Action | Keterangan |
|---|---|---|---|
| `GET` | `/api/generalaffair/stationery/{tx_type}` | `view` | List transaksi paged (`date_from`, `date_to`, `search`, `branch`, `page`, `page_size`). Wajib filter `transactiontype='I'` & `invtranstype` & `branch_code`. |
| `GET` | `/api/generalaffair/stationery/{tx_type}/{tx_id}` | `detail` *(atau `view`)* | Detail header + array `items` (`inv_id`, `inv_code`, `inv_name`, `unit_code`, `qty`, `qty_before`, `description`). Wajib `branch_scope` / `in_scope` + cocokkan `invtranstype` (cross-type ID → 404). |
| `POST` | `/api/generalaffair/stationery/{tx_type}` | `tambah` | Simpan transaksi + mutasi stok atomik (`FOR UPDATE`). Nomor transaksi auto-generate di server (`custom_idgen`, `idname='TRANSACTION'`). |
| `PUT` | `/api/generalaffair/stationery/{tx_type}/{tx_id}` | `edit` | Update transaksi (tergantung Keputusan #1: untuk non-opname hanya jika belum melewati opname berikutnya; reverse mutasi lama → validasi stok → apply mutasi baru dalam 1 transaksi `FOR UPDATE`; tolak edit untuk Stock Opname). |

**Contoh Payload `POST /api/generalaffair/stationery/receipts`**:
```json
{
  "transaction_date": "2026-12-06",
  "po_number": "PO-2026-0041",
  "receive_by": "Budi Santoso",
  "description": "Pengadaan ATK triwulan IV",
  "items": [
    { "inv_id": 12, "qty": 10, "description": "Kertas A4 80gr" }
  ]
}
```
*Catatan: `inputer_id` (`inputuser`) dan `branch_code` selalu di-inject BFF dari session (`session_json` / `resolve_branch`), bukan dipercaya dari payload client.*

**Contoh Response List**:
```json
{
  "data": {
    "rows": [
      {
        "transaction_id": 25200,
        "transaction_no": "202612.001.0000001",
        "transaction_date": "2026-12-06",
        "branch_code": "001",
        "po_number": "PO-2026-0041",
        "receive_by": "Budi Santoso",
        "description": "Pengadaan ATK triwulan IV",
        "item_count": 1,
        "total_qty": 10
      }
    ],
    "pagination": { "page": 1, "page_size": 25, "total": 1, "total_pages": 1 }
  },
  "meta": { "request_id": "..." }
}
```

### 3.4 Lima Laporan ATK (`report-api` + BFF proxy)

| Laporan | BFF & report-api Path | Menu Key (`view`) | DWH View Sumber |
|---|---|---|---|
| Lap. Penerimaan ATK | `/api/generalaffair/report/stationery-receipt` (+ `/export.xlsx`) | `generalaffair.report.stationery-receipt` | `dwh.v_ga_atk_receipt` |
| Lap. Retur ATK | `/api/generalaffair/report/stationery-return` (+ `/export.xlsx`) | `generalaffair.report.stationery-return` | `dwh.v_ga_atk_return` |
| Lap. Pemakaian ATK | `/api/generalaffair/report/stationery-usage` (+ `/export.xlsx`) | `generalaffair.report.stationery-usage` | `dwh.v_ga_atk_usage` |
| Lap. ATK Hilang/Rusak | `/api/generalaffair/report/stationery-disposal` (+ `/export.xlsx`) | `generalaffair.report.stationery-disposal` | `dwh.v_ga_atk_disposal` |
| Lap. Rekap ATK | `/api/generalaffair/report/stationery-recap` (+ `/export.xlsx`) | `generalaffair.report.stationery-recap` | `dwh.v_ga_atk_mutation` |

- **Query params 4 laporan transaksi**: `date_from` (wajib, ISO), `date_to` (wajib, ISO, `date_from <= date_to`), `inv_id` (opsional), `branch` (opsional untuk `all`; dikunci di BFF untuk `single`), `page` (default=1), `page_size` (default=25, maks=200).
- **Query params Lap. Rekap ATK**: `date_from` (wajib), `date_to` (wajib), `search` (opsional), `branch` (di-resolve BFF — wajib per cabang atau agregat cabang terpilih), `page`, `page_size`. Response menyertakan `meta_note` (catatan tanggal stock opname acuan, ekuivalen `ProcessMessage` legacy).
- **Export `.xlsx`**: batas maksimal `CAP = 50_000` baris (422 bila terlampaui), seluruh sel teks dibungkus `safe_cell()`.

---

## 4. Database & DWH Views

### 4.1 Tabel Eksisting (`mziss_laz`, schema `personalia`) & Migration Baru

Semua tabel inti sudah ada di `mziss_laz_dev`:
`personalia.inventoryunit`, `personalia.inventory`, `personalia.inventorystock`, `personalia.transaction`, `personalia.transactionitem`, `personalia.inventorytransaction`, `personalia.inventorytransactionitem`.

**Migration baru**: `infra/db/migrations/personalia/V001__ga_atk_stock_constraints.sql` (portal Zakat saja):
1. Backfill `personalia.inventoryunit`: `UPDATE personalia.inventoryunit SET status = 'A' WHERE status IS NULL;` (mengamankan 31 baris legacy).
2. Bersihkan data yatim `personalia.inventorystock`: hapus 78 baris dengan `branchcode IS NULL AND qty = 0` yang tidak direferensikan `personalia.inventorytransactionitem.invstockid` (akibat bug `Branch_Code` di legacy `fInventory_data.py`).
3. Tambahkan constraint & index:
   - `UNIQUE (invunitcode)` pada `personalia.inventoryunit` (pastikan tidak ada duplikat di data aktual sebelum `ALTER`).
   - `UNIQUE (invcode)` pada `personalia.inventory` (di-scope `invtype = 'N'`).
   - `UNIQUE (invid, branchcode)` pada `personalia.inventorystock` serta `NOT NULL` pada `branchcode` (mencegah row stok ganda per item per cabang saat operasi konkurensi).
   - Index performa laporan: `idx_personalia_tx_type_date_branch ON personalia.transaction(transactiontype, branchcode, transactiondate)` dan `idx_personalia_txitem_txid ON personalia.transactionitem(transactionid)`.

**Discriminators (wajib di setiap query)**:
- `inventory.invtype = 'N'`
- `transaction.transactiontype = 'I'`
- `transactionitem.transactionitemtype = 'I'`
- `inventorytransaction.invtranstype IN ('R', 'T', 'U', 'D', 'S')`
- `inventorytransactionitem.invtransitemtype`: `'I'` (`invintransitemtype='R'`), `'O'` (`invouttransitemtype IN ('R','U','D')`), `'S'` (opname)

### 4.2 5 DWH Views (`infra/db/migrations/dwh/v_ga_atk_*.sql`)

Seluruh view memakai `CREATE OR REPLACE VIEW` dan `CAST(expr AS type)` (dilarang `::type`).

1. **`dwh.v_ga_atk_receipt`**: join `transaction` (`transactiontype='I'`), `inventorytransaction` (`invtranstype='R'`), `transactionitem` (`transactionitemtype='I'`), `inventorytransactionitem`, `inventory` (`invtype='N'`), `inventoryunit`. Kolom: `transaction_id`, `transaction_item_id`, `transaction_no`, `CAST(transactiondate AS date) AS transaction_date`, `branch_code`, `po_number`, `receive_by`, `inv_id`, `inv_code`, `inv_name`, `unit_code`, `CAST(qty AS numeric(18,2)) AS qty`, `item_description`, `tx_description`, `input_user`.
2. **`dwh.v_ga_atk_return`**: sama dengan filter `invtranstype = 'T'` (tanpa `po_number`/`receive_by`).
3. **`dwh.v_ga_atk_usage`**: sama dengan filter `invtranstype = 'U'`.
4. **`dwh.v_ga_atk_disposal`**: sama dengan filter `invtranstype = 'D'`.
5. **`dwh.v_ga_atk_mutation`** *(dan `dwh.v_ga_atk_recap`)*: view mutasi terpadu seluruh `invtranstype IN ('R','T','U','D','S')` per `(inv_id, inv_code, inv_name, unit_code, branch_code, transaction_date, transaction_id, inv_trans_type, qty, qty_before)` yang dipakai `report-api` untuk menghitung rekap berparameter `date_from`..`date_to` (Stok Awal, Penerimaan, Retur, Pemakaian, Hilang/Rusak, Stok Akhir) dalam **1 query SQL agregasi**, menggantikan loop N+1 dan memperbaiki bug swap `R`/`T` di `fLapRekapATK_data.py`.

---

## 5. Menu Keys & Role Matrix (`isf_auth_zakat`)

| Menu Key | Label UI | Route Path | Roles (`view`) | Roles (`tambah`/`edit`) |
|---|---|---|---|---|
| `generalaffair.parameter.stationery-unit` | Satuan Unit ATK | `/generalaffair/parameter/stationery-unit` | `ADM, GA, SPVGA, SPVADM` | `ADM, GA, SPVGA` *(SPVGA: toggle status)* |
| `generalaffair.parameter.stationery-item` | Daftar Alat Tulis Kantor | `/generalaffair/parameter/stationery-item` | `ADM, GA, SPVGA, SPVADM` | `ADM, GA` |
| `generalaffair.stationery.receipt` | Penerimaan ATK | `/generalaffair/stationery/receipt` | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |
| `generalaffair.stationery.return` | Retur ATK | `/generalaffair/stationery/return` | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |
| `generalaffair.stationery.usage` | Pemakaian ATK | `/generalaffair/stationery/usage` | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |
| `generalaffair.stationery.disposal` | ATK Hilang/Rusak | `/generalaffair/stationery/disposal` | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |
| `generalaffair.stationery.stock-opname` | Stock Opname ATK | `/generalaffair/stationery/stock-opname` | `ADM, GA, SPVGA` | `ADM, GA, SPVGA` |
| `generalaffair.report.stationery-receipt` | Lap. Penerimaan ATK | `/generalaffair/report/stationery-receipt` | `ADM, GA, SPVGA, QAC` | — |
| `generalaffair.report.stationery-return` | Lap. Retur ATK | `/generalaffair/report/stationery-return` | `ADM, GA, SPVGA, QAC` | — |
| `generalaffair.report.stationery-usage` | Lap. Pemakaian ATK | `/generalaffair/report/stationery-usage` | `ADM, GA, SPVGA, QAC` | — |
| `generalaffair.report.stationery-disposal` | Lap. ATK Hilang/Rusak | `/generalaffair/report/stationery-disposal` | `ADM, GA, SPVGA, QAC` | — |
| `generalaffair.report.stationery-recap` | Lap. Rekap ATK | `/generalaffair/report/stationery-recap` | `ADM, GA, SPVGA, QAC` | — |

---

## 6. Keamanan (Wajib — Checklist A1–F11)

- **Menu key & aksi (A1, A2, A6)**:
  - Setiap route BFF wajib memasang `Depends(require_menu(menu_key, action=...))`: `action="view"` untuk GET list/detail/laporan/export, `action="tambah"` untuk POST, `action="edit"` untuk PUT/PATCH.
  - Endpoint lookup (`/units/lookup`, `/items/lookup`) minimal wajib `current_user_id_or_401(request)` dan hanya mengembalikan field non-sensitif (ID, kode, nama, satuan, stok cabang scope).
  - Route laporan & export wajib memeriksa `menu_key` masing-masing (`generalaffair.report.stationery-*`) agar role `QAC` tetap mendapat akses laporan namun ditolak (403) pada endpoint mutasi/master.
- **Scope cabang — Mutasi Stok, By-ID, Laporan, & Export (A3, A4, A11, B3)**:
  - Seluruh endpoint tulis (`POST /items`, `POST /stationery/{tx_type}`) menentukan `branch_code` dari `resolve_branch(request, requested)` di BFF; field `branch_code` dari body client **diabaikan/ditimpa**.
  - Seluruh endpoint list (`GET /items`, `GET /stationery/{tx_type}`) dan 5 laporan/export (`GET /report/stationery-*`, `/export.xlsx`) wajib meneruskan `branch` hasil `resolve_branch(request, requested)`. User dengan `branch_access='single'` yang meminta cabang lain atau `ALL` mendapat `403 BRANCH_DENIED`.
  - Seluruh endpoint by-id (`GET/PUT /stationery/{tx_type}/{tx_id}`) wajib meneruskan `branch_scope(request)` dan diverifikasi di `api-python` via `in_scope` (404 jika milik cabang lain atau `invtranstype` tidak cocok dengan path `{tx_type}`).
  - Lookup `items/lookup` dan perhitungan stok pada mutasi selalu membaca `personalia.inventorystock` untuk `(inv_id, branch_code)` milik cabang scope saja; tidak boleh menggunakan `inv_stock_id` kiriman client.
- **Identitas pelaku (A5, B5)**:
  - `session_json(request, identity=("inputuser",), force_branch=True)` pada create dan `identity=("edituser",)` pada update di BFF. Di `api-python`, wajib `require_actor(...)` tanpa fallback `'SYSTEM'`.
- **Integritas Mutasi Stok & Transaksi Atomik (B1, B2, B4, B14, B15)**:
  - Semua query SQL memakai parameter asyncpg (`$1..$n`); `ORDER BY` divalidasi via whitelist dict; error memakai `safe_error(e)`.
  - Seluruh mutasi stok (`receipt`, `return`, `usage`, `disposal`, `stock-opname`) berjalan dalam **satu** `async with conn.transaction():`.
  - Kunci baris `personalia.inventorystock` menggunakan `SELECT invstockid, qty FROM personalia.inventorystock WHERE invid=$1 AND branchcode=$2 FOR UPDATE` (urutkan `inv_id` menaik sebelum lock untuk mencegah deadlock multi-item!). Jika baris belum ada, buat dulu secara aman (`INSERT ... ON CONFLICT (invid, branchcode) DO NOTHING`) lalu `FOR UPDATE`.
  - Validasi server-side: `items` tidak boleh kosong, tidak boleh ada `inv_id` duplikat dalam 1 transaksi (atau gabung sebelum lock), `qty > 0` untuk `receipt`/`return`/`usage`/`disposal` dan `qty >= 0` untuk `stock-opname`, tolak `NaN`/`Inf`. Untuk transaksi keluar (`return`/`usage`/`disposal`), tolak (422) jika `qty > current_qty`.
  - Untuk `PUT` (jika diizinkan sesuai Keputusan #1): kunci header `transaction` + `inventorystock` dengan `FOR UPDATE`, cek tidak melebihi batas opname/stok, balikkan efek item lama lalu terapkan item baru secara atomik.
- **Export Excel & Formula Injection (B10, B16, F8)**:
  - Seluruh sel string (`inv_code`, `inv_name`, `unit_code`, `receive_by`, `po_number`, `transaction_no`, `description`) di `report-api/.../export.py` wajib ditulis melalui `app.shared.xlsx.safe_cell()`.
  - Laporan hanya menampilkan metadata inventaris dan nama penerima internal (`receive_by`); tidak ada PII sensitif (NIK/NPWP/rekening).
- **Frontend & Logging (D1–D4, E1–E3, F1–F11)**:
  - Tidak ada `v-html`, tidak ada akses langsung ke `:8000`/`:8010`, tidak ada `console.log` payload, tidak ada logging body/DSN/secret.

---

## 7. Keputusan Terbuka (Menunggu Konfirmasi Sebelum Implementasi)

1. **Kebijakan Edit & Void Transaksi ATK / Stock Opname:**
   - *Konteks*: Legacy membolehkan edit bebas via `DeleteAllTransactItems()`, kecuali Stock Opname yang rusak (`DeleteAllTransactItems` dikomentari), dan tidak punya fitur hapus.
   - *Opsi A (Rekomendasi)*: Untuk 4 transaksi mutasi (`receipt`, `return`, `usage`, `disposal`), izinkan **Edit** hanya selama `transaction_date` tidak mendahului Stock Opname terakhir di cabang tsb (dengan lock `FOR UPDATE` + validasi stok tidak negatif). Untuk **Stock Opname**, jadikan **immutable** setelah simpan (koreksi dilakukan dengan membuat Stock Opname baru). Tidak ada DELETE fisik.
   - *Opsi B*: Semua 5 transaksi boleh di-edit bebas dengan lock & rollback stok lama.
2. **Maker-Checker (Otorisasi SPVGA):**
   - *Konteks*: Legacy `fInventory_data.py` punya dead code `save()` menuju `otorisasi` (`HR003`/`HR004`), namun di runtime semua master & 5 transaksi ATK berjalan langsung tanpa otorisasi.
   - *Opsi A (Rekomendasi)*: Direct write teraudit (`inputuser`/`edituser`, `FOR UPDATE`, `role_menu_permission` membatasi siapa yang punya aksi `tambah`/`edit`).
   - *Opsi B*: Wajibkan `save-and-submit` otorisasi `SPVGA` untuk Stock Opname dan/atau Master ATK baru.
3. **Pembersihan Data Dev (`inventorystock` 78 Baris `branchcode IS NULL`) & Constraint:**
   - *Opsi A (Rekomendasi)*: Jalankan migration pembersihan 78 baris `inventorystock` (`branchcode IS NULL AND qty = 0`, tidak direferensikan item transaksi) + tambah `UNIQUE (invid, branchcode)` & `NOT NULL` pada `branchcode`.
   - *Opsi B*: Pertahankan data apa adanya dan tambahkan `WHERE branchcode IS NOT NULL` di seluruh query.
4. **Perilaku Laporan Rekap ATK (`fLapRekapATK`) & Bug Legacy `R`/`T`:**
   - *Konteks*: Legacy `fLapRekapATK_data.py` menukar kolom `R` dan `T` pada perhitungan `StokAwal` pra-periode, memotong rentang ke tanggal Stock Opname bila ada opname di tengah periode, dan rawan double-count transaksi pada hari yang sama dengan opname.
   - *Opsi A (Rekomendasi)*: Perbaiki bug swap `R`/`T`, gunakan tanggal + `transactionid` opname terakhir sebelum `date_from` sebagai acuan `StokAwal` (atau ikuti acuan opname dalam periode dengan batas `transactionid > opname_tx_id` di hari yang sama agar tidak double-count), dan tampilkan banner periode efektif di UI.
   - *Opsi B*: Pertahankan hanya mutasi dalam rentang `[date_from, date_to]` tanpa memotong ke tanggal opname di tengah periode (opname di tengah periode dicatat sebagai kolom penyesuaian `Opname` terpisah).
5. **Penomoran `transactionno` & Label `ponumber`:**
   - *Opsi A (Rekomendasi)*: Auto-generate `transactionno` di server memakai `personalia.custom_idgen` (`idname='TRANSACTION'`, format `{YYYY}{M}.{BranchCode}.{0000001}` sesuai `InventoryScp.py`), read-only di form UI, dan standarkan label `ponumber` menjadi `"No. PO / Invoice"`.
   - *Opsi B*: Izinkan input manual `transactionno` seperti form legacy.
6. **Tabel Legacy Kosong (`invreceivetransaction`, `normalinv*`):**
   - *Opsi A (Rekomendasi)*: Tetap tulis/baca ke 7 tabel aktif (`inventoryunit`, `inventory`, `inventorystock`, `transaction`, `transactionitem`, `inventorytransaction`, `inventorytransactionitem`) sesuai pemetaan aktual `personalia.mdt` dan `mziss_laz_dev`; tabel `normalinvtransactitem` (20 baris lama) dibiarkan read-only sebagai arsip.
7. **Visibilitas Cabang untuk Peran `QAC` & `SPVGA`:**
   - *Opsi A (Rekomendasi)*: Terapkan `resolve_branch` seragam di semua endpoint (termasuk 5 laporan); user pusat (`QAC`/`SPVGA`) diberi `branch_access='all'` pada konfigurasi user sehingga dapat memfilter per cabang atau semua cabang, sedangkan operator cabang terkunci ke cabangnya.
8. **Konsolidasi Menu Duplikat & File Legacy Mati:**
   - *Opsi A (Rekomendasi)*: Gabungkan `Parameter › Alat Tulis Kantor` dan `Aset dan ATK › List Alat Tulis Kantor` menjadi satu halaman Master ATK (menampilkan daftar item + stok cabang) di bawah satu `menu_key` (`generalaffair.parameter.stationery-item`, dengan tautan di grup yang disepakati), serta abaikan file mati legacy (`fStockOpnameATK`, `QStockOpnameATK`, `MnuPemakaianATK`, `pMnuInventoryUnit`).
