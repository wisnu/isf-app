# TSD Finance — Transaksi Umum (transaksi_umum · GT)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Finance** · review DB & alur proses |
| Fungsi | Jurnal umum multi-baris (GL / Kas-Bank / Penghimpunan / Penyaluran) lewat maker-checker |
| Portal | Zakat (`mziss_laz`; dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key (FE & BFF) | `finance.transactions.general` (aksi `view` = GET, `tambah` = POST, `hapus` = DELETE) |
| `entity_type` otorisasi | `transaksi_umum` (menu approver `finance.monitoring.authorization`) |
| Kode transaksi | `GT` (`transaction.transaction.transactioncode`); `journal_type`/`parameterjournalid`/`transaction_tag` = `GT` |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/general/{GeneralTransactionCreateView,GeneralTransactionListView}.vue`, `components/general-transaction/*` (`ItemDrawer`, `GlPanel`, `CashBankPanel`, `CollectionPanel`, `DistributionPanel`, `useAccountLookup.ts`, `types.ts`, `constants.ts`), `routes.ts:254-265` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:792-920` (`general_transaction_router`) |
| File acuan api-python | `api-python/app/modules/finance/transaction/general/{router,service,schema}.py`; otorisasi: `finance/monitoring/authorization/service.py` |

Transaksi Umum membuat satu transaksi `GT` berisi ≥ 2 baris mutasi (Debet = Kredit) dengan empat jenis baris:
**G** = akun GL/COA, **B** = rekening Kas/Bank (mengubah saldo `financialaccount`), **C** = Penghimpunan (selalu kredit),
**D** = Penyaluran. Form **tidak** menulis tabel transaksi; ia mengirim `save-and-submit` ke mesin otorisasi
([00-authorization.md](00-authorization.md)). Tabel transaksi baru terisi oleh *dispatcher* `general.service.create_from_payload`
setelah approve. Satu transaksi DB (`conn.transaction()`) membungkus: nomor → header → journalblock/journal →
(per baris: transactionitem → accounttransactionitem → UPDATE saldo → journalitem) → riwayat.

> ⚠ Ringkasan temuan penting (rinci di [Catatan review](#catatan-review)): (1) baris tipe **C** membuat dispatcher
> `KeyError: 'mutation_type'`; (2) arah UPDATE saldo baris **B** terbalik dibanding modul lain; (3) `DELETE` transaksi dari
> list FE tidak punya route BFF; (4) tidak ada limit auto-authorize untuk `transaksi_umum` (selalu `PENDING`).

---

## Peta alur

```mermaid
flowchart TD
    subgraph F1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        subgraph FE1["FE · web-vue :5173"]
            A1["Cell A1 route + guard menu"] --> A2["Cell A2 form header + drawer item"]
            A2 --> A3["Cell A3 lookup kas-bank / produk / program / donor / COA"]
            A3 --> A4["Cell A4 POST /api/finance/transaction/general/"]
        end
        subgraph BFF1["BFF · bff-api :7000"]
            B1["Cell B1 require_menu(tambah)<br/>session_json: inputer_id + branch_code"]
        end
        subgraph API1["api-python :8000"]
            B2["Cell B2 GeneralCreate (pydantic)"] --> B3["Cell B3 validasi items + balance"]
            B3 --> B4["Cell B4 save_and_submit('transaksi_umum')"]
        end
        subgraph DB1["DB"]
            S1[("INSERT otorisasi.submission<br/>status PENDING")]
        end
        A4 --> B1 --> B2
        B4 --> S1
    end
    S1 --> Q(["Antrian Otorisasi (00-authorization.md#cell-b5)"])
    Q -- Reject --> RJ(["REJECTED"])
    Q -- Approve --> PR[("UPDATE submission → PROCESSING")]
    subgraph F2["② SESUDAH APPROVE — dispatcher, satu transaksi DB (00-authorization.md#cell-b6)"]
        PR -. BackgroundTask execute_dispatch .-> D1["Cell B5.1 nomor transaksi & jurnal"]
        D1 --> D2["Cell B5.2 INSERT transaction"]
        D2 --> D3["Cell B5.3 INSERT journalblock + journal"]
        D3 --> L{"per item (urut)"}
        L --> D4["Cell B5.4 INSERT transactionitem (G/B/C/D)"]
        D4 --> D5["Cell B5.5 INSERT accounttransactionitem (B/C/D)"]
        D5 --> D6["Cell B5.6 UPDATE financialaccount (hanya B)"]
        D6 --> D7["Cell B5.7 INSERT journalitem"]
        D7 -- item berikut --> L
        L -- selesai --> D8["Cell B5.8 INSERT transhistoryofchanges"]
        D8 --> OK[("submission AUTHORIZED<br/>result_entity_id = transactionid")]
        D1 -. exception .-> ER[("rollback · submission kembali PENDING + dispatch_error")]
    end
```

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (header + drawer item) | FE | A1 | A3 / A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE→SIMPAN | A2, A3 | B1 |
| [A5](#cell-a5) | Daftar & detail | FE | A1 | – |
| [A6](#cell-a6) | Hapus (draft / transaksi) | FE | A5 | – |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | APPROVE (00) |
| [B5](#cell-b5) · [B5.1](#cell-b5-1)–[B5.8](#cell-b5-8) | Dispatch / posting | DISPATCH | 00 `#cell-b6` | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Daftar | `/finance/transactions/general` · name `finance-transactions-general` · `GeneralTransactionListView.vue` | `web-vue/src/modules/finance/routes.ts:254-259` |
| Input | `/finance/transactions/general/create` · name `finance-transactions-general-create` · `GeneralTransactionCreateView.vue` | `routes.ts:260-265` |
| `meta.menu_key` | `finance.transactions.general` (terdaftar di `MENU_KEYS`) | `routes.ts:258,264`; `shared/constants/menu-keys.ts:45` |
| Guard | `beforeEach`: bila `to.meta.menu_key` ada dan `!auth.hasMenu(key)` → redirect `dashboard?denied=<key>` | `app/router/guards.ts:25-27` |
| `v-if` role | Tombol "Input Transaksi" di list **tidak** dibungkus `v-if` menu (hanya guard route); aksi `tambah/hapus` ditegakkan BFF | `GeneralTransactionListView.vue:189` |
| Aksi | create (POST), list/detail (GET), hapus (DELETE → lihat A6) | – |

> Output: user tanpa menu `finance.transactions.general` dialihkan ke dashboard. Hak aksi per-method dicek BFF di [B1](#cell-b1).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3) → [A4](#cell-a4)

Layar input = **header** (kartu kiri) + **tabel detail** (kanan) + **drawer item** (`ItemDrawer.vue`). Item ditambah lewat 4 tombol:
`+ Kas / Bank` (B), `+ Penyaluran Dana` (D), `+ Penghimpunan Dana` (C), `+ GL Accounting` (G) (`CreateView.vue:246-249`).

**Header** (`GeneralTransactionCreateView.vue`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Tanggal Transaksi | `formDate` (default `todayIso()`) | string ISO `YYYY-MM-DD` | ya (default hari ini) | – | `DateField.vue` |
| Keterangan Transaksi | `formDescription` | string | **ya** | `trim()` kosong → "Deskripsi transaksi wajib diisi" (`:87`) | `<textarea>` |
| No. Referensi / Cek / Kwitansi | `formReferenceNo` | string | tidak | – | `Input.vue` |
| (daftar item) | `formItems` | `AnyItem[]` | ≥ 2 | `length < 2` → "Minimal 2 item mutasi" (`:88`) | tabel + `ItemDrawer` |

**Validasi balance FE** (`:38-46`): `totalDebet` = Σ `amount` item ber-`mutation_type==='D'`; `totalKredit` = Σ item ber-`'C'`;
`isBalanced = items.length >= 2 && |D − K| < 0.01`. Tombol "Simpan Transaksi" disabled bila `saving || !isBalanced || items.length < 2` (`:225`).

**Field umum drawer** (`ItemDrawer.vue`, panel kanan "Nominal Transaksi") — berlaku semua jenis

| Label | State | Wajib | Validasi FE | Catatan |
|---|---|---|---|---|
| Jenis Mutasi | `mutationType` `'D'`/`'C'` | ya | – | Tipe C: opsi `C` "Kredit (Penerimaan)" / `D` "Debit (Reversal Penerimaan)"; tipe D: `D` "Debit (Penyaluran)" / `C` "Kredit (Reversal Penyaluran)" (`:58-75`) |
| Valuta | `currency` (IDR/USD/EUR/MYR/SGD/SAR) | ya | – | non-IDR → tampil input Kurs |
| Nilai | `nominal` (`AmountInput.vue`) | **ya** | `!nominal || nominal <= 0` → toast "Nilai harus lebih dari 0" (`:104`) | |
| Kurs (ke IDR) | `rate` | bila non-IDR | `v-model.number`, `min=1` | `equivalent = Math.round(nominal × rate)` (`:45-47`) |
| Keterangan | `description` | tidak | – | |

Item yang dibentuk `build(base)`: `base = {valuta, kurs, nominal, amount: equivalent, mutation_type, description}` (`ItemDrawer.vue:108-115`).
`amount` = **ekuivalen IDR**; hanya `amount` yang dipakai BE (lihat Catatan ⚠).

**Panel per jenis**

| Jenis | Field panel | Wajib | Validasi FE | Komponen | Field tambahan dalam item |
|---|---|---|---|---|---|
| G | Rekening Ledger (COA); Kode Anggaran; Ket. Anggaran | COA | tanpa COA → toast "Pilih akun COA" (`GlPanel.vue:96`) | `<select>` native (opsi dari COA `is_detail=T`) | `item_type:'G'`, `account_code`, `account_name`, `kode_anggaran`, `ket_anggaran` |
| B | Rekening Kas / Bank | ya | → toast "Pilih rekening kas/bank" (`CashBankPanel.vue:24`) | `SearchSelect.vue` | `item_type:'B'`, `account_no`, `account_name` |
| C | Donatur (cari + kode + nama); Produk Penghimpunan; Jenis Dana (1–3) | produk | → toast "Pilih produk penghimpunan" (`CollectionPanel.vue:80`) | `Input`, `SearchSelect`, `Select` | `item_type:'C'`, `product_account_no`, `product_name`, `donor_id` (default 0), `donor_name` (default `HAMBA ALLAH`), `donor_no`, `fund_entity`, `is_reversal = (mutation_type==='D')` |
| D | Nama Program; Sumber Dana; Jenis Dana (1–5); Ashnaf | program | → toast "Pilih program penyaluran" (`DistributionPanel.vue:178`) | `SearchSelect`, `Select` | `item_type:'D'`, `dist_account_no`, `dist_account_name`, `fund_account_no`, `fund_account_name`, `ashnaf` (default `F`), `fund_entity`, `is_correction = (mutation_type==='C')` |

> Output: array `formItems` di memori. Belum ada panggilan simpan.
> ⚠ Sumber Dana (`fund_account_no`) tidak wajib di FE, tetapi `fund_account_no` wajib di schema BE (string, boleh `''`).

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Pemicu | Endpoint BFF (GET) | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| Buka drawer **B** | `/api/finance/transaction/general/lookup/cash-bank?search=` | opsi rekening kas/bank (`account_no`, `account_name`) | `CashBankPanel.vue:11` |
| Buka drawer **D** | `/api/finance/transaction/general/lookup/distribution?search=` | opsi program penyaluran | `DistributionPanel.vue:159` |
| Buka drawer **D** | `/api/finance/transaction/general/lookup/product?search=` | opsi *sumber dana* (memakai lookup produk) | `DistributionPanel.vue:160` |
| Buka drawer **C** & ganti Jenis Dana | `/api/finance/transaction/general/lookup/product?search=&fund_entity=<1..3>` | opsi produk penghimpunan | `CollectionPanel.vue:32-34,65-68` |
| Klik "Cari" donatur | `/api/finance/transaction/general/lookup/donor?search=<q>` | daftar donor (`donor_id`, `donor_name`, `donor_no`) | `CollectionPanel.vue:36-49` |
| Buka drawer **G** (sekali per halaman) | `/api/finance/master/coa/accounts?is_detail=T&page_size=500` | opsi COA | `GlPanel.vue:81` |
| Mount list | `/api/finance/transaction/general/?…` dan `/api/finance/monitoring/authorization/my-submissions/?entity_type=transaksi_umum` | lihat [A5](#cell-a5) | `ListView.vue:119-126` |

Semua lookup mengembalikan maksimum 20 baris (`LIMIT 20`) — lihat [B3](#cell-b3) untuk SQL. Filter `search` **tidak** dikirim oleh panel (parameter `search=` kosong) sehingga FE hanya melihat 20 baris pertama (⚠ lihat Catatan).

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submitForm():
    formError = None
    if not description.strip():        tolak("Deskripsi transaksi wajib diisi")
    if len(items) < 2:                 tolak("Minimal 2 item mutasi")
    if not isBalanced:                 tolak(f"Jurnal belum balance: Debet {D} ≠ Kredit {K}")
    saving = True                                           # loading
    try:
        api.post('/api/finance/transaction/general/', {
            actual_date, description.strip(), reference_no.strip(), items })   # items apa adanya (termasuk field ekstra)
        toast.success('Transaksi umum berhasil disubmit untuk otorisasi')
        router.push('finance-transactions-general')
    except e:
        formError = e.message or 'Gagal menyimpan transaksi'; toast.error(formError)
    finally:
        saving = False
```

Contoh payload yang dikirim FE (nilai ilustratif; kode akun bukan data aktual):

```json
{
  "actual_date": "2026-12-07",
  "description": "Koreksi biaya admin bank",
  "reference_no": "KW-001",
  "items": [
    { "valuta": "IDR", "kurs": 1, "nominal": 150000, "amount": 150000, "mutation_type": "D",
      "description": "", "item_type": "G",
      "account_code": "<kode COA detail>", "account_name": "<nama akun>",
      "kode_anggaran": "", "ket_anggaran": "" },
    { "valuta": "IDR", "kurs": 1, "nominal": 150000, "amount": 150000, "mutation_type": "C",
      "description": "", "item_type": "B",
      "account_no": "BANK0054", "account_name": "<nama rekening>" }
  ]
}
```

Penanganan error (`api/client.ts`): pesan diambil dari `error.message` envelope BFF/api-python; `401 UNAUTHORIZED` → `unauthorizedHandler` (logout/redirect).

| Respons | Tampilan |
|---|---|
| 200 `{data:{submission_id,status,transaction_id,bypassed_auth,entity_type}}` | toast sukses + kembali ke list (selalu `PENDING`, lihat [B4](#cell-b4)) |
| 401 | redirect login (`UNAUTHORIZED`) |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `formError` + toast berisi pesan BFF |
| 400 `VALIDATION_ERROR` (mis. `entity_type … tidak dikenal`, identitas kosong) | `formError` + toast |
| 422 (pydantic: item invalid / tidak balance) | ⚠ api-python tidak punya handler `RequestValidationError` (hanya `HTTPException`, `ValueError`, dll.: `api-python/app/main.py:157-180`), body 422 berbentuk `{"detail":[…]}` tanpa `error.message` → FE menampilkan `statusText` generik ("Unprocessable Entity") |
| 409 | tidak ada jalur 409 pada GT (`transaksi_umum` tidak punya hold guard) |

> Output: 1 request `POST`. Tidak ada retry; tombol disabled selama `saving`.

---

<a id="cell-a5"></a>
### Cell A5 · Daftar & detail

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

`GeneralTransactionListView.vue` — tata letak 3 bagian (toolbar → count/pagination → tabel); data **dimuat saat mount** (`onMounted(load)`, `:179`).

```python
def load():
    loading = True
    params = {page, limit: 25, date_from, date_to (default hari ini), search?}
    tx, sub = await parallel(
        GET '/api/finance/transaction/general/?' + params,                          # transaksi posted
        GET '/api/finance/monitoring/authorization/my-submissions/?entity_type=transaksi_umum'
            .catch(lambda: {rows: []}))                                             # submission milik user
    txRows = tx.rows ; totalRec = tx.pagination.total ; totalPages = tx.pagination.total_pages
    subRows = sub.rows
# filter status FE: 'all' = subRows + txRows ; 'posted' = txRows ; 'draft' = subRows
```

| Elemen | Perilaku |
|---|---|
| Filter | Dari/Sampai (`DateField`), Status (Semua/Posted/Draft-Pending), Cari (`No. transaksi / deskripsi`) |
| Pagination | `limit` 25; `TablePagination` tampil bila `totalPages > 1`; teks "Showing X–Y of Z records" |
| Baris `tx` | No. Transaksi, `dmy(actual_date)`, deskripsi, nilai, badge "Posted" (hard-coded), inputer; klik → modal detail |
| Baris `sub` | "Draft #id", status via `StatusBadge`, "Alasan" bila `REJECTED` + `rejection_notes`, ikon hapus bila `DRAFT` |
| Detail | `GET /api/finance/transaction/general/{transactionid}` → modal "Baris Jurnal" (kode, nama, D/K, jumlah) |

> ⚠ Daftar `sub` **tidak** ikut filter tanggal/paging; `my-submissions` mengembalikan seluruh submission `transaksi_umum` milik user (parameter `page_size` BFF default 25) berapa pun tanggalnya.
> ⚠ Tidak ada aksi revisi `REJECTED` → `DRAFT`/`update-and-submit` pada layar ini (hanya melihat alasan). Hanya `DRAFT` yang bisa dihapus.

---

<a id="cell-a6"></a>
### Cell A6 · Hapus (draft / transaksi)

> 🧭 Tahap: FE · Dari: [A5](#cell-a5)

```python
def confirmDelete():
    deleteLoading = True
    try:
        if row._kind == 'tx':
            api.delete(f'/api/finance/transaction/general/{transactionid}')           # ← tidak ada route BFF
        else:
            api.delete(f'/api/finance/monitoring/authorization/submission/{id}')     # hapus draft
        toast.success('Transaksi berhasil dihapus'); load()
    except e:
        toast.error(e.message or 'Gagal menghapus transaksi')
    finally:
        deleteLoading = False
```

- **Hapus draft** → `DELETE /submission/{id}` (BFF `monitoring.py:569-590`): `require` menu aksi `hapus` untuk entity (`finance.transactions.general`), lalu api-python `repo.delete_submission(id, user_id)` (`authorization/router.py:102-117`). Detail di [00-authorization.md](00-authorization.md).
- **Hapus transaksi posted** → `DELETE /api/finance/transaction/general/{id}`: ⚠ `general_transaction_router` hanya mendefinisikan GET/POST (`transaction.py:805-920`); tidak ada handler DELETE di BFF maupun api-python `general/router.py`. Permintaan akan ditolak (405/404) dan FE menampilkan toast error. Pembatalan transaksi posted yang sah ada di [14-transaction-history.md](14-transaction-history.md).

> Output: draft terhapus dari `otorisasi.submission`; transaksi posted **tidak** terhapus.

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

| Method + path BFF | Dependency | Target api-python | Rujukan |
|---|---|---|---|
| `GET /api/finance/transaction/general/` | `require_menu('finance.transactions.general')` → aksi `view` | `GET /api/transaction/general` (+`branch_code` bila single-access) | `transaction.py:805-827` |
| `GET …/lookup/cash-bank` | idem | `/api/transaction/general/lookup/cash-bank` (+`branch_code` bila single) | `:830-844` |
| `GET …/lookup/product` | idem | `/api/transaction/general/lookup/product` (+`fund_entity`, `branch_code`) | `:847-864` |
| `GET …/lookup/distribution` | idem | `/api/transaction/general/lookup/distribution` | `:867-878` |
| `GET …/lookup/donor` | idem | `/api/transaction/general/lookup/donor` + `scope_branch` (`branch_scope`) | `:881-892` |
| `GET …/{transaction_id}` | idem | `/api/transaction/general/{id}` + `scope_branch` | `:895-904` |
| `POST /api/finance/transaction/general/` | `require_menu(...)` → aksi `tambah` (`METHOD_ACTION['POST']`, `services/auth.py:106-114`) | `POST /api/transaction/general` | `:907-917` |

```python
# POST (transaction.py:907-917)
body = session_json(request, identity=('inputer_id',), force_branch=True)
#   - IDENTITY_FIELDS yang ada di body ditimpa user_id session
#   - body['inputer_id']  = session.user_id                      (selalu di-set)
#   - body['branch_code'] = resolve_branch(request, body.get('branch_code'))
#         branch_access='all'  → branch yang diminta, fallback primary_branch → '001'
#         single               → primary_branch; meminta cabang lain → 403 BRANCH_DENIED
resp = POST f"{api_python_base_url}/api/transaction/general", json=body      # header X-Internal-Token (internal_client)
return JSONResponse(resp.status_code, resp.json())
```

Filter cabang untuk baca (`_session`, `:13-18`): user `single` → `branch_code=<primary_branch>` ditambahkan pada list & lookup kas-bank/produk; user `all` → tanpa filter.

> Output: body ke api-python berisi `actual_date, description, reference_no, items[], inputer_id, branch_code` (identitas/cabang dari session, bukan dari client).

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`GeneralCreate` (`general/schema.py:133-175`) — Pydantic default `extra='ignore'`, sehingga field FE yang tak dideklarasikan (`valuta`, `kurs`, `nominal`, `kode_anggaran`, `ket_anggaran`, `donor_no`, `mutation_type` pada tipe C) **dibuang** oleh `model_dump()`.

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | `str` | ya | – | tidak ada (format tak divalidasi; di-parse saat dispatch) |
| `description` | `str` | ya | – | tidak ada (boleh `''`) |
| `reference_no` | `str` | tidak | `''` | – |
| `items` | `list[ItemGL \| ItemKasBank \| ItemPenghimpunan \| ItemPenyaluran]` (discriminator `item_type`) | ya | – | `validate_items` ([B3](#cell-b3)) |
| `inputer_id` | `str` | tidak | `''` | diisi BFF |
| `branch_code` | `str` | tidak | `''` | diisi BFF |

| Item (`item_type`) | Field (tipe, wajib/default) | Validator |
|---|---|---|
| `G` `ItemGL` (`:9-29`) | `account_code: str`, `account_name: str`, `mutation_type: str`, `amount: float`, `description: str=''` | `mutation_type` ∈ {D,C} (di-uppercase) → "mutation_type harus 'D' (Debet) atau 'C' (Kredit)"; `amount > 0` → "amount harus lebih dari 0" |
| `B` `ItemKasBank` (`:33-53`) | `account_no: str`, `account_name: str`, `mutation_type: str`, `amount: float`, `description=''` | idem G |
| `C` `ItemPenghimpunan` (`:57-80`) | `product_account_no: str`, `product_name: str`, `donor_id: int=0`, `donor_name: str='HAMBA ALLAH'`, `fund_entity: int`, `amount: float`, `description=''`, `is_reversal: bool=False` — **tidak ada `mutation_type`** | `amount > 0`; `fund_entity` ∈ 1..5 → "fund_entity harus 1-5 (Zakat/Infaq/Wakaf/Amil/Non-halal)" |
| `D` `ItemPenyaluran` (`:84-123`) | `dist_account_no`, `dist_account_name`, `fund_account_no`, `fund_account_name`, `ashnaf`, `fund_entity: int`, `mutation_type`, `amount`, `description=''`, `is_correction: bool=False` | `mutation_type` ∈ {D,C}; `amount>0`; `ashnaf` ∈ F/M/U/H/G/S/I/A → "ashnaf harus F/M/U/H/G/S/I/A"; `fund_entity` 1..5 |

> Output: objek `GeneralCreate` tervalidasi, atau HTTP 422 dari FastAPI.

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# GeneralCreate.validate_items (schema.py:141-175)
if len(items) < 2:
    tolak(422, 'Minimal 2 item jurnal (1 debet + 1 kredit)')
total_d = total_c = 0.0
for item in items:
    if item.item_type == 'C':                 # Penghimpunan: SELALU kredit (mutation_type diabaikan)
        total_c += item.amount
    elif item.mutation_type == 'D': total_d += item.amount
    elif item.mutation_type == 'C': total_c += item.amount
if abs(total_d - total_c) > 0.01:
    tolak(422, f'Jurnal tidak balance: Total Debet {total_d:,.2f} ≠ Total Kredit {total_c:,.2f}')

# Router POST (general/router.py:94-121)
payload     = body.model_dump()
user_id     = require_actor(payload.pop('inputer_id', ''), 'inputer_id')   # kosong → 400 VALIDATION_ERROR
branch_code = payload.pop('branch_code', '') or '001'
```

Tidak ada validasi BE untuk: keberadaan akun COA / rekening kas-bank / produk / program (hanya string), kecocokan `branch_code` dengan cabang akun, periode terkunci, saldo cukup, `actual_date` valid.
`inputer_id`/`branch_code` dikeluarkan (`pop`) dari payload sebelum disimpan.

Lookup SQL (dipakai FE [A3](#cell-a3); semua `LIMIT 20`):

```sql
-- general/service.py:351-382  lookup_kasbank  (B3.a)
SELECT accountno AS account_no, accountname AS account_name
FROM transaction.financialaccount
WHERE financialaccounttype = 'C' AND (LOWER(accountno) LIKE $1 OR LOWER(accountname) LIKE $1)   -- filter hanya bila search diisi
ORDER BY accountname ASC LIMIT 20;

-- :385-418  lookup_produk (B3.b)  fund_entity diterima tetapi TIDAK dipakai di SQL
SELECT pa.accountno AS account_no, COALESCE(fa.accountname, pa.accountno) AS account_name
FROM transaction.productaccount pa
LEFT JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
WHERE pa.accountno ~ '^[0-9]'  [AND (LOWER(pa.accountno) LIKE $1 OR LOWER(fa.accountname) LIKE $1)]
ORDER BY fa.accountname ASC NULLS LAST LIMIT 20;

-- :421-456  lookup_penyaluran (B3.c) — identik B3.b dengan WHERE pa.accountno ~ '^[A-Za-z]'

-- :459-500  lookup_donor (B3.d)
SELECT donorid AS donor_id, donorname AS donor_name, donorno AS donor_no
FROM fund.donor
WHERE [(LOWER(donorname) LIKE $1 OR LOWER(donorno) LIKE $1)] [AND branchcode = $2]   -- $2 = scope_branch (single-access)
ORDER BY donorname ASC LIMIT 20;
```

> Output: payload valid; atau 422 (pydantic) / 400 (identitas kosong).
> ⚠ `lookup_kasbank` menerima `branch_code` tetapi tidak memakainya (semua cabang terlihat); `lookup_produk` mengabaikan `fund_entity`.

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: APPROVE ([00-authorization.md#cell-b5](00-authorization.md#cell-b5))

Mekanisme umum `save_and_submit` → [00-authorization.md#cell-b3](00-authorization.md#cell-b3). Khusus GT:

```python
result = otorisasi_service.save_and_submit(
    entity_type='transaksi_umum', module='keuangan', payload=payload, user_id=user_id, branch_code=branch_code)
#   config = repo.get_entity_config('transaksi_umum')            # ada di dev (label 'Transaksi Umum', level_required 1)
#   nilai_limit = get_user_limit_for_entity(user_id, 'transaksi_umum')
#        ENTITY_TRANSACTION_CODE tidak memuat 'transaksi_umum' → 0.0
#   _submit_guard: 'transaksi_umum' tidak ada di _HOLD_GUARD_PROVIDERS → nullcontext
#   sub_id = repo.create_submission(...)                         # INSERT otorisasi.submission
#   total  = compute_total_amount('transaksi_umum', payload)      # extractor default = Σ items[*].amount (SEMUA item, D+C)
#   bypassed = nilai_limit > 0 and 0 < total <= nilai_limit and entity_type not in HOLD_GUARDED_ENTITIES   # → False
#   → repo.submit_submission(sub_id)  → status PENDING
```

```sql
-- authorization/repo.py:9-23  create_submission  (B4.a)
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5) RETURNING id;
-- $1='transaksi_umum' $2='keuangan' $3=branch_code (BFF) $4=json(payload tanpa inputer_id/branch_code) $5=user_id (session)
```

Payload yang tersimpan di `otorisasi.submission.payload` (hasil `model_dump()`; field ekstra FE sudah hilang; tipe C **tanpa** `mutation_type`):

```json
{
  "actual_date": "2026-12-07", "description": "Koreksi biaya admin bank", "reference_no": "KW-001",
  "items": [
    {"item_type": "G", "account_code": "<kode COA detail>", "account_name": "<nama akun>", "mutation_type": "D", "amount": 150000.0, "description": ""},
    {"item_type": "B", "account_no": "BANK0054", "account_name": "<nama rekening>", "mutation_type": "C", "amount": 150000.0, "description": ""}
  ]
}
```

Respons: `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false, entity_type:'transaksi_umum'}` (`router.py:115-121`).

> Output: 1 baris `otorisasi.submission` status `PENDING` (+ `submit_submission`). Tabel transaksi **belum** tersentuh.
> ⚠ `transaksi_umum` tidak punya baris limit (`ENTITY_TRANSACTION_CODE`), sehingga tidak pernah auto-AUTHORIZED walau `transaction.transactiontype` memuat `GT` (`jenis_limit='O'` di DB dev). Seluruh GT harus di-approve supervisor.

---

<a id="cell-b5"></a>
### Cell B5 · Dispatch / posting

> 🧭 Tahap: DISPATCH · Dari: [00-authorization.md#cell-b6](00-authorization.md#cell-b6) · Sub: B5.1 → B5.8 · Lanjut: [B6](#cell-b6)

Dispatcher dipanggil `execute_dispatch` (BackgroundTask setelah approve) sebagai `dispatcher(payload=…, user_id=submitted_by, branch_code=submission.branch_code)` — `user_id` = **pembuat (maker)**, bukan approver (`authorization/router.py:213-221`; `service.py:288`). Registrasi: `service.py:53` (`register_dispatcher('transaksi_umum', general_service.create_from_payload)`).

Seluruh B5.1–B5.8 berada dalam satu `async with pool.acquire() as conn: async with conn.transaction():` (`general/service.py:148-149`) → gagal di mana pun = rollback total. Tidak ada `SELECT … FOR UPDATE`; idempotensi dijaga mesin otorisasi (klaim `claim_dispatch`), bukan oleh fungsi ini.

```python
def create_from_payload(payload, user_id, branch_code):
    actual_date  = date.fromisoformat(payload['actual_date'])     # ValueError bila tak valid
    description  = payload.get('description','') or ''
    reference_no = payload.get('reference_no','') or ''
    items        = payload['items']
    now_naive    = utcnow()                                       # naive UTC
    total_amount = sum(float(i['amount']) for i in items if i['mutation_type'] == 'D')   # ← KeyError utk item tipe C
    with transaction():
        B5.1 nomor → B5.2 header → B5.3 journalblock+journal
        for seq_no, item in enumerate(items, start=1):
            item_type = item.get('item_type','G')
            B5.4 transactionitem   # cabang per item_type
            B5.5 accounttransactionitem        # B, C, D
            B5.6 UPDATE financialaccount       # hanya B
            B5.7 journalitem                   # semua tipe
        B5.8 transhistoryofchanges
    return transaction_id        # → submission.result_entity_id
```

> ⚠ Baris `total_amount` (`service.py:144-146`) mengevaluasi `i['mutation_type']` untuk **setiap** item. Payload tipe `C` tersimpan **tanpa** `mutation_type` ([B2](#cell-b2)) → `KeyError` sebelum transaksi DB dimulai → dispatch gagal, submission kembali `PENDING` + `dispatch_error` (lihat [B6](#cell-b6)). Berarti GT yang memuat baris Penghimpunan tidak dapat diposting. Perlu dikonfirmasi lewat uji E2E; kode tidak mengandung penanganan lain.

<a id="cell-b5-1"></a>
#### Cell B5.1 · Nomor transaksi & nomor jurnal

```python
year      = actual_date.year
seq       = nextval('transaction.seq_transactionnumber')
transaction_no = f"GT-{year}-{branch_code}-{seq:07d}"
jseq      = nextval('transaction.seq_transactionnumber')      # sequence YANG SAMA, diambil kedua
journal_no = f"GT001.{year}.{actual_date.month:02d}.{jseq:07d}"
journal_code = 'GT'
transaction_id = nextval('transaction.seq_transaction')
```

```sql
SELECT nextval('transaction.seq_transactionnumber');   -- B5.1.a (transaction_no)   service.py:152
SELECT nextval('transaction.seq_transactionnumber');   -- B5.1.b (journal_no)       service.py:156
SELECT nextval('transaction.seq_transaction');         -- B5.1.c (transactionid)    service.py:162
```

| Nilai | Ekspresi | Asal |
|---|---|---|
| `transaction_no` | `GT-{tahun actual_date}-{branch_code}-{seq:07d}` | sequence + payload + submission.branch_code |
| `journal_no` | `GT001.{tahun}.{bulan:02d}.{jseq:07d}` | sequence kedua |
| `transactionid` | `nextval('transaction.seq_transaction')` | sequence |

> Output: tiga angka sequence (satu transaksi mengonsumsi 2× `seq_transactionnumber` → nomor transaksi & jurnal berselisih ±1 dan ada "lompatan" pada urutan `transaction_no`).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Header `transaction.transaction`

```sql
-- general/service.py:163-173
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode, transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'GT','10',$8,'T',false,$9,$10,'IDR',$11);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `$1` | `seq_transaction` |
| `transactiondate` | `$2` = `actual_date` | payload.actual_date |
| `transactiontime` | `$3` = `now_naive.time()` | jam server UTC saat dispatch |
| `actualdate` | `$4` = `actual_date` | payload.actual_date |
| `referenceno` | `$5` | payload.reference_no |
| `description` | `$6` | payload.description |
| `inputer` | `$7` = `user_id.upper()` | submitted_by (maker) |
| `transactioncode` | `'GT'` | konstanta |
| `channelcode` | `'10'` | konstanta |
| `branchcode` | `$8` | submission.branch_code |
| `authstatus` | `'T'` | konstanta — langsung "sudah otorisasi" |
| `isposted` | literal `false` | konstanta (kolom `varchar`) |
| `journalno` | `$9` = `journal_no` | B5.1 |
| `amount` | `$10` = Σ amount item `mutation_type='D'` | dihitung (lihat ⚠ di B5) |
| `currencycode` | `'IDR'` | konstanta |
| `transactionno` | `$11` | B5.1 |

Kolom tidak diisi (NULL): `authuser`, `authdate`, `batchid`, `journalblockid`, `donorid`, dll.

> Output: 1 baris `transaction.transaction`.
> ⚠ `isposted` kolom `varchar` tetapi diisi literal `false` → tersimpan sebagai teks `'false'` (cast assignment bool→varchar), berbeda dengan konvensi `'T'`/`'F'` (README §5). Data dev: semua baris GT/TI yang ada bernilai `'T'`/`'F'` (tidak ada `'false'`).
> ⚠ `authuser`/`authdate` kosong — approver tidak tercatat di tabel transaksi (tercatat di `otorisasi.approval_log`).

<a id="cell-b5-3"></a>
#### Cell B5.3 · `journalblock` + `journal`

```sql
-- service.py:176-182  (journalblock)
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','GT');
-- $1 = nextval('transaction.seq_journalblock')  $2 = transaction_id  $3 = journal_no

-- service.py:183-192  (journal)
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
  userid_create, userid_posting, is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'GT',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,$7);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.id_journalblock` | `nextval('transaction.seq_journalblock')` | sequence |
| `journalblock.class_id` / `subsystemcode` / `transaction_tag` | `'Transaction'` / `'CORE'` / `'GT'` | konstanta |
| `journalblock.key_id` | `transaction_id` | B5.1 |
| `journalblock.journal_no` | `journal_no` | B5.1 |
| `journal.journal_no` | `$1` | B5.1 |
| `journal.journal_type` | `'GT'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `$2` = `actual_date` | payload |
| `journal.description` | `$3` | payload.description |
| `journal.userid_create`, `userid_posting` | `$4` = `user_id.upper()` | maker |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta (langsung posted) |
| `journal.branch_code` | `$5` | submission.branch_code |
| `journal.source_app` / `source_app_class` | `'CORE'` / `'Transaction'` | konstanta |
| `journal.source_app_ref` | `$6` = `str(transaction_id)` | B5.1 |
| `journal.lastitemno` | `$7` = `len(items)` | jumlah item payload |

> Output: 1 baris `journalblock` + 1 baris `journal` (journal berstatus `posted`).
> ⚠ `transaction.journalblockid` tidak di-update untuk menunjuk `id_journalblock` (hanya `journalblock.key_id → transactionid`).

<a id="cell-b5-4"></a>
#### Cell B5.4 · `transaction.transactionitem` (per item)

Per item: `item_id = nextval('transaction.seq_transactionitem')` (`service.py:200`), lalu INSERT sesuai `item_type`. Nilai umum semua tipe: `branchcode = branch_code`, `currencycode='IDR'`, `rate=1.0`, `ekuivalenamount = amount`, `parameterjournalid = 'GT'`, `description = item.description or header.description`.

```python
if item_type == 'G':   # service.py:203-221
    account_code, account_name, mutation_type = item['account_code'], item['account_name'], item['mutation_type']
    INSERT transactionitem (..., mutationtype=mutation_type, transactionitemtype='G', refaccountno=account_code, refaccountname=account_name, accountcode=account_code)
elif item_type == 'B': # :223-238
    INSERT transactionitem (..., mutationtype=item.mutation_type, transactionitemtype='A', refaccountno=item.account_no, refaccountname=item.account_name, accountcode=item.account_no)
elif item_type == 'C': # :261-277
    INSERT transactionitem (..., mutationtype='C' (literal), transactionitemtype='A', refaccountno=item.product_account_no, refaccountname=item.product_name, accountcode=item.product_account_no)
elif item_type == 'D': # :292-310
    INSERT transactionitem (..., mutationtype=item.mutation_type, transactionitemtype='A', refaccountno=item.dist_account_no, refaccountname=item.dist_account_name, accountcode=item.dist_account_no)
else:
    raise ValueError(f"Unknown item_type: {item_type}")        # :325-326
```

```sql
-- B5.4.G  (service.py:210-214)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
  transactionitemtype, description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'G',$6,$7,$8,$7,$9);
-- B5.4.B (:230-234) dan B5.4.D (:302-306): identik, literal tipe 'A' (B: $7=account_no; D: $7=dist_account_no)
-- B5.4.C (:270-274): mutationtype literal 'C' → VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$7,$6,$8)
```

| Kolom | G | B | C | D |
|---|---|---|---|---|
| `transactionitemid` | `$1` seq | idem | idem | idem |
| `transactionid` | `$2` header | idem | idem | idem |
| `branchcode` | `$3` branch | idem | idem | idem |
| `currencycode` | `'IDR'` | idem | idem | idem |
| `mutationtype` | `$4` = payload `mutation_type` | `$4` payload | **`'C'` literal** | `$4` payload |
| `amount` / `ekuivalenamount` | `$5` = `float(amount)` | idem | idem | idem |
| `rate` | `1.0` | idem | idem | idem |
| `transactionitemtype` | `'G'` | `'A'` | `'A'` | `'A'` |
| `description` | `item.description` atau header | idem | idem | idem |
| `refaccountno` / `accountcode` | `account_code` | `account_no` | `product_account_no` | `dist_account_no` |
| `refaccountname` | `account_name` | `account_name` | `product_name` | `dist_account_name` |
| `parameterjournalid` | `'GT'` | idem | idem | idem |
| `glnumber`, `glname`, `rc_code` | NULL | NULL | NULL | NULL |

> Output: 1 baris `transactionitem` per item (jumlah = `len(items)`).
> ⚠ `currencycode` selalu `'IDR'`, `rate=1.0`. Valuta/kurs yang dipilih di FE dibuang oleh pydantic; `amount` yang diterima adalah ekuivalen IDR dari FE.
> ⚠ `kode_anggaran`/`ket_anggaran` (G) dibuang — tidak tersimpan; `transactionbudget` tidak ditulis. `fund_account_no`/`fund_account_name` pada tipe D: `fund_account_no` disimpan di B5.5, `fund_account_name` tidak dipakai.

<a id="cell-b5-5"></a>
#### Cell B5.5 · `transaction.accounttransactionitem` (tipe B, C, D)

Tipe **G tidak** menulis tabel ini.

```sql
-- B5.5.B  (service.py:241-246)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');

-- B5.5.C  (:280-286)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance, donorid)
VALUES ($1, $2, 'D', $3, 'T', $4);

-- B5.5.D  (:313-319)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance, ashnaf, distributionitemaccount, fundaccountno)
VALUES ($1, $2, 'Z', $3, 'T', $4, $5, $6);
```

| Kolom | B (Kas/Bank) | C (Penghimpunan) | D (Penyaluran) |
|---|---|---|---|
| `transactionitemid` | `$1` = item_id | idem | idem |
| `accountno` | `$2` = `account_no` | `$2` = `product_account_no` | `$2` = `dist_account_no` |
| `accounttitype` | `'A'` | `'D'` | `'Z'` |
| `fundentity` | `0` | `$3` = `item.fund_entity` (default 1 via `.get`) | `$3` = `item.fund_entity` |
| `isupdatebalance` | `'T'` | `'T'` | `'T'` |
| `donorid` | – | `$4` = `item.donor_id` (`or 0`) | – |
| `ashnaf` | – | – | `$4` = `item.ashnaf` |
| `distributionitemaccount` | – | – | `$5` = `dist_account_no` |
| `fundaccountno` | – | – | `$6` = `item.fund_account_no` |

> Output: 1 baris per item B/C/D.
> ⚠ `isupdatebalance='T'` pada C dan D menandakan "update saldo", namun tidak ada `UPDATE` saldo produk/program (`financialaccount`) pada tipe C/D di fungsi ini (hanya B, lihat B5.6). Bandingkan [01-fund-collection.md](01-fund-collection.md) / [02-fund-distribution.md](02-fund-distribution.md) yang meng-UPDATE saldo.
> ⚠ `donor_name` payload dan `is_reversal`/`is_correction` tidak disimpan di mana pun.

<a id="cell-b5-6"></a>
#### Cell B5.6 · UPDATE saldo `financialaccount` (hanya tipe B)

```python
if item_type == 'B':
    sign = 1 if mutation_type == 'C' else -1          # service.py:249
    UPDATE financialaccount SET balance = balance + amount*sign WHERE accountno = account_no
```

```sql
-- service.py:250-255
UPDATE transaction.financialaccount
SET balance = balance + $1          -- $1 = amount * sign
WHERE accountno = $2;               -- $2 = account_no (payload item B)
```

| Kondisi | Efek saldo |
|---|---|
| Kas/Bank, `mutation_type='C'` | `balance + amount` |
| Kas/Bank, `mutation_type='D'` | `balance − amount` |
| Tipe G / C / D | tidak ada UPDATE |

Tidak ada `FOR UPDATE`, tidak ada `COALESCE(balance,0)` (bila `balance` NULL hasilnya NULL), tidak ada cek `rowcount` (akun tak ada → 0 baris, tanpa error).

> Output: 0..n baris `financialaccount` ter-UPDATE (satu per item B; dua item B pada rekening sama = dua UPDATE berurutan).
> ⚠ **Arah terbalik**: pada GT, Kredit **menambah** saldo dan Debet **mengurangi**. Pada modul lain Debet kas menambah / Kredit mengurangi: `inter_account_transfer/service.py:265` (sumber = `C` → `balance − amount`), `:297` (tujuan = `D` → `+`); `fund_collection/service.py:167` (`+`), `fund_distribution/service.py:165` (`−`). Perlu konfirmasi bisnis/DBA; hasilnya saldo kas/bank GT berlawanan terhadap jurnal (`journalitem`) yang sama-sama dibuat di B5.7.

<a id="cell-b5-7"></a>
#### Cell B5.7 · `transaction.journalitem` (semua tipe)

```python
# per item, setelah B5.4–B5.6
if G: debit_amt = amount if mutation_type=='D' else 0 ; credit_amt = amount if mutation_type=='C' else 0
if B: idem ; account_code = account_no
if C: debit_amt = 0 ; credit_amt = amount ; account_code = product_account_no
if D: debit/credit seperti G ; account_code = dist_account_no
INSERT journalitem (journalitem_no = seq_no (1..n), fl_account = account_code, …)
```

```sql
-- service.py:329-337
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
  journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,'IDR','V',$8,$9,'TransactionItem',$10);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `fl_journal` | `journal_no` | B5.1 |
| `journalitem_no` | `seq_no` (mulai 1, urutan payload) | `enumerate(items, 1)` |
| `fl_account` | G: `account_code`; B: `account_no`; C: `product_account_no`; D: `dist_account_no` | payload |
| `amount_debit` / `amount_credit` | lihat pseudo-code | payload.amount + mutation_type |
| `description` | `item.description` atau header | payload |
| `branch_code` | `$7` | submission.branch_code |
| `valuta_code` | `'IDR'` | konstanta |
| `journalitemtype` | `'V'` | konstanta |
| `userid_create` | `$8` = `user_id.upper()` | maker |
| `id_journalblock` | `$9` = `block_id` | B5.3 |
| `source_class_id` / `source_key_id` | `'TransactionItem'` / `item_id` | B5.4 |

> Output: `len(items)` baris `journalitem`.
> ⚠ Untuk tipe B/C/D `fl_account` = nomor rekening keuangan/produk/program (bukan kode COA GL); berbeda dengan TI yang memakai `cashaccount.accountinterface` ([04](04-inter-account-transfer.md)). Pemetaan ke akun GL bergantung pada data `accountinterface`; GT tidak melakukan lookup tsb. ⚠ Verifikasi ke desain jurnal.
> ⚠ `source_class_id='TransactionItem'` untuk semua tipe, sedangkan TI memakai `'AccountTransactionItem'` untuk baris rekening.

<a id="cell-b5-8"></a>
#### Cell B5.8 · Riwayat `transhistoryofchanges`

```sql
-- service.py:340-346
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
-- $1 = nextval('transaction.seq_transhistoryofchanges')  $2 = transaction_id  $3 = transaction_no
-- $4 = user_id.upper()  $5 = now_naive   changetype = 'I' (Insert)
```

> Output: 1 baris riwayat. Fungsi `return transaction_id` → `submission.result_entity_id`.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Simpan sukses | `PENDING` | 1 `otorisasi.submission` | 200, `status:'PENDING'`, `bypassed_auth:false` |
| `inputer_id` kosong | – | – | 400 `VALIDATION_ERROR` (`MissingIdentityError`) |
| Item/jurnal invalid (pydantic) | – | – | 422 `{detail:[…]}` (⚠ tanpa envelope `error`) |
| Cabang di luar hak (single-access) | – | – | BFF 403 `BRANCH_DENIED` |
| Tanpa hak `tambah` | – | – | BFF 403 `MENU_DENIED` |
| Approve → dispatch sukses | `PROCESSING` → `AUTHORIZED`, `result_entity_id=transactionid` | transaction, journalblock, journal, transactionitem×n, accounttransactionitem×(B/C/D), journalitem×n, transhistoryofchanges, UPDATE `financialaccount`×(B) | – |
| Dispatch: payload memuat item tipe C | kembali `PENDING` + `dispatch_error` | rollback (tidak ada baris; `KeyError` terjadi sebelum `conn.transaction()` dimulai) | – (lihat ⚠ B5) |
| Dispatch: `actual_date` tidak valid / `item_type` tak dikenal | `PENDING` + `dispatch_error` | rollback | – |
| Dispatcher gagal / restart saat PROCESSING | `PENDING` / `PROCESSING` + `PERLU_CEK_MANUAL` (sweeper) | tergantung titik gagal | rujuk [00-authorization.md](00-authorization.md) (bagian sweeper) |

---

## Matriks skenario → data terbentuk

Kolom = jumlah baris yang terbentuk **per item** (kecuali kolom header). `n` = jumlah item pada payload.

| Skenario | `submission` | `transaction` | `journalblock` / `journal` | `transactionitem` | `accounttransactionitem` | UPDATE `financialaccount` | `journalitem` | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|
| Submit (semua skenario) | 1 `PENDING` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Dispatch: item G | – | 1 (header) | 1 / 1 | 1 (`type G`) | 0 | 0 | 1 | 1 (header) |
| Dispatch: item B Kredit | – | – | – | 1 (`type A`, C) | 1 (`A`, fundentity 0) | 1 (`+amount`) | 1 (kredit) | – |
| Dispatch: item B Debet | – | – | – | 1 (`type A`, D) | 1 | 1 (`−amount`) | 1 (debet) | – |
| Dispatch: item C (Penghimpunan) | – | – | – | 1 (C literal) | 1 (`D`, donorid) | 0 | 1 (kredit) | – (⚠ gagal `KeyError`, lihat B5) |
| Dispatch: item D Debet | – | – | – | 1 (`type A`, D) | 1 (`Z`, ashnaf, fundaccountno) | 0 | 1 (debet) | – |
| Dispatch: item D Kredit (koreksi) | – | – | – | 1 (C) | 1 (`Z`) | 0 | 1 (kredit) | – |
| Tidak balance / <2 item | 0 (422) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Dispatch gagal | tetap `PENDING` + `dispatch_error` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Reject | `REJECTED` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Total satu transaksi G+B sukses: 1 transaction, 1 journalblock, 1 journal, 2 transactionitem, 1 accounttransactionitem, 1 UPDATE saldo, 2 journalitem, 1 history.

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard | A1 | `web-vue/src/modules/finance/routes.ts:254-265`; `app/router/guards.ts:25-27` | – |
| Form & item | A2 | `…/GeneralTransactionCreateView.vue:38-111`; `…/general-transaction/ItemDrawer.vue:94-119` | – |
| Lookup | A3 / B3 | `…/general-transaction/useAccountLookup.ts`; `api-python/…/general/service.py:351-500` | B3.a–B3.d |
| Submit FE | A4 | `GeneralTransactionCreateView.vue:85-111` | – |
| Daftar/detail | A5 | `GeneralTransactionListView.vue:107-152`; `general/service.py:10-123` | list/detail SELECT |
| Hapus | A6 | `GeneralTransactionListView.vue:159-177`; `bff-api/…/monitoring.py:569-590` | – |
| BFF POST | B1 | `bff-api/app/modules/finance/transaction.py:907-917`; `services/session_ctx.py` (`session_json`, `resolve_branch`) | – |
| Model & validator | B2 / B3 | `general/schema.py:9-175`; `general/router.py:94-121` | – |
| Simpan submission | B4 | `authorization/service.py:587-599, 540-584`; `authorization/repo.py:9-23` | B4.a |
| Nomor | B5.1 | `general/service.py:151-162` | B5.1.a–c |
| Header | B5.2 | `general/service.py:163-173` | B5.2 |
| Journal block/header | B5.3 | `general/service.py:176-192` | B5.3 |
| Transactionitem | B5.4 | `general/service.py:200-326` | B5.4.G/B/C/D |
| Accounttransactionitem | B5.5 | `general/service.py:241-319` | B5.5.B/C/D |
| Saldo | B5.6 | `general/service.py:248-255` | B5.6 |
| Journalitem | B5.7 | `general/service.py:328-337` | B5.7 |
| Riwayat | B5.8 | `general/service.py:339-346` | B5.8 |
| Registrasi dispatcher | B5 | `authorization/service.py:53` | – |

---

<a id="catatan-review"></a>
## Catatan review

| # | Temuan ⚠ | Rujukan | Dampak |
|---|---|---|---|
| 1 | `total_amount` membaca `i['mutation_type']` untuk semua item, tetapi `ItemPenghimpunan` tidak punya `mutation_type` → `KeyError` pada dispatch bila ada item tipe C. FE tetap menawarkan "+ Penghimpunan Dana". | `general/service.py:144-146`; `schema.py:57-66` | GT berisi Penghimpunan tidak bisa diposting; submission kembali `PENDING` + `dispatch_error`. |
| 2 | Reversal Penghimpunan (FE: `mutation_type='D'`, `is_reversal=true`) tidak didukung BE: `mutation_type` dan `is_reversal` dibuang/diabaikan; BE memperlakukan tipe C **selalu kredit** (`schema.py:162-164`, `service.py:274` literal `'C'`, `:288-290`). FE menghitung balance dengan mutasi pilihan user → payload yang balance di FE bisa ditolak 422 di BE (mis. C-Debet 100 + B-Kredit 100). | `ItemDrawer.vue:58-63`; `CollectionPanel.vue:90`; `schema.py:162-164` | Inkonsistensi FE↔BE. |
| 3 | Arah UPDATE saldo kas/bank: `C → +`, `D → −`, kebalikan modul lain (TI, penghimpunan, penyaluran). | `general/service.py:249`; `inter_account_transfer/service.py:265,297` | Saldo `financialaccount` GT berlawanan dengan sisi jurnal; perlu konfirmasi bisnis. |
| 4 | Tipe C dan D menandai `isupdatebalance='T'` tetapi tidak meng-UPDATE saldo produk/program; hanya tipe B. | `general/service.py:241-319` | Saldo dana tidak bergerak padahal flag menyatakan update. |
| 5 | Valuta/kurs/nominal asing dari FE tidak dikirim ke BE (dibuang pydantic); BE selalu `currencycode='IDR'`, `rate=1`. `kode_anggaran`/`ket_anggaran`, `donor_no`, `donor_name`, `fund_account_name` tidak tersimpan. | `schema.py` (tanpa field tsb); `service.py:210-214` | Informasi valas dan anggaran hilang; hanya `amount` (ekuivalen IDR) yang tersimpan. |
| 6 | `DELETE /api/finance/transaction/general/{id}` dipanggil FE tetapi tidak ada route BFF/api-python. | `GeneralTransactionListView.vue:164`; `transaction.py:805-920` | Hapus transaksi posted selalu gagal. |
| 7 | `transaksi_umum` tidak ada di `ENTITY_TRANSACTION_CODE` → limit selalu 0 → tidak pernah auto-authorize; docstring dispatcher "or within-limit auto" menyesatkan. | `authorization/service.py:433-441` | Semua GT butuh approver. |
| 8 | `isposted=false` literal ke kolom `varchar` → kemungkinan tersimpan `'false'` (bukan `'T'/'F'`); `authuser`/`authdate`/`batchid`/`journalblockid` NULL. | `general/service.py:169`; DB: `transaction.transaction.isposted varchar` | Laporan/filter berbasis `isposted='T'` bisa melewatkan GT baru. Verifikasi hasil dispatch nyata. |
| 9 | Tidak ada validasi BE atas akun (COA/kas-bank/produk/program), cabang akun vs `branch_code`, kecukupan saldo, periode, atau format `actual_date`; `UPDATE financialaccount` tanpa cek `rowcount`/`FOR UPDATE`. | `service.py:248-255` | Rekening fiktif menghasilkan baris tanpa efek saldo; race pada saldo paralel. |
| 10 | `description` wajib di FE tetapi tidak di BE (`str` tanpa validator); `fund_account_no` tipe D tidak wajib di FE tetapi wajib (boleh `''`) di BE. | `schema.py:133-139,84-95` | Data kosong dapat lolos jalur non-FE. |
| 11 | Lookup panel selalu `search=` kosong (maks 20 baris) dan `lookup_kasbank` mengabaikan `branch_code`, `lookup_produk` mengabaikan `fund_entity`. | `useAccountLookup.ts`; `service.py:351-418` | Opsi terbatas 20 baris; daftar kas-bank lintas cabang. |
| 12 | `journalitem.fl_account` untuk B/C/D = nomor rekening/produk/program, bukan `accountinterface` (berbeda dengan TI). | `service.py:259,290,323` vs TI `service.py:184,197` | Perlu dipastikan pemetaan jurnal-GL tipe ini. |
| 13 | 422 pydantic tidak memiliki envelope `error` → toast generik. | `api-python/app/main.py:157-180`; `client.ts:53-56` | UX: pesan "Jurnal tidak balance" tidak terbaca user. |
| 14 | Layar tidak mendukung revisi submission `REJECTED` (hanya lihat alasan); daftar submission tidak ikut filter tanggal/paging. | `GeneralTransactionListView.vue:119-126,285` | Alur revisi (`update-and-submit`) tidak tersedia dari layar ini. |
| 15 | `seq_transactionnumber` dikonsumsi dua kali per transaksi (nomor transaksi & jurnal). | `general/service.py:152,156` | Nomor `GT-…` tidak berurutan rapat. |
| 16 | Batas panjang kolom DB: `transaction.description` `varchar(100)`, `referenceno` `varchar(30)`, `transactionitem.description` `varchar(100)`, `journal(item).description` `varchar(200)`. FE GT (textarea Keterangan) dan BE tidak membatasi panjang → keterangan >100 karakter gagal saat INSERT di dispatch (setelah approve). | DB dev (`information_schema`); `GeneralTransactionCreateView.vue:152-157`; `schema.py:133-139` | Dispatch gagal, submission kembali `PENDING` + `dispatch_error`. |
