# TSD Finance — Penyaluran Dana (penyaluran · DD001)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Finance · review DB & alur proses |
| Fungsi | Input penyaluran/distribusi dana ke mustahiq/program (dana produk berkurang, kas/bank/aset berkurang) — maker-checker lewat `otorisasi.submission` |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.transactions.fund_distribution` (aksi `view` / `tambah` / `edit`) |
| entity_type | `penyaluran` (FROZEN; modul `keuangan`) |
| Kode transaksi | `DD001` (limit: `ENTITY_TRANSACTION_CODE['penyaluran']`) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/fund-distribution/{FundDistributionCreateView,FundDistributionListView}.vue`, `modules/finance/routes.ts:201-217` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:107-204` (lookup, list, detail), `bff-api/app/modules/finance/monitoring.py:622-668` (save-and-submit) |
| File acuan api-python | `api-python/app/modules/finance/transaction/fund_distribution/{router,schema,service,repo}.py` (router sengaja kosong); lookup/list/detail di `finance/upload/collection/router.py:139-231` |

> Path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Struktur data sangat mirip
> [01-fund-collection.md](01-fund-collection.md) (arah mutasi **dibalik**); bagian yang identik hanya dirujuk, bagian yang berbeda dirinci.
> Mekanisme maker-checker umum: [00-authorization.md](00-authorization.md).

Ringkasan:

1. Operator mengisi form (tanggal, jenis pembayaran `B/C/K/A`, **sumber dana penghimpunan**, item produk + ashnaf + kode anggaran) → **Simpan & Submit** →
   `POST /api/finance/monitoring/authorization/save-and-submit/` dengan `entity_type='penyaluran'`.
2. Payload disimpan apa adanya di `otorisasi.submission` (tanpa validasi bentuk). Total = Σ `items[*].amount` dibanding limit user (kode `DD001`):
   ≤ limit → langsung dispatch (AUTHORIZED); selain itu PENDING menunggu supervisor.
3. Posting terjadi di dispatcher `fund_distribution.service.create_from_payload`: satu transaksi DB yang menulis `transactionbatch` (bila belum ada), `transaction`, `journalblock`, `journal`,
   `transactionitem` (N item produk **D** + 1 item pembayaran **C**), `accounttransactionitem` (`accounttitype='Z'`, `ashnaf`, `fundaccountno`, …), `journalitem`,
   `UPDATE financialaccount.balance` (**−**), `UPDATE transaction.journalno`, `transhistoryofchanges`.
4. Tidak ada jalur POST langsung (dihapus — `bff-api/.../transaction.py:201-204`, `upload/collection/router.py:230-231`, `fund_distribution/router.py:1-14`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /finance/transactions/fund-distribution[/create|/edit/:id]"]
        A2["A2 Form FundDistributionCreateView"]
        A3["A3 Lookup ashnaf · produk · rekening · sumber dana · limit"]
        A4["A4 Simpan & Submit"]
        A5["A5 Daftar + draft/pending (ListView)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu('finance.transactions.fund_distribution', 'tambah')<br/>resolve_branch · user_id session"]
    end
    subgraph API["api-python"]
        B2["B2 PenyaluranCreate (pydantic) — dipakai saat dispatch"]
        B3["B3 Validasi: ashnaf zakat · _resolve_payment · amount > 0"]
        B4["B4 INSERT otorisasi.submission · hitung total · cek limit"]
        B5["B5 create_fund_distribution (1 transaksi DB)"]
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
        B3 -- "gagal" --> PE[("PENDING + dispatch_error (approve) / DRAFT + error (bypass)")]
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
| `/finance/transactions/fund-distribution` | `finance-transactions-fund-distribution` | `FundDistributionListView.vue` | `finance.transactions.fund_distribution` |
| `/finance/transactions/fund-distribution/create` | `finance-transactions-fund-distribution-create` | `FundDistributionCreateView.vue` | idem |
| `/finance/transactions/fund-distribution/edit/:id` | `finance-transactions-fund-distribution-edit` | `FundDistributionCreateView.vue` (`:id` = **id submission**) | idem |

Rujukan: `web-vue/src/modules/finance/routes.ts:201-217`; key terdaftar `web-vue/src/shared/constants/menu-keys.ts:40`.

- Guard navigasi (`app/router/guards.ts:25-28`): bila `!auth.hasMenu(menu_key)` → redirect `dashboard?denied=<key>` (kosmetik; BFF tetap 403 `MENU_DENIED`).
- Aksi per baris di list sama dengan penghimpunan: **Submit/Edit** (`DRAFT`), "Menunggu otorisasi" (`PENDING`), **Revisi/Hapus** + tooltip alasan (`REJECTED`) — `FundDistributionListView.vue:302-340`.
- Hak BFF: `view` (GET), `tambah` (POST save-and-submit), `edit` (PUT revisi, POST `/submission/{id}/submit`), `hapus` (DELETE draft) — lihat [B1](#cell-b1).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

`FundDistributionCreateView.vue`: komponen `DateField`, `Input`, `SearchSelect`, `Select` (ashnaf), `AmountInput`, `Button`, `Alert`; `<textarea>` native (Keterangan), `<input>` native (Kode Aset, Kode Anggaran).

**Header**

| Label | v-model (state) | Tipe | Wajib | Validasi FE (`validate()` :183-196) | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Tanggal | `actualDate` (default `todayIso()`) | ISO `YYYY-MM-DD` | ya | "Tanggal transaksi wajib diisi" | `DateField` | `actual_date` |
| No. Referensi | `referenceNo` | string | tidak | – | `Input` | `reference_no` (`'' → null`) |
| Keterangan | `description` | string | tanda `*`, **tidak divalidasi** ⚠ | – | `<textarea>` | `description` |
| Dibayarkan Kepada | `paidTo` (default `''`) | string | tidak | – | `Input` | `paid_to` (`'' → null`) |
| Diterima Dari | `receivedFrom` (default `auth.user.username`) | string | tidak | – | `Input` | **tidak dikirim** ⚠ ([Catatan](#catatan-review) #3) |
| Jenis Pembayaran | `paymentType` (default `'B'`) tab: B Bank · C Kas Cabang · K Kas Kecil · A Aset/GL | `'B'|'C'|'K'|'A'` | ya | – | tombol tab | `payment_type` |
| Rekening Bank / Kas Kecil | `paymentAccountNo` (ke `onBankSelected`) | string \| null | ya bila `paymentType ≠ 'C'` | "Rekening pembayaran wajib dipilih" | `SearchSelect` | `payment_account_no` |
| Kode Aset (tipe A) | `paymentAccountNo` | string | ya | idem | `<input>` | `payment_account_no` ⚠ |
| Sumber Dana | `fundAccountNo` | string \| null | **ya** | "Sumber dana penghimpunan wajib dipilih" | `SearchSelect` (opsi dari lookup fund-product-account) | `fund_account_no` |
| Cabang Produk | `productBranchCode` (default `'001'`) | string | – | – | `Input` | `product_branch_code` |
| (tidak ada UI) | `rate` = 1.0, `currencyCode` = `'IDR'` | – | – | – | – | `rate`, `currency_code` |

**Item distribusi** (`items[]`, "+ Tambah Item" / `Alt+N`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Produk | `item.product_id` → `onProductSelected` (:172-181) mengisi `account_no`, `fund_entity`, `ashnaf` (`''` bila zakat, `'L'` selain), `description` | number | ya | "Semua item harus memiliki produk yang dipilih" | `SearchSelect` | `product_id`, `account_no`, `fund_entity` |
| Ashnaf (hanya `fund_entity === 1`) | `item.ashnaf` | string (`F,M,A,K,R,G,S,I`) | ya bila zakat | `fund_entity === 1 && (!ashnaf || ashnaf === 'L')` → "Ashnaf wajib diisi untuk produk Zakat" | `Select` (opsi dari lookup ashnaf) | `ashnaf` (`fund_entity === 1 ? ashnaf : 'L'`) |
| Jumlah (Rp) | `item.amount` | number | ya | `!amount || amount <= 0` → "Jumlah item harus lebih dari 0" | `AmountInput` | `amount` |
| Keterangan | `item.description` (default nama produk) | string | tidak | – | `Input` | `description` (`item.description || description`) |
| Kode Anggaran | `item.dist_item_account` | string \| null | tidak | – | `<input>` | `dist_item_account` |
| (tidak ada UI) | `item.distribution_category` | null | – | – | – | `distribution_category` (selalu `null`) ⚠ |

Submit nonaktif bila `loading || items.length === 0`. Panel limit: `willBypass = hasLimit && total > 0 && total <= nilaiLimit` (:100-102).

> Output: state form di memori; belum ada request tulis.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Semua GET lewat `api.get`; error lookup **ditelan** (`.catch(() => [])`).

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` | `GET /api/finance/transaction/fund-distribution/lookup/ashnaf` | Opsi ashnaf (`code`, `name`) | `…CreateView.vue:115-122` |
| `onMounted` | `GET …/lookup/product` (tanpa `branch_code`; BFF memakai cabang session) | Opsi produk (`product_id`, `account_no`, `fund_entity`) | idem |
| `onMounted` + tiap ganti tab | `GET …/lookup/account?type=bank\|petty\|cabang` (`B→bank`, `K→petty`, `C→cabang`, `A→bank`) | Opsi rekening pembayaran | `:124-130`, `:144-150` |
| Setelah rekening bank/kas kecil dipilih (`onBankSelected`) | `GET …/lookup/fund-product-account?bank_account_no={no}` | Opsi **Sumber Dana**; bila hanya 1 baris → otomatis terpilih | `:132-142` |
| `onMounted` (bukan edit) | `GET /api/finance/monitoring/authorization/user-limit/?entity_type=penyaluran` | `nilai_limit`, `has_limit` | `:297-311` |
| Mode edit | `GET /api/finance/monitoring/authorization/submission/{id}` | Isi ulang form dari `payload`; memanggil `loadRekening()` + `onBankSelected()` | `:198-238` |

