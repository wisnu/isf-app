# TSD Finance — Penghimpunan Dana (penghimpunan · SD001)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Finance · review DB & alur proses |
| Fungsi | Input penerimaan ZIS (uang masuk ke dana produk, kas/bank/aset bertambah) — maker-checker lewat `otorisasi.submission` |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.transactions.fund_collection` (aksi `view` / `tambah` / `edit`) |
| entity_type | `penghimpunan` (FROZEN; modul `keuangan`) |
| Kode transaksi | `SD001` (limit: `ENTITY_TRANSACTION_CODE['penghimpunan']`) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/fund-collection/{FundCollectionCreateView,FundCollectionListView}.vue`, `modules/finance/routes.ts:183-199` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:12-105` (lookup, list, detail), `bff-api/app/modules/finance/monitoring.py:622-668` (save-and-submit) |
| File acuan api-python | `api-python/app/modules/finance/transaction/fund_collection/{router,schema,service,repo}.py`; helper `fund_distribution/repo.py` (`get_cashaccount`, `get_branch_cash`, `fetch_rekening`, `fetch_products`); list/detail/lookup di `finance/upload/collection/router.py:236-318` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker umum
> (save-and-submit, approve, dispatcher, sweeper) ada di [00-authorization.md](00-authorization.md) — di sini hanya
> bagian yang spesifik penghimpunan.

Ringkasan:

1. Operator mengisi form (tanggal, donatur opsional, jenis pembayaran `C/B/K/A`, item produk) lalu **Simpan & Submit** →
   `POST /api/finance/monitoring/authorization/save-and-submit/` dengan `entity_type='penghimpunan'`.
2. **Tidak ada validasi bentuk payload saat submit**; payload disimpan apa adanya di `otorisasi.submission.payload` (JSONB).
   Total nominal (Σ `items[*].amount`) dibandingkan dengan limit user: ≤ limit → langsung dispatch (AUTHORIZED), selain itu PENDING.
3. Posting ke tabel bisnis **hanya** terjadi di dispatcher `fund_collection.service.create_from_payload` (saat bypass-limit atau
   sesudah supervisor approve): 1 transaksi DB yang menulis `transactionbatch` (bila belum ada), `transaction`, `journalblock`,
   `journal`, `transactionitem` (N item produk **C** + 1 item pembayaran **D**), `accounttransactionitem`, `journalitem`,
   `UPDATE financialaccount.balance` (+), `UPDATE transaction.journalno`, `transhistoryofchanges`.
4. Tidak ada jalur POST langsung ke tabel transaksi (dihapus karena alasan keamanan — `bff-api/.../transaction.py:102-105`,
   `upload/collection/router.py:321-322`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /finance/transactions/fund-collection[/create|/edit/:id]<br/>guard meta.menu_key"]
        A2["A2 Form FundCollectionCreateView"]
        A3["A3 Lookup produk · rekening · donor · limit"]
        A4["A4 Simpan & Submit"]
        A5["A5 Daftar + draft/pending (ListView)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu('finance.transactions.fund_collection', 'tambah')<br/>resolve_branch · user_id dari session"]
    end
    subgraph API["api-python"]
        B2["B2 PenghimpunanCreate (pydantic) — baru dipakai saat dispatch"]
        B3["B3 Validasi: _resolve_payment · amount > 0"]
        B4["B4 INSERT otorisasi.submission · hitung total · cek limit"]
        B5["B5 create_fund_collection (1 transaksi DB)"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission")]
        T[("transaction.* · financialaccount")]
    end
    subgraph F1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        A2 --> A3 --> A4 --> B1 --> B4 --> S
        B4 --> L{"total ≤ limit?"}
    end
    L -- "Ya (bypass)" --> B2
    L -- "Tidak → PENDING" --> Q(["Antrian Otorisasi → approve (00#cell-b5) → PROCESSING"])
    Q -. BackgroundTask .-> B2
    subgraph F2["② SESUDAH APPROVE / BYPASS — dispatcher"]
        B2 --> B3 --> B5 --> T
        B5 --> AU[("UPDATE submission AUTHORIZED")]
        B3 -- "gagal" --> PE[("PENDING + dispatch_error (approve) / DRAFT + HTTP error (bypass)")]
    end
    A5 -. GET list / detail .-> T
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, draft, submit, revisi, hapus draft | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B4 |
| [B2](#cell-b2) | Model input | DISPATCH | B4 / approve | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN & DISPATCH | B2 | B5 |
| [B4](#cell-b4) | Simpan submission & keputusan limit | SIMPAN | B1 | 00#cell-b5 / B2 |
| [B5](#cell-b5) | Posting (B5.1–B5.9) | DISPATCH | B3 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |
| [B7](#cell-b7) | Query baca (list/detail/lookup) | Referensi | A3, A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/finance/transactions/fund-collection` | `finance-transactions-fund-collection` | `FundCollectionListView.vue` | `finance.transactions.fund_collection` |
| `/finance/transactions/fund-collection/create` | `finance-transactions-fund-collection-create` | `FundCollectionCreateView.vue` | idem |
| `/finance/transactions/fund-collection/edit/:id` | `finance-transactions-fund-collection-edit` | `FundCollectionCreateView.vue` (`:id` = **id submission**, bukan id transaksi) | idem |

