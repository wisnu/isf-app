# TSD Finance — Master Data: COA, Kas, Bank, Kas Kecil, Pemilik Anggaran (`bank` · `budget_owner` · tanpa kode transaksi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance 12 · master data keuangan (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | Lima sub-master: **COA** (`finance.coa`), **Kas** (`finance.cash`), **Bank** (`finance.bank`), **Kas Kecil** (`finance.petty_cash`), **Pemilik Anggaran** (`finance.parameter.budget_owner`) |
| Portal Zakat | Ya (DB dev `mziss_laz_dev`, prod `mziss_laz`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.coa` · `finance.cash` · `finance.bank` · `finance.petty_cash` · `finance.parameter.budget_owner` (+ sub-key FE `.create` / `.edit` / `.delete`) — `web-vue/src/shared/constants/menu-keys.ts:7-10,68-71` |
| `entity_type` otorisasi | `bank` (dispatcher ada), `budget_owner` (dispatcher ada), `coa` & `kas` (**terdaftar di `entity_config`, TIDAK ada dispatcher**), Kas Kecil **tidak lewat otorisasi** (tulis langsung) |
| Kode transaksi | – (master data tidak punya kode transaksi → tidak ada limit nominal → submission **selalu `PENDING`**) |
| File acuan FE | `web-vue/src/modules/finance/views/master/{coa,cash,bank,petty-cash,budget-owner}/*.vue`, `components/parameter/BudgetOwner{Form,Delete}Modal.vue`, `routes.ts:44-96` |
| File acuan BFF | `bff-api/app/modules/finance/master.py` (route master), `monitoring.py:16-41,89-160,622-637` (save-and-submit generik), `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/finance/master/{coa,bank,petty_cash,parameter}/{router,schema,service}.py`, `monitoring/authorization/service.py:21-93,192-251,540-600` |

> ⚠ **Usang sebagian (dicek 2026-12-21).** Sejak COA-KAS, `coa`, `cash_branch` (Kas Besar/Cabang) dan `petty_cash` (Kas Kecil)
> **sudah punya dispatcher + hold guard**. Kas Kecil tidak lagi menulis langsung, dan entity generik `kas` sudah dipecah. Ringkasan butir 1, 2, 4
> dan [Cell B5.8](#cell-b5-8) di bawah tidak berlaku lagi. SQL dispatcher yang berlaku ada di
> [`../dispatcher/03-finance-master-budget-period.md`](../dispatcher/03-finance-master-budget-period.md)
> ([coa](../dispatcher/03-finance-master-budget-period.md#coa), [cash_branch](../dispatcher/03-finance-master-budget-period.md#cash_branch),
> [petty_cash](../dispatcher/03-finance-master-budget-period.md#petty_cash), [bank](../dispatcher/03-finance-master-budget-period.md#bank),
> [budget_owner](../dispatcher/03-finance-master-budget-period.md#budget_owner)).

**Ringkasan.**
1. **COA** hanya *dibaca* (`transaction.account`, list + export XLSX). Tombol "Tambah COA" mengirim submission `coa`, namun **tidak ada dispatcher** → setelah approve status `AUTHORIZED` tanpa satu baris pun ditulis ke DB (lihat [Cell B5.8](#cell-b5-8)).
2. **Kas** (`finance.cash`): layar list memakai **data dummy** di FE; "Tambah Kas" mengirim submission `kas` yang juga **tanpa dispatcher** (sama seperti COA).
3. **Bank**: tambah/ubah/hapus lewat maker-checker (`entity_type='bank'`). Dispatcher menulis `transaction.financialaccount` + `transaction.cashaccount` dalam satu transaksi DB.
4. **Kas Kecil**: tambah/ubah/hapus **langsung** (POST/PUT/DELETE → api-python), tanpa otorisasi, menulis tabel yang sama dengan Bank (`cashaccounttype='P'`).
5. **Pemilik Anggaran**: tambah/ubah/hapus lewat maker-checker (`entity_type='budget_owner'`), menulis `transaction.budgetowner` + `transaction.budgetownerhierarchy`.
6. Semua jalur otorisasi memakai mesin generik [00-authorization.md](00-authorization.md) (save-and-submit, approve, dispatcher) — tidak diulang di sini.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["Bank / Pemilik Anggaran / COA / Kas<br/>POST save-and-submit"]
        F2["Kas Kecil<br/>POST/PUT/DELETE langsung"]
        F3["List & lookup (GET)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["monitoring.py save_and_submit<br/>_check_dynamic_menu(entity→menu, aksi dari payload.action)<br/>resolve_branch"]
        B2["master.py petty_cash_router<br/>require_menu(finance.petty_cash) + session_json(force_branch)"]
        B3["master.py GET *<br/>require_menu(view)"]
    end
    subgraph API["api-python"]
        A1["authorization.save_and_submit<br/>limit=0 → PENDING"]
        A2["approve → PROCESSING → dispatcher(entity_type)"]
        A3["petty_cash.service create/update/delete"]
        A4["master/*.service list / detail / lookup"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        D1[("INSERT otorisasi.submission<br/>PENDING")]
        D2[("transaction.financialaccount<br/>transaction.cashaccount")]
        D3[("transaction.budgetowner<br/>transaction.budgetownerhierarchy")]
        D4[("transaction.account (SELECT)")]
    end
    F1 --> B1 --> A1 --> D1
    D1 -. "① sebelum approve: master belum berubah" .-> A2
    A2 -- "bank" --> D2
    A2 -- "budget_owner" --> D3
    A2 -- "coa / kas: TIDAK ada dispatcher → AUTHORIZED saja" --> D1
    F2 --> B2 --> A3 --> D2
    F3 --> B3 --> A4 --> D4
    A4 --> D2
    A4 --> D3
```

| Fase | Bank · Pemilik Anggaran | COA · Kas | Kas Kecil |
|---|---|---|---|
| ① sebelum approve | INSERT `otorisasi.submission` (PENDING). Tabel master **belum disentuh** | idem | – (langsung ke ②) |
| ② sesudah approve / simpan | dispatcher menulis tabel master (1 transaksi DB) | **tidak ada penulisan master** | INSERT/UPDATE/DELETE langsung |

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (per sub-master) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan (payload) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain (list, filter, export, hapus, revisi) | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input (pydantic / payload) | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN / DISPATCH | B2 | B4 / B5 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | [00#cell-b5](00-authorization.md#cell-b5) |
| [B5.1](#cell-b5-1)–[B5.3](#cell-b5-3) | Dispatcher Bank: create / edit / delete | DISPATCH | 00 (approve) | B6 |
| [B5.4](#cell-b5-4) | Kas Kecil: create / update / delete (langsung) | POSTING | B3 | B6 |
| [B5.5](#cell-b5-5)–[B5.7](#cell-b5-7) | Dispatcher Pemilik Anggaran: create / edit / delete | DISPATCH | 00 (approve) | B6 |
| [B5.8](#cell-b5-8) | COA & Kas: approve tanpa dispatcher | DISPATCH | 00 (approve) | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Sub-master | Path (route name) | `meta.menu_key` | Rujukan |
|---|---|---|---|
| COA list / tambah | `/finance/coa` (`finance-coa`) · `/finance/coa/create` (`finance-coa-create`) | `finance.coa` | `routes.ts:44-54` |
| Kas list / tambah | `/finance/cash` (`finance-cash`) · `/finance/cash/create` (`finance-cash-create`) | `finance.cash` | `routes.ts:56-66` |
| Bank list / tambah | `/finance/bank` (`finance-bank`) · `/finance/bank/create` (`finance-bank-create`) | `finance.bank` | `routes.ts:68-78` |
| Kas Kecil list / tambah | `/finance/petty-cash` (`finance-petty-cash`) · `/finance/petty-cash/create` (`finance-petty-cash-create`) | `finance.petty_cash` | `routes.ts:80-90` |
| Pemilik Anggaran | `/finance/master/budget-owner` (`finance-master-budget-owner`) | `finance.parameter.budget_owner` | `routes.ts:91-96` |

```python
# guards.ts:25-28 — beforeEach
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})
# Gating tombol per layar (v-if tied ke Pinia auth, bukan CSS):
#   Pemilik Anggaran: Tambah  -> auth.hasMenu('finance.parameter.budget_owner.create')   BudgetOwnerView.vue:113
#                     Ubah    -> auth.hasMenu('finance.parameter.budget_owner.edit')     BudgetOwnerView.vue:233
#                     Hapus   -> auth.hasMenu('finance.parameter.budget_owner.delete')   BudgetOwnerView.vue:244
#   Bank / Kas Kecil / COA / Kas: tombol Tambah/Ubah/Hapus TIDAK dibungkus v-if (hanya guard route + BFF)
```

> Output: layar terbuka bila `menus[]` sesi memuat `menu_key`. Penegakan sebenarnya ada di BFF ([B1](#cell-b1)).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

#### A2.1 · COA — `views/master/coa/CoaListView.vue`, `CoaCreateView.vue`

List COA (read-only) + filter client-side + export XLSX. Form tambah (`CoaCreateView.vue:14-52`):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Akun | `form.code` | string | Ya | `trim()` tidak kosong (`:28`) | `Input` |
| Nama Akun | `form.name` | string | Ya | idem | `Input` |
| Tipe | `form.type_code` | `A/L/E/I/X` (default `A`) | – | – | `Select` |
| Parent | `form.parent` | string (kode akun induk) | Tidak | kosong → `null` | `Input` |
| Detail? | `form.is_detail` | boolean (default `true`) | – | – | checkbox |

#### A2.2 · Kas — `views/master/cash/CashListView.vue`, `CashCreateView.vue`

`CashListView.vue:24-70` memuat **array `accounts` hard-coded (data dummy)** + `Alert` "Data dummy". Tidak ada GET ke BFF. Form tambah (`CashCreateView.vue:14-44`): `code` (wajib), `name` (wajib), `holder` (opsional); komponen `Input`.

#### A2.3 · Bank — `BankListView.vue` (list + modal ubah/hapus), `BankCreateView.vue`

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Nama Rekening | `form.account_name` | string | Ya | non-kosong | `Input` |
| No Rekening Bank | `form.bank_account_no` | string | Ya | non-kosong & `length >= 8` (`BankCreateView.vue:85-86`) | `Input` |
| Nama Bank | `form.bank_code` | kode bank | Ya | dipilih | `SearchSelect` (lookup `banks`) |
| Cabang BPZIS | `form.branch_code` | kode cabang | Ya | dipilih | `SearchSelect` (lookup `branches`) |
| Valuta | `form.currency_code` | kode valuta | Ya | dipilih | `SearchSelect` (lookup `currencies`) |
| GL Interface | `form.account_interface` | kode akun COA | Ya | dipilih | `SearchSelect` (lookup `gl_accounts`) |
| Tgl Buka | `form.opening_date` | ISO `YYYY-MM-DD` | Tidak | – | `DateField` |
| Rekening Amil? | `form.is_amil_account` | boolean | – | bila `true` → `product_id` dikosongkan (`watch`, `BankListView.vue`) | checkbox |
| Produk | `form.product_id` | string → `Number` | Tidak | dinonaktifkan bila amil | `SearchSelect` (lookup `products`) |
| Kode Kas | `form.cash_code` | string | Tidak | `trim()` | `Input` |

Rujukan validasi: `BankCreateView.vue:83-92`, `BankListView.vue:228-238`. List: toolbar pencarian, paginasi atas (`TablePagination`, default 25), kolom Kode Rekening/Nama/Bank/No Rek/Cabang/Valuta/Saldo/Status/Aksi; tombol edit/hapus hanya tampil bila `r.status === 'A'` (`BankListView.vue` ±baris 458).

#### A2.4 · Kas Kecil — `PettyCashListView.vue`, `PettyCashCreateView.vue`

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Nama Rekening | `form.account_name` | string | Ya | non-kosong (`PettyCashCreateView.vue:68`) | `Input` |
| Cabang | `form.branch_code` | kode cabang | Ya (create) | dipilih | `SearchSelect` |
| Valuta | `form.currency_code` | kode valuta | Ya (create) | dipilih | `SearchSelect` |
| GL Interface | `form.account_interface` | kode akun | Ya | dipilih | `SearchSelect` |
| Kode Kas | `form.cash_code` | string | Tidak | – | `Input` |
| Tgl Buka | `form.opening_date` | ISO | Tidak | – | `DateField` |

Modal ubah (`PettyCashListView.vue:158-181`) memuat field yang sama; `branch_code` **dimuat tetapi tidak dikirim** saat PUT (`:217-243`). Modal hapus read-only (`:182-199`).

#### A2.5 · Pemilik Anggaran — `BudgetOwnerView.vue` + `BudgetOwnerFormModal.vue` + `BudgetOwnerDeleteModal.vue`

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Pemilik | `form.owner_code` | string, `maxlength=10`, di-`toUpperCase()` saat kirim | Ya (create); read-only saat edit | `FormModal.vue:81` | `Input` |
| Nama Pemilik | `form.owner_name` | string, `maxlength=100` | Ya | `:82` | `Input` |
| Tipe | `form.is_detail` | `'F'` Induk / `'T'` Detail (default `'F'`) | – | radio; **dinonaktifkan saat edit** | radio |
| Pemilik Induk | `form.parent_owner_id` | string → `Number` | Ya bila `is_detail='T'` (`:83`) | – | `SearchSelect` |
| Status | `form.status` | `'A'` / `'N'` (default `'A'`) | – | – | `Select` |

> Output: layar siap; belum ada request tulis.

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Layar | Kapan | Endpoint BFF (GET) | Dipakai untuk |
|---|---|---|---|
| COA list | `onMounted` (`CoaListView.vue:185`) | `/api/finance/master/coa/accounts?page=1&page_size=500` lalu halaman 2..n paralel (`:152-168`) | memuat **seluruh** COA ke memori; filter/paging di client |
| COA list | `onMounted` | `/api/finance/monitoring/authorization/my-submissions/?entity_type=coa` (`:74-83`, error disenyapkan) | menampilkan submission COA milik user |
| COA export | klik Export | `/api/finance/master/coa/accounts.xlsx` (`downloadBlob`, `:170`) | unduh XLSX |
| Bank list | `onMounted` (`BankListView.vue:332`) & saat cari/paging | `/api/finance/master/bank/accounts?page&page_size[&search]` (debounce 300 ms) | tabel |
| Bank create/edit/hapus | saat form dibuka (`loadLookups`) | `/api/finance/master/bank/lookup/{banks,branches,currencies,gl_accounts,products}` (5 paralel) | opsi `SearchSelect` |
| Bank edit/hapus | `openEdit`/`openDelete` | `/api/finance/master/bank/accounts/{account_no}` | isi form / modal hapus (dengan `scope_branch`) |
| Kas Kecil list | `onMounted` | `/api/finance/master/petty-cash/accounts?...` | tabel |
| Kas Kecil form | saat form dibuka | `/api/finance/master/petty-cash/lookup/{branches,currencies,gl_accounts}` | opsi |
| Kas Kecil edit/hapus | `openEdit`/`openDelete` | `/api/finance/master/petty-cash/accounts/{account_no}` | isi form |
| Pemilik Anggaran list | `onMounted` | `/api/finance/master/parameter/budget-owner?page&limit[&q]` | tabel |
| Pemilik Anggaran form | `onMounted` modal (`FormModal.vue:68-78`) | `/api/finance/master/parameter/budget-owner/lookup` | opsi "Pemilik Induk" (hanya `is_detail='F'` & `status='A'`) |
| Kas list | – | **tidak ada** (dummy) | – |

> Output: opsi dropdown & data baris tersedia di FE. Kolom list Bank memakai `r.status === 'A'` untuk menampilkan tombol aksi.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola semua submit: `submitting=true` → panggil API → `toast.success` → `finally submitting=false`; error → `toast.error(msg)` (`ApiError.message` dari `{error:{code,message}}`). Respon `401 UNAUTHORIZED` ditangani global (redirect login); `403 MENU_DENIED/BRANCH_DENIED`, `409`, `422` muncul sebagai pesan toast + `Alert` form.

#### A4.1 · Bank — tambah (`BankCreateView.vue:94-130`)

`POST /api/finance/monitoring/authorization/save-and-submit/`

```json
{
  "entity_type": "bank",
  "module": "keuangan",
  "payload": {
    "action": "create",
    "account_name": "ZAKAT FITRAH",
    "bank_account_no": "1234567890",
    "bank_code": "014",
    "bank_name": "014 — BCA",
    "branch_code": "001",
    "branch_name": "001 — Pusat",
    "currency_code": "IDR",
    "account_interface": "110101",
    "opening_date": "2026-12-07",
    "is_amil_account": false,
    "product_id": 12,
    "cash_code": null
  }
}
```

`bank_name`/`branch_name` hanya label tampilan di detail submission — **diabaikan dispatcher** ([B5.1](#cell-b5-1)). `product_id` = `null` bila amil atau kosong.

#### A4.2 · Bank — ubah (`BankListView.vue:239-282`)

Sama dengan A4.1 tetapi `"action": "edit"` + `"account_no": "<BANKnnnn>"`. Toast: "Permintaan ubah rekening dikirim untuk otorisasi".

#### A4.3 · Bank — hapus (`BankListView.vue:313-331`)

```json
{ "entity_type": "bank", "module": "keuangan", "payload": { "action": "delete", "account_no": "BANK0007" } }
```

#### A4.4 · COA — tambah (`CoaCreateView.vue:27-52`) dan Kas — tambah (`CashCreateView.vue:18-44`)

```json
{ "entity_type": "coa", "module": "keuangan",
  "payload": { "action": "create", "code": "110199", "name": "Kas Lain", "type_code": "A", "parent": null, "is_detail": true } }
```
```json
{ "entity_type": "kas", "module": "keuangan",
  "payload": { "code": "1-1600", "name": "Kas Booth", "holder": null } }
```
Toast sukses: "Permintaan tambah COA dikirim untuk otorisasi" / "Permintaan tambah kas disubmit untuk otorisasi". ⚠ Tidak ada dispatcher — lihat [B5.8](#cell-b5-8).

#### A4.5 · Kas Kecil — langsung (tanpa save-and-submit)

| Aksi | Request | Rujukan |
|---|---|---|
| Tambah | `POST /api/finance/master/petty-cash/accounts` body `{account_name, account_interface, currency_code, branch_code, cash_code, opening_date}` | `PettyCashCreateView.vue:75-97` |
| Ubah | `PUT /api/finance/master/petty-cash/accounts/{account_no}` body `{account_name, account_interface, currency_code, cash_code, opening_date}` | `PettyCashListView.vue:217-243` |
| Hapus | `DELETE /api/finance/master/petty-cash/accounts/{account_no}` | `PettyCashListView.vue:245-261` |

Sukses: toast "Rekening kas kecil berhasil ditambahkan/diperbarui/dihapus" lalu `loadAccounts()`.

#### A4.6 · Pemilik Anggaran (`BudgetOwnerFormModal.vue:87-131`, `BudgetOwnerDeleteModal.vue:28-48`)

```json
{ "entity_type": "budget_owner", "module": "keuangan",
  "payload": { "action": "create", "owner_code": "PRD", "owner_name": "Divisi Produk",
               "is_detail": "T", "parent_owner_id": 3, "status": "A" } }
```
```json
{ "entity_type": "budget_owner", "module": "keuangan",
  "payload": { "action": "edit", "owner_id": 15, "owner_name": "Divisi Produk Baru", "status": "A" } }
```
```json
{ "entity_type": "budget_owner", "module": "keuangan",
  "payload": { "action": "delete", "owner_id": 15 } }
```

> Output: 1 request ke BFF. Respons sukses save-and-submit: `{data:{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false}}` (lihat [B4](#cell-b4)).

---

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2)

| Aksi | Perilaku | Rujukan |
|---|---|---|
| List + paging | Paginasi atas (`TablePagination`, default 25/halaman), "Showing X–Y of Z" lewat `totalRecords`. COA: paging **client-side** atas hasil semua halaman | `BankListView.vue:84-104`, `CoaListView.vue:152-168` |
| Filter COA | `f.global`, `f.typeLabels[]`, `f.isDetail` — semua di FE (`filteredRows`), bukan query BE | `CoaListView.vue:93-130` |
| Export COA | `api.downloadBlob('/api/finance/master/coa/accounts.xlsx', nama)` — tidak menulis DB | `CoaListView.vue:170-183` |
| Edit/hapus Bank | Modal (`drawerMode='edit'|'delete'`); keduanya mengirim submission (A4.2/A4.3). Setelah sukses hanya `closeDrawer()` — **list tidak di-reload** (perubahan baru tampil setelah approve) | `BankListView.vue:260-270,313-331` |
| Edit/hapus Kas Kecil | Langsung ke BE lalu `loadAccounts()` | `PettyCashListView.vue:217-261` |
| Revisi submission REJECTED | Tidak ada UI khusus di layar master; revisi dilakukan lewat layar Otorisasi/Riwayat ([00-authorization.md](00-authorization.md)) | – |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/finance/master.py` — `require_menu(key)` menurunkan aksi dari HTTP method (`GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus`; `app/services/auth.py:106-119`) dan memeriksa **kecocokan persis `menu_key`** pada `menus[]` sesi (`menus_allow`, `auth.py:122-126`).

| Method + path BFF | `require_menu` | Cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /api/finance/master/coa/accounts` | `finance.coa` (view) | – | `/api/finance/master/coa/accounts` (+`page,page_size,search,type,is_detail,max_level`) | `master.py:34-53` |
| `GET /api/finance/master/coa/accounts.xlsx` | `finance.coa` | – | `…/accounts.xlsx` | `master.py:56-92` |
| `GET /api/finance/master/bank/accounts` | `finance.bank` | **tidak di-scope** | `…/bank/accounts` | `master.py:97-114` |
| `GET /api/finance/master/bank/accounts/{account_no}` | `finance.bank` | `branch_scope(request)` → `scope_branch` | `…/bank/accounts/{no}` (`seg()` meng-encode path) | `master.py:117-130` |
| `GET /api/finance/master/bank/lookup/{banks,branches,currencies,gl_accounts,products}` | `finance.bank` | – | `…/bank/lookup/*` | `master.py:133-205` |
| `GET /api/finance/master/petty-cash/accounts` | `finance.petty_cash` | **tidak di-scope** | `…/petty-cash/accounts` | `master.py:212-229` |
| `GET …/petty-cash/accounts/{no}` | `finance.petty_cash` | `branch_scope` | idem | `master.py:232-245` |
| `POST …/petty-cash/accounts` (201) | `finance.petty_cash` (tambah) | `session_json(force_branch=True)` → `body.branch_code = resolve_branch(...)` | `POST …/petty-cash/accounts` | `master.py:248-259` |
| `PUT …/petty-cash/accounts/{no}` | `finance.petty_cash` (edit) | `forward_scoped` (`scope_branch`) | `PUT …/{no}` | `master.py:262-276` |
| `DELETE …/petty-cash/accounts/{no}` | `finance.petty_cash` (hapus) | `forward_scoped` | `DELETE …/{no}` | `master.py:279-291` |
| `GET …/petty-cash/lookup/{branches,currencies,gl_accounts}` | `finance.petty_cash` | – | `…/lookup/*` | `master.py:294-335` |
| `GET …/parameter/budget-owner` | `finance.parameter.budget_owner` | – (master global, tanpa kolom cabang) | `…/parameter/budget-owner` (`page,limit,q`) | `master.py:340-355` |
| `GET …/parameter/budget-owner/lookup` | idem | – | `…/budget-owner/lookup` | `master.py:358-371` |
| `GET …/parameter/budget-owner/{owner_id}` | idem | – | `…/budget-owner/{id}` | `master.py:374-385` |
| `POST /api/finance/monitoring/authorization/save-and-submit/` | **dinamis**: `_ENTITY_MENU[entity_type]` + aksi dari `payload.action` | `resolve_branch(request, body.branch_code ∥ payload.branch_code)` | `…/save-and-submit/?user_id=&branch_code=` | `monitoring.py:622-637` |

Pemetaan `entity_type → menu_key` (`monitoring.py:16-41`): `coa→finance.coa`, `kas→finance.cash`, `bank→finance.bank`, `budget_owner→finance.parameter.budget_owner`. Pemetaan `payload.action → aksi menu` (`monitoring.py:89-106`): `create/add→tambah`, `edit/update→edit`, `delete→hapus`, tak dikenal → `edit` (fail-closed), tanpa `action` → `tambah` (default; berlaku untuk `kas`).

```python
# monitoring.py:622-637 (diringkas)
def save_and_submit(request):
    body = request.json()
    entity_type = body.entity_type
    menu_key = _ENTITY_MENU.get(entity_type)
    if not menu_key:
        tolak(403, 'MENU_DENIED', f"entity_type tidak diizinkan: '{entity_type}'")
    require_menu(menu_key, action=_submission_action(body))      # 403 MENU_DENIED bila role tak punya aksi
    branch = resolve_branch(request, body.branch_code or body.payload.branch_code)
    # single-access : hanya primary_branch; branch lain -> 403 BRANCH_DENIED
    # all-access    : branch diminta ∥ primary_branch ∥ '001' (DEFAULT_BRANCH)
    POST api-python /save-and-submit/ params={user_id: session.user_id, branch_code: branch}   # body diteruskan apa adanya
```

> **Yang di-inject BFF:** `user_id` (dari sesi) dan `branch_code` (di-resolve) hanya sebagai **query param**; **isi `payload` tidak ditimpa/diperiksa** (mis. `payload.branch_code`, `account_no`, `owner_id` dipercaya apa adanya). Untuk Kas Kecil POST, `branch_code` di body ditimpa `resolve_branch`.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**Envelope save-and-submit** — `SaveAndSubmitIn` (`monitoring/authorization/schema.py`): `entity_type: str` (wajib), `module: str` (wajib), `payload: dict[str, Any]` (wajib). **Tidak ada skema per-entity** — isi `payload` baru dibaca dispatcher saat approve.

**Kas Kecil** — `petty_cash/schema.py:161-175`

| Model | Field | Tipe | Wajib | Default |
|---|---|---|---|---|
| `PettyCashCreate` | `account_name` | `str` | Ya | – |
| | `cash_code` | `str \| None` | Tidak | `None` |
| | `account_interface` | `str` | Ya | – |
| | `currency_code` | `str` | Ya | – |
| | `branch_code` | `str` | Ya | – |
| | `opening_date` | `str \| None` (ISO) | Tidak | `None` |
| `PettyCashUpdate` | idem tanpa `branch_code` | | | |

**Query list** (`router.py` tiap modul): `search` (maks 100), `page ≥ 1`, `page_size` 1–500 (default 25; COA 50). COA tambahan: `type` (CSV `A/L/E/I/X`), `is_detail` (`T`/`F`), `max_level` 0–10 (`coa/router.py:15-23`). Budget owner: `page`, `limit` 1–100, `q`.

**Payload dispatcher** (dibaca dengan `payload.get(...)`, tanpa validator pydantic):

| Entity | Field payload | Default bila hilang | Rujukan |
|---|---|---|---|
| `bank` | `action` (`create`) , `account_no` (edit/delete), `account_name` (`""`), `bank_code` (`""`), `bank_account_no` (`""`), `branch_code` (→ cabang submission), `currency_code` (`"IDR"`), `account_interface` (`""`), `opening_date`, `is_amil_account`, `product_id`, `cash_code` | lihat kolom | `bank/service.py:455-575` |
| `budget_owner` | `action` (`create`), `owner_code`, `owner_name`, `is_detail` (`"T"`), `parent_owner_id`, `status` (`"A"`), `owner_id` (edit/delete) | lihat kolom | `parameter/service.py:195-330` |

> Output: tidak ada penolakan di tahap ini selain validasi pydantic Kas Kecil (`422`).

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN (Kas Kecil) / DISPATCH (Bank, Pemilik Anggaran) · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) / [B5](#cell-b5-1)

**Fakta penting:** untuk `bank`, `budget_owner`, `coa`, `kas` **tidak ada pre-validasi saat submit** — `_HOLD_GUARD_PROVIDERS` (`authorization/service.py:104-122`) tidak memuat entity ini, jadi satu-satunya cek saat submit hanyalah `entity_config` ada (`service.py:587-597`). Seluruh validasi bisnis dijalankan **dispatcher saat approve** (error → submission kembali `PENDING` + `dispatch_error`, lihat [00#cell-b6](00-authorization.md#cell-b6)).

#### B3.1 · Kas Kecil (saat request, sinkron)

```python
# petty_cash/router.py:50-86, service.py:362-392
def create(payload: PettyCashCreate):
    if not ping(): tolak(503, 'DB_UNAVAILABLE', 'Database connection not ready')
    async with conn.transaction():
        if payload.cash_code:
            n = sql("B3.a", cash_code=payload.cash_code)
            if n > 0: tolak(422, None, 'Kode Kas sudah digunakan. Silakan ganti kode kas.')
        ...                                  # lanjut B5.4

def update(account_no, payload, scope_branch):
    if get_petty_cash_detail(account_no, scope_branch) is None:   # filter cashaccounttype='P' + cabang
        tolak(404, 'NOT_FOUND', 'Rekening kas kecil tidak ditemukan')
    if payload.cash_code: sql("B3.b", cash_code, exclude=account_no) > 0 -> tolak(422, ...same msg)

def delete(account_no, scope_branch):
    if get_petty_cash_detail(...) is None: tolak(404, 'NOT_FOUND', 'Rekening kas kecil tidak ditemukan')
```

```sql
-- B3.a  (create) _validate_cash_code_unique, service.py:379-387
SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.cashaccount WHERE cashcode = $1;   -- $1 = payload.cash_code
-- B3.b  (update) service.py:368-377
SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.cashaccount
WHERE cashcode = $1 AND accountno <> $2;                                                   -- $2 = account_no
```

#### B3.2 · Bank (dispatcher) — hampir tanpa validasi

```python
# bank/service.py:455-575
async with transaction() as conn:
    action = payload.get('action', 'create')
    if action == 'create':
        bank_name = sql("B3.c", bank_code)?.bankshortname or payload.bank_code   # tak ada tolak bila bank_code tak ada
        ...  # tidak ada cek: bank_account_no unik, cash_code unik, branch/currency/GL ada
    elif action == 'edit':   account_no = payload['account_no']   # KeyError bila hilang -> exception -> dispatch_error
    elif action == 'delete': account_no = payload['account_no']
    else: raise ValueError(f'Unknown action: {action}')
```
```sql
-- B3.c  service.py:465-469
SELECT bankshortname FROM transaction.bank WHERE bankcode = $1;     -- $1 = payload.bank_code
```

#### B3.3 · Pemilik Anggaran (dispatcher)

```python
# parameter/service.py:195-330
def _create(payload):
    ownercode = (payload.owner_code or '').strip(); ownername = (payload.owner_name or '').strip()
    is_detail = payload.get('is_detail','T'); parent = payload.parent_owner_id or None; status = payload.get('status','A')
    if not ownercode: tolak(422, None, 'owner_code wajib diisi')
    if not ownername: tolak(422, None, 'owner_name wajib diisi')
    if is_detail == 'T' and not parent: tolak(422, None, 'parent_owner_id wajib diisi untuk node detail')
    if sql("B3.d", ownercode): tolak(409, None, f"Kode pemilik '{ownercode}' sudah digunakan")
    level = 1
    if parent:
        p = sql("B3.e", parent)
        if not p: tolak(422, None, 'Parent tidak ditemukan')
        if p.is_detail == 'T': tolak(422, None, "Parent harus bertipe Induk (is_detail='F')")
        level = int(p.level) + 1
def _update(payload):
    if not owner_id: tolak(422, None, 'owner_id wajib diisi'); if not ownername: tolak(422, None, 'owner_name wajib diisi')
    if not sql("B3.f", owner_id): tolak(404, None, 'Pemilik anggaran tidak ditemukan')
def _delete(payload):
    if not owner_id: tolak(422, None, 'owner_id wajib diisi')
    if sql("B3.g", owner_id).x: tolak(409, None, 'Tidak bisa dihapus — ada pemilik anggaran child')
    if sql("B3.h", owner_id).x: tolak(409, None, 'Tidak bisa dihapus — ada data anggaran yang merujuk record ini')
```
```sql
-- B3.d  service.py:209-211      SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1;
-- B3.e  service.py:217-221      SELECT level, is_detail FROM transaction.budgetowner WHERE ownerid = $1;      -- $1 = parent_owner_id
-- B3.f  service.py:284-286      SELECT ownerid FROM transaction.budgetowner WHERE ownerid = $1;
-- B3.g  service.py:307-311      SELECT EXISTS(SELECT 1 FROM transaction.budgetowner WHERE parentownerid = $1) AS x;
-- B3.h  service.py:317-321      SELECT EXISTS(SELECT 1 FROM transaction.budget WHERE ownerid = $1) AS x;
```

> Output: Kas Kecil: `422/404/503` langsung ke FE. Bank/Pemilik Anggaran: kegagalan baru muncul sebagai `dispatch_error` pada submission (mis. `HTTPException(409,…)` → pesan lewat `safe_error`).

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [00#cell-b3 / b5](00-authorization.md#cell-b3)

Berlaku untuk `bank`, `budget_owner`, `coa`, `kas`. Mesin lengkap: [00-authorization.md](00-authorization.md) (`#cell-b3` save-and-submit, `#cell-b5` approve/dispatch).

```python
# authorization/service.py:587-598 (save_and_submit) + 540-584 (_decide_and_finalize)
config = sql("B4.a", entity_type)                       # otorisasi.entity_config -> 400 "entity_type '<x>' tidak dikenal" bila kosong
nilai_limit = get_user_limit_for_entity(user_id, entity_type)
#   ENTITY_TRANSACTION_CODE (service.py:433-441) hanya memuat penghimpunan/penyaluran/…/uang_muka/piutang/amil_income
#   -> bank, budget_owner, coa, kas TIDAK ada -> nilai_limit = 0.0
async with _submit_guard(entity_type, payload, branch):      # tidak ada guard utk entity ini -> nullcontext
    sub_id = sql("B4.b", entity_type, module, branch, payload, user_id)
    total  = compute_total_amount(entity_type, payload)      # default _sum_items_amount -> payload tanpa 'items' => None
    bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit and entity_type not in HOLD_GUARDED_ENTITIES
    # bypassed selalu False -> jalur else:
    sql("B4.c", sub_id)                                  # repo.submit_submission -> status PENDING
    return {submission_id: sub_id, status: 'PENDING', transaction_id: None, bypassed_auth: False}
```
```sql
-- B4.a  repo.py:200-203
SELECT * FROM otorisasi.entity_config WHERE entity_type = $1;
-- B4.b  repo.py:9-23  (status memakai default tabel 'DRAFT'; level_current default 0)
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5) RETURNING id;
-- B4.c  repo.py:67-80  submit_submission(sub_id)
UPDATE otorisasi.submission
SET status = 'PENDING', level_current = 1, submitted_at = NOW(), updated_at = NOW()
WHERE id = $1 AND status IN ('DRAFT', 'REJECTED')
RETURNING id;
```

| Kolom `otorisasi.submission` | Nilai | Asal |
|---|---|---|
| `entity_type` | `bank` / `budget_owner` / `coa` / `kas` | body |
| `module` | `keuangan` | body (`module`) |
| `branch_code` | cabang efektif | `resolve_branch` BFF (query `branch_code`) |
| `payload` | JSON apa adanya | body.`payload` |
| `submitted_by` | user login (UPPERCASE) | BFF query `user_id` |

Persetujuan: `entity_config.menu_key` = `finance.monitoring.authorization`, `level_required = 1` untuk keempat entity (hasil SELECT DB dev 2026-12-07). Approve oleh pemegang `finance.monitoring.authorization:edit` selain pembuat (`start_approve`, `service.py:192-251`).

> Output: 1 baris `otorisasi.submission` `PENDING`; tabel master tidak berubah.

---

<a id="cell-b5-1"></a>
### Cell B5.1 · Dispatcher Bank — `action = create`

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B6](#cell-b6)

Registry: `register_dispatcher('bank', bank_service.create_from_payload)` (`authorization/service.py:28`). Dipanggil `execute_dispatch` (BackgroundTask) dengan `payload`, `user_id = submitted_by`, `branch_code = submission.branch_code`. **Satu transaksi DB** (`async with transaction() as conn`, `bank/service.py:457`): kedua INSERT berhasil bersama atau di-rollback.

```python
seq = sql("B5.1.a")                                  # nextval('seq_bankcash')  (tak diberi schema)
account_no = f'BANK{seq:04d}'
bank_name = sql("B3.c", payload.bank_code)?.bankshortname or payload.bank_code
is_amil = 'T' if payload.is_amil_account else 'F'
sql("B5.1.b", ...)                                   # financialaccount
sql("B5.1.c", ...)                                   # cashaccount
return None                                          # result_entity_id = NULL (accountno varchar, bukan integer)
```

```sql
-- B5.1.a  service.py:461
SELECT nextval('seq_bankcash') AS seq;

-- B5.1.b  service.py:474-487
INSERT INTO transaction.financialaccount
    (accountno, accountname, branchcode, currencycode,
     financialaccounttype, status, balance, openingdate)
VALUES ($1, $2, $3, $4, 'C', 'A', 0, $5);

-- B5.1.c  service.py:489-506
INSERT INTO transaction.cashaccount
    (accountno, bankname, bankaccountno, accountcurrency, cashaccounttype,
     bankcode, accountinterface, cashcode, productid, isamilaccount, isreconaccount)
VALUES ($1, $2, $3, $4, 'A', $5, $6, $7, $8, $9, 'F');
```

**`transaction.financialaccount`** (1 baris)

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `accountno` | `BANK` + `nextval('seq_bankcash')` 4 digit | sequence (`transaction.seq_bankcash`) |
| `accountname` | `payload.account_name` (default `""`) | payload |
| `branchcode` | `payload.branch_code`, default `branch_code` submission | payload / submission |
| `currencycode` | `payload.currency_code` (default `"IDR"`) | payload |
| `financialaccounttype` | `'C'` | konstanta |
| `status` | `'A'` | konstanta |
| `balance` | `0` | konstanta |
| `openingdate` | `_parse_date(payload.opening_date)` (ISO `YYYY-MM-DD`; tak valid/kosong → `NULL`) | payload |
| `accountcode`, `lastdaybalance`, `lastdailybalanceid`, `balancedeposit` | tidak diisi (`NULL`) | – |

**`transaction.cashaccount`** (1 baris)

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `accountno` | sama dengan di atas | sequence |
| `bankname` | `transaction.bank.bankshortname` untuk `bankcode`; bila tidak ada → `payload.bank_code` | lookup B3.c / payload |
| `bankaccountno` | `payload.bank_account_no` (default `""`) | payload |
| `accountcurrency` | `payload.currency_code` (default `"IDR"`) | payload |
| `cashaccounttype` | `'A'` (A = bank) | konstanta |
| `bankcode` | `payload.bank_code` (default `""`) | payload |
| `accountinterface` | `payload.account_interface` (default `""`) = kode GL | payload |
| `cashcode` | `payload.cash_code or NULL` | payload |
| `productid` | `payload.product_id or NULL` | payload |
| `isamilaccount` | `'T'` bila `payload.is_amil_account` truthy, selain itu `'F'` | payload |
| `isreconaccount` | `'F'` | konstanta |
| `username`, `fundcategory` | tidak diisi | – |

> Output: 1 baris `financialaccount` (saldo 0, status `A`) + 1 baris `cashaccount` tipe `A`. Tidak ada jurnal / saldo awal. `submission.result_entity_id` = `NULL`.

---

<a id="cell-b5-2"></a>
### Cell B5.2 · Dispatcher Bank — `action = edit`

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) · Lanjut: [B6](#cell-b6)

```python
account_no = payload['account_no']
bank_name = sql("B3.c", payload.bank_code)?.bankshortname or payload.bank_code
is_amil = 'T' if payload.is_amil_account else 'F'
sql("B5.2.a", ...)          # UPDATE financialaccount  (tanpa cek baris ada / rows affected)
sql("B5.2.b", ...)          # UPDATE cashaccount
return None
```
```sql
-- B5.2.a  service.py:520-535
UPDATE transaction.financialaccount SET
    accountname  = $1, branchcode = $2, currencycode = $3, openingdate = $4
WHERE accountno = $5;

-- B5.2.b  service.py:537-560
UPDATE transaction.cashaccount SET
    bankname = $1, bankaccountno = $2, accountcurrency = $3, bankcode = $4,
    accountinterface = $5, cashcode = $6, productid = $7, isamilaccount = $8
WHERE accountno = $9;
```

| Kolom di-UPDATE | Nilai | Asal |
|---|---|---|
| `financialaccount.accountname/branchcode/currencycode/openingdate` | `payload.account_name`, `payload.branch_code` (default cabang submission), `payload.currency_code` (default `IDR`), `_parse_date(payload.opening_date)` | payload |
| `cashaccount.bankname` | `bankshortname` hasil lookup (fallback `bank_code`) | lookup |
| `cashaccount.bankaccountno/accountcurrency/bankcode/accountinterface` | payload (default `""`/`IDR`) | payload |
| `cashaccount.cashcode / productid` | `payload.cash_code or NULL` / `payload.product_id or NULL` | payload |
| `cashaccount.isamilaccount` | `'T'`/`'F'` | payload |
| **Tidak diubah** | `balance`, `status`, `financialaccounttype`, `cashaccounttype`, `isreconaccount` | – |

> Output: baris yang sama berubah; bila `account_no` tidak ada → UPDATE 0 baris, **tidak ada error**, submission tetap `AUTHORIZED`.

---

<a id="cell-b5-3"></a>
### Cell B5.3 · Dispatcher Bank — `action = delete`

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B6](#cell-b6)

```python
account_no = payload['account_no']
sql("B5.3.a", account_no)      # DELETE cashaccount dulu
sql("B5.3.b", account_no)      # lalu financialaccount
return None                    # tanpa cek saldo / pemakaian di transaksi
```
```sql
-- B5.3.a  service.py:565-569   DELETE FROM transaction.cashaccount WHERE accountno = $1;
-- B5.3.b  service.py:570-574   DELETE FROM transaction.financialaccount WHERE accountno = $1;
```

> Output: 2 baris terhapus (urutan anak → induk, dalam 1 transaksi). Bila rekening sudah dipakai tabel lain yang punya FK ke `financialaccount` (FK tidak terdaftar di `\d` — hanya PK), penghapusan akan lolos tanpa penjaga aplikasi ⚠ (lihat Catatan review).

---

<a id="cell-b5-4"></a>
### Cell B5.4 · Kas Kecil — create / update / delete (langsung)

> 🧭 Tahap: POSTING (sinkron di request) · Dari: [B3.1](#cell-b3) · Lanjut: [B6](#cell-b6)

Tanpa otorisasi: tabel master berubah **saat request selesai**. Tiap fungsi dibungkus `async with transaction() as conn` (`petty_cash/service.py:396,438,476`).

#### B5.4.a · Create (`service.py:395-432`)

```python
async with conn.transaction():
    if payload.cash_code: _validate_cash_code_unique(...)         # B3.a
    seq = sql("B5.4.a")                                            # nextval('transaction.seq_pettycashid')
    account_no = f'PC.{payload.branch_code}.{payload.currency_code}.{seq:04d}'
    sql("B5.4.b", ...)   # financialaccount
    sql("B5.4.c", ...)   # cashaccount
    return account_no    # respon: {data:{account_no}} (HTTP 201)
```
```sql
-- B5.4.a  service.py:400
SELECT nextval('transaction.seq_pettycashid') AS seq;
-- B5.4.b  service.py:404-417
INSERT INTO transaction.financialaccount
    (accountno, accountname, branchcode, currencycode, financialaccounttype, status, balance, openingdate)
VALUES ($1, $2, $3, $4, 'C', 'A', 0, $5);
-- B5.4.c  service.py:419-430
INSERT INTO transaction.cashaccount
    (accountno, cashaccounttype, accountinterface, cashcode, accountcurrency)
VALUES ($1, 'P', $2, $3, $4);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `financialaccount.accountno` / `cashaccount.accountno` | `PC.<branch>.<ccy>.<seq 4 digit>` | `payload.branch_code`, `payload.currency_code`, sequence |
| `financialaccount.accountname` | `payload.account_name` | payload |
| `financialaccount.branchcode` | `payload.branch_code` (sudah di-resolve BFF) | payload |
| `financialaccount.currencycode` / `cashaccount.accountcurrency` | `payload.currency_code` | payload |
| `financialaccount.financialaccounttype / status / balance` | `'C'` / `'A'` / `0` | konstanta |
| `financialaccount.openingdate` | `_parse_date(payload.opening_date)` | payload |
| `cashaccount.cashaccounttype` | `'P'` (P = kas kecil) | konstanta |
| `cashaccount.accountinterface` | `payload.account_interface` | payload |
| `cashaccount.cashcode` | `payload.cash_code or NULL` | payload |
| `cashaccount` kolom bank (`bankname`, `bankaccountno`, `bankcode`, `productid`, `isamilaccount`, `isreconaccount`) | tidak diisi | – |

#### B5.4.b · Update (`service.py:437-470`) — cabang tidak berubah

```sql
-- B5.4.d  service.py:442-455
UPDATE transaction.financialaccount SET accountname = $1, currencycode = $2, openingdate = $3 WHERE accountno = $4;
-- B5.4.e  service.py:457-470
UPDATE transaction.cashaccount SET accountinterface = $1, cashcode = $2, accountcurrency = $3 WHERE accountno = $4;
```
Nilai: `payload.account_name`, `payload.currency_code`, `_parse_date(payload.opening_date)`, `payload.account_interface`, `payload.cash_code or NULL`. `accountno` dari path; **`accountno` tidak berubah walau `currency_code` berubah** (nomor tetap memuat valuta lama).

#### B5.4.c · Delete (`service.py:475-486`)

```sql
-- B5.4.f  DELETE FROM transaction.cashaccount WHERE accountno = $1;
-- B5.4.g  DELETE FROM transaction.financialaccount WHERE accountno = $1;
```
Dijaga hanya oleh `get_petty_cash_detail(...)` (harus tipe `P` dan dalam cabang scope). Tidak ada cek saldo ≠ 0 atau keterpakaian transaksi.

> Output create: 1 baris `financialaccount` + 1 baris `cashaccount` tipe `P`, respon `201 {account_no}`. Update: 2 UPDATE. Delete: 2 DELETE. Idempotensi: create tidak idempoten (setiap panggilan menghabiskan 1 nomor sequence). Lock: tidak ada `FOR UPDATE`; keunikan `cash_code` hanya cek aplikasi (tidak ada unique index pada `cashaccount.cashcode` — `pg_indexes`: hanya `cashaccount_pkey`).

---

<a id="cell-b5-5"></a>
### Cell B5.5 · Dispatcher Pemilik Anggaran — `action = create`

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B6](#cell-b6)

Registry `register_dispatcher('budget_owner', parameter_service.create_from_payload)` (`authorization/service.py:29-30`). Satu transaksi DB (`parameter/service.py:182`) mencakup `budgetowner` + `budgetownerhierarchy`. Validasi: [B3.3](#cell-b3).

```python
level = 1 if not parent else parent.level + 1
row = sql("B5.5.a", ...)                      # INSERT budgetowner ... RETURNING ownerid  (id dari nextval)
ownerid = row.ownerid
_insert_hierarchy(ownerid, parent):           # B5.5.b..d
    sql("B5.5.b", ownerid)                    # baris diri sendiri (child=parent=ownerid, level 0)
    if parent:
        ancestors = sql("B5.5.c", parent)     # semua baris hierarki dengan child = parent (termasuk self-row parent), urut level
        for anc in ancestors:
            sql("B5.5.d", ownerid, anc.parentownerid, anc.level + 1)
return ownerid                                # -> submission.result_entity_id
```
```sql
-- B5.5.a  service.py:232-237
INSERT INTO transaction.budgetowner
    (ownerid, ownercode, ownername, level, is_detail, parentownerid, status, userpengubah, terminalubah)
VALUES (nextval('transaction.seq_budgetowner'), $1, $2, $3, $4, $5, $6, $7, $8)
RETURNING ownerid;

-- B5.5.b  service.py:247-252
INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level)
VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $1, 0);

-- B5.5.c  service.py:255-263
SELECT parentownerid, level FROM transaction.budgetownerhierarchy WHERE childownerid = $1 ORDER BY level;   -- $1 = parentownerid

-- B5.5.d  service.py:266-271  (loop)
INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level)
VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $2, $3);
```

**`transaction.budgetowner`** (1 baris)

| Kolom | Nilai | Asal |
|---|---|---|
| `ownerid` | `nextval('transaction.seq_budgetowner')` | sequence (bukan MAX+1) |
| `ownercode` | `payload.owner_code.strip()` (FE sudah UPPERCASE) | payload |
| `ownername` | `payload.owner_name.strip()` | payload |
| `level` | `1` bila tanpa parent, selain itu `parent.level + 1` | lookup B3.e |
| `is_detail` | `payload.is_detail` (default `'T'`) — **tidak divalidasi** (`T`/`F`) | payload |
| `parentownerid` | `payload.parent_owner_id or NULL` | payload |
| `status` | `payload.status` (default `'A'`) — tidak divalidasi | payload |
| `userpengubah` | `user_id` (pembuat submission) | submission |
| `terminalubah` | `branch_code` submission (dipakai sebagai "terminal") | submission |
| `tglubah` | tidak diisi → default tabel `CURRENT_TIMESTAMP` | default DB |

**`transaction.budgetownerhierarchy`** (1 + jumlah leluhur baris, "closure table")

| Kolom | Nilai | Asal |
|---|---|---|
| `hierarchyid` | `nextval('transaction.seq_budgetownerhierarchy')` | sequence |
| `childownerid` | `ownerid` baru | hasil B5.5.a |
| `parentownerid` | `ownerid` sendiri (level 0) / `anc.parentownerid` | B5.5.b / B5.5.c |
| `level` | `0` / `anc.level + 1` | konstanta / B5.5.c |

Contoh: owner baru `D` di bawah `C` (rantai `A→B→C`): baris `(D,D,0)`, `(D,C,1)`, `(D,B,2)`, `(D,A,3)`.

> Output: 1 `budgetowner` + (1 + kedalaman) `budgetownerhierarchy`; `result_entity_id = ownerid`.

---

<a id="cell-b5-6"></a>
### Cell B5.6 · Dispatcher Pemilik Anggaran — `action = edit`

> 🧭 Tahap: DISPATCH · Dari: [B5.5](#cell-b5-5) · Lanjut: [B6](#cell-b6)

```python
if not owner_id or not owner_name: tolak(422, ...)
if not sql("B3.f", owner_id): tolak(404, None, 'Pemilik anggaran tidak ditemukan')
sql("B5.6.a", owner_name, status, user_id, branch_code, owner_id)
return None
```
```sql
-- B5.6.a  service.py:290-299
UPDATE transaction.budgetowner
SET ownername = $1, status = $2, userpengubah = $3, terminalubah = $4, tglubah = CURRENT_TIMESTAMP
WHERE ownerid = $5;
```
Nilai: `payload.owner_name.strip()`, `payload.status` (default `'A'`), `user_id` submission, `branch_code` submission, `payload.owner_id`. **Tidak berubah:** `ownercode`, `is_detail`, `parentownerid`, `level`, tabel hierarki. Menonaktifkan (`status='N'`) tidak diteruskan ke anak maupun ke `budget`.

> Output: 1 baris `budgetowner` di-UPDATE.

---

<a id="cell-b5-7"></a>
### Cell B5.7 · Dispatcher Pemilik Anggaran — `action = delete`

> 🧭 Tahap: DISPATCH · Dari: [B5.6](#cell-b5-6) · Lanjut: [B6](#cell-b6)

```python
if not owner_id: tolak(422, None, 'owner_id wajib diisi')
if sql("B3.g", owner_id).x: tolak(409, None, 'Tidak bisa dihapus — ada pemilik anggaran child')
if sql("B3.h", owner_id).x: tolak(409, None, 'Tidak bisa dihapus — ada data anggaran yang merujuk record ini')
sql("B5.7.a", owner_id)        # hierarki dulu
sql("B5.7.b", owner_id)        # lalu owner
```
```sql
-- B5.7.a  service.py:325-327   DELETE FROM transaction.budgetownerhierarchy WHERE childownerid = $1;
-- B5.7.b  service.py:328-330   DELETE FROM transaction.budgetowner WHERE ownerid = $1;
```
Cek B3.h memakai kolom nyata `transaction.budget.ownerid` (komentar keputusan 2026-12-04, `service.py:315-316`). Baris hierarki yang menjadikan owner ini `parentownerid` bagi anak tidak perlu dihapus karena penghapusan ditolak bila ada anak.

> Output: baris `budgetownerhierarchy` (child = owner) + 1 baris `budgetowner` terhapus. ⚠ Tidak dicek: `transaction.budgetitem.ownerid` (item master milik owner).

---

<a id="cell-b5-8"></a>
### Cell B5.8 · COA & Kas — approve tanpa dispatcher

> ⚠ **Tidak berlaku lagi**: lihat [katalog dispatcher](../dispatcher/03-finance-master-budget-period.md#coa).

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B6](#cell-b6)

`_register_defaults()` berakhir dengan komentar `# coa, kas dispatcher ditambahkan saat modul master tersedia` (`authorization/service.py:93`) — tidak ada `register_dispatcher('coa'|'kas', …)`.

```python
# start_approve  authorization/service.py:229-247
if level >= level_required:
    dispatcher = _DISPATCHERS.get(sub['entity_type'])      # None untuk coa / kas
    if dispatcher: ... PROCESSING ...
    if not authorize_tx(conn, submission_id, 'PENDING'):    # service.py:245
        tolak(409, None, 'Submission sudah diproses')
    return {status: 'AUTHORIZED', needs_dispatch: False}   # <- tidak ada tabel master yang ditulis
```

> Output: `otorisasi.submission.status = 'AUTHORIZED'`, `result_entity_id = NULL`. **Tidak ada baris di `transaction.account` (COA) maupun tabel kas.** Operator melihat "disetujui" padahal master tidak berubah. Lihat Catatan review #1.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B5.1](#cell-b5-1)–[B5.8](#cell-b5-8)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Bank/Owner/COA/Kas — user tanpa aksi menu | – | – | `403 MENU_DENIED` (BFF) |
| `entity_type` tidak ada di `_ENTITY_MENU` | – | – | `403 MENU_DENIED "entity_type tidak diizinkan: '…'"` |
| `payload.branch_code` ≠ `primary_branch` (user single) | – | – | `403 BRANCH_DENIED` |
| `entity_type` tidak ada di `otorisasi.entity_config` | – | – | `400 "entity_type '…' tidak dikenal"` |
| Submit sukses (semua entity ber-limit 0) | `PENDING` | 1 baris `submission` | `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false}` |
| Approve `bank` sukses | `PROCESSING → AUTHORIZED` | B5.1/B5.2/B5.3 | `result_entity_id = NULL` |
| Approve `budget_owner` create sukses | `AUTHORIZED` | B5.5 | `result_entity_id = ownerid` |
| Approve `budget_owner` edit/delete sukses | `AUTHORIZED` | B5.6 / B5.7 | `result_entity_id = NULL` |
| Dispatcher gagal (mis. kode pemilik duplikat → 409, parent tidak ada → 422, `KeyError`, pelanggaran constraint kolom) | kembali `PENDING` + `dispatch_error` | rollback transaksi dispatcher | pesan via `safe_error` |
| Approve `coa` / `kas` | `AUTHORIZED` langsung | **tidak ada** | – |
| Kas Kecil: `cash_code` dobel | – | rollback | `422 {error:{code:'HTTP_ERROR', message:"Kode Kas sudah digunakan. Silakan ganti kode kas."}}` (handler global `main.py:157-159`) |
| Kas Kecil: rekening tidak ada / bukan tipe `P` / cabang lain | – | – | `404 NOT_FOUND "Rekening kas kecil tidak ditemukan"` |
| DB tidak siap (GET/POST master) | – | – | `503 DB_UNAVAILABLE` |
| Detail Bank tidak ada / cabang lain | – | – | `404 NOT_FOUND "Rekening tidak ditemukan"` |
| Detail Pemilik Anggaran tidak ada | – | – | `404 HTTP_ERROR "Pemilik anggaran tidak ditemukan"` (`HTTPException` → `err('HTTP_ERROR', detail)`, `main.py:157-159`) |
| `ValueError` tak tertangkap di api-python | – | – | `400 VALIDATION_ERROR` (`main.py:178-180`) |

---

## Matriks skenario → data terbentuk

| # | Skenario | `otorisasi.submission` | `financialaccount` | `cashaccount` | `budgetowner` | `budgetownerhierarchy` |
|---|---|---|---|---|---|---|
| 1 | Bank tambah (non-amil, ada produk) | +1 (PENDING→AUTHORIZED) | +1 (`BANKnnnn`, `balance 0`, `status A`) | +1 (`type A`, `isamilaccount F`, `productid`) | – | – |
| 2 | Bank tambah — rekening amil | +1 | +1 | +1 (`isamilaccount T`, `productid NULL`) | – | – |
| 3 | Bank ubah | +1 | U 1 (4 kolom) | U 1 (8 kolom) | – | – |
| 4 | Bank hapus | +1 | D 1 | D 1 | – | – |
| 5 | Kas Kecil tambah | – | +1 (`PC.<cab>.<ccy>.nnnn`) | +1 (`type P`) | – | – |
| 6 | Kas Kecil ubah | – | U 1 (3 kolom) | U 1 (3 kolom) | – | – |
| 7 | Kas Kecil hapus | – | D 1 | D 1 | – | – |
| 8 | Owner tambah — Induk (`F`), tanpa parent | +1 | – | – | +1 (`level 1`) | +1 (self) |
| 9 | Owner tambah — Detail (`T`) di bawah parent kedalaman *k* | +1 | – | – | +1 (`level k+1`) | +(1 + k) |
| 10 | Owner ubah | +1 | – | – | U 1 (`ownername,status,userpengubah,terminalubah,tglubah`) | – |
| 11 | Owner hapus (tanpa anak & tanpa budget) | +1 | – | – | D 1 | D baris `childownerid = id` |
| 12 | Owner hapus — ada anak / ada `budget` | +1 (kembali PENDING + `dispatch_error`) | – | – | – | – |
| 13 | COA tambah / Kas tambah (approve) | +1 (AUTHORIZED) | – | – | – | – (tidak ada penulisan master) |
| 14 | COA list / export, Kas list (dummy) | – | – | – | – | – (SELECT saja) |

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `web-vue/src/modules/finance/routes.ts:44-96`, `app/router/guards.ts:25-28` | – |
| Form Bank / payload | A2.3, A4.1–A4.3 | `…/master/bank/BankCreateView.vue:83-130`, `BankListView.vue:228-331` | – |
| Form Pemilik Anggaran / payload | A2.5, A4.6 | `…/components/parameter/BudgetOwnerFormModal.vue:80-131`, `BudgetOwnerDeleteModal.vue:28-48` | – |
| Form Kas Kecil | A2.4, A4.5 | `…/master/petty-cash/PettyCashCreateView.vue:67-97`, `PettyCashListView.vue:217-261` | – |
| BFF menu & cabang | B1 | `bff-api/app/modules/finance/monitoring.py:16-41,89-160,622-637`; `master.py:34-385` | – |
| Submission & limit | B4 | `api-python/…/authorization/service.py:540-598`, `repo.py:9-23,200-203` | B4.a–B4.c |
| Dispatcher Bank create | B5.1 | `api-python/app/modules/finance/master/bank/service.py:455-507` | B5.1.a–c |
| Dispatcher Bank edit | B5.2 | `…/bank/service.py:509-561` | B5.2.a–b |
| Dispatcher Bank delete | B5.3 | `…/bank/service.py:563-575` | B5.3.a–b |
| Kas Kecil create/update/delete | B5.4 | `…/petty_cash/service.py:395-486` | B5.4.a–g, B3.a–b |
| Owner create + hierarki | B5.5 | `…/parameter/service.py:195-271` | B5.5.a–d, B3.d–e |
| Owner edit | B5.6 | `…/parameter/service.py:274-299` | B5.6.a, B3.f |
| Owner delete | B5.7 | `…/parameter/service.py:302-330` | B5.7.a–b, B3.g–h |
| COA/Kas tanpa dispatcher | B5.8 | `…/authorization/service.py:93,229-247` | – |
| Registry dispatcher | B5.1/B5.5 | `…/authorization/service.py:28-30` | – |

## Catatan review

Struktur tabel di bawah diverifikasi read-only ke DB dev `mziss_laz_dev` (`\d`, `pg_indexes`, `otorisasi.entity_config`) pada 2026-12-07.

1. ⚠ **COA & Kas: submission disetujui tetapi tidak menulis apa pun.** `entity_type` `coa`/`kas` ada di `_ENTITY_MENU` (`monitoring.py:20-21`) dan `entity_config` (DB dev), FE menampilkan toast "dikirim untuk otorisasi", tetapi `_register_defaults()` tidak mendaftarkan dispatcher (`authorization/service.py:93`); `start_approve` lalu langsung `AUTHORIZED` (`:245-247`). Kas List di FE bahkan hanya data dummy (`CashListView.vue:24-70`).
2. ⚠ **Kas Kecil menulis langsung tanpa maker-checker**, sedangkan Bank (struktur tabel identik) lewat otorisasi. Tidak ada kode limit/approver untuk Kas Kecil; `PettyCash` create/update/delete hanya dijaga `require_menu('finance.petty_cash')` (`master.py:248-291`). Perlu konfirmasi apakah ini keputusan desain.
3. ⚠ **Tidak ada validasi saat submit Bank/Pemilik Anggaran** — semua cek terjadi saat dispatch (setelah approver menyetujui). Contoh: kode pemilik duplikat baru ketahuan saat approve (409 → submission balik `PENDING` + `dispatch_error`). Panjang kolom DB: `financialaccount.accountname varchar(50)`, `cashaccount.bankname varchar(30)`, `bankaccountno varchar(20)`, `accountinterface varchar(20)`, `cashcode varchar(10)`, `budgetowner.ownercode varchar(10)`; FE hanya membatasi `owner_code` (10) dan `owner_name` (100) — nilai terlalu panjang pada Bank akan gagal sebagai error DB di dispatcher.
4. ⚠ **Edit/hapus Bank tidak dicek kepemilikan cabang & tidak ada hold.** BFF hanya me-resolve `payload.branch_code`; payload `delete`/`edit` dengan `account_no` rekening cabang lain tidak ditolak (UPDATE/DELETE hanya `WHERE accountno`, `bank/service.py:520-574`). FE menutup celah ini (detail `scope_branch` → 404) tetapi API tidak. Tidak ada `hold_guard` untuk `bank`/`budget_owner` (dua perubahan paralel pada objek sama bisa tertunda bersamaan).
5. ⚠ **Delete Bank/Kas Kecil tanpa cek pemakaian atau saldo** (`bank/service.py:563-575`, `petty_cash/service.py:475-486`). `\d` hanya menampilkan PK pada `financialaccount`/`cashaccount` (tanpa FK masuk di tabel ini), jadi referensi dari transaksi/piutang tidak terjaga; `balance ≠ 0` juga tidak dicek.
6. ⚠ **Keunikan hanya di aplikasi, tanpa unique index & tanpa lock:** `cashaccount.cashcode` (Kas Kecil; Bank **tidak** mengecek sama sekali) dan `budgetowner.ownercode` (hanya `pk_budgetowner`). Dua request bersamaan dapat membuat duplikat.
7. ⚠ **List Bank & Kas Kecil tidak di-scope cabang** (`master.py:97-114,212-229`; `list_bank_accounts`/`list_petty_cash` tanpa `add_branch_filter`), padahal detail by-id di-scope (404). User single-branch melihat rekening semua cabang pada list.
8. ⚠ **RBAC Pemilik Anggaran: FE vs BFF memakai kunci berbeda.** FE menyembunyikan tombol dengan sub-key `finance.parameter.budget_owner.{create,edit,delete}` (`BudgetOwnerView.vue:113,233,244`), sedangkan BFF memeriksa `finance.parameter.budget_owner` dengan aksi `tambah/edit/hapus` (`monitoring.py:24,98-106`, kecocokan persis `menu_key` di `auth.py:122-126`). Perlu dipastikan seed `role_menu` memuat kedua bentuk.
9. ⚠ **Edit Pemilik Anggaran tidak bisa mengubah induk/tipe; `status='N'` tidak menurun ke anak maupun `budget`.** `is_detail` dan `status` di payload tidak divalidasi nilainya (`parameter/service.py:198-200`). Hapus Pemilik tidak mengecek `budgetitem.ownerid`.
10. ⚠ **Kolom `terminalubah` diisi `branch_code`** (bukan terminal), dan `result_entity_id` Bank = `NULL` sehingga submission Bank tidak menunjuk `accountno` hasil (`bank/service.py:507`).
11. ⚠ **Nomor rekening Kas Kecil memuat valuta saat dibuat** (`PC.<cab>.<ccy>.nnnn`); `update` dapat mengganti `currency_code` tanpa mengubah `accountno` (`petty_cash/service.py:442-470`). `nextval('seq_bankcash')` pada Bank tidak diberi schema (bergantung `search_path`; sequence ada di `transaction.seq_bankcash` dan `fund.*` tidak punya padanan `bankcash`).
12. ⚠ **Edit/hapus Bank: list tidak di-reload** setelah submit (`BankListView.vue:260-270`), dan tombol aksi hanya muncul untuk `status === 'A'` — rekening non-aktif tidak bisa dihapus dari UI.
13. ⚠ Daftar COA dimuat **seluruhnya** (semua halaman 500 baris) ke FE (`CoaListView.vue:152-168`); filter/paging client-side — `search/type/is_detail` BE tidak dipakai layar.