⚠ Sumber Dana hanya terisi lewat `onBankSelected`, yang hanya terhubung ke dropdown rekening (tipe `B`/`K`). Untuk tipe `C` (Kas Cabang) dan `A` (Aset/GL) opsi Sumber Dana
**kosong** dan `validate()` menolak submit ("Sumber dana penghimpunan wajib dipilih") — lihat [Catatan](#catatan-review) #2.

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submit():                                     # FundDistributionCreateView.vue:240-295
    err = validate()
    if err: toast.error(err); return
    loading = True; errorMsg = None
    try:
        payload = {...}                           # bentuk di bawah
        if isEditMode:
            res = api.put(f'/api/finance/monitoring/authorization/save-and-submit/{editId}', {'payload': payload})
        else:
            res = api.post('/api/finance/monitoring/authorization/save-and-submit/',
                           {'entity_type': 'penyaluran', 'module': 'keuangan', 'payload': payload})
        toast.success('Transaksi berhasil — langsung efektif' if res.status == 'AUTHORIZED'
                      else 'Transaksi dikirim — menunggu otorisasi')
        router.push('finance-transactions-fund-distribution')
    except Exception as e:
        errorMsg = e.message; toast.error('Gagal menyimpan transaksi')
    finally:
        loading = False
```

Contoh payload (pembayaran Bank, 1 item zakat + 1 item non-zakat):

```json
{
  "entity_type": "penyaluran",
  "module": "keuangan",
  "payload": {
    "actual_date": "2026-12-07",
    "reference_no": null,
    "description": "Bantuan fakir miskin Desember",
    "paid_to": "Budi",
    "payment_type": "B",
    "payment_account_no": "1.1.02.001",
    "fund_account_no": "2.1.01.001",
    "product_branch_code": "001",
    "rate": 1.0,
    "currency_code": "IDR",
    "items": [
      { "product_id": 21, "account_no": "2.1.01.001", "amount": 2000000, "description": "Zakat Maal", "fund_entity": 1, "ashnaf": "F", "dist_item_account": "5.1.01", "distribution_category": null },
      { "product_id": 24, "account_no": "2.2.01.001", "amount": 750000,  "description": "Infaq Umum", "fund_entity": 2, "ashnaf": "L", "dist_item_account": null,    "distribution_category": null }
    ]
  }
}
```

Field model yang **tidak dikirim** FE: `received_from`, `asset_code`, `asset_currency`, `donor_id`, `sponsor_id`, `volunteer_id`, `items[].budget_id`, `items[].budget_code`.

Respons sukses (`data`): `{ "submission_id", "status": "PENDING"|"AUTHORIZED", "transaction_id", "bypassed_auth" }` (`monitoring/authorization/service.py:540-584`).

| HTTP / kode | Sumber | Tampilan FE |
|---|---|---|
| 401 `UNAUTHORIZED` | BFF | `unauthorizedHandler` → login |
| 403 `MENU_DENIED` | BFF `require_menu(…, 'tambah')` | toast "Gagal menyimpan transaksi" + `Alert` pesan server |
| 403 `BRANCH_DENIED` | `resolve_branch` | idem |
| 400 | `entity_type '…' tidak dikenal` (`service.py:594`) | idem |
| 409 | `Submission sudah diproses` | idem |
| 5xx | dispatcher gagal pada jalur bypass | idem; submission jadi `DRAFT` ([B6](#cell-b6)) |
| 422 | tidak muncul dari save-and-submit (payload tidak divalidasi saat submit) | – |

`loading` dikunci di tombol, direset di `finally`.

> Output: 1 baris `otorisasi.submission` ([B4](#cell-b4)); tabel transaksi belum tersentuh kecuali jalur bypass.

<a id="cell-a5"></a>
### Cell A5 · Daftar, draft, submit, revisi, hapus draft

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Query: [B7](#cell-b7)

`FundDistributionListView.vue` — `onMounted(load)` (:193); filter tanggal default hari ini; default 25/halaman; teks "Showing X–Y of Z records"; `TablePagination` di atas tabel (**disembunyikan bila `totalPages ≤ 1`**, :244).

| Aksi | Endpoint BFF | Kondisi | Rujukan |
|---|---|---|---|
| Muat daftar | `GET /api/finance/transaction/fund-distribution/?begin&end&page&page_size[&search]` | "Tampilkan"/Enter | `:92-136` |
| Muat draft/pending sendiri | `GET /api/finance/monitoring/authorization/my-submissions/?entity_type=penyaluran` | paralel | `:109` |
| Submit draft | `POST …/authorization/submission/{id}/submit` | `DRAFT` | `:139-150` |
| Edit/Revisi | route `…-edit` → [A4](#cell-a4) `PUT save-and-submit/{id}` | `DRAFT` / `REJECTED` | `:152-154` |
| Hapus | `DELETE …/authorization/submission/{id}` | `REJECTED` | `:156-167` |
| Detail | route `finance-transactions-history-detail` | klik baris transaksi | `:186-191` |

Label status transaksi di list ini (**berbeda** dari penghimpunan, `authLabel` :175-178): `P` → "Pending", `A` → "Disetujui", `T` → "Ditolak"; selain itu apa adanya. Label channel: `P` Kas Kecil, `R` Kas Cabang, `A` Bank, `G` Aset (:170-173).
⚠ Lihat [Catatan](#catatan-review) #1 (legacy `authstatus='T'` tampil "Ditolak").

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B4](#cell-b4)

| Method + path (BFF) | Guard | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `POST /api/finance/monitoring/authorization/save-and-submit/` | `_check_dynamic_menu(request,'penyaluran', _submission_action(body))` → `require_menu('finance.transactions.fund_distribution', action='tambah')` | `resolve_branch(request, body.branch_code ‖ payload.branch_code)` | `POST …/save-and-submit/?user_id=&branch_code=` | `monitoring.py:622-637`, `:141-160`, `:98-105`, `:690-695` |
| `PUT …/save-and-submit/{id}` | `_precheck_any('edit')` + detail (`branch_scope`) + `_check_dynamic_menu(entity,'edit')` | `branch_scope` | `PUT …/save-and-submit/{id}?user_id=&scope_branch=` | `monitoring.py:640-668` |
| `GET …/user-limit/?entity_type=penyaluran` | `_check_dynamic_menu(…,'view')` | – | `GET …/user-limit/?user_id=&entity_type=` | `monitoring.py:671-687` |
| `GET /api/finance/transaction/fund-distribution/lookup/{ashnaf,account,product,fund-product-account}` | `require_menu(_MENU)` (→ `view`) | lihat B7 | – | `transaction.py:120-164` |
| `GET …/fund-distribution/`, `GET …/fund-distribution/{id}` | idem | `_session()` / `branch_scope` | `/api/finance/fund-distribution/…` | `transaction.py:167-198` |

- Entity→menu: `_ENTITY_MENU['penyaluran'] = 'finance.transactions.fund_distribution'` (`monitoring.py:18`).
- `resolve_branch` (`bff-api/app/services/session_ctx.py:56-79`): all-access → `requested ‖ primary_branch ‖ '001'`; single → `primary_branch`, request cabang lain → 403 `BRANCH_DENIED`. FE tidak mengirim `branch_code` → submission memakai `primary_branch` user.
- BFF tidak menimpa/inject field `payload`; hanya query `user_id` (session) dan `branch_code`. `payload.product_branch_code` dari FE tidak diperiksa.
- Router api-python `/finance/transaction/fund-distribution` **kosong** (`fund_distribution/router.py`); semua lookup/list/detail dilayani `upload/collection/router.py` (`/api/finance/fund-distribution/…`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4) / approve · Lanjut: [B3](#cell-b3)

`SaveAndSubmitIn.payload: dict[str, Any]` (tanpa struktur). `PenyaluranCreate(**payload)` baru dibentuk di `create_from_payload` (`fund_distribution/service.py:230-234`) — **saat dispatch**.

`PenyaluranCreate` (`fund_distribution/schema.py:42-73`):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | str | ya | – | `date.fromisoformat` |
| `reference_no` | str \| None | tidak | None | – |
| `description` | str | tidak | `''` | – |
| `paid_to` / `received_from` | str \| None | tidak | None | – |
| `payment_type` | Literal `'K','C','B','A'` | ya | – | enum |
| `payment_account_no` | str \| None | tidak | None | – |
| `asset_code` / `asset_currency` | str \| None | tidak | None | – |
| `rate` | float | tidak | `1.0` | – |
| `currency_code` | str | tidak | `'IDR'` | – |
| `fund_account_no` | str | **ya** | – | – |
| `product_branch_code` | str | ya | – | – |
| `donor_id` | int \| None | tidak | None | – |
| `sponsor_id` | int \| None | tidak | None | – |
| `volunteer_id` | str \| None | tidak | None | – |
| `items` | list[`PenyaluranItem`] | ya | – | `items tidak boleh kosong` |

`PenyaluranItem` (:22-33): `product_id: int` (ya), `account_no: str` (ya), `ashnaf: str` (ya), `amount: float` (ya; validator `amount harus > 0`), `description: str = ''`, `fund_entity: int` (ya),
`dist_item_account: str | None`, `budget_id: int | None`, `budget_code: str | None`, `distribution_category: str | None`.
Konstanta: `CHANNEL_CODE_MAP = {'K':'P','C':'R','B':'A','A':'G'}` (:8); `FUND_ENTITY_MAP = {'Z':1,'I':2,'T':2,'W':3,'A':4,'N':5}` (:6, dipakai lookup produk); `ASHNAF_LIST` (:10-19: F Fakir, M Miskin, A Amil, K Mualaf, R Riqab, G Gharimin, S Fi Sabilillah, I Ibnu Sabil).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B5](#cell-b5) · Gagal: [B6](#cell-b6)

**(a) Saat save-and-submit** (`monitoring/authorization/service.py:587-599`): hanya cek `entity_config`.

```python
config = sql("B3.a", entity_type)                  # SELECT * FROM otorisasi.entity_config WHERE entity_type = $1  (repo.py:200-203)
if not config: tolak(400, f"entity_type '{entity_type}' tidak dikenal")
# tidak ada validasi payload; 'penyaluran' tidak di _HOLD_GUARD_PROVIDERS (service.py:105-120) → nullcontext
```

**(b) Saat dispatch** (`fund_distribution/service.py:69-90`; `_resolve_payment` :32-66 — identik dengan 01):

```python
req = PenyaluranCreate(**payload)                  # ValidationError → dispatch gagal
for item in req.items:                             # :74-76 — SEBELUM transaksi DB dibuka
    if item.fund_entity == 1 and item.ashnaf in ('L', '', None):
        raise ValueError('Ashnaf wajib diisi untuk produk Zakat (fund_entity=1)')
journal_code = '10' if req.product_branch_code == branch_code else '15'      # :84
total_amount = sum(item.amount for item in req.items)                         # :85 (float)
channel_code = CHANNEL_CODE_MAP[req.payment_type]                             # :86

def _resolve_payment(req, branch_code):            # → (accountno, coa, cash_code)
    if req.payment_type == 'B':
        ca = sql("B3.b", req.payment_account_no or '')
        if not ca: raise ValueError(f'Rekening bank {req.payment_account_no} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), (ca.cashcode or 'BANK')
    elif req.payment_type == 'K':
        ca = sql("B3.b", req.payment_account_no or '')
        if not ca: raise ValueError(f'Rekening kas kecil {req.payment_account_no} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), (ca.cashcode or 'KAS')
    elif req.payment_type == 'C':
        ca = sql("B3.c", branch_code, req.currency_code)
        if not ca: raise ValueError(f'Rekening kas cabang {branch_code} tidak ditemukan')
        return ca.accountno, (ca.accountinterface or ca.accountno), 'KAS'
    elif req.payment_type == 'A':
        code = req.asset_code or ''                # ⚠ payment_account_no tidak dipakai
        return code, code, 'ASET'
```

```sql
-- B3.b  get_cashaccount — fund_distribution/repo.py:178-186
SELECT ca.accountno, ca.accountinterface, ca.cashaccounttype,
       ca.cashcode, fa.currencycode, fa.branchcode
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;                         -- $1 = payload.payment_account_no

-- B3.c  get_branch_cash — fund_distribution/repo.py:189-198
SELECT ca.accountno, ca.accountinterface
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.cashaccounttype = 'R' AND fa.branchcode = $1
  AND fa.currencycode = $2
LIMIT 1;                                         -- $1 = branch_code submission, $2 = payload.currency_code
```

**Tidak** divalidasi di BE: kecukupan saldo kas/bank/dana produk (saldo bisa negatif); kepemilikan cabang `payment_account_no`; keberadaan `items[].account_no` dan `fund_account_no` di `financialaccount`;
kecocokan `fund_account_no` dengan `payment_account_no`/produk; nilai `ashnaf` ∈ `ASHNAF_LIST`; `fund_entity` vs produk; panjang kolom (`description` ≤ 100, `paidto`/`receivedfrom` ≤ 30, `referenceno` ≤ 30,
`volunteerid` ≤ 10, `distributionitemaccount` ≤ 20, `ashnaf` = 1 karakter, `distributioncategory` = 1 karakter); `rate > 0`.

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: approve → [00#cell-b5](00-authorization.md#cell-b5); bypass → [B2](#cell-b2); umum [00#cell-b3](00-authorization.md#cell-b3)

Alur dan SQL **identik** dengan [01#cell-b4](01-fund-collection.md#cell-b4); perbedaan hanya nilai parameter:

```python
sub_id = sql("B4.a", entity_type='penyaluran', module='keuangan', branch_code=BFF.resolve_branch, payload=json, submitted_by=session.user_id)
nilai_limit = sql("B4.b", user_id, transaction_code=ENTITY_TRANSACTION_CODE['penyaluran'])    # 'DD001'
total = _sum_items_amount(payload)                      # Σ items[*].amount; None → fail-closed (PENDING)
bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit
if bypassed:  claim DRAFT→PROCESSING (B4.c) → dispatcher(payload, user_id, branch_code) → AUTHORIZED (+ approval_log SYSTEM_AUTO)
else:         DRAFT → PENDING
```

```sql
-- B4.a  authorization/repo.py:9-23
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5) RETURNING id;

-- B4.b  authorization/repo.py:217-231
SELECT lt.nilai_limit
FROM enterprise.limittransaksi lt
JOIN transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE lt.id_user = UPPER($1) AND tt.transactioncode = $2
LIMIT 1;

-- B4.c  authorization/repo.py:343-356
UPDATE otorisasi.submission
SET status = 'PROCESSING', dispatch_started_at = NOW(), dispatch_error = NULL, updated_at = NOW()
WHERE id = $1 AND status = $2 AND dispatched_at IS NULL RETURNING id;
```

Rujukan kode: `ENTITY_TRANSACTION_CODE` `service.py:433-441` (`'penyaluran': 'DD001'`); `ENTITY_AMOUNT_EXTRACTOR['penyaluran'] = _sum_items_amount` (`service.py:501`); `_decide_and_finalize` `:540-584`;
`save_and_submit` `:587-599`; revisi `update_and_submit` `:602-622`; registrasi dispatcher `service.py:27` (`register_dispatcher('penyaluran', fund_distribution_service.create_from_payload)`).
Dispatcher memakai `user_id = submission.submitted_by`, `branch_code = submission.branch_code` (`router.py:196-225`, `service.py:288-332`) → `inputer` = pembuat, bukan approver.

> Output: 1 baris `otorisasi.submission` (+ `approval_log` `SYSTEM_AUTO` bila bypass).

<a id="cell-b5"></a>
### Cell B5 · Posting (dispatcher `create_from_payload` → `create_fund_distribution`)

> 🧭 Tahap: DISPATCH · Dari: [B3](#cell-b3) · Sub: B5.1 → B5.9 · Lanjut: [B6](#cell-b6) · Dispatcher umum: [00#cell-b6](00-authorization.md#cell-b6)

Batas transaksi DB: B5.1–B5.9 dalam **satu** `async with pool.acquire() as conn: async with conn.transaction():` (`service.py:88-89`) → rollback otomatis. `get_cashaccount`/`get_branch_cash` memakai koneksi pool lain
(read-only, di luar transaksi). Tanpa `FOR UPDATE`; tanpa idempotensi di fungsi ini (dijaga klaim `dispatch_started_at` — 00).

```python
async def create_fund_distribution(req, user_id, branch_code):                  # service.py:69-227
    validasi_ashnaf_zakat(req.items)                                            # B3
    now = utcnow_naive(); actual_date = date.fromisoformat(req.actual_date); year = actual_date.year
    async with conn.transaction():
        batch_id = _get_or_create_batch(conn, actual_date, user_id, branch_code, now)       # B5.1
        pay_acct, pay_coa, cash_code = _resolve_payment(conn, req, branch_code)             # B3
        seq  = nextval('transaction.seq_transactionnumber'); transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{seq:07d}"
        jseq = nextval('transaction.seq_transactionnumber'); journal_no = f"DD001.{year}.{actual_date.month:02d}.{jseq:07d}"
        transaction_id = nextval('transaction.seq_transaction'); sql("B5.2")
        block_id = nextval('transaction.seq_journalblock'); sql("B5.5a"); sql("B5.5b")
        for item in req.items:                                                      # produk = DEBIT (dana keluar)
            item_id = nextval('transaction.seq_transactionitem')
            sql("B5.3a"); sql("B5.4a"); sql("B5.6a"); sql("B5.5c")
        pay_item_id = nextval('transaction.seq_transactionitem')                    # pembayaran = KREDIT
        sql("B5.3b"); sql("B5.4b")
        if req.payment_type != 'A': sql("B5.6b")
        sql("B5.5d"); sql("B5.7"); sql("B5.8")
    return {transaction_id, transaction_no}
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · Batch (`transaction.transactionbatch`)

```sql
-- B5.1a  fund_distribution/service.py:11-20
SELECT batchid FROM transaction.transactionbatch
WHERE DATE(batchdate) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER BY batchid DESC LIMIT 1;

-- B5.1b  :22-29
INSERT INTO transaction.transactionbatch
(batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, 'Penyaluran Dana', $3, $4, 'F', 'F');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `nextval('transaction.seq_transactionbatch')` | sequence |
| `batchdate` | `actual_date` | payload |
| `description` | `'Penyaluran Dana'` | konstanta |
| `inputer` / `branchcode` | `user_id.upper()` / `branch_code` | submission |
| `isclosed` / `isposted` | `'F'` / `'F'` | konstanta |

⚠ Batch dicari tanpa filter `description`/`isclosed` — batch penghimpunan hari yang sama milik user/cabang yang sama (`'Penghimpunan Dana'`) dapat terpakai (dan sebaliknya).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Header transaksi (`transaction.transaction`)

```sql
-- B5.2  fund_distribution/service.py:101-112
INSERT INTO transaction.transaction
(transactionid, transactiondate, transactiontime, actualdate,
 referenceno, description, inputer, transactioncode, channelcode,
 branchcode, authstatus, isposted, batchid, donorid,
 paidto, receivedfrom, amount, currencycode, rate,
 transactionno, channelaccountno, sponsorid, volunteerid)
VALUES ($1,$2,$3,$4,$5,$6,$7,'DD001',$8,$9,'P','F',$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` ($1) | `nextval('transaction.seq_transaction')` | sequence |
| `transactiondate` ($2), `actualdate` ($4) | `actual_date` | payload |
| `transactiontime` ($3) | `datetime.now(UTC)` tanpa tz | server (UTC) ⚠ |
| `referenceno` ($5), `description` ($6) | payload | payload |
| `inputer` ($7) | `user_id.upper()` | `submission.submitted_by` |
| `transactioncode` | `'DD001'` | konstanta |
| `channelcode` ($8) | `CHANNEL_CODE_MAP[payment_type]` | konstanta |
| `branchcode` ($9) | `branch_code` | submission |
| `authstatus` / `isposted` | `'P'` / `'F'` | konstanta ⚠ |
| `batchid` ($10) | `batch_id` | B5.1 |
| `donorid` ($11) | `req.donor_id` | payload (FE tidak mengirim → NULL) |
| `paidto` ($12) | `req.paid_to` (tanpa fallback; beda dengan 01) | payload |
| `receivedfrom` ($13) | `req.received_from` | payload (FE tidak mengirim → NULL) ⚠ |
| `amount` ($14) | `Σ item.amount` | hitung (float) |
| `currencycode` ($15), `rate` ($16) | payload | payload |
| `transactionno` ($17) | `KK-{year}-{branch_code}-{cash_code}-{seq:07d}` | `seq_transactionnumber` + `cash_code` B3 |
| `channelaccountno` ($18) | `payment_acctno` bila `payment_type ≠ 'A'`, selain itu `req.asset_code` | B3 / payload |
| `sponsorid` ($19), `volunteerid` ($20) | payload | payload |
| `journalno`, `donorno`, `donorname`, `marketerid` | `journalno` diisi di B5.7; tiga lainnya tidak diisi | – |

<a id="cell-b5-3"></a>
#### Cell B5.3 · Item transaksi (`transaction.transactionitem`)

```sql
-- B5.3a  item produk — service.py:142-150 (mutasi D)
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, branchcode, currencycode,
 mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
 description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'A',$8,$9,$9,$10);

-- B5.3b  item pembayaran — :182-189 (mutasi C)
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, branchcode, currencycode,
 mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
 description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$9,$10);
```

| Kolom | B5.3a (produk) | B5.3b (pembayaran) |
|---|---|---|
| `transactionitemid` | `nextval('transaction.seq_transactionitem')` | idem (`pay_item_id`) |
| `transactionid` | `transaction_id` | idem |
| `branchcode` / `currencycode` | `branch_code` / `req.currency_code` | idem |
| `mutationtype` | `'D'` | `'C'` |
| `amount` | `item.amount` | `total_amount` |
| `rate` / `ekuivalenamount` | `req.rate` / `item.amount * req.rate` | `req.rate` / `total_amount * req.rate` |
| `transactionitemtype` | `'A'` | `'A'` |
| `description` | `item.description or req.description` | `req.description` |
| `refaccountno` = `accountcode` | `item.account_no` | `payment_acctno` |
| `parameterjournalid` | `'10'` bila `product_branch_code == branch_code`, selain itu `'15'` | idem |

<a id="cell-b5-4"></a>
#### Cell B5.4 · Rincian akun (`transaction.accounttransactionitem`)

```sql
-- B5.4a  produk — service.py:153-160
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accounttitype, accountno, ashnaf,
 fundentity, distributionitemaccount, distributioncategory,
 fundaccountno, isupdatebalance)