Rujukan: `web-vue/src/modules/finance/routes.ts:183-199`; key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:41`.

```python
# app/router/guards.ts:25-28 (beforeEach)
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})      # kosmetik; BFF tetap 403 MENU_DENIED
```

- Gating tombol/aksi memakai data `auth.menus` (snapshot login). Detail baris transaksi mengarah ke route `finance-transactions-history-detail`
  (`FundCollectionListView.vue:184-189`, dokumen [14-transaction-history.md](14-transaction-history.md)).
- Aksi per baris submission di list view: **Submit/Edit** (status `DRAFT`), teks "Menunggu otorisasi" (`PENDING`),
  **Revisi/Hapus** + tooltip alasan (`REJECTED`) — `FundCollectionListView.vue:280-330`.
- Hak yang dibutuhkan di BFF: `view` (GET lookup/list/detail), `tambah` (POST save-and-submit), `edit` (PUT revisi, POST `/submission/{id}/submit`), `hapus` (DELETE draft) — lihat [B1](#cell-b1).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Layar `FundCollectionCreateView.vue` (2 panel: kiri = header + pembayaran, kanan = detail produk). Komponen: `DateField`, `Input`,
`SearchSelect` (mode `remote` untuk donatur), `AmountInput`, `Button`, `Alert`; `<textarea>` native untuk Keterangan, `<input>` native untuk Kode Aset.

**Header**

| Label | v-model (state) | Tipe | Wajib (tanda `*`) | Validasi FE (`validate()` :197-207) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Tanggal | `actualDate` (default `todayIso()`) | ISO `YYYY-MM-DD` | ya | `!actualDate` → "Tanggal transaksi wajib diisi" | `DateField` | `actual_date` |
| No. Referensi | `referenceNo` | string | tidak | – | `Input` | `reference_no` (`'' → null`) |
| Keterangan | `description` | string | tanda `*` ada, **tidak divalidasi** ⚠ | – | `<textarea>` | `description` |
| Disetor Oleh | `paidTo` (default `auth.user.username`) | string | tidak | – | `Input` | `paid_to` (`'' → null`) |
| Cari Donatur | `donorSelectedValue` → mengisi `donorId/donorNo/donorName` | string | tidak (opsional) | – | `SearchSelect remote` | `donor_id` |
| No. / Nama Donatur (manual) | `donorNo`, `donorName` (tampil bila belum pilih donatur) | string | tidak | – | `Input` | `donor_no`, `donor_name` (`'' → null`) |
| Jenis Pembayaran | `paymentType` (default `'C'`) tab: C Kas Cabang · B Bank · K Kas Kecil · A Aset/GL | `'B'|'C'|'K'|'A'` | ya | – | tombol tab | `payment_type` |
| Rekening Bank / Kas Kecil | `paymentAccountNo` | string \| null | ya bila `paymentType ≠ 'C'` | "Rekening pembayaran wajib dipilih" | `SearchSelect` | `payment_account_no` |
| Kode Aset (tipe A) | `paymentAccountNo` (input teks bebas) | string | ya | idem | `<input>` | `payment_account_no` ⚠ (lihat [Catatan](#catatan-review) #1) |
| Cabang Produk | `productBranchCode` (default `'001'`) | string | – | – | `Input` | `product_branch_code` |
| (tidak ada UI) | `rate` = 1.0, `currencyCode` = `'IDR'` | number/string | – | – | – | `rate`, `currency_code` |

**Item produk** (`items[]`, tombol "+ Tambah Item" / `Alt+N`, hapus per baris)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Produk | `item.product_id` (via `onProductSelected` :187-195 → mengisi `account_no`, `fund_entity`, `description` dari produk) | number | ya | "Semua item harus memiliki produk yang dipilih" | `SearchSelect` | `product_id`, `account_no`, `fund_entity` |
| Jumlah (Rp) | `item.amount` | number | ya | `!amount || amount <= 0` → "Jumlah item harus lebih dari 0" | `AmountInput` | `amount` |
| Keterangan | `item.description` (default = nama produk) | string | tidak | – | `Input` | `description` (`item.description || description`) |
| (tidak ada UI) | `percentage_of_amil` (selalu 0) | number | – | – | – | `percentage_of_amil` ⚠ (diabaikan BE) |

Validasi lain: tombol submit nonaktif bila `loading || items.length === 0` (:550); minimal 1 item ("Minimal satu item produk harus diisi").
Panel "Limit info" (:517-539) menampilkan total, limit user, dan apakah transaksi akan langsung efektif (`willBypass`, :117-119):
`hasLimit && total > 0 && total <= nilaiLimit`.

> Output: state form di memori; belum ada request tulis.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Semua GET lewat `shared/api/client.ts` (`api.get`, kredensial cookie). Error lookup **ditelan** (`.catch(() => [])`) sehingga daftar kosong tanpa pesan.

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` (sekali) | `GET /api/finance/transaction/fund-collection/lookup/product?branch_code={productBranchCode}` | Opsi produk (`product_id`, `account_no`, `fund_entity`) | `…CreateView.vue:132-136` |
| `onMounted` + tiap ganti tab pembayaran | `GET …/lookup/account?type=bank\|petty\|cabang` (`B→bank`, `K→petty`, `C→cabang`, `A→bank`) | Opsi rekening (`account_no`, `account_name`, `cash_code`) | `:138-143`, `:163-167` |
| Tiap ketikan di SearchSelect donatur | `GET …/lookup/donor?q={q}` | Opsi donatur (maks 20; token respons usang dibuang via `donorReq`) | `:145-161` |
| `onMounted` (bukan mode edit) | `GET /api/finance/monitoring/authorization/user-limit/?entity_type=penghimpunan` | `nilai_limit`, `has_limit` untuk panel limit | `:303-317` |
| Mode edit (`:id`) | `GET /api/finance/monitoring/authorization/submission/{id}` | Isi ulang form dari `payload` submission | `:209-244` |

Catatan perilaku: lookup produk **tidak dimuat ulang** saat field "Cabang Produk" diubah; untuk user single-branch dengan `primary_branch ≠ '001'`,
request awal (`branch_code=001`) ditolak BFF `403 BRANCH_DENIED` dan ditelan → daftar produk kosong ⚠ ([Catatan](#catatan-review) #5).

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submit():                                    # FundCollectionCreateView.vue:246-301
    err = validate()
    if err: toast.error(err); return
    loading = True; errorMsg = None
    try:
        payload = {...}                          # bentuk di bawah
        if isEditMode:                           # revisi submission REJECTED
            res = api.put(f'/api/finance/monitoring/authorization/save-and-submit/{editId}', {'payload': payload})
        else:
            res = api.post('/api/finance/monitoring/authorization/save-and-submit/',
                           {'entity_type': 'penghimpunan', 'module': 'keuangan', 'payload': payload})
        if res.status == 'AUTHORIZED': toast.success('Transaksi berhasil — langsung efektif')
        else:                          toast.success('Transaksi dikirim — menunggu otorisasi')
        router.push('finance-transactions-fund-collection')
    except Exception as e:
        errorMsg = e.message; toast.error('Gagal menyimpan transaksi')
    finally:
        loading = False
```

Contoh payload request (nama field asli; contoh pembayaran Bank, 2 item):

```json
{
  "entity_type": "penghimpunan",
  "module": "keuangan",
  "payload": {
    "actual_date": "2026-12-07",
    "reference_no": "INV-0012",
    "description": "Penerimaan ZIS donatur A",
    "paid_to": "RAIS",
    "donor_id": 1523,
    "donor_no": "D-000123",
    "donor_name": "Ahmad",
    "payment_type": "B",
    "payment_account_no": "1.1.02.001",
    "rate": 1.0,
    "currency_code": "IDR",
    "product_branch_code": "001",
    "items": [
      { "product_id": 11, "account_no": "4.1.01.001", "amount": 1000000, "description": "Zakat Maal", "fund_entity": 1, "percentage_of_amil": 0 },
      { "product_id": 14, "account_no": "4.2.01.001", "amount": 500000,  "description": "Infaq Umum", "fund_entity": 2, "percentage_of_amil": 0 }
    ]
  }
}
```

Field model yang **tidak pernah dikirim** FE: `asset_code`, `asset_currency`, `marketer_id`, `sponsor_id`, `volunteer_id`.

Respons sukses (diunwrap `api.post` → `data`): `{ "submission_id": 981, "status": "PENDING"|"AUTHORIZED", "transaction_id": null|123456, "bypassed_auth": bool }`
(`monitoring/authorization/service.py:540-584`).

| HTTP / kode | Sumber | Tampilan FE |
|---|---|---|
| 401 `UNAUTHORIZED` | BFF `current_user_id_or_401` | `unauthorizedHandler` → ke login |
| 403 `MENU_DENIED` | BFF `require_menu` (tanpa hak `tambah`/`edit`) | toast "Gagal menyimpan transaksi" + `Alert` pesan server |
| 403 `BRANCH_DENIED` | `resolve_branch` (single-branch minta cabang lain) | idem |
| 400 | api-python: `entity_type 'x' tidak dikenal` (`service.py:594`) | idem |
| 409 | api-python: `Submission sudah diproses` (klaim bypass/revisi gagal) | idem |
| 5xx | dispatcher gagal di jalur bypass (exception non-HTTP) | idem; submission jadi `DRAFT` ([B6](#cell-b6)) |
| 422 `VALIDATION_ERROR` | **tidak muncul dari save-and-submit** (payload tidak divalidasi) — validasi pydantic baru terjadi saat dispatch ([B2](#cell-b2)) | – |

`loading` mengunci tombol (`:disabled="loading || items.length === 0"`), direset di `finally`.

> Output: 1 baris `otorisasi.submission` (lihat [B4](#cell-b4)); tabel transaksi **belum** tersentuh kecuali jalur bypass-limit.

<a id="cell-a5"></a>
### Cell A5 · Daftar, draft, submit, revisi, hapus draft

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Query: [B7](#cell-b7)

`FundCollectionListView.vue` — `onMounted(load)` (auto-load saat dibuka; filter default hari ini). Paginasi **di atas tabel** (`TablePagination`), default 25/halaman, teks "Showing X–Y of Z records".

| Aksi | Endpoint BFF | Kondisi | Rujukan |
|---|---|---|---|
| Muat daftar transaksi | `GET /api/finance/transaction/fund-collection/?begin&end&page&page_size[&search]` | tombol "Tampilkan"/Enter | `:93-136` |
| Muat draft/pending milik sendiri | `GET /api/finance/monitoring/authorization/my-submissions/?entity_type=penghimpunan` (paralel dengan di atas) | idem | `:109-111` |
| Submit draft | `POST /api/finance/monitoring/authorization/submission/{id}/submit` | status `DRAFT` | `:139-150` |
| Edit draft / Revisi | navigasi ke route `…-edit` (`:id`) → [A4](#cell-a4) `PUT save-and-submit/{id}` | `DRAFT` / `REJECTED` | `:152-154` |
| Hapus | `DELETE /api/finance/monitoring/authorization/submission/{id}` | status `REJECTED` (tombol hanya muncul di sini) | `:156-167` |
| Detail | route `finance-transactions-history-detail` (`/{transaction_id}`) | klik baris transaksi | `:184-189` |

Label status transaksi (`authLabel` :169-176): `authstatus='T'`+`authaction='R'` → "Ditolak"; `'T'` → "Disetujui"; `'F'` → "Belum Otorisasi"; selain itu → "Pending".
Label channel: `P` Kas Kecil, `R` Kas Cabang, `A` Bank, `G` Aset/GL (:72-74). Detail alur DRAFT→PENDING→… ada di [00-authorization.md](00-authorization.md).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B4](#cell-b4)

| Method + path (BFF) | Guard | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `POST /api/finance/monitoring/authorization/save-and-submit/` | `_check_dynamic_menu(request, 'penghimpunan', _submission_action(body))` → `require_menu('finance.transactions.fund_collection', action='tambah')` (tanpa `payload.action` → default `tambah`) | `resolve_branch(request, body.branch_code ‖ payload.branch_code)` | `POST /api/finance/monitoring/authorization/save-and-submit/?user_id=&branch_code=` | `monitoring.py:622-637`, `:141-160`, `:98-105`, `:690-695` |
| `PUT …/save-and-submit/{id}` | `_precheck_any('edit')` + fetch detail (`branch_scope`) + `_check_dynamic_menu(entity, 'edit')` | `branch_scope` (`scope_branch`) | `PUT …/save-and-submit/{id}?user_id=&scope_branch=` | `monitoring.py:640-668` |
| `GET …/user-limit/?entity_type=penghimpunan` | `_check_dynamic_menu(…, 'view')` | – | `GET …/user-limit/?user_id=&entity_type=` | `monitoring.py:671-687` |
| `GET /api/finance/transaction/fund-collection/lookup/{product,account,donor}` | `require_menu(_MENU)` (aksi turunan method → `view`) | lihat tabel B7 | – | `transaction.py:25-65` |
| `GET …/fund-collection/` , `GET …/fund-collection/{id}` | idem | `_session()` / `branch_scope` | `/api/finance/fund-collection/…` | `transaction.py:68-99` |

Pemetaan entity→menu: `_ENTITY_MENU['penghimpunan'] = 'finance.transactions.fund_collection'` (`monitoring.py:17`).
Penentuan cabang (`session_ctx.resolve_branch`, `bff-api/app/services/session_ctx.py:56-79`):

```python
def resolve_branch(request, requested):
    if session.branch_access == 'all':
        return requested or session.primary_branch or '001'        # DEFAULT_BRANCH = '001'
    if not session.primary_branch: tolak(403, 'BRANCH_DENIED', 'User tidak memiliki cabang utama')
    if requested and requested != session.primary_branch:
        tolak(403, 'BRANCH_DENIED', f"Akses ke cabang '{requested}' tidak diizinkan")
    return session.primary_branch
```

- FE tidak mengirim `branch_code`, sehingga `branch_code` submission = `primary_branch` user (atau `'001'` bila all-access tanpa primary).
- BFF **tidak** meng-inject/menimpa field di `payload`; yang dikirim sebagai query: `user_id` (dari `request.session['user_id']`) dan `branch_code`. `payload.product_branch_code` (dari FE) tidak disentuh.
- `user_id` kemudian dipakai sebagai `submitted_by` dan, saat dispatch, sebagai `inputer` transaksi (UPPER di service).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4) / approve · Lanjut: [B3](#cell-b3)

Skema `SaveAndSubmitIn` (`monitoring/authorization/schema.py`): `entity_type: str`, `module: str`, `payload: dict[str, Any]` — **tanpa** isi payload terstruktur.
`PenghimpunanCreate(**payload)` baru dibentuk di `create_from_payload` (`fund_collection/service.py:233-237`), yaitu **saat dispatch**.

`PenghimpunanCreate` (`fund_collection/schema.py:25-57`):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | str | ya | – | `date.fromisoformat(v)` (ValueError bila bukan ISO) |
| `reference_no` | str \| None | tidak | None | – |
| `description` | str | tidak | `''` | – |
| `paid_to` | str \| None | tidak | None | – |
| `donor_id` | int \| None | tidak | None | – |
| `donor_no` / `donor_name` | str \| None | tidak | None | – |
| `marketer_id` | int \| None | tidak | None | – |
| `sponsor_id` | int \| None | tidak | None | – |
| `volunteer_id` | str \| None | tidak | None | – |
| `payment_type` | Literal `'K','C','B','A'` | ya | – | enum |
| `payment_account_no` | str \| None | tidak | None | – |
| `asset_code` / `asset_currency` | str \| None | tidak | None | – |
| `rate` | float | tidak | `1.0` | – (tidak ada batas > 0) |
| `currency_code` | str | tidak | `'IDR'` | – |
| `product_branch_code` | str | ya | – | – |
| `items` | list[`PenghimpunanItem`] | ya | – | `items tidak boleh kosong` |

`PenghimpunanItem` (:9-22): `product_id: int` (ya), `account_no: str` (ya), `amount: float` (ya; validator `amount harus > 0`), `description: str = ''`,
`fund_entity: int` (ya), `percentage_of_amil: float = 0.0`.
Peta konstanta: `CHANNEL_CODE_MAP = {'K':'P','C':'R','B':'A','A':'G'}` (:6).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B5](#cell-b5) · Gagal: [B6](#cell-b6)

**(a) Saat save-and-submit** (`monitoring/authorization/service.py:587-599`) — satu-satunya validasi isi:

```python
config = sql("B3.a", entity_type)                       # otorisasi.entity_config
if not config: tolak(400, f"entity_type '{entity_type}' tidak dikenal")
# TIDAK ada validasi payload; 'penghimpunan' tidak ada di _HOLD_GUARD_PROVIDERS (service.py:105-120) → nullcontext
```

```sql
-- B3.a  authorization/repo.py:200-203 (get_entity_config)
SELECT * FROM otorisasi.entity_config WHERE entity_type = $1;
```

**(b) Saat dispatch** (`fund_collection/service.py:75-100`, helper `_resolve_payment` :38-72):

```python
req = PenghimpunanCreate(**payload)                     # B2: ValidationError → dispatch gagal
journal_code  = '10' if req.product_branch_code == branch_code else '15'    # :86
total_amount  = sum(item.amount for item in req.items)                      # :87 (float)
channel_code  = CHANNEL_CODE_MAP[req.payment_type]                          # :88

def _resolve_payment(req, branch_code):                                     # → (accountno, coa, cash_code)
    if req.payment_type == 'B':
        ca = sql("B3.b", account_no=req.payment_account_no or '')
        if not ca: raise ValueError(f'Rekening bank {req.payment_account_no} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), (ca.cashcode or 'BANK')
    elif req.payment_type == 'K':
        ca = sql("B3.b", account_no=req.payment_account_no or '')
        if not ca: raise ValueError(f'Rekening kas kecil {req.payment_account_no} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), (ca.cashcode or 'KAS')
    elif req.payment_type == 'C':
        ca = sql("B3.c", branch=branch_code, currency=req.currency_code)
        if not ca: raise ValueError(f'Rekening kas cabang {branch_code} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), 'KAS'
    elif req.payment_type == 'A':
        code = req.asset_code or ''                     # ⚠ payment_account_no TIDAK dipakai
        return code, code, 'ASET'
```

```sql
-- B3.b  get_cashaccount — fund_distribution/repo.py:178-186 (dipakai tipe B & K)
SELECT ca.accountno, ca.accountinterface, ca.cashaccounttype,
       ca.cashcode, fa.currencycode, fa.branchcode
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;                                -- $1 = payload.payment_account_no

-- B3.c  get_branch_cash — fund_distribution/repo.py:189-198 (dipakai tipe C)
SELECT ca.accountno, ca.accountinterface
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.cashaccounttype = 'R' AND fa.branchcode = $1
  AND fa.currencycode = $2
LIMIT 1;                                                -- $1 = branch_code submission, $2 = payload.currency_code
```

Hal yang **tidak** divalidasi di BE (lihat Catatan): kepemilikan cabang `payment_account_no`; keberadaan `items[].account_no` di `financialaccount`;
konsistensi `fund_entity` dengan produk (`product_id` tidak dipakai sama sekali); panjang kolom (`description` ≤ 100, `paid_to` ≤ 30, `reference_no` ≤ 30,
`donor_no` ≤ 20, `donor_name` ≤ 150, `volunteer_id` ≤ 10 — kolom `varchar` di DB); `rate > 0`; kecocokan `currency_code` dengan mata uang rekening.

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: approve → [00#cell-b5](00-authorization.md#cell-b5); bypass → [B2](#cell-b2); mekanisme umum [00#cell-b3](00-authorization.md#cell-b3)

```python
async def save_and_submit(entity_type, module, payload, user_id, branch_code):          # service.py:587-599
    config = get_entity_config(entity_type)
    if not config: tolak(400, ...)
    nilai_limit = get_user_limit_for_entity(user_id, entity_type)      # SQL B4.b; 0.0 bila tak ada mapping
    async with _submit_guard(...):                                      # nullcontext untuk penghimpunan
        sub_id = sql("B4.a", ...)                                       # INSERT submission (status default DRAFT)
        return await _decide_and_finalize(sub_id, entity_type, payload, user_id, branch_code, nilai_limit)

async def _decide_and_finalize(...):                                    # service.py:540-584
    total = compute_total_amount('penghimpunan', payload)               # _sum_items_amount (:444-460)
    bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit \
               and entity_type not in HOLD_GUARDED_ENTITIES
    if bypassed:
        if not claim_for_bypass_dispatch(sub_id, 'DRAFT'):  tolak(409, 'Submission sudah diproses')   # B4.c
        try:
            result_entity_id = await dispatcher(payload=dict(payload), user_id=user_id, branch_code=branch_code)  # → B2/B5
        except Exception:
            revert_processing(sub_id, 'DRAFT', None); raise
        insert_approval_log(sub_id, 0, 'SYSTEM_AUTO', 'APPROVED', 'Dalam limit')
        _finalize_after_dispatch(sub_id, result_entity_id)               # AUTHORIZED
        return {'submission_id': sub_id, 'status': 'AUTHORIZED', 'transaction_id': result_entity_id, 'bypassed_auth': True}
    else:
        submit_submission(sub_id)                                        # DRAFT → PENDING
        return {'submission_id': sub_id, 'status': 'PENDING', 'transaction_id': None, 'bypassed_auth': False}
```

```sql
-- B4.a  authorization/repo.py:9-23 — status/level memakai default kolom
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5)
RETURNING id;
-- $1 'penghimpunan' · $2 'keuangan' (dari FE) · $3 branch_code (BFF resolve_branch) · $4 json.dumps(payload) · $5 user_id session

-- B4.b  authorization/repo.py:217-231 — limit user untuk SD001
SELECT lt.nilai_limit
FROM enterprise.limittransaksi lt
JOIN transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE lt.id_user = UPPER($1) AND tt.transactioncode = $2    -- $2 = ENTITY_TRANSACTION_CODE['penghimpunan'] = 'SD001'
LIMIT 1;

-- B4.c  authorization/repo.py:343-356 — klaim atomik jalur bypass
UPDATE otorisasi.submission
SET status = 'PROCESSING', dispatch_started_at = NOW(), dispatch_error = NULL, updated_at = NOW()
WHERE id = $1 AND status = $2 AND dispatched_at IS NULL     -- $2 = 'DRAFT'
RETURNING id;
```

Perhitungan total untuk limit: `Σ items[*].amount` (float); `None` (fail-closed → PENDING) bila `items` bukan list/kosong, ada `amount` null/non-numerik, NaN, atau negatif.
Rate **tidak** dikalikan. Revisi `REJECTED` memakai `update_and_submit` (`service.py:602-622`; `update_payload_if_status` → status `DRAFT`, lalu `_decide_and_finalize` yang sama).
Approve oleh supervisor (cek self-approve, level, `PROCESSING`, BackgroundTask `execute_dispatch`): [00#cell-b5](00-authorization.md#cell-b5); dispatcher dipanggil dengan
`user_id = submission.submitted_by` dan `branch_code = submission.branch_code` (`router.py:196-225`, `service.py:288-332`) — jadi `inputer` transaksi = pembuat submission, **bukan** approver.

> Output: 1 baris `otorisasi.submission` (+ `approval_log` `SYSTEM_AUTO` bila bypass). Registrasi dispatcher: `service.py:26` (`register_dispatcher('penghimpunan', fund_collection_service.create_from_payload)`).

<a id="cell-b5"></a>
### Cell B5 · Posting (dispatcher `create_from_payload` → `create_fund_collection`)

> 🧭 Tahap: DISPATCH · Dari: [B3](#cell-b3) · Sub: B5.1 → B5.9 · Lanjut: [B6](#cell-b6) · Mekanisme dispatcher umum: [00#cell-b6](00-authorization.md#cell-b6)

Batas transaksi DB: seluruh B5.1–B5.9 berada dalam **satu** `async with pool.acquire() as conn: async with conn.transaction():`
(`service.py:90-91`) → rollback otomatis bila exception. Pengecualian: `get_cashaccount` / `get_branch_cash` memakai koneksi pool lain (read-only, di luar transaksi). Tidak ada `FOR UPDATE`;
tidak ada idempotensi di dalam fungsi ini (idempotensi dijaga klaim `dispatch_started_at` di otorisasi — 00).

```python
async def create_fund_collection(req, user_id, branch_code):                  # service.py:75-230
    now = utcnow_naive(); actual_date = date.fromisoformat(req.actual_date); year = actual_date.year
    async with conn.transaction():
        batch_id = _get_or_create_batch(conn, actual_date, user_id, branch_code, now)       # B5.1
        pay_acct, pay_coa, cash_code = _resolve_payment(conn, req, branch_code)             # B3
        seq  = nextval('transaction.seq_transactionnumber')
        transaction_no = f"KM-{year}-{branch_code}-{cash_code}-{seq:07d}"
        jseq = nextval('transaction.seq_transactionnumber')                                 # sequence yang SAMA
        journal_no = f"SD001.{year}.{actual_date.month:02d}.{jseq:07d}"
        transaction_id = nextval('transaction.seq_transaction')
        sql("B5.2")                                                                          # header transaction
        block_id = nextval('transaction.seq_journalblock'); sql("B5.5a"); sql("B5.5b")       # journalblock, journal
        for item in req.items:                                                               # produk = KREDIT
            item_id = nextval('transaction.seq_transactionitem')
            sql("B5.3a"); sql("B5.4a"); sql("B5.6a"); sql("B5.5c")
        pay_item_id = nextval('transaction.seq_transactionitem')                             # pembayaran = DEBIT
        sql("B5.3b"); sql("B5.4b")
        if req.payment_type != 'A': sql("B5.6b")                                             # saldo kas/bank
        sql("B5.5d"); sql("B5.7"); sql("B5.8")                                               # journalitem D, journalno, riwayat
    return {transaction_id, transaction_no}
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · Batch (`transaction.transactionbatch`)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.2

```python
row = sql("B5.1a", actual_date, user_id.upper(), branch_code)
if row: batch_id = row.batchid                    # pakai ulang
else:
    batch_id = nextval('transaction.seq_transactionbatch')
    sql("B5.1b", batch_id, actual_date, user_id.upper(), branch_code)
```

```sql
-- B5.1a  fund_collection/service.py:17-26 (_get_or_create_batch)
SELECT batchid FROM transaction.transactionbatch
WHERE DATE(batchdate) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER BY batchid DESC LIMIT 1;

-- B5.1b  :28-35
INSERT INTO transaction.transactionbatch
(batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, 'Penghimpunan Dana', $3, $4, 'F', 'F');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `nextval('transaction.seq_transactionbatch')` | sequence |
| `batchdate` | `actual_date` | `payload.actual_date` |
| `description` | `'Penghimpunan Dana'` | konstanta |
| `inputer` | `user_id.upper()` | `submission.submitted_by` |
| `branchcode` | `branch_code` | `submission.branch_code` |
| `isclosed` / `isposted` | `'F'` / `'F'` | konstanta |
| `batchno`, `batchtag` | tidak diisi (NULL) | – |

⚠ Pencarian batch tidak memfilter `description` maupun `isclosed` (batch milik user/tanggal/cabang yang sama dipakai bersama modul lain, mis. penyaluran).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Header transaksi (`transaction.transaction`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: B5.1 · Lanjut: B5.3

```sql
-- B5.2  fund_collection/service.py:101-122
INSERT INTO transaction.transaction
(transactionid, transactiondate, transactiontime, actualdate,
 referenceno, description, inputer, transactioncode, channelcode,
 branchcode, authstatus, isposted, batchid,
 donorid, donorno, donorname, marketerid,
 paidto, amount, currencycode, rate,
 transactionno, channelaccountno, sponsorid, volunteerid)
VALUES ($1,$2,$3,$4,$5,$6,$7,'SD001',$8,$9,'P','F',$10,
        $11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22);
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `transactionid` ($1) | `nextval('transaction.seq_transaction')` | sequence |
| `transactiondate` ($2) | `actual_date` | `payload.actual_date` |
| `transactiontime` ($3) | `datetime.now(UTC)` tanpa tzinfo | waktu server (UTC) ⚠ |
| `actualdate` ($4) | `actual_date` | `payload.actual_date` |
| `referenceno` ($5) | `req.reference_no` | payload |
| `description` ($6) | `req.description` | payload |
| `inputer` ($7) | `user_id.upper()` | `submission.submitted_by` |
| `transactioncode` | `'SD001'` | konstanta |
| `channelcode` ($8) | `CHANNEL_CODE_MAP[payment_type]` (K→P, C→R, B→A, A→G) | lookup konstanta |
| `branchcode` ($9) | `branch_code` | `submission.branch_code` |
| `authstatus` | `'P'` | konstanta ⚠ |
| `isposted` | `'F'` | konstanta ⚠ |
| `batchid` ($10) | `batch_id` | B5.1 |
| `donorid` ($11), `donorno` ($12), `donorname` ($13) | `req.donor_id`, `req.donor_no`, `req.donor_name` | payload |
| `marketerid` ($14) | `req.marketer_id` | payload (FE tidak mengirim → NULL) |
| `paidto` ($15) | `req.paid_to or user_id.upper()` | payload / fallback inputer |
| `amount` ($16) | `Σ item.amount` | hitung (float) |
| `currencycode` ($17), `rate` ($18) | `req.currency_code`, `req.rate` | payload (default IDR, 1.0) |
| `transactionno` ($19) | `KM-{year}-{branch_code}-{cash_code}-{seq:07d}` | sequence `seq_transactionnumber` + `cash_code` dari B3 |
| `channelaccountno` ($20) | `payment_acctno` bila `payment_type ≠ 'A'`, selain itu `req.asset_code` | B3 / payload |
| `sponsorid` ($21), `volunteerid` ($22) | `req.sponsor_id`, `req.volunteer_id` | payload (FE tidak mengirim) |
| `journalno` | diisi di B5.7 | – |

> Output: 1 baris `transaction` (`authstatus='P'`, `isposted='F'`). Lihat [Catatan](#catatan-review) #2 terkait nilai `authstatus`.

<a id="cell-b5-3"></a>
#### Cell B5.3 · Item transaksi (`transaction.transactionitem`)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.4

Satu baris per item produk (mutasi **C**) + satu baris pembayaran (mutasi **D**) dengan nilai total.

```sql
-- B5.3a  item produk — fund_collection/service.py:148-156 (dalam for item in items)
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, branchcode, currencycode,
 mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
 description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$9,$10);

-- B5.3b  item pembayaran — :185-192
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, branchcode, currencycode,
 mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
 description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'A',$8,$9,$9,$10);
```

| Kolom | B5.3a (produk) | B5.3b (pembayaran) |
|---|---|---|
| `transactionitemid` | `nextval('transaction.seq_transactionitem')` → `item_id` | `nextval(...)` → `pay_item_id` |
| `transactionid` | `transaction_id` (B5.2) | idem |
| `branchcode` | `branch_code` | idem |
| `currencycode` | `req.currency_code` | idem |
| `mutationtype` | `'C'` | `'D'` |
| `amount` | `item.amount` | `total_amount` |
| `rate` | `req.rate` | `req.rate` |
| `ekuivalenamount` | `item.amount * req.rate` | `total_amount * req.rate` |
| `transactionitemtype` | `'A'` | `'A'` |
| `description` | `item.description or req.description` | `req.description` |
| `refaccountno` = `accountcode` ($9 dipakai dua kali) | `item.account_no` | `payment_acctno` |
| `parameterjournalid` | `journal_code` = `'10'` bila `req.product_branch_code == branch_code`, selain itu `'15'` | idem |
| `glnumber`, `glname`, `refaccountname`, `rc_code` | tidak diisi | tidak diisi |

<a id="cell-b5-4"></a>
#### Cell B5.4 · Rincian akun (`transaction.accounttransactionitem`)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.5

```sql
-- B5.4a  produk — fund_collection/service.py:159-164
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accounttitype, accountno,
 fundentity, isupdatebalance)
VALUES ($1,'D',$2,$3,'T');

-- B5.4b  pembayaran — :195-199
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```

| Kolom | B5.4a (produk) | B5.4b (pembayaran) |
|---|---|---|
| `transactionitemid` | `item_id` | `pay_item_id` |
| `accounttitype` | `'D'` (donasi/penghimpunan) | tidak diisi (NULL) |
| `accountno` | `item.account_no` | `payment_acctno` |
| `fundentity` | `item.fund_entity` (dari payload) | NULL |
| `isupdatebalance` | `'T'` | `'T'` |
| `percentageofamil`, `donorid`, `marketerid`, `ashnaf`, dll. | tidak diisi — `percentage_of_amil` payload **dibuang** ⚠ | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Jurnal (`journalblock` → `journal` → `journalitem`)

> 🧭 Bagian dari [B5](#cell-b5) · Dari: B5.2 · Lanjut: B5.6

Urutan eksekusi: `journalblock` (B5.5a) → `journal` (B5.5b) → tiap item produk `journalitem` (B5.5c, kredit) → akhirnya `journalitem` pembayaran (B5.5d, debit).
Total debit = total kredit = `total_amount` (nilai tidak dikali rate).

```sql
-- B5.5a  service.py:125-129
INSERT INTO transaction.journalblock
(id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','SD001');

-- B5.5b  :132-137
INSERT INTO transaction.journal
(journal_no, journal_type, journal_date, journal_date_posting,
 transaction_date, description, userid_create, userid_posting,
 is_posted, status, journal_state, branch_code,
 source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'SD001',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,$7);

-- B5.5c  baris kredit produk — :172-178 (dalam for item)
INSERT INTO transaction.journalitem
(fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
 description, branch_code, valuta_code, journalitemtype,
 userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,0,$4,$5,$6,$7,'V',$8,$9,'ProductTransactionItem',$10);

-- B5.5d  baris debit pembayaran — :207-213
INSERT INTO transaction.journalitem
(fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
 description, branch_code, valuta_code, journalitemtype,
 userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,0,$5,$6,$7,'V',$8,$9,'AccountTransactionItem',$10);
```

| Tabel · Kolom | Nilai | Asal |
|---|---|---|
| `journalblock.id_journalblock` | `nextval('transaction.seq_journalblock')` | sequence |
| `journalblock.class_id` / `key_id` | `'Transaction'` / `transaction_id` | konstanta / B5.2 |
| `journalblock.journal_no` | `SD001.{year}.{MM}.{jseq:07d}` | `seq_transactionnumber` (nextval ke-2) |
| `journalblock.subsystemcode` / `transaction_tag` | `'CORE'` / `'SD001'` | konstanta |
| `journal.journal_no` | idem | idem |
| `journal.journal_type` | `'SD001'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `actual_date` (param $2 dipakai 3×) | payload |
| `journal.description` | `req.description` | payload (kolom 200) |
| `journal.userid_create` = `userid_posting` | `user_id.upper()` | submitted_by |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta (langsung posted) |
| `journal.branch_code` | `branch_code` | submission |
| `journal.source_app` / `source_app_class` | `'CORE'` / `'Transaction'` | konstanta |
| `journal.source_app_ref` | `str(transaction_id)` | B5.2 |
| `journal.lastitemno` | `len(items) + 1` | hitung |
| `journalitem.fl_journal` | `journal_no` | B5.5b |
| `journalitem.journalitem_no` | 1..N (produk, urut payload), N+1 (pembayaran) | counter lokal `journalitem_no` |
| `journalitem.fl_account` | produk: `item.account_no`; pembayaran: `payment_coa` (= `accountinterface` atau `accountno`) | payload / B3 |
| `journalitem.amount_debit` / `amount_credit` | produk: `0` / `item.amount`; pembayaran: `total_amount` / `0` | payload / hitung |
| `journalitem.description` | produk: `item.description or req.description`; pembayaran: `req.description` | payload |
| `journalitem.branch_code`, `valuta_code` | `branch_code`, `req.currency_code` | submission / payload |
| `journalitem.journalitemtype` | `'V'` | konstanta |
| `journalitem.userid_create` | `user_id.upper()` | submitted_by |
| `journalitem.id_journalblock` | `block_id` | B5.5a |
| `journalitem.source_class_id` / `source_key_id` | produk: `'ProductTransactionItem'` / `item_id`; pembayaran: `'AccountTransactionItem'` / `pay_item_id` | konstanta / B5.3 |

<a id="cell-b5-6"></a>
#### Cell B5.6 · Saldo (`UPDATE transaction.financialaccount`)

> 🧭 Bagian dari [B5](#cell-b5) · Lanjut: B5.7

```python
for item in items:  sql("B5.6a", account_no=item.account_no, amount=item.amount)     # saldo produk/dana bertambah
if req.payment_type != 'A':
    sql("B5.6b", account_no=payment_acctno, amount=total_amount)                      # saldo kas/bank bertambah
# tipe 'A' (aset/GL): tidak ada update saldo
```

```sql
-- B5.6a  fund_collection/service.py:166-169 (per item produk)
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;
-- $1 = item.account_no, $2 = item.amount

-- B5.6b  :201-204 (sekali, bila payment_type != 'A')
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;
-- $1 = payment_acctno, $2 = total_amount
```

Update bersifat relatif (`balance + n`) sehingga aman terhadap tulis bersamaan pada baris yang sama; baris dikunci sampai transaksi commit. Tidak ada `SELECT … FOR UPDATE` eksplisit
dan tidak ada pemeriksaan jumlah baris terpengaruh — bila `accountno` tidak ada di `financialaccount`, UPDATE **diam-diam** tidak mengubah apa pun (tidak ada FK di DB dev).
Nilai `rate` tidak dikalikan ke saldo.

<a id="cell-b5-7"></a>
#### Cell B5.7 · Tautan nomor jurnal ke header

```sql
-- B5.7  fund_collection/service.py:217-220
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
-- $1 = transaction_id, $2 = journal_no
```

<a id="cell-b5-8"></a>
#### Cell B5.8 · Riwayat perubahan (`transaction.transhistoryofchanges`)

```sql
-- B5.8  fund_collection/service.py:222-228
INSERT INTO transaction.transhistoryofchanges
(historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` | sequence |
| `transactionid` / `transactionno` | `transaction_id` / `transaction_no` | B5.2 |
| `userid` | `user_id.upper()` | submitted_by |
| `processtime` | `now_naive` (UTC) | waktu server |
| `changetype` | `'I'` | konstanta |

<a id="cell-b5-9"></a>
#### Cell B5.9 · Penutup dispatcher

`create_from_payload` mengembalikan `transaction_id` (`service.py:233-237`) → caller mengisi `otorisasi.submission.result_entity_id` dan menandai `AUTHORIZED`
(`_finalize_after_dispatch`, `authorization/service.py:261-285`; rinci di [00#cell-b6](00-authorization.md#cell-b6)).

> Output B5 (contoh 2 item produk, pembayaran bank): `transactionbatch` 0–1, `transaction` 1, `journalblock` 1, `journal` 1,
> `transactionitem` 3 (2 C + 1 D), `accounttransactionitem` 3, `journalitem` 3 (2 kredit + 1 debit), `financialaccount` UPDATE 3 kali (2 produk + 1 bank), `transhistoryofchanges` 1.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5)

| Kondisi | Jalur | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|---|
| Total ≤ limit, dispatch sukses | save-and-submit (bypass) | `AUTHORIZED` (+ `approval_log` `SYSTEM_AUTO`) | semua tabel B5 terisi | 200 `{status:'AUTHORIZED', transaction_id, bypassed_auth:true}` |
| Total > limit / limit 0 / total tak terhitung | save-and-submit | `PENDING` | hanya `submission` | 200 `{status:'PENDING', …}` |
| `entity_type` tak ada di `entity_config` | save-and-submit | – | tidak ada | 400 `entity_type '…' tidak dikenal` |
| Tanpa hak menu `tambah` / cabang terlarang | BFF | – | tidak ada | 403 `MENU_DENIED` / `BRANCH_DENIED` |
| Dispatcher gagal (ValidationError, `ValueError` rekening tak ditemukan, error DB mis. panjang kolom) saat bypass | save-and-submit | `DRAFT` (`revert_processing(…,'DRAFT',None)`) lalu exception dilempar | transaksi DB di-rollback; hanya `submission` tersisa | router `save_and_submit_endpoint` hanya menangkap `HTTPException` (`router.py:306-318`) → exception lain ke handler global (⚠ tidak diverifikasi), FE: "Gagal menyimpan transaksi" |
| Supervisor approve, dispatch sukses | approve (BackgroundTask) | `PROCESSING` → `AUTHORIZED` | semua tabel B5 | approve mengembalikan `{status:'PROCESSING'}` < 1 dtk |
| Supervisor approve, dispatcher gagal | approve | `PENDING` + `dispatch_error` (`safe_error(exc)[:500]`) | rollback; hanya `submission` | UI Otorisasi: baris PENDING dengan error |
| Dispatch sukses, finalisasi gagal | approve/bypass | `PROCESSING` + `dispatch_error='DISPATCHED_OK: …'` → sweeper → `AUTHORIZED` | B5 sudah commit | – |
| Reject | reject | `REJECTED` | tidak ada | peluang revisi → [A5](#cell-a5) |

Pesan error asli dispatcher: `Rekening bank {no} tidak ditemukan`, `Rekening kas kecil {no} tidak ditemukan`, `Rekening kas cabang {branch} tidak ditemukan`,
`payment_type tidak dikenal: {x}`; pydantic: `amount harus > 0`, `items tidak boleh kosong`, error `fromisoformat`.

<a id="cell-b7"></a>
### Cell B7 · Query baca (lookup, daftar, detail)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5) — hanya SELECT, tidak menulis DB

| Fungsi | BFF → api-python | Parameter / scoping | SQL (ringkas, dari kode) |
|---|---|---|---|
| Lookup produk | `GET …/lookup/product` → `/api/finance/fund-collection/lookup/product` (`upload/collection/router.py:246-252`) | `branch_code = resolve_branch(request, branch_code)`; `currency` default IDR | `fetch_products` (`fund_distribution/repo.py:122-146`): `SELECT p.productid,p.productname,p.fundcategory,p.productcode,pa.accountno FROM transaction.product p JOIN transaction.productaccount pa ON pa.productid=p.productid JOIN transaction.financialaccount fa ON fa.accountno=pa.accountno WHERE fa.branchcode=$1 AND fa.currencycode=$2 AND p.isdetail='T' AND p.status='A' ORDER BY p.fundcategory,p.productname`; `fund_entity = FUND_ENTITY_MAP[fundcategory]` (Z→1, I/T→2, W→3, A→4, N→5, default 2) |
| Lookup rekening | `GET …/lookup/account` → `/api/finance/fund-collection/lookup/account` (`:236-243`) | `type` bank→`'A'`, petty→`'P'`, cabang→`'R'`; `branch` hanya diisi BFF untuk single-branch (`_session`) | `fetch_rekening` (`repo.py:88-119`): `SELECT ca.accountno, fa.accountname, ca.accountinterface, fa.currencycode, fa.branchcode, ca.bankname, ca.bankaccountno, ca.cashcode, ca.productid, ca.fundcategory FROM transaction.cashaccount ca JOIN transaction.financialaccount fa ON fa.accountno=ca.accountno WHERE ca.cashaccounttype=$1 [AND fa.branchcode=$2] ORDER BY fa.accountname` |
| Lookup donatur | `GET …/lookup/donor?q=` → `/api/finance/transaction/fund-collection/lookup/donor?search=&scope_branch=` (`fund_collection/router.py:19-27`) | `scope_branch` = primary branch (single) / kosong (all) | `search_donors` (`fund_collection/repo.py:88-111`): `SELECT d.donorid,d.donorno,d.donorname,d.phonenumber,d.donortype FROM fund.donor d WHERE (UPPER(COALESCE(d.donorname,'')) LIKE $1 OR UPPER(COALESCE(d.donorno,'')) LIKE $1) [AND d.branchcode=$2] ORDER BY d.donorname LIMIT 20` |
| Daftar | `GET …/` → `/api/finance/fund-collection/` (`:265-283`) | `branch` dari session (single); `page_size` ≤ 200 | `count_list` + `fetch_list` (`fund_collection/repo.py:7-86`): `WHERE t.transactioncode='SD001' AND t.actualdate >= $2 AND t.actualdate <= $3 [AND t.branchcode=$n] [AND UPPER(COALESCE(t.transactionno,'')) LIKE $n]`, `ORDER BY t.actualdate DESC, t.transactionid DESC LIMIT/OFFSET`; join `financialaccount` untuk `channel_name` |
| Detail | `GET …/{id}` → `/api/finance/fund-collection/{id}` (`:286-318`) | `branch_scope` → `scope_branch` (`add_branch_filter` pada `t.branchcode`); 404 `NOT_FOUND` bila di luar cabang | header `transaction` (`transactioncode='SD001'`) + item (`transactionitem ⨝ accounttransactionitem ⨝ financialaccount`) |

---

## Matriks skenario → data terbentuk

Baris dihitung dari kode B5 untuk **N item produk**. "bypass" vs "approve" tidak mengubah data transaksi (hanya status/`approval_log`).

| Skenario | `transactionbatch` | `transaction` | `transactionitem` | `accounttransactionitem` | `journalblock`/`journal` | `journalitem` | `financialaccount` UPDATE | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|
| `payment_type='B'` (bank), N item | I 0–1 | I 1 (`channelcode='A'`, `KM-…-{cashcode‖BANK}-…`) | I N+1 | I N+1 | I 1 / I 1 | I N+1 | U N+1 (+ per item, + bank) | I 1 |
| `payment_type='K'` (kas kecil), N item | idem | I 1 (`channelcode='P'`, cashcode‖`KAS`) | N+1 | N+1 | 1 / 1 | N+1 | N+1 | 1 |
| `payment_type='C'` (kas cabang) | idem | I 1 (`channelcode='R'`, `KAS`; rekening dari `cashaccounttype='R'` cabang+valuta) | N+1 | N+1 | 1 / 1 | N+1 | N+1 | 1 |
| `payment_type='A'` (aset/GL) | idem | I 1 (`channelcode='G'`, `channelaccountno = asset_code`, `-ASET-`) | N+1 | N+1 | 1 / 1 | N+1 | **N** (tanpa update sisi pembayaran) | 1 |
| 1 item vs banyak item | – | 1 | N+1 | N+1 | 1 / 1 | N+1 | – | 1 |
| `product_branch_code == branch_code` | – | – | `parameterjournalid='10'` | – | – | – | – | – |
| `product_branch_code != branch_code` | – | – | `parameterjournalid='15'` | – | – | – | – | – |
| Donatur dipilih vs manual | – | `donorid/no/name` terisi / hanya `donorno,donorname` manual | – | – | – | – | – | – |
| Bypass-limit (total ≤ limit) | – | semua tabel terbentuk **saat submit** (sinkron) | idem | idem | idem | idem | idem | idem |
| PENDING → approve | – | terbentuk **saat background dispatch** | idem | idem | idem | idem | idem | idem |
| PENDING → reject | tidak ada | tidak ada | – | – | – | – | – | – |
| Dispatcher gagal | rollback | rollback | rollback | rollback | rollback | rollback | rollback | rollback (hanya `submission` berubah status) |

---

## Keterlacakan

| Langkah | Cell | file:baris | SQL label |
|---|---|---|---|
| Guard route FE | A1 | `web-vue/src/app/router/guards.ts:25-28`, `modules/finance/routes.ts:183-199` | – |
| Validasi & payload FE | A2/A4 | `FundCollectionCreateView.vue:197-207`, `:246-301` | – |
| Lookup produk/rekening/donor/limit | A3 / B7 | `…CreateView.vue:132-161`, `:303-317`; `transaction.py:25-65`; `upload/collection/router.py:236-262`; `fund_collection/repo.py:88-111` | B7 |
| BFF save-and-submit | B1 | `bff-api/app/modules/finance/monitoring.py:622-637` | – |
| Entity→menu | B1 | `monitoring.py:16-19` | – |
| Resolusi cabang | B1 | `bff-api/app/services/session_ctx.py:56-79` | – |
| Simpan submission & limit | B4 | `monitoring/authorization/service.py:540-599`; `repo.py:9-23`, `:217-231`, `:343-356` | B4.a, B4.b, B4.c |
| Dispatcher terdaftar | B4 | `monitoring/authorization/service.py:26` | – |
| Parse payload | B2 | `fund_collection/schema.py:9-57`; `service.py:233-237` | – |
| Resolusi pembayaran | B3 | `fund_collection/service.py:38-72`; `fund_distribution/repo.py:178-198` | B3.b, B3.c |
| Batch | B5.1 | `fund_collection/service.py:17-35` | B5.1a, B5.1b |
| Header transaksi | B5.2 | `service.py:93-122` | B5.2 |
| Item transaksi | B5.3 | `service.py:145-156`, `:183-192` | B5.3a, B5.3b |
| Rincian akun | B5.4 | `service.py:159-164`, `:195-199` | B5.4a, B5.4b |
| Jurnal | B5.5 | `service.py:123-143`, `:172-178`, `:207-213` | B5.5a–d |
| Saldo | B5.6 | `service.py:166-169`, `:200-204` | B5.6a, B5.6b |
| Link jurnal & riwayat | B5.7/B5.8 | `service.py:217-228` | B5.7, B5.8 |
| Approve & dispatch background | B4 (rujukan 00) | `authorization/router.py:196-225`; `service.py:192-258`, `:288-332` | – |
| Detail / daftar | B7 | `upload/collection/router.py:265-318`; `fund_collection/repo.py:7-86` | B7 |

---

<a id="catatan-review"></a>
## Catatan review

Semua temuan berasal dari kode yang dibaca (dan, bila disebut, `information_schema`/SELECT read-only di DB dev). Tidak ada eksekusi tulis.

1. ⚠ **Tipe pembayaran `A` (Aset/GL) tidak berfungsi dari FE.** FE mengisi `payment_account_no` dengan "Kode Aset" (`FundCollectionCreateView.vue:483-491`, payload :261) dan **tidak mengirim `asset_code`**;
   BE untuk tipe `A` memakai `req.asset_code or ''` (`service.py:69-71`, `_resolve_payment`) dan mengabaikan `payment_account_no`. Hasil: `payment_acctno=''`,
   `transaction.channelaccountno=NULL`, `transactionitem.refaccountno=''`, `accounttransactionitem.accountno=''`, `journalitem.fl_account=''` (jurnal terbentuk dengan akun kosong). DB dev tidak memiliki FK ke `financialaccount`, jadi tidak ada penolakan.
2. ⚠ **`authstatus='P'` dan `isposted='F'` pada header `transaction` tidak pernah diubah** sesudah submission `AUTHORIZED` (tidak ada `UPDATE transaction.transaction SET authstatus` di jalur otorisasi; `_finalize_after_dispatch` hanya mengubah `otorisasi.submission`).
   Di dev DB, seluruh baris SD001/DD001 hasil legacy berstatus `authstatus='T'`, `authaction='A'`, `isposted='T'`. Dispatcher lain (`amil_income/service.py:223-225`, `general/service.py:167-169`) menulis `authstatus='T'`.
   Dampak: daftar FE menampilkan "Pending" (`authLabel`), report-api donor/target memfilter `authstatus='T'` (`report-api/app/modules/fundraising/service.py:34,134`), `amil_income` memetakan non-`T` → "PENDING". Perlu konfirmasi: apakah `'P'` memang disengaja.
3. ⚠ **Tidak ada validasi payload saat submit.** `SaveAndSubmitIn.payload` bebas; `PenghimpunanCreate` baru dibentuk saat dispatch. Payload tak valid (mis. rekening tak ada, string terlalu panjang untuk `varchar`) baru gagal saat approve/bypass:
   jalur approve → `PENDING + dispatch_error`; jalur bypass → submission `DRAFT` + error non-HTTP dari endpoint.
4. ⚠ **Field payload yang dibuang/tidak dipakai:** `percentage_of_amil` (kolom `accounttransactionitem.percentageofamil` ada tapi tidak diisi), `product_id` (hanya lookup FE), `asset_currency`. `marketer_id`, `sponsor_id`, `volunteer_id` ada di model & INSERT tetapi FE tidak mengirimnya (selalu NULL dari layar ini).
5. ⚠ **Cabang Produk default `'001'` (hard-coded FE).** (a) Untuk user single-branch dengan `primary_branch ≠ '001'`, `GET lookup/product?branch_code=001` → `403 BRANCH_DENIED` (`session_ctx.resolve_branch`) yang ditelan `.catch(() => [])` → produk kosong tanpa pesan.
   (b) `journal_code` (`parameterjournalid`) menjadi `'15'` untuk semua user di cabang selain `001` yang tidak mengubah field. (c) Lookup produk tidak dimuat ulang saat field diubah.
6. ⚠ **Rekening pembayaran tidak divalidasi terhadap cabang user.** `get_cashaccount(payment_account_no)` (`fund_distribution/repo.py:178-186`) tidak membatasi `fa.branchcode`; user single-branch dapat mengirim rekening bank cabang lain via payload (BFF hanya memfilter *lookup*, bukan submit). Demikian pula `items[].account_no` dan `fund_entity` diterima apa adanya.
7. ⚠ **Ketergantungan `float`.** `amount`, `rate`, `total_amount` bertipe `float` Python (`sum` float) lalu masuk ke kolom `numeric`/`double precision`; selisih representasi (mis. 0,1+0,2) dapat membuat `transaction.amount` ≠ Σ `transactionitem.amount` pada digit paling akhir. Tidak ada pembulatan eksplisit.
8. ⚠ **`transactiontime` dan `processtime` memakai UTC** (`datetime.now(timezone.utc).replace(tzinfo=None)`), sementara `actualdate` berasal dari input user — beda zona dengan waktu lokal operasional (WIB) bila kolom dibaca apa adanya.
9. ⚠ **Nomor transaksi dan nomor jurnal memakai satu sequence** `transaction.seq_transactionnumber` (dua `nextval` per transaksi → nomor transaksi tidak berurutan 1,2,3 melainkan loncat 2). Tidak ada unique index pada `transactionno` (hanya PK pada id).
10. ⚠ **Batch dipakai bersama** (B5.1a tanpa filter `description`/`isclosed`) dan select-then-insert tanpa lock → dispatch bersamaan oleh user/tanggal/cabang yang sama dapat membuat dua batch (tidak ada unique constraint).
11. ⚠ **Label "Keterangan *" wajib di FE tetapi tidak divalidasi** (FE `validate()` dan BE `description: str = ''`); `transaction.description` & `transactionitem.description` bertipe `varchar(100)` tanpa batas di pydantic.
12. ⚠ **Daftar FE: baris `my-submissions` berstatus `AUTHORIZED` ikut ditampilkan** bersama baris transaksi hasilnya (`FundCollectionListView.vue:109-129`; tidak difilter status, tidak ada tombol aksi) sehingga satu transaksi dapat tampil ganda (sebagai "Draft #id" dan baris transaksi) — perlu dikonfirmasi ke perilaku `my-submissions` untuk status `AUTHORIZED`.
13. Catatan kecil BFF: `transaction.py` mendefinisikan ulang `_MENU` dan `_session` untuk router penyaluran di modul yang sama (`:109`, `:112`); router penghimpunan tidak terdampak karena `Depends(require_menu(_MENU))` dievaluasi saat dekorasi (nilai `finance.transactions.fund_collection`), tetapi `_session` yang dipanggil saat runtime adalah definisi kedua (isinya identik).
14. `my-submissions` dipanggil FE tanpa filter status (`FundCollectionListView.vue:109`) dan hanya halaman pertama default 25 baris (`page_size` default BFF 25) — draft lama dapat tidak tampil bila submission pengguna banyak.