VALUES ($1,'Z',$2,$3,$4,$5,$6,$7,'T');

-- B5.4b  pembayaran — :192-196
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```

| Kolom | B5.4a (produk) | B5.4b (pembayaran) |
|---|---|---|
| `transactionitemid` | `item_id` | `pay_item_id` |
| `accounttitype` | `'Z'` (penyaluran) | NULL |
| `accountno` | `item.account_no` | `payment_acctno` |
| `ashnaf` | `item.ashnaf` bila `fund_entity == 1`, selain itu `'L'` | NULL |
| `fundentity` | `item.fund_entity` | NULL |
| `distributionitemaccount` | `item.dist_item_account` (kode anggaran; kolom `varchar(20)`) | NULL |
| `distributioncategory` | `item.distribution_category` (FE selalu `null`) | NULL |
| `fundaccountno` | `req.fund_account_no` (sama untuk semua item) | NULL |
| `isupdatebalance` | `'T'` | `'T'` |
| `mustahiqid`, `idpropinsi`, `kota`, `kecamatan`, `distributiontransferid`, … | tidak diisi (`budget_id`/`budget_code` payload dibuang) | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Jurnal (`journalblock` → `journal` → `journalitem`)

Urutan: `journalblock` (B5.5a) → `journal` (B5.5b) → tiap item produk `journalitem` **debit** (B5.5c) → `journalitem` pembayaran **kredit** (B5.5d). Σ debit = Σ kredit = `total_amount` (tanpa rate).

```sql
-- B5.5a  service.py:120-124
INSERT INTO transaction.journalblock
(id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','DD001');

-- B5.5b  :127-132
INSERT INTO transaction.journal
(journal_no, journal_type, journal_date, journal_date_posting,
 transaction_date, description, userid_create, userid_posting,
 is_posted, status, journal_state, branch_code,
 source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'DD001',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,$7);

-- B5.5c  debit produk — :170-176
INSERT INTO transaction.journalitem
(fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
 description, branch_code, valuta_code, journalitemtype,
 userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,0,$5,$6,$7,'V',$8,$9,'ProductTransactionItem',$10);

-- B5.5d  kredit pembayaran — :204-210
INSERT INTO transaction.journalitem
(fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
 description, branch_code, valuta_code, journalitemtype,
 userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,0,$4,$5,$6,$7,'V',$8,$9,'AccountTransactionItem',$10);
```

| Tabel · Kolom | Nilai | Asal |
|---|---|---|
| `journalblock.id_journalblock` | `nextval('transaction.seq_journalblock')` | sequence |
| `journalblock.class_id` / `key_id` / `transaction_tag` | `'Transaction'` / `transaction_id` / `'DD001'` | konstanta / B5.2 |
| `journalblock.journal_no`, `journal.journal_no` | `DD001.{year}.{MM}.{jseq:07d}` | `seq_transactionnumber` (nextval ke-2) |
| `journalblock.subsystemcode` | `'CORE'` | konstanta |
| `journal.journal_type` | `'DD001'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `actual_date` | payload |
| `journal.description` | `req.description` | payload |
| `journal.userid_create` = `userid_posting` | `user_id.upper()` | submitted_by |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `branch_code` | submission |
| `journal.source_app` / `source_app_class` / `source_app_ref` | `'CORE'` / `'Transaction'` / `str(transaction_id)` | konstanta / B5.2 |
| `journal.lastitemno` | `len(items) + 1` | hitung |
| `journalitem.fl_journal` | `journal_no` | B5.5b |
| `journalitem.journalitem_no` | 1..N (produk), N+1 (pembayaran) | counter lokal |
| `journalitem.fl_account` | produk: `item.account_no`; pembayaran: `payment_coa` | payload / B3 |
| `journalitem.amount_debit` / `amount_credit` | produk: `item.amount` / `0`; pembayaran: `0` / `total_amount` | payload / hitung |
| `journalitem.description` | produk: `item.description or req.description`; pembayaran: `req.description` | payload |
| `journalitem.branch_code`, `valuta_code` | `branch_code`, `req.currency_code` | submission / payload |
| `journalitem.journalitemtype` | `'V'` | konstanta |
| `journalitem.userid_create` | `user_id.upper()` | submitted_by |
| `journalitem.id_journalblock` | `block_id` | B5.5a |
| `journalitem.source_class_id` / `source_key_id` | produk: `'ProductTransactionItem'` / `item_id`; pembayaran: `'AccountTransactionItem'` / `pay_item_id` | konstanta / B5.3 |

<a id="cell-b5-6"></a>
#### Cell B5.6 · Saldo (`UPDATE transaction.financialaccount`)

```python
for item in items:  sql("B5.6a", account_no=item.account_no, amount=item.amount)      # saldo dana produk BERKURANG
if req.payment_type != 'A':
    sql("B5.6b", account_no=payment_acctno, amount=total_amount)                       # saldo kas/bank BERKURANG
```

```sql
-- B5.6a  service.py:164-167 (per item produk)
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) - $2 WHERE accountno = $1;

-- B5.6b  :198-201 (sekali, bila payment_type != 'A')
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) - $2 WHERE accountno = $1;
```

Update relatif (aman terhadap tulis bersamaan di baris yang sama; baris terkunci sampai commit). **Tanpa** pemeriksaan saldo cukup dan tanpa pemeriksaan jumlah baris terpengaruh (akun tak ada → no-op diam-diam).
`fund_account_no` ("sumber dana") **tidak** menyebabkan update saldo apa pun; hanya disimpan di `accounttransactionitem.fundaccountno`.

<a id="cell-b5-7"></a>
#### Cell B5.7 · Tautan nomor jurnal

```sql
-- B5.7  service.py:214-217
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
```

<a id="cell-b5-8"></a>
#### Cell B5.8 · Riwayat perubahan (`transaction.transhistoryofchanges`)

```sql
-- B5.8  service.py:219-225
INSERT INTO transaction.transhistoryofchanges
(historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` | sequence |
| `transactionid` / `transactionno` | B5.2 | – |
| `userid` | `user_id.upper()` | submitted_by |
| `processtime` | `now_naive` (UTC) | server |
| `changetype` | `'I'` | konstanta |

<a id="cell-b5-9"></a>
#### Cell B5.9 · Penutup dispatcher

`create_from_payload` mengembalikan `transaction_id` (`service.py:230-234`) → `otorisasi.submission.result_entity_id`, status `AUTHORIZED` (`_finalize_after_dispatch`, `authorization/service.py:261-285`; [00#cell-b6](00-authorization.md#cell-b6)).

> Output B5 (contoh 2 item, pembayaran bank): `transactionbatch` 0–1, `transaction` 1, `journalblock` 1, `journal` 1, `transactionitem` 3 (2 D + 1 C), `accounttransactionitem` 3,
> `journalitem` 3 (2 debit + 1 kredit), `financialaccount` UPDATE 3× (−), `transhistoryofchanges` 1.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5)

| Kondisi | Jalur | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|---|
| Total ≤ limit, dispatch sukses | save-and-submit (bypass) | `AUTHORIZED` (+ `approval_log` `SYSTEM_AUTO`) | semua tabel B5 | 200 `{status:'AUTHORIZED', transaction_id, bypassed_auth:true}` |
| Total > limit / limit 0 / total tak terhitung | save-and-submit | `PENDING` | hanya `submission` | 200 `{status:'PENDING'}` |
| `entity_type` tidak ada di `entity_config` | save-and-submit | – | tidak ada | 400 `entity_type '…' tidak dikenal` |
| Tanpa hak `tambah` / cabang terlarang | BFF | – | tidak ada | 403 `MENU_DENIED` / `BRANCH_DENIED` |
| Dispatcher gagal saat bypass (ValidationError, `Ashnaf wajib diisi untuk produk Zakat (fund_entity=1)`, rekening tak ditemukan, error DB mis. panjang kolom) | save-and-submit | `DRAFT` (`revert_processing(…,'DRAFT',None)`), exception dilempar | rollback; hanya `submission` | `router.py:306-318` hanya menangkap `HTTPException` → exception lain ke handler global (⚠ tidak diverifikasi); FE: "Gagal menyimpan transaksi" |
| Approve, dispatch sukses | approve | `PROCESSING` → `AUTHORIZED` | semua tabel B5 | approve → `{status:'PROCESSING'}` |
| Approve, dispatcher gagal | approve | `PENDING` + `dispatch_error` (`safe_error(exc)[:500]`) | rollback | baris PENDING + error di UI Otorisasi |
| Dispatch sukses, finalisasi gagal | approve/bypass | `PROCESSING` + `DISPATCHED_OK: …` → sweeper → `AUTHORIZED` | B5 sudah commit | – |
| Reject | reject | `REJECTED` | tidak ada | revisi → [A5](#cell-a5) |

Pesan error asli: `Ashnaf wajib diisi untuk produk Zakat (fund_entity=1)`, `Rekening bank {no} tidak ditemukan`, `Rekening kas kecil {no} tidak ditemukan`, `Rekening kas cabang {branch} tidak ditemukan`,
`payment_type tidak dikenal: {x}`, pydantic `amount harus > 0` / `items tidak boleh kosong`.

<a id="cell-b7"></a>
### Cell B7 · Query baca (lookup, daftar, detail)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5) — hanya SELECT

| Fungsi | BFF → api-python | Parameter / scoping | SQL (ringkas, dari kode) |
|---|---|---|---|
| Lookup ashnaf | `GET …/lookup/ashnaf` → `/api/finance/fund-distribution/lookup/ashnaf` (`upload/collection/router.py:141-143`) | – | konstanta `ASHNAF_LIST` (tanpa SQL) |
| Lookup rekening | `GET …/lookup/account` → `…/fund-distribution/lookup/account` (`:146-153`) | `type` bank→`'A'`, petty→`'P'`, cabang→`'R'`; `branch` hanya diisi BFF untuk single-branch (`_session`) | `fetch_rekening` (`fund_distribution/repo.py:88-119`): `… FROM transaction.cashaccount ca JOIN transaction.financialaccount fa ON fa.accountno=ca.accountno WHERE ca.cashaccounttype=$1 [AND fa.branchcode=$2] ORDER BY fa.accountname` |
| Lookup produk | `GET …/lookup/product` → `…/lookup/product` (`:156-162`) | `branch_code = resolve_branch(request, branch_code)`; `currency` default IDR | `fetch_products` (`repo.py:122-146`): `product ⨝ productaccount ⨝ financialaccount WHERE fa.branchcode=$1 AND fa.currencycode=$2 AND p.isdetail='T' AND p.status='A' ORDER BY p.fundcategory, p.productname`; `fund_entity = FUND_ENTITY_MAP[fundcategory]` (default 2) |
| Lookup sumber dana | `GET …/lookup/fund-product-account?bank_account_no=` → `…/fund-product-account` (`:165-171`) | `branch_code = resolve_branch(request, branch_code)` | `fetch_fund_product_accounts` (`repo.py:149-175`): `SELECT pa.accountno, fa.accountname, ca.productid, ca.fundcategory FROM transaction.cashaccount ca JOIN transaction.productaccount pa ON pa.productid=ca.productid JOIN transaction.financialaccount fa ON fa.accountno=pa.accountno WHERE ca.accountno=$1 AND fa.branchcode=$2`; bila kosong → fallback `SELECT pa.accountno, fa.accountname, pa.productid, NULL AS fundcategory FROM transaction.productaccount pa JOIN transaction.financialaccount fa … WHERE fa.branchcode=$1 AND fa.currencycode='IDR' ORDER BY fa.accountname LIMIT 20` |
| Daftar | `GET …/` → `/api/finance/fund-distribution/` (`:174-192`) | `branch` dari session (single); `page_size` ≤ 200 | `count_list` + `fetch_list` (`repo.py:10-86`): `WHERE t.transactioncode='DD001' AND t.actualdate >= $2 AND t.actualdate <= $3 [AND t.branchcode=$n] [AND UPPER(COALESCE(t.transactionno,'')) LIKE $n] ORDER BY t.actualdate DESC, t.transactionid DESC LIMIT/OFFSET`; join `financialaccount` (channel_name) |
| Detail | `GET …/{id}` → `…/fund-distribution/{id}` (`:195-227`) | `branch_scope` → `scope_branch` (`add_branch_filter` pada `t.branchcode`); 404 `NOT_FOUND` di luar cabang | header `transaction` (`transactioncode='DD001'`) + item (`transactionitem ⨝ accounttransactionitem ⨝ financialaccount`; kolom `ashnaf`, `fundentity`, `distributionitemaccount`, `distributioncategory`, `fundaccountno`) |

---

## Matriks skenario → data terbentuk

Untuk **N item produk**. "bypass" vs "approve" hanya membedakan waktu posting & status/`approval_log`.

| Skenario | `transactionbatch` | `transaction` | `transactionitem` | `accounttransactionitem` | `journalblock`/`journal` | `journalitem` | `financialaccount` UPDATE (−) | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|
| `payment_type='B'` (bank), N item | I 0–1 | I 1 (`channelcode='A'`, `KK-…-{cashcode‖BANK}-…`) | I N+1 (N D + 1 C) | I N+1 | I 1 / I 1 | I N+1 (N debit + 1 kredit) | U N+1 | I 1 |
| `payment_type='K'` (kas kecil) | idem | I 1 (`'P'`, cashcode‖`KAS`) | N+1 | N+1 | 1 / 1 | N+1 | N+1 | 1 |
| `payment_type='C'` (kas cabang) | idem | I 1 (`'R'`, `KAS`) | N+1 | N+1 | 1 / 1 | N+1 | N+1 | 1 |
| `payment_type='A'` (aset/GL) | idem | I 1 (`'G'`, `channelaccountno=asset_code`, `-ASET-`) | N+1 | N+1 | 1 / 1 | N+1 | **N** (tanpa sisi pembayaran) | 1 |
| Item `fund_entity == 1` (zakat) | – | – | – | `ashnaf` = pilihan user (wajib bukan `L`/kosong) | – | – | – | – |
| Item `fund_entity ≠ 1` | – | – | – | `ashnaf = 'L'` | – | – | – | – |
| `product_branch_code == branch_code` | – | – | `parameterjournalid='10'` | – | – | – | – | – |
| `product_branch_code != branch_code` | – | – | `parameterjournalid='15'` | – | – | – | – | – |
| Bypass-limit | – | terbentuk **saat submit** (sinkron) | idem | idem | idem | idem | idem | idem |
| PENDING → approve | – | terbentuk **saat background dispatch** | idem | idem | idem | idem | idem | idem |
| PENDING → reject | tidak ada | tidak ada | – | – | – | – | – | – |
| Dispatcher gagal (mis. ashnaf zakat kosong) | rollback / tidak dibuka | rollback | rollback | rollback | rollback | rollback | rollback | rollback |

---

## Keterlacakan

| Langkah | Cell | file:baris | SQL label |
|---|---|---|---|
| Guard route FE | A1 | `web-vue/src/app/router/guards.ts:25-28`, `modules/finance/routes.ts:201-217` | – |
| Validasi & payload FE | A2/A4 | `FundDistributionCreateView.vue:183-196`, `:240-295` | – |
| Lookup | A3 / B7 | `…CreateView.vue:115-150`, `:297-311`; `transaction.py:120-164`; `upload/collection/router.py:141-171`; `fund_distribution/repo.py:88-175` | B7 |
| BFF save-and-submit | B1 | `bff-api/app/modules/finance/monitoring.py:622-637` | – |
| Entity→menu | B1 | `monitoring.py:16-19` | – |
| Resolusi cabang | B1 | `bff-api/app/services/session_ctx.py:56-79` | – |
| Simpan submission & limit | B4 | `monitoring/authorization/service.py:540-599`; `repo.py:9-23`, `:217-231`, `:343-356` | B4.a–c |
| Dispatcher terdaftar | B4 | `monitoring/authorization/service.py:27` | – |
| Parse payload | B2 | `fund_distribution/schema.py:22-73`; `service.py:230-234` | – |
| Validasi ashnaf zakat | B3 | `fund_distribution/service.py:74-76` | – |
| Resolusi pembayaran | B3 | `service.py:32-66`; `repo.py:178-198` | B3.b, B3.c |
| Batch | B5.1 | `service.py:11-29` | B5.1a, B5.1b |
| Header transaksi | B5.2 | `service.py:93-116` | B5.2 |
| Item transaksi | B5.3 | `service.py:139-150`, `:180-189` | B5.3a, B5.3b |
| Rincian akun | B5.4 | `service.py:153-160`, `:192-196` | B5.4a, B5.4b |
| Jurnal | B5.5 | `service.py:118-137`, `:170-176`, `:204-210` | B5.5a–d |
| Saldo | B5.6 | `service.py:164-167`, `:197-201` | B5.6a, B5.6b |
| Link jurnal & riwayat | B5.7/B5.8 | `service.py:214-225` | B5.7, B5.8 |
| Approve & dispatch background | B4 (rujukan 00) | `authorization/router.py:196-225`; `service.py:192-258`, `:288-332` | – |
| Detail / daftar | B7 | `upload/collection/router.py:174-227`; `fund_distribution/repo.py:10-86` | B7 |

---

<a id="catatan-review"></a>
## Catatan review

Semua temuan bersumber dari kode yang dibaca (dan, bila disebut, SELECT/`information_schema` read-only di DB dev). Tidak ada eksekusi tulis.

1. ⚠ **Label status di list penyaluran tidak konsisten dengan data.** `FundDistributionListView.vue:175-178` memetakan `T` → "Ditolak" (merah) dan `A` → "Disetujui", sedangkan data legacy DD001 di DB dev
   seluruhnya `authstatus='T'`, `authaction='A'` (5.122 baris; SELECT `group by`), dan list penghimpunan memetakan `T` → "Disetujui". Selain itu `PenyaluranListRow` tidak memuat `auth_action`
   (`fund_distribution/schema.py:76-87`) dan `_LIST_SELECT` tidak men-select `authaction`. Hasil: transaksi disetujui tampil "Ditolak".
2. ⚠ **Tipe pembayaran `C` (Kas Cabang) dan `A` (Aset/GL) tidak dapat disubmit dari FE.** `fundAccountNo` ("Sumber Dana", wajib di `validate()` :194 dan di `PenyaluranCreate.fund_account_no: str`) hanya terisi lewat
   `onBankSelected` (:132-142) yang terhubung ke dropdown rekening tipe `B`/`K`; `onPaymentTypeChange` (:144-150) mengosongkan `fundAccountNo` dan `fundAccountOptions` dan tidak memuat ulang opsi untuk `C`/`A`.
3. ⚠ **"Diterima Dari" tidak dikirim.** State `receivedFrom` (default username) ada di form tetapi tidak ada di `innerPayload` (:246-267) → `transaction.receivedfrom` selalu NULL dari layar ini. `paidto` juga tanpa fallback
   (berbeda dengan penghimpunan yang fallback ke `user_id`).
4. ⚠ **Tipe `A` memiliki bug yang sama seperti 01:** FE mengirim kode aset di `payment_account_no`, BE memakai `asset_code` (tidak dikirim) → `payment_acctno=''` (`service.py:63-65`) dan jurnal/`accounttransactionitem` dengan akun kosong (tanpa FK di DB dev). Lihat [01 Catatan #1](01-fund-collection.md#catatan-review).
5. ⚠ **`authstatus='P'`, `isposted='F'` tidak pernah diperbarui** sesudah AUTHORIZED (lihat [01 Catatan #2](01-fund-collection.md#catatan-review)); dispatcher lain (`amil_income`, `general`) menulis `'T'`. `dwh.v_distribution` menyimpan `authstatus` apa adanya (`infra/db/migrations/dwh/v_distribution.sql:31`) — konsumen yang memfilter `'T'` tidak akan melihat transaksi baru.
6. ⚠ **Tidak ada pemeriksaan saldo.** B5.6 mengurangi `financialaccount.balance` (dana produk dan kas/bank) tanpa memeriksa kecukupan; saldo dapat negatif. Validasi saldo (bila ada) tidak ditemukan di FE maupun BE untuk jalur ini.
7. ⚠ **Field payload yang dibuang atau tak terpakai:** `items[].budget_id`, `items[].budget_code` (ada di model, tidak dipakai service), `product_id`, `asset_currency`; `distribution_category` selalu `null` dari FE (tidak ada UI) sehingga kolom `accounttransactionitem.distributioncategory` tidak terisi.
   `mustahiqid` dan kolom wilayah tidak diisi — penerima manfaat tidak tercatat di baris ini.
8. ⚠ **Validasi ashnaf hanya untuk `fund_entity == 1`**, dan `fund_entity` berasal dari client (bukan dari produk di server). Client yang mengirim `fund_entity=2` untuk produk zakat menghindari validasi ashnaf (kolom di-set `'L'`). Nilai `ashnaf` tidak dicek terhadap `ASHNAF_LIST`.
9. ⚠ **Validasi dilakukan di dispatch, bukan saat submit** (`SaveAndSubmitIn.payload` bebas). Payload tak valid (mis. ashnaf zakat kosong, rekening tak ada, kolom melebihi `varchar`) menghasilkan `PENDING + dispatch_error` (jalur approve) atau submission `DRAFT` + error (jalur bypass).
10. ⚠ **Rekening pembayaran, `fund_account_no`, dan `items[].account_no` tidak divalidasi terhadap cabang user maupun keberadaan akun**; hanya lookup FE yang dibatasi cabang (BFF). `UPDATE financialaccount` ke akun yang tidak ada adalah no-op diam-diam.
11. ⚠ **Cabang Produk default `'001'` hard-coded** (`:77`) → `parameterjournalid='15'` untuk user cabang selain `001` yang tidak mengubah field; `fund-product-account` memakai cabang session (BFF) bukan `productBranchCode`.
12. ⚠ **Float dan zona waktu:** `amount`/`total_amount` bertipe `float` (tanpa pembulatan) dan `transactiontime`/`processtime` memakai UTC (lihat [01 Catatan #7–#8](01-fund-collection.md#catatan-review)).
13. ⚠ **Nomor transaksi & jurnal berbagi satu sequence** `seq_transactionnumber` (dua `nextval` per transaksi) dan batch dipakai bersama modul lain (B5.1a tanpa filter `description`/`isclosed`, select-then-insert tanpa lock). Awalan nomor transaksi `KK-` juga dipakai uang muka (`cash_advance/service.py:246`) dan LPJ/pengembalian (`cash_advance_settlement/service.py:196`) — pada `transactionno` saja, DD001 tidak dapat dibedakan dari KK; pembeda hanya `transactioncode`.
14. ⚠ **Router api-python `fund_distribution/router.py` kosong; implementasi baca ada di `upload/collection/router.py`** (prefix `/finance/fund-distribution`). Lookup BFF memakai jalur ini; perubahan salah satu sisi tanpa yang lain berisiko memutus FE.
15. Paginator list penyaluran disembunyikan saat `totalPages ≤ 1` (`FundDistributionListView.vue:244`) sementara teks "Showing X–Y of Z records" tetap tampil di atas; list penghimpunan menampilkan paginator bila `hasLoaded`.
