# TSD Finance — Anggaran: Import, Tambah/Edit/Hapus, Revisi, Item & Periode (`budget_import` · `budget` · `budget_update` · `budget_delete` · tanpa kode transaksi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance 13 · modul Anggaran (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | (1) Import anggaran dari Excel, (2) tambah anggaran tunggal, (3) edit, (4) hapus, (5) revisi nominal batch, (6) master Item Anggaran, (7) master Periode Anggaran |
| Portal Zakat | Ya (DB dev `mziss_laz_dev`, prod `mziss_laz`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.budget.import` · `finance.budget.revise` · `finance.parameter.budget.item` · `finance.parameter.budget.period` · (lookup memakai `finance.budget.inquiry`) — `web-vue/src/shared/constants/menu-keys.ts:11-13,72-74` |
| `entity_type` otorisasi | `budget_import` (TRANS036), `budget` (TRANS038, tambah), `budget_update` (TRANS037, edit), `budget_delete` (hapus). Revisi batch, Item, Periode **tidak** lewat otorisasi |
| Kode transaksi | – (tanpa `ENTITY_TRANSACTION_CODE` → limit 0 → submission **selalu `PENDING`**, tidak pernah auto-authorize) |
| File acuan FE | `web-vue/src/modules/finance/views/budget/{import/BudgetImportView.vue, revise/BudgetReviseListView.vue, revise/BudgetReviseCreateView.vue, item/BudgetItemView.vue, period/BudgetPeriodView.vue}`, `routes.ts:98-128` |
| File acuan BFF | `bff-api/app/modules/finance/budget.py` |
| File acuan api-python | `api-python/app/modules/finance/budget/{router,schema,service,parse,template}.py`, `monitoring/authorization/service.py:21-93,104-123,192-251,440-600` |

**Ringkasan.**
1. **Import Excel**: template → *preview* (parse + validasi file & DB, **tidak menulis**) → *submit* (validasi ulang → `otorisasi.submission` `budget_import`, `PENDING`) → setelah approve dispatcher `import_budgets` menulis `budgetitem` (grup + detail) dan `budget` per baris, **all-or-nothing** (satu baris gagal = seluruh file batal).
2. **Tambah / Edit / Hapus** anggaran tunggal: juga maker-checker (`budget`, `budget_update`, `budget_delete`); dispatcher memvalidasi ulang. Edit/hapus dijaga **hold** (satu perubahan tertunda per anggaran, `409 BUDGET_ON_HOLD`).
3. **Revisi nominal batch** (`POST /revise`): **tulis langsung** tanpa otorisasi → `INSERT transaction.budgetrevision` + `UPDATE transaction.budget`.
4. **Item Anggaran** & **Periode Anggaran** (parameter): tulis langsung (INSERT/UPDATE/DELETE `budgetitem`, INSERT `budgetperiod` + 12 bulan). ⚠ Kontrak FE ↔ BE kedua layar ini **tidak cocok** (lihat Catatan review #3).
5. ⚠ Beberapa kolom kunci tabel anggaran **NOT NULL tanpa default** di DB dev sementara INSERT di kode tidak mengisinya, dan `entity_config` untuk keempat entity anggaran **belum ada** di DB dev (Catatan review #1–#2).
6. Mesin otorisasi: [00-authorization.md](00-authorization.md) (`#cell-b3`, `#cell-b5`, `#cell-b6`) — tidak diulang.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["Import: pilih tahun + file<br/>Baca File (preview) → Simpan"]
        F2["Revisi: Tambah / Edit / Hapus (modal)"]
        F3["Item & Periode (modal)"]
        F4["Revisi inline nominal → POST /revise"]
    end
    subgraph BFF["BFF · bff-api budget.py"]
        B1["require_menu(finance.budget.import / .revise, aksi)<br/>session_json(force_branch) · resolve_branch"]
        B2["require_menu(finance.parameter.budget.item / .period)"]
    end
    subgraph API["api-python finance/budget"]
        A1["preview_import: parse + validasi (TIDAK menulis)"]
        A2["submit_import / submit_create / submit_update / submit_delete<br/>→ authorization.save_and_submit → PENDING"]
        A3["dispatcher: import_from_payload / create_from_payload /<br/>update_from_payload / delete_from_payload"]
        A4["revise_budget (langsung, FOR UPDATE + cek hold)"]
        A5["create/update/delete_master_item · create_master_period"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        D1[("otorisasi.submission PENDING")]
        D2[("transaction.budgetitem (L1 grup, L2 detail)<br/>transaction.budget")]
        D3[("transaction.budgetrevision + UPDATE budget")]
        D4[("transaction.budgetitem / budgetperiod")]
    end
    F1 --> B1 --> A1
    F1 --> B1 --> A2 --> D1
    F2 --> B1 --> A2
    D1 -. "① sebelum approve" .-> A3
    A3 -- "② sesudah approve (1 transaksi DB)" --> D2
    F4 --> B1 --> A4 --> D3
    F3 --> B2 --> A5 --> D4
```

| Fase | Import · Tambah · Edit · Hapus | Revisi batch · Item · Periode |
|---|---|---|
| ① sebelum approve | `INSERT otorisasi.submission` (PENDING); tabel anggaran **belum berubah** | – |
| ② sesudah approve / simpan | dispatcher menulis `budgetitem`/`budget` (all-or-nothing / atomik) | langsung saat request |

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan (payload) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain (template, preview, list, hold, revisi inline) | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi (file, DB, hold) | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | [00#cell-b5](00-authorization.md#cell-b5) |
| [B5.1](#cell-b5-1) | Import: orkestrasi all-or-nothing | DISPATCH | 00 (approve) | B5.2–B5.4 |
| [B5.2](#cell-b5-2) | INSERT `budgetitem` level 1 (grup) | DISPATCH | B5.1 / tambah | B5.3 |
| [B5.3](#cell-b5-3) | INSERT `budgetitem` level 2 (detail) | DISPATCH | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | INSERT `budget` | DISPATCH | B5.3 | B6 |
| [B5.5](#cell-b5-5) | Edit: UPDATE `budget` + `budgetitem` | DISPATCH | 00 (approve) | B6 |
| [B5.6](#cell-b5-6) | Hapus: DELETE `budget` (+ anak bulanan) | DISPATCH | 00 (approve) | B6 |
| [B5.7](#cell-b5-7) | Revisi batch: INSERT `budgetrevision` + UPDATE `budget` | POSTING | B3 | B6 |
| [B5.8](#cell-b5-8) | Master Item: INSERT/UPDATE/DELETE `budgetitem` | POSTING | B3 | B6 |
| [B5.9](#cell-b5-9) | Master Periode: INSERT `budgetperiod` (+12 bulan) | POSTING | B3 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Layar | Path (route name) | `meta.menu_key` | Menu sidebar | Rujukan |
|---|---|---|---|---|
| Buat Anggaran Baru (import) | `/finance/budget/import` (`finance-budget-import`) | `finance.budget.import` | "Buat Anggaran Baru" | `routes.ts:99-104`, `menu.ts:51` |
| Revisi Anggaran (list) | `/finance/budget/revise` (`finance-budget-revise`) | `finance.budget.revise` | "Revisi Anggaran" | `routes.ts:105-110` |
| Tambah Anggaran | `/finance/budget/revise/create` (`finance-budget-revise-create`) | `finance.budget.revise` | – (tombol "Tambah" di list) | `routes.ts:111-116` |
| Item Anggaran | `/finance/budget/item` (`finance-budget-item`) | `finance.parameter.budget.item` | "Item Anggaran" | `routes.ts:117-122` |
| Periode Anggaran | `/finance/budget/period` (`finance-budget-period`) | `finance.parameter.budget.period` | "Periode Anggaran" | `routes.ts:123-128` |

```python
# guards.ts:25-28 : menu_key route tidak ada di auth.menus -> redirect dashboard?denied=<menu_key>
# Gating tombol di dalam layar:
#   Import  : tombol "Simpan" -> v-if="canAdd"  (usePermission('finance.budget.import'))   BudgetImportView.vue:60,380
#   Revisi/Item/Periode: tombol Tambah/Edit/Hapus TIDAK dibungkus v-if (hanya guard route + BFF)
```

> Inquiry anggaran (`/finance/budget/inquiry*`, `finance.budget.inquiry`) read-only — di luar dokumen ini ([README §6](README.md#laporan)).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

#### A2.1 · Import — `BudgetImportView.vue`

| Label | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Tahun Anggaran | `selectedPeriod` | `period_id` (string) | Ya | hanya tahun `is_open === 'T'` yang tampil (`:112-124`) | `SearchSelect` |
| File Excel | `selectedFile` | `File` `.xlsx,.xls` | Ya | `accept=".xlsx,.xls"`; tombol "Baca File" nonaktif bila periode/file kosong (`:302`) | `<input type="file">` |
| Unduh Template | – | tombol | – | – | `Button` |
| Hanya error | `onlyErrors` | boolean | – | otomatis `true` bila ada baris error | checkbox |

State mesin: `phase = idle → preview → submitted`. `canSubmit` (`:101-108`) = `phase==='preview' && total_rows>0 && error_rows===0 && !submitting` (all-or-nothing). Tabel preview dipaginasi di client (25/halaman) dengan "range X–Y".

#### A2.2 · Revisi Anggaran (list) — `BudgetReviseListView.vue`

Filter **Pemilik Anggaran** (`selectedOwner`) dan **Periode** (`selectedPeriod`) (`SearchSelect`, keduanya wajib). Data dimuat saat periode dipilih atau klik "Muat Data". Kolom: Kode Budget, Kelompok Kegiatan, Rincian Kebutuhan, Anggaran, Realisasi, Sisa (= `amount − realization`), Aksi. Baris dengan `on_hold` mengunci tombol Edit/Hapus (tooltip `HOLD_TITLE`). Modal Edit / Hapus:

| Label | v-model | Tipe | Wajib | Validasi FE |
|---|---|---|---|---|
| Kode Budget | `form.budget_code` | string | Ya | non-kosong (`:192`) |
| Kelompok Kegiatan | `form.item_group` | string | Ya | non-kosong |
| Rincian Kebutuhan | `form.item_name` | string | Ya | non-kosong |
| Nilai Anggaran | `form.amount` | number | Ya | `> 0` (`:195`) |

#### A2.3 · Tambah Anggaran — `BudgetReviseCreateView.vue`

Pemilik (`selectedOwner`, `SearchSelect`), Periode (`selectedPeriod`, `SearchSelect`, dimuat setelah pemilik dipilih), Kode Budget (`budgetCode`), Kelompok Kegiatan (`itemGroup`), Rincian Kebutuhan (`itemName`), Nilai Anggaran (`amount`, number). Validasi FE (`:72-77`): semua wajib, `amount > 0`. Setelah sukses menampilkan kartu "Submission ID #… · Status …" + tombol "Lihat Otorisasi".

#### A2.4 · Item Anggaran — `BudgetItemView.vue`

Toolbar cari (`searchInput`, debounce 300 ms) + paginasi atas (25) + modal: **Kode Item** (`form.item_code`, wajib), **Nama Item** (`form.item_name`, wajib) — validasi non-kosong (`:123-130`).

#### A2.5 · Periode Anggaran — `BudgetPeriodView.vue`

Daftar tahun (kolom `period_year`, `period_status`, `month_count`) + modal tambah: **Tahun** (`form.period_year`, number; validasi `2000 ≤ tahun ≤ 2099`, `:64-67`, default tahun depan).

> Output: layar siap; belum ada penulisan.

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Layar | Kapan | Endpoint BFF (GET) | Dipakai untuk |
|---|---|---|---|
| Import | mount (`loadPeriods`, `:112-124`) | `/api/finance/budget/periods` | opsi tahun (disaring `is_open==='T'` di FE) |
| Import | klik "Unduh Template" | `/api/finance/budget/import/template` (`downloadBlob`) | file `template-import-anggaran.xlsx` |
| Import | klik "Baca File" | `POST /api/finance/budget/import/preview?period_id=…` (multipart `file`) | preview + error per baris |
| Revisi list | mount (`loadOwners`) | `/api/finance/budget/owners` | opsi pemilik (detail `T` & aktif `A`) |
| Revisi list | pilih pemilik (`loadPeriods`) | `/api/finance/budget/periods/{owner_id}` | opsi periode (**hanya tahun yang sudah punya anggaran untuk pemilik itu**) |
| Revisi list | pilih periode / "Muat Data" | `/api/finance/budget/?owner_id&period_id&page&limit` | baris anggaran + `on_hold` |
| Tambah | mount; pilih pemilik | `/api/finance/budget/owners`; `/api/finance/budget/periods/{owner_id}` | opsi |
| Item | mount, cari, paging | `/api/finance/budget/parameter/items?page&limit[&q]` | tabel item |
| Periode | mount | `/api/finance/budget/parameter/periods` | tabel periode |

> ⚠ Semua lookup `owners`/`periods`/`/` di BFF dijaga **`finance.budget.inquiry`** (bukan menu layar import/revisi) — lihat [B1](#cell-b1) & Catatan review #6.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola semua submit: `loading/saving/submitting = true` → API → `toast.success` → `finally` reset. Error: `toast.error(e.message)` dari `ApiError`. Penanganan khusus: import `VALIDATION_ERROR` → pesan + ". Baca & validasi ulang file." (`BudgetImportView.vue:220-222`); `409 BUDGET_ON_HOLD` tampil sebagai toast pesan server.

#### A4.1 · Import (`submitImport`, `BudgetImportView.vue:200-228`)

`POST /api/finance/budget/import`
```json
{
  "period_id": 7,
  "rows": [
    { "row_number": 2, "owner_code": "0101", "item_group": "Operasional Kantor",
      "item_name": "Alat Tulis Kantor", "budget_code": "ATK01", "amount": "1500000.00" }
  ]
}
```
Sukses → `phase='submitted'`, toast "Import anggaran disimpan. Silakan diotorisasi di menu Otorisasi." Respons: `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false, entity_type:'budget_import'}`.

#### A4.2 · Tambah (`BudgetReviseCreateView.vue:71-97`)

`POST /api/finance/budget/`
```json
{ "owner_id": 12, "period_id": 7, "budget_code": "ATK01",
  "item_group": "Operasional Kantor", "item_name": "Alat Tulis Kantor", "amount": 1500000 }
```
Respons `201 {data:{submission_id, status:'PENDING', …, entity_type:'budget'}}`.

#### A4.3 · Edit (`submitForm`, `BudgetReviseListView.vue:191-218`)

`PUT /api/finance/budget/{budget_id}` body `{budget_code, item_group, item_name, amount}` → submission `budget_update`. Sukses: toast "Perubahan anggaran diajukan (submission #…)", `closeModal()`, `loadBudgets()`.

#### A4.4 · Hapus (`submitDelete`, `:220-236`)

`DELETE /api/finance/budget/{budget_id}` (tanpa body) → submission `budget_delete`.

#### A4.5 · Revisi inline batch (`submitRevision`, `:246-267`)

`POST /api/finance/budget/revise` body `{"items":[{"budget_id":101,"amount":2000000}]}` → langsung. ⚠ Tombol "Simpan Revisi" hanya muncul bila `changedItems.size > 0`, tetapi **`onAmountChange` (satu-satunya yang mengisi `changedItems`, `:240-244`) tidak dipanggil dari template** — jalur ini tidak terjangkau dari UI (Catatan review #4).

#### A4.6 · Item & Periode (langsung)

| Aksi | Request FE | Rujukan |
|---|---|---|
| Item tambah | `POST /api/finance/budget/parameter/items` body `{item_code, item_name}` | `BudgetItemView.vue:135-141` |
| Item ubah | `PUT …/parameter/items/{item_id}` body `{item_code, item_name}` | `:144` |
| Item hapus | `DELETE …/parameter/items/{item_id}` | `:157-169` |
| Periode tambah | `POST /api/finance/budget/parameter/periods` body JSON `{period_year}` | `BudgetPeriodView.vue:71-73` |

> ⚠ Kontrak tidak cocok dengan BE (BE meminta `item_description`, dan `year` sebagai **query**) — Catatan review #3.

---

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2)

| Aksi | Perilaku | Rujukan |
|---|---|---|
| Unduh template | `GET /import/template` → XLSX 2 sheet (`ImportAnggaran`, `Petunjuk`) | `BudgetImportView.vue:157-167`, `template.py:20-61` |
| Preview | upload ke `/import/preview`; menampilkan `total_rows`, `valid_rows`, `error_rows`, `total_amount`; toast warning bila ada baris error | `BudgetImportView.vue:171-196` |
| Reset | `resetUpload()` mengosongkan file + preview | `:149-153` |
| Paging list Revisi | server-side (`page`, `limit` default 25), "TablePagination" di atas tabel | `BudgetReviseListView.vue:116-138` |
| Lock `on_hold` | tombol edit/hapus nonaktif; `openEdit/openDelete` return bila `item.on_hold` | `:161-181` |
| Revisi submission REJECTED | lewat layar Otorisasi/Riwayat ([00](00-authorization.md)) | – |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/finance/budget.py`, prefix `/api/finance/budget`. Konstanta menu (`:22-24,103-104`): `_MENU_INQUIRY=finance.budget.inquiry`, `_MENU_REVISI=finance.budget.revise`, `_MENU_IMPORT=finance.budget.import`, `_MENU_PARAM=finance.parameter.budget.item`, `_MENU_PERIOD=finance.parameter.budget.period`.

| Method + path BFF | `require_menu` (aksi) | Cabang / field yang di-inject | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /owners` | inquiry (view) | – | `/owners` | `:43-50` |
| `GET /periods` | inquiry | – | `/periods` | `:53-60` |
| `GET /periods/{owner_id}` | inquiry | `branch_code` = primary (hanya user single) | `/periods/{owner_id}` | `:63-75` |
| `GET /search/codes` | inquiry | `branch_code` primary bila single | `/search/codes` | `:78-96` |
| `GET /parameter/items` | item (view) | `branch_code` primary bila single (**diabaikan api-python**) | `/parameter/items` | `:107-121` |
| `POST /parameter/items` | item (tambah) | `session_json` (timpa identitas) + `scope_branch` | `/parameter/items` | `:124-135` |
| `PUT /parameter/items/{id}` | item (edit) | `forward_scoped` | `/parameter/items/{id}` | `:138-147` |
| `DELETE /parameter/items/{id}` | item (hapus) | `forward_scoped` | idem | `:150-157` |
| `GET /parameter/periods` | period (view) | – | `/parameter/periods` | `:160-167` |
| `POST /parameter/periods?year=` | period (tambah) | – (body `{}`) | `/parameter/periods?year=` | `:170-180` |
| `GET /summary` | inquiry | branch primary | `/summary` | `:188-200` |
| `GET /` | inquiry | `branch_code` primary bila single | `/` | `:208-227` |
| `GET /{budget_id}` · `/{budget_id}/transactions` | inquiry | `branch_scope` | idem | `:230-251` |
| `POST /` (201) | **revise (tambah)** | `session_json(force_branch=True)`; `branch_code` jadi query, `user_id` dari sesi; payload hanya 6 field `_CREATE_FIELDS` | `POST /submit` | `:265-279` |
| `PUT /{budget_id}` | **revise (edit)** | `branch_scope` + `user_id`; payload hanya `_EDIT_FIELDS`; cabang submission ditentukan api-python (= cabang budget) | `POST /{id}/submit-edit` | `:282-298` |
| `DELETE /{budget_id}` | **revise (hapus)** | `branch_scope` + `user_id` | `POST /{id}/submit-delete` | `:307-321` |
| `POST /revise` | revise (edit) | `session_json(identity=('inputer_id',), force_branch hanya bila bukan all-access)`; `branch_scope`; `user_id` sesi | `POST /revise` | `:329-351` |
| `GET /import/template` | import (view) | – | `/import/template` | `:363-376` |
| `POST /import/preview` | import (view) | `resolve_branch(request, branch_code)`; file lewat `read_upload` (413/415, ekstensi Excel) | `/import/preview?period_id=&branch_code=` | `:379-397` |
| `POST /import` | import (tambah, dari method POST) | `session_json(force_branch=True)`; `branch_code` query, hanya `period_id`+`rows` diteruskan; timeout 60 s | `POST /import/submit` | `:400-415` |

```python
# Pola create/import BFF (budget.py:265-279, 400-415)
body = session_json(request, force_branch=True)            # body.branch_code = resolve_branch(...)
params = {'user_id': session_user_id(request), 'branch_code': body.pop('branch_code')}
payload = {k: body.get(k) for k in FIELDS}                 # whitelist field
POST api-python /submit | /import/submit  params=params json=payload
# single-access : branch_code dipaksa primary_branch (403 BRANCH_DENIED bila lain)
# all-access    : branch_code diminta ∥ primary_branch ∥ '001'
```

> Output: request diteruskan dengan `user_id` dari sesi dan cabang efektif; client **tidak** bisa menentukan identitas atau field di luar whitelist.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`budget/schema.py:71-109,178-186`

| Model | Field | Tipe | Wajib | Validator |
|---|---|---|---|---|
| `BudgetNewRequest` | `owner_id` | `int` | Ya | – |
| | `period_id` | `int` | Ya | – |
| | `budget_code`, `item_group`, `item_name` | `str` | Ya | di-`strip()` + batas panjang di service |
| | `amount` | `Decimal` | Ya | `Field(gt=0, decimal_places=2)` |
| `BudgetEditRequest` | `budget_code`, `item_group`, `item_name`, `amount` | idem | Ya | idem |
| `BudgetReviseRequest` | `items: list[BudgetReviseItem]` | list (boleh kosong) | Ya | – |
| `BudgetReviseItem` | `budget_id: int`, `amount: Decimal` | | Ya | `Field(gt=0, decimal_places=2)` |
| `BudgetImportRequest` | `period_id: int`, `rows: list[BudgetImportRow]` | | Ya | – |
| `BudgetImportRow` | `row_number:int`, `owner_code`, `item_group`, `item_name`, `budget_code: str`, `amount: Decimal` | | Ya | `Field(ge=0, decimal_places=2)` (submit lalu menolak `≤ 0`) |
| `BudgetMasterItemRequest` | `item_code: str` (wajib), `item_description: str` (**wajib**), `level: int = 2`, `is_detail: str = 'T'`, `parent_item_id: int \| None`, `owner_id: int \| None`, `branch_code: str \| None` | | | – |
| (query) periode | `year: int` | | Ya (query) | – |

Batas panjang kolom import/tambah/edit (`parse.py:33-39`): `owner_code ≤ 10`, `item_group ≤ 250`, `item_name ≤ 60`, `budget_code ≤ 10`; `amount` angka `> 0`, maks 2 desimal; maksimal `MAX_ROWS = 5000` baris/file (`parse.py:30`). Kolom Excel dicari **berdasar nama header** (alias: `kodepemilik|ownercode|pemilik`, `kelompokkegiatan|itemgroup|kelompok`, `rinciankebutuhan|itemname|rincian`, `kodebudget|kodeanggaran|budgetcode`, `nilaianggaran|nilai|amount|jumlah`), urutan bebas, huruf besar/kecil & spasi diabaikan.

> Output: model tervalidasi; `422` bila skema pydantic gagal.

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

#### B3.1 · Preview import (tidak menulis) — `service.py:969-978`, `parse.py:172-210`

```python
def preview_import(filename, data, period_id, branch_code):
    period_value, err = _validate_period(period_id)            # B3.a
    if err: raise ValueError(err)                              # router -> 422 VALIDATION_ERROR
    rows = parse_workbook(filename, data)                      # thread (asyncio.to_thread)
    #  ekstensi bukan .xlsx/.xls            -> ValueError 'Format file tidak didukung. Gunakan .xlsx atau .xls'
    #  tidak terbaca                        -> ValueError 'File tidak dapat dibaca sebagai Excel'
    #  tanpa baris non-kosong               -> ValueError 'File kosong'
    #  header kurang                        -> ValueError 'Kolom wajib tidak ditemukan di baris header: … Gunakan template import anggaran.'
    #  > 5000 baris                         -> ValueError 'Maksimal 5000 baris data per file'
    #  tanpa data di bawah header           -> ValueError 'Tidak ada baris data di bawah header'
    for row in rows:                                           # validate_rows (parse.py:148-169)
        wajib & panjang: '<Label> wajib diisi' / '<Label> maksimal N karakter'
        duplikat (owner_code, lower(budget_code)) dalam file -> "Kode Budget 'X' duplikat dengan baris N"
        amount: 'Nilai Anggaran wajib diisi' | 'harus berupa angka' | 'harus lebih dari 0' | 'maksimal 2 angka desimal'
    validate_import_rows_db(period_id, rows, branch_code)      # B3.b, B3.c
    return _summary(...)    # rows, total_rows, valid_rows, error_rows, total_amount (hanya baris tanpa error)
```

```sql
-- B3.a  _validate_period, service.py:900-904
SELECT periodvalue, isopen FROM transaction.budgetperiod
WHERE periodid = $1 AND parentperiodid IS NULL;
--   tidak ada     -> 'Tahun anggaran tidak ditemukan'
--   isopen <> 'T' -> 'Tahun anggaran <tahun> sudah ditutup'

-- B3.b  validate_import_rows_db — kode pemilik, service.py:920-924
SELECT ownercode, ownerid FROM transaction.budgetowner
WHERE ownercode = ANY($1::varchar[]) AND is_detail = 'T';
--   tidak ketemu  -> "Kode Pemilik '<x>' tidak ditemukan atau bukan pemilik level detail"

-- B3.c  duplikat kode budget, service.py:930-940
SELECT ownerid, LOWER(budgetcode) AS code FROM transaction.budget
WHERE budgettype = 'Y' AND periodid = $1 AND branchcode = $2
  AND ownerid = ANY($3::int[]) AND LOWER(budgetcode) = ANY($4::varchar[]);
--   sudah ada     -> "Kode Budget '<x>' sudah ada di tahun anggaran ini"
```
Catatan: `owner_code` dicocokkan **tanpa status `A`** (hanya `is_detail='T'`), sedangkan lookup pemilik di layar tambah/revisi (`get_budget_owners`) memfilter `status='A'`.

#### B3.2 · Submit import — `service.py:981-1036`

```python
def submit_import(data, branch_code, user_id):
    if not data.rows: raise ValueError('Tidak ada baris anggaran untuk disimpan')
    period_value, err = _validate_period(data.period_id)      # B3.a (ulang; jangan percaya preview)
    rows = [PreviewRow(... .strip() ...) for r in data.rows]
    for r in rows:
        if r.amount is None or r.amount <= 0: r.errors.append('Nilai Anggaran harus lebih dari 0')
    validate_rows(rows)                                        # wajib, panjang, duplikat dalam payload
    validate_import_rows_db(data.period_id, rows, branch_code) # B3.b, B3.c
    errors = [{'row': r.row_number, 'error': '; '.join(r.errors)} for r in rows if r.errors]
    if errors: raise ImportValidationError(f'{len(errors)} baris tidak valid — tidak ada data yang disimpan', errors)
    # router: 422 VALIDATION_ERROR dengan details=errors ; ValueError -> 422 ; HTTPException -> status + code 'ERROR'
```

#### B3.3 · Submit tambah — `_validate_new` (`service.py:1190-1209`)

```python
data = trim(budget_code, item_group, item_name)
errors = _field_errors(code, group, name, amount)             # aturan panjang/wajib SAMA dengan import + 'Nilai Anggaran harus lebih dari 0'
if errors: raise ValueError('; '.join(errors))
if not branch_code: raise ValueError('Cabang wajib diisi')
period_value, err = _validate_period(data.period_id)           # B3.a
if not _owner_is_detail(data.owner_id):                        # B3.d
    raise ValueError('Pemilik anggaran tidak ditemukan atau bukan pemilik level detail')
if _budget_code_taken(period_id, owner_id, branch_code, code): # B3.e
    raise ValueError(f"Kode Budget '{code}' sudah ada di tahun anggaran ini")
```
```sql
-- B3.d  service.py:1167-1172
SELECT 1 AS ok FROM transaction.budgetowner WHERE ownerid = $1 AND is_detail = 'T';
-- B3.e  _budget_code_taken, service.py:1178-1186  (+ "AND budgetid <> $5" saat edit)
SELECT COUNT(*) AS c FROM transaction.budget WHERE budgettype = 'Y' AND periodid = $1
  AND ownerid = $2 AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4);
```

#### B3.4 · Submit edit — `submit_update` (`service.py:1252-1297`)

```python
current = _load_budget(budget_id, scope_branch)                # B3.f ; None -> router 404 NOT_FOUND 'Budget tidak ditemukan'
errors = _field_errors(...) ; if errors: raise ValueError('; '.join(errors))
branch_code = current.branchcode or ''
if _budget_code_taken(current.periodid, current.ownerid, branch_code, code, exclude_id=budget_id):   # B3.e
    raise ValueError(f"Kode Budget '{code}' sudah ada di tahun anggaran ini")
# cabang submission = cabang BUDGET (bukan input client)
```
```sql
-- B3.f  _load_budget, service.py:1213-1226  (+ AND b.branchcode = $2 bila scope_branch)
SELECT b.budgetid, b.periodid, b.ownerid, b.branchcode, b.budgetcode, b.amount,
       bi.budgetitemdescription AS item_name, bp.budgetitemdescription AS item_group
FROM transaction.budget b
LEFT JOIN transaction.budgetitem bi ON bi.itemid = b.itemid
LEFT JOIN transaction.budgetitem bp ON bp.itemid = bi.parentitemid
WHERE b.budgetid = $1 AND b.budgettype = 'Y';
```

#### B3.5 · Submit hapus — `submit_delete` (`service.py:1339-1371`)

```python
current = _load_budget(budget_id, scope_branch)                # B3.f
realization = sql("B3.g", budget_id)
if _has_realization(budget_id, realization):                   # B3.h
    raise ValueError('Anggaran sudah memiliki realisasi/transaksi sehingga tidak dapat dihapus')   # 422
```
```sql
-- B3.g  service.py:1348-1350    SELECT realization FROM transaction.budget WHERE budgetid = $1;
-- B3.h  _has_realization, service.py:645-653   (jalan setelah cek realization <> 0 di Python)
SELECT COUNT(*) AS c FROM transaction.budgettransaction bt
WHERE bt.budgetid = $1
   OR bt.budgetid IN (SELECT b2.budgetid FROM transaction.budget b2 WHERE b2.parentbudgetid = $1);
```

#### B3.6 · Hold guard (edit & hapus) — `service.py:1067-1151`

Dipasang di semua jalur submit (`save-and-submit`, submit DRAFT, revisi REJECTED) lewat `_HOLD_GUARD_PROVIDERS['budget_update'|'budget_delete'] = '…budget.service:hold_guard'` (`authorization/service.py:104-106`).

```python
@asynccontextmanager
async def hold_guard(payload, branch_code, exclude_submission_id=None):
    budget_id = payload_budget_id(payload)       # int murni > 0 (bukan bool/str) else HTTPException 422 'Payload anggaran tanpa budget_id yang valid'
    async with transaction() as conn:
        locked = _lock_budgets(conn, [budget_id], branch_code)       # B3.i  FOR UPDATE, filter cabang submission
        if not locked: raise HTTPException(422, f'Anggaran {budget_id} tidak ditemukan di cabang submission')
        if _pending_holds(conn, [budget_id], exclude_submission_id): # B3.j
            raise BudgetOnHoldError([(budget_id, locked[0].budgetcode)])   # 409 BUDGET_ON_HOLD
        yield      # kunci ditahan sampai submission dibuat (PENDING)
```
```sql
-- B3.i  _lock_budgets, service.py:1103-1110
SELECT budgetid, budgetcode, branchcode FROM transaction.budget
WHERE budgetid = ANY(CAST($1 AS BIGINT[])) AND budgettype = 'Y' [AND branchcode = $2]
ORDER BY budgetid FOR UPDATE;
-- B3.j  _pending_holds, service.py:1120-1128
SELECT DISTINCT s.payload->>'budget_id' AS budget_id FROM otorisasi.submission s
WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[]))     -- ['budget_update','budget_delete'] / ['PENDING','PROCESSING']
  AND s.payload->>'budget_id' = ANY(CAST($3 AS TEXT[])) [AND s.id <> $4];
```
Pesan 409: "Anggaran `<kode>` (id `<id>`) masih memiliki perubahan/penghapusan yang menunggu otorisasi. Selesaikan (setujui/tolak) di menu Otorisasi terlebih dahulu." dengan `details.budget_ids`.

#### B3.7 · Revisi batch & master

- Revisi (`revise_budget`, `service.py:689-737`): router terlebih dulu `budgets_in_scope(ids, scope_branch)` — satu ID di luar cabang → `404 NOT_FOUND` untuk seluruh batch (`router.py:213-216`); lalu B3.i + B3.j atas semua ID → `409 BUDGET_ON_HOLD` untuk seluruh batch.
- Master Item `PUT/DELETE`: `budget_item_in_scope` (item global `branchcode` NULL/'' atau milik cabang) → `404 "Budget item tidak ditemukan"`; `POST` dengan `parent_item_id` di luar scope → `404 "Budget item induk tidak ditemukan"` (`router.py:324-370`). Hapus item: cek anak & pemakaian ([B5.8](#cell-b5-8)).
- Master Periode: `409` bila tahun sudah ada ([B5.9](#cell-b5-9)).

> Output: bila semua cek lolos lanjut ke [B4](#cell-b4) (submission) atau [B5.7–B5.9](#cell-b5-7) (tulis langsung).

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [00#cell-b3](00-authorization.md#cell-b3) / [00#cell-b5](00-authorization.md#cell-b5)

Keempat fungsi memanggil `authorization_service.save_and_submit(entity_type, module='keuangan', payload, user_id, branch_code)` — mesin & kolom `otorisasi.submission` dijelaskan di [00-authorization.md](00-authorization.md#cell-b3).

| Entity | `payload` yang disimpan | `branch_code` submission | Hold guard | Total nominal (limit) |
|---|---|---|---|---|
| `budget_import` | `{period_id, period_value, total_rows, total_amount, rows:[{row_number, owner_code, item_group, item_name, budget_code, amount(str)}]}` (`service.py:1013-1029`) | cabang efektif BFF | – | Σ `rows[*].amount` (`ENTITY_AMOUNT_EXTRACTOR`, `authorization/service.py:~505`) |
| `budget` | `{owner_id, period_id, period_value, budget_code, item_group, item_name, amount(str)}` (`:1234-1242`) | cabang efektif BFF | – | `payload.amount` |
| `budget_update` | `{budget_id, owner_id, period_id, budget_code, item_group, item_name, amount, previous:{budget_code, item_group, item_name, amount}}` (`:1276-1290`) | **cabang budget** | `hold_guard` | `payload.amount` |
| `budget_delete` | `{budget_id, owner_id, period_id, budget_code, item_group, item_name, amount}` (`:1356-1364`) | **cabang budget** | `hold_guard` | `payload.amount` (diisi server dari DB) |

```python
# authorization/service.py:540-598 (ringkas, berlaku keempatnya)
nilai_limit = get_user_limit_for_entity(user_id, entity_type)    # ENTITY_TRANSACTION_CODE tak memuat entity anggaran -> 0.0
async with _submit_guard(entity_type, payload, branch):          # hold_guard utk budget_update/budget_delete; selain itu nullcontext
    sub_id = INSERT otorisasi.submission (status default 'DRAFT')
    bypassed = nilai_limit > 0 and ... and entity_type not in HOLD_GUARDED_ENTITIES   # False
    submit_submission(sub_id)                                    # -> PENDING, level_current=1
    return {submission_id, status:'PENDING', transaction_id: None, bypassed_auth: False}
```
Konfigurasi seed: `otorisasi.entity_config` (`entity_type, module, level_required, label, menu_key`) → `('budget','keuangan',1,'Tambah Anggaran','finance.monitoring.authorization')`, `('budget_update',…,'Edit Anggaran')`, `('budget_delete',…,'Hapus Anggaran')`, `('budget_import',…,'Import Anggaran')` — `infra/db/migrations/seed/seed-entity-config-budget.sql`, `seed-entity-config-budget-import.sql`. Index pendukung hold: `idx_otorisasi_submission_budget_hold` (`otorisasi/007_submission_budget_hold_index.sql`).

> ⚠ Pada `mziss_laz_dev` (SELECT 2026-12-07) keempat `entity_type` ini **tidak ada** di `otorisasi.entity_config` (28 baris, tidak memuat `budget*`) → `save_and_submit` menjawab `400 "entity_type '…' tidak dikenal"` sampai seed dijalankan (Catatan review #2).

> Output: 1 baris `otorisasi.submission` `PENDING`; tabel anggaran belum berubah. Edit/hapus: anggaran menjadi `on_hold` di list.

---

<a id="cell-b5-1"></a>
### Cell B5.1 · Import: orkestrasi all-or-nothing

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B5.2](#cell-b5-2)

Registry: `register_dispatcher('budget_import', budget_service.import_from_payload)` (`authorization/service.py:62`).

```python
# import_from_payload (service.py:1039-1053) -> import_budgets (service.py:742-878)
req = BudgetImportRequest(period_id=payload.period_id, rows=payload.rows)
if not req.rows: raise ValueError('Payload import anggaran tanpa baris')
async with get_pool().acquire() as conn:
    try:
        async with conn.transaction():                        # transaksi LUAR = seluruh file
            for row in req.rows:
                try:
                    async with conn.transaction():            # SAVEPOINT per baris
                        owner = sql("B5.1.a", row.owner_code)
                        if not owner: errors.append({row, f"Owner code '{x}' not found or not detail"}); continue
                        if sql("B3.e'", ...) > 0: errors.append({row, f"Budget code '{x}' already exists"}); continue
                        item_group_id  = sql("B5.2", ...)     # budgetitem L1
                        item_detail_id = sql("B5.3", ...)     # budgetitem L2
                        sql("B5.4", ...)                      # budget
                        imported_count += 1
                except Exception as e:
                    errors.append({row, safe_error(e)})
            if errors: raise _ImportRolledBack()              # rollback seluruh transaksi luar
    except _ImportRolledBack: imported_count = 0
if result.rolled_back:
    raise ValueError(f"Import anggaran dibatalkan ({n} baris gagal): baris r: …")   # maks 5 pesan -> submission kembali PENDING + dispatch_error
return None                                                    # result_entity_id = NULL
```
```sql
-- B5.1.a  service.py:762-766
SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1 AND is_detail = 'T';
-- B3.e'   duplikat, service.py:779-790 (sama dengan B3.e, branch = branch submission)
```
Idempotensi: dispatch ulang setelah sukses ditolak oleh cek duplikat kode budget (bukan lock); seluruh file di-rollback bila ada error → approve ulang aman. Dispatcher **tidak** memanggil `_validate_period` lagi (tahun yang ditutup setelah submit tetap bisa terisi) — Catatan review #10.

> Output: untuk *N* baris valid: *N* × (2 `budgetitem` + 1 `budget`) atau **0 baris** bila ada error.

---

<a id="cell-b5-2"></a>
### Cell B5.2 · INSERT `transaction.budgetitem` level 1 (kelompok kegiatan)

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) / `budget` (tambah) · Lanjut: [B5.3](#cell-b5-3)

Dipakai oleh **import** (`service.py:800-816`) dan **tambah anggaran** (`create_budget`, `service.py:471-487`); keduanya dalam transaksi DB yang sama dengan [B5.3](#cell-b5-3) dan [B5.4](#cell-b5-4). Dispatcher `budget` = `create_from_payload` → `_validate_new` (ulang B3.3) → `create_budget` (`async with transaction()`, setelah SELECT duplikat lagi, `service.py:455-469`).

```sql
-- B5.2  service.py:474-478 / 803-807
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6)
RETURNING itemid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `budgetitemcode` | `'GRP_' + budget_code` | konstanta + payload |
| `budgetitemdescription` | `item_group` | payload |
| `level` | `1` | konstanta |
| `is_detail` | `'F'` | konstanta |
| `ownerid` | `owner_id` (tambah: payload; import: lookup `ownercode`) | payload / lookup |
| `branchcode` | cabang submission | submission |
| `itemid` | **tidak diisi** (kolom `NOT NULL`, tanpa default di DB dev — Catatan review #1) | – |
| `budgetitemname` | **tidak diisi** (kolom `NOT NULL varchar(200)`, tanpa default) | – |
| `parentitemid`, `parentbudgetitemcode` | tidak diisi (`NULL`) | – |

> Output: 1 baris grup per anggaran (grup **tidak dipakai bersama** antar anggaran); `itemid` hasil `RETURNING` dipakai [B5.3](#cell-b5-3).

---

<a id="cell-b5-3"></a>
### Cell B5.3 · INSERT `transaction.budgetitem` level 2 (rincian kebutuhan)

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```sql
-- B5.3  service.py:492-496 / 821-825
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7)
RETURNING itemid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `budgetitemcode` | `budget_code` | payload |
| `budgetitemdescription` | `item_name` | payload |
| `level` | `2` | konstanta |
| `is_detail` | `'T'` | konstanta |
| `parentitemid` | `itemid` grup (B5.2) | `RETURNING` B5.2 |
| `ownerid`, `branchcode` | sama dengan B5.2 | payload/lookup, submission |
| `itemid`, `budgetitemname` | tidak diisi (NOT NULL tanpa default) | – |

> Output: 1 baris detail anak dari grup.

---

<a id="cell-b5-4"></a>
### Cell B5.4 · INSERT `transaction.budget`

> 🧭 Tahap: DISPATCH · Dari: [B5.3](#cell-b5-3) · Lanjut: [B6](#cell-b6)

```sql
-- B5.4  service.py:511-515 (create_budget) / 840-844 (import)
INSERT INTO transaction.budget
    (periodid, ownerid, budgetcode, itemid, itemcode, itemname,
     currencycode, amount, realization, branchcode, budgettype, isdetail)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
RETURNING budgetid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `periodid` | `period_id` | payload |
| `ownerid` | `owner_id` (import: dari lookup `ownercode`) | payload / lookup |
| `budgetcode` | `budget_code` | payload |
| `itemid` | `itemid` detail (B5.3) | `RETURNING` B5.3 |
| `itemcode` | `''` (string kosong) | konstanta |
| `itemname` | `item_name` | payload |
| `currencycode` | `'IDR'` | konstanta |
| `amount` | `float(amount)` (kolom `double precision`) | payload |
| `realization` | `0.0` | konstanta |
| `branchcode` | cabang submission | submission |
| `budgettype` | `'Y'` | konstanta |
| `isdetail` | `'F'` | konstanta |
| `budgetid` | **tidak diisi** (NOT NULL tanpa default; sequence `transaction.seq_budget` ada tetapi tidak dipanggil) | – |
| `revisionid`, `parentbudgetid`, `level` | tidak diisi (`NULL`) | – |

Urutan & batas: B5.2 → B5.3 → B5.4 di dalam **satu transaksi DB** (`create_budget`: `async with transaction()`; import: transaksi luar + savepoint baris). `create_from_payload` mengembalikan `budgetid` → `submission.result_entity_id`. Idempotensi tambah: dispatch ulang → cek duplikat `_budget_code_taken` menolak (tidak ada posting ganda); **tanpa lock** pada pemeriksaan (check-then-insert) dan tanpa unique index `(periodid, ownerid, branchcode, budgetcode)` — hanya `pk_budget` (`pg_indexes`).

> Output tambah: 3 baris (2 `budgetitem` + 1 `budget`), `result_entity_id = budgetid`. Bulanan (`parentbudgetid`) **tidak** dibuat.

---

<a id="cell-b5-5"></a>
### Cell B5.5 · Edit anggaran: UPDATE `budget` + `budgetitem` (`budget_update`)

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B6](#cell-b6)

Registry `register_dispatcher('budget_update', budget_service.update_from_payload)` (`authorization/service.py:65`).

```python
# update_from_payload (service.py:1314-1336) -> edit_budget (service.py:541-630)
if payload.budget_id is None: raise ValueError('Payload edit anggaran tanpa budget_id')
if not branch_code: raise ValueError('Submission edit anggaran tanpa cabang')
data = BudgetEditRequest(payload...) ; errors = _field_errors(...)     # ulang validasi field
if errors: raise ValueError('; '.join(errors))
async with transaction() as conn:
    row = sql("B5.5.a", budget_id, branch_code)              # FOR UPDATE, WHERE branchcode = cabang submission
    if not row: raise ValueError(f'Budget {budget_id} not found')
    if sql("B5.5.b", row.periodid, row.ownerid, row.branchcode or branch_code, budget_code, budget_id) > 0:
        raise ValueError(f"Budget code '{code}' already exists for this owner/period/branch")
    sql("B5.5.c", ...)       # UPDATE budget
    sql("B5.5.d", ...)       # UPDATE budgetitem level 2
    parent = sql("B5.5.e", row.itemid)
    if parent and parent.parentitemid:
        sql("B5.5.f", ...)   # UPDATE budgetitem level 1
return budget_id             # -> result_entity_id
```
```sql
-- B5.5.a  service.py:557-564
SELECT itemid, periodid, ownerid, branchcode FROM transaction.budget
WHERE budgetid = $1 AND budgettype = 'Y' AND branchcode = $2 FOR UPDATE;
-- B5.5.b  service.py:568-580   (duplikat kode, id berbeda)
SELECT COUNT(*) AS c FROM transaction.budget
WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2 AND branchcode = $3
  AND LOWER(budgetcode) = LOWER($4) AND budgetid <> $5;
-- B5.5.c  service.py:587-598
UPDATE transaction.budget SET budgetcode = $1, itemname = $2, amount = $3 WHERE budgetid = $4;
-- B5.5.d  service.py:601-610
UPDATE transaction.budgetitem SET budgetitemdescription = $1 WHERE itemid = $2 AND level = 2;
-- B5.5.e  service.py:613-617
SELECT parentitemid FROM transaction.budgetitem WHERE itemid = $1;
-- B5.5.f  service.py:619-628
UPDATE transaction.budgetitem SET budgetitemdescription = $1 WHERE itemid = $2 AND level = 1;
```

| Tabel.kolom di-UPDATE | Nilai | Asal |
|---|---|---|
| `budget.budgetcode` | `budget_code` (trim) | payload |
| `budget.itemname` | `item_name` | payload |
| `budget.amount` | `float(amount)` | payload |
| `budgetitem.budgetitemdescription` (L2, `itemid = budget.itemid`) | `item_name` | payload |
| `budgetitem.budgetitemdescription` (L1, `itemid = parentitemid`) | `item_group` | payload |
| **Tidak diubah** | `budget.realization`, `revisionid`, `periodid`, `ownerid`, `branchcode`; `budgetitem.budgetitemcode`, `budgetitemname`; **tidak ada** baris `budgetrevision` | – |

Lock: `FOR UPDATE` pada baris `budget` (bersama `hold_guard` saat submit). Idempoten: menulis nilai sama berulang menghasilkan state sama.

> Output: 1 UPDATE `budget` + 1–2 UPDATE `budgetitem`.

---

<a id="cell-b5-6"></a>
### Cell B5.6 · Hapus anggaran: DELETE `budget` (+ anak bulanan) (`budget_delete`)

> 🧭 Tahap: DISPATCH · Dari: [00 approve](00-authorization.md#cell-b5) · Lanjut: [B6](#cell-b6)

Registry `register_dispatcher('budget_delete', budget_service.delete_from_payload)` (`authorization/service.py:67`).

```python
# delete_from_payload -> delete_budget (service.py:657-684)
budget_id = payload_budget_id(payload)                   # int murni > 0
if not branch_code: raise ValueError('Submission hapus anggaran tanpa cabang')
async with transaction() as conn:
    row = sql("B5.6.a", budget_id, branch_code)          # FOR UPDATE, cabang submission
    if not row: raise ValueError(f'Budget {budget_id} not found')       # sudah terhapus / cabang lain
    if _has_realization(budget_id, row.realization):     # B3.h
        raise ValueError('Anggaran sudah memiliki realisasi/transaksi sehingga tidak dapat dihapus')
    sql("B5.6.b", budget_id)                             # anak bulanan dulu
    sql("B5.6.c", budget_id, branch_code)                # lalu budget utama
return budget_id
```
```sql
-- B5.6.a  service.py:666-669
SELECT budgetid, realization FROM transaction.budget
WHERE budgetid = $1 AND budgettype = 'Y' AND branchcode = $2 FOR UPDATE;
-- B5.6.b  service.py:678
DELETE FROM transaction.budget WHERE parentbudgetid = $1;
-- B5.6.c  service.py:679-684
DELETE FROM transaction.budget WHERE budgetid = $1 AND branchcode = $2;
```
Idempoten: dispatch ulang setelah terhapus → "not found" → gagal tanpa penulisan.

> Output: 1 + (jumlah anak bulanan) baris `budget` terhapus. **Tidak dihapus:** baris `budgetitem` (grup `GRP_…` & detail) dan `budgetrevision` milik anggaran itu (yatim) — Catatan review #8.

---

<a id="cell-b5-7"></a>
### Cell B5.7 · Revisi batch: INSERT `budgetrevision` + UPDATE `budget` (langsung)

> 🧭 Tahap: POSTING (sinkron) · Dari: [B3.7](#cell-b3) · Lanjut: [B6](#cell-b6)

```python
# revise_budget (service.py:689-737) — satu transaksi DB (async with transaction())
ids = sorted({i.budget_id for i in items})
locked = _lock_budgets(conn, ids)                        # B3.i (FOR UPDATE, urut id)
held = _pending_holds(conn, ids)                         # B3.j
if held: raise BudgetOnHoldError(...)                    # 409 untuk SELURUH batch
for item in items:                                       # item ganda -> dua revisi, nilai terakhir menang
    rev = sql("B5.7.a", item.budget_id, item.amount, user_id)    # INSERT budgetrevision RETURNING revisionid
    sql("B5.7.b", item.amount, rev.revisionid, item.budget_id)   # UPDATE budget
return {'revised_count': n}
```
```sql
-- B5.7.a  service.py:710-719
INSERT INTO transaction.budgetrevision (budgetid, amount, userid) VALUES ($1, $2, $3) RETURNING revisionid;
-- B5.7.b  service.py:724-733
UPDATE transaction.budget SET amount = $1, revisionid = $2 WHERE budgetid = $3;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `budgetrevision.budgetid` | `item.budget_id` | body |
| `budgetrevision.amount` | `float(item.amount)` (nominal **baru**, bukan selisih) | body |
| `budgetrevision.userid` | `user_id` sesi (`varchar(20)`) | BFF query `user_id` |
| `budgetrevision.revisionid` | **tidak diisi** (NOT NULL tanpa default; sequence `transaction.seq_budgetrevision` ada) | – |
| `budget.amount` | `float(item.amount)` | body |
| `budget.revisionid` | `revisionid` hasil B5.7.a | `RETURNING` |

Tanpa otorisasi, tanpa cek `isopen` tahun anggaran, tanpa pembanding terhadap `realization`.

> Output: *N* baris `budgetrevision` + *N* UPDATE `budget`, respons `{revised_count: N}`.

---

<a id="cell-b5-8"></a>
### Cell B5.8 · Master Item Anggaran: INSERT / UPDATE / DELETE `budgetitem` (langsung)

> 🧭 Tahap: POSTING (sinkron) · Dari: [B3.7](#cell-b3) · Lanjut: [B6](#cell-b6)

```sql
-- B5.8.a  create_master_item, service.py:1597-1602
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING itemid;
-- B5.8.b  update_master_item, service.py:1617-1623
UPDATE transaction.budgetitem
SET budgetitemcode=$1, budgetitemdescription=$2, level=$3, is_detail=$4, parentitemid=$5, ownerid=$6, branchcode=$7
WHERE itemid=$8 RETURNING itemid;
-- B5.8.c  delete_master_item, service.py:1642-1656   (dalam satu transaksi)
SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budgetitem WHERE parentitemid=$1;   -- >0 -> ValueError 'Item memiliki sub-item. Hapus sub-item terlebih dahulu.'
SELECT CAST(COUNT(*) AS INTEGER) AS c FROM transaction.budget WHERE itemid=$1;            -- >0 -> ValueError 'Item sudah digunakan di anggaran. Tidak bisa dihapus.'
DELETE FROM transaction.budgetitem WHERE itemid=$1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `budgetitemcode` | `item_code` | body |
| `budgetitemdescription` | `item_description` (**wajib** di model) | body |
| `level` | `level` (default `2`) | body/default |
| `is_detail` | `is_detail` (default `'T'`) | body/default |
| `parentitemid` | `parent_item_id` | body |
| `ownerid` / `branchcode` | `owner_id` / `branch_code` (BFF `session_json` menimpa `branch_code` hanya bila ada di body) | body |
| `itemid`, `budgetitemname` | tidak diisi (NOT NULL tanpa default) | – |

Hasil error: update item tak ada → `ValueError` → `404`; hapus ditolak → `409` (`router.py:339-370`). Respons create `{data:{item_id}}`.

> Output: INSERT 1 / UPDATE 1 / DELETE 1 baris `budgetitem`.

---

<a id="cell-b5-9"></a>
### Cell B5.9 · Master Periode Anggaran: INSERT `budgetperiod` (+12 bulan) (langsung)

> 🧭 Tahap: POSTING (sinkron) · Dari: [B3.7](#cell-b3) · Lanjut: [B6](#cell-b6)

```python
# create_master_period (service.py:1686-1716) — satu transaksi
if sql("B5.9.a", year): raise ValueError(f'Periode tahun {year} sudah ada.')          # router -> 409
root = sql("B5.9.b", year)                         # INSERT akar, RETURNING periodid
for month in range(1, 13): sql("B5.9.c", month, root.periodid)
return {'period_id': root.periodid, 'year': year, 'months_created': 12}
```
```sql
-- B5.9.a  service.py:1689-1693   SELECT periodid FROM transaction.budgetperiod WHERE periodvalue=$1 AND parentperiodid IS NULL;
-- B5.9.b  service.py:1696-1703
INSERT INTO transaction.budgetperiod (periodvalue, isopen, parentperiodid) VALUES ($1, 'T', NULL) RETURNING periodid;
-- B5.9.c  service.py:1707-1714   (× 12)
INSERT INTO transaction.budgetperiod (periodvalue, isopen, parentperiodid) VALUES ($1, 'T', $2);
```

| Kolom | Akar (tahun) | Bulan (×12) |
|---|---|---|
| `periodvalue` | `year` (query) | `1..12` |
| `isopen` | `'T'` | `'T'` |
| `parentperiodid` | `NULL` | `periodid` akar |
| `periodid` | tidak diisi (NOT NULL tanpa default) | idem |
| `periodname` | tidak diisi | idem |

Tidak ada endpoint buka/tutup tahun; satu-satunya jalur mengubah `isopen` di kode ini tidak ada (hanya dibaca oleh `_validate_period`).

> Output: 13 baris `budgetperiod` (1 akar + 12 bulan).

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B5.1](#cell-b5-1)–[B5.9](#cell-b5-9)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Tanpa hak menu / aksi | – | – | `403 MENU_DENIED` (BFF) |
| Cabang di body ≠ `primary_branch` (single) | – | – | `403 BRANCH_DENIED` |
| File bukan `.xlsx/.xls` / terlalu besar | – | – | `415` / `413` (`read_upload`) |
| Preview: file/kolom/periode salah | – | – | `422 VALIDATION_ERROR` + pesan (B3.1) |
| Submit import: ≥1 baris invalid | – (tidak dibuat) | – | `422 VALIDATION_ERROR`, `details=[{row,error}]` |
| Submit tambah/edit/hapus: aturan gagal (kode dobel, pemilik bukan detail, berealisasi, tahun tutup) | – | – | `422 VALIDATION_ERROR` |
| Budget tidak ada / cabang lain (edit/hapus/revisi) | – | – | `404 NOT_FOUND "Budget tidak ditemukan"` |
| Edit/hapus/revisi saat ada perubahan tertunda | – | – | `409 BUDGET_ON_HOLD` + `details.budget_ids` |
| `entity_type` belum ada di `entity_config` | – | – | `400 "entity_type '…' tidak dikenal"` |
| Submit sukses | `PENDING` | 1 `submission` | `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false, entity_type}` |
| Approve `budget_import` sukses | `AUTHORIZED` | B5.2–B5.4 × N baris | `result_entity_id = NULL` |
| Approve `budget_import` ada baris gagal | kembali `PENDING` + `dispatch_error` ("Import anggaran dibatalkan …") | **rollback seluruh file** | – |
| Approve `budget` sukses / `budget_update` sukses / `budget_delete` sukses | `AUTHORIZED` | B5.2–B5.4 / B5.5 / B5.6 | `result_entity_id = budgetid` |
| Dispatcher gagal (mis. kode dobel baru muncul, budget sudah terhapus/berealisasi) | kembali `PENDING` + `dispatch_error` | rollback transaksi dispatcher | – |
| Revisi batch sukses | – (tanpa submission) | B5.7 | `{data:{revised_count}}` |
| Master item/periode: duplikat tahun, item punya anak/terpakai | – | rollback | `409` |

---

## Matriks skenario → data terbentuk

| # | Skenario | `otorisasi.submission` | `budgetitem` | `budget` | `budgetrevision` | `budgetperiod` |
|---|---|---|---|---|---|---|
| 1 | Import *N* baris valid, approve sukses | +1 | +2·N | +N | – | – |
| 2 | Import ada ≥1 baris gagal (saat dispatch) | +1 (kembali PENDING) | 0 | 0 | – | – |
| 3 | Import ada baris invalid (saat submit) | 0 (ditolak 422) | – | – | – | – |
| 4 | Tambah anggaran, approve sukses | +1 | +2 (grup L1 + detail L2) | +1 | – | – |
| 5 | Edit anggaran (`budget_update`) | +1 | U 1–2 (deskripsi L2, L1) | U 1 (`budgetcode, itemname, amount`) | – | – |
| 6 | Hapus anggaran tanpa realisasi | +1 | – (**tidak dihapus**) | D 1 + anak bulanan | – | – |
| 7 | Hapus anggaran berrealisasi | 0 (422) atau PENDING+error bila realisasi muncul setelah submit | – | – | – | – |
| 8 | Edit/hapus saat `on_hold` | 0 (409) | – | – | – | – |
| 9 | Revisi batch *N* item | – | – | U N (`amount, revisionid`) | +N | – |
| 10 | Item master tambah / ubah / hapus | – | +1 / U 1 / D 1 | – | – | – |
| 11 | Periode tambah (tahun baru) | – | – | – | – | +13 (1 akar + 12 bulan) |
| 12 | Periode tambah (tahun sudah ada) | – | – | – | – | 0 (409) |
| 13 | Preview import / template / list / inquiry | – | – | – | – | – (read-only) |

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route, menu, guard | A1 | `web-vue/src/modules/finance/routes.ts:98-128`, `app/router/guards.ts:25-28` | – |
| Import FE (preview/submit) | A2.1, A4.1 | `…/budget/import/BudgetImportView.vue:112-228` | – |
| Tambah/Edit/Hapus FE | A2.2–A2.3, A4.2–A4.4 | `…/revise/BudgetReviseListView.vue:191-236`, `BudgetReviseCreateView.vue:71-97` | – |
| Revisi inline FE | A4.5 | `…/revise/BudgetReviseListView.vue:240-267` | – |
| Item / Periode FE | A2.4–A2.5, A4.6 | `…/item/BudgetItemView.vue:122-169`, `…/period/BudgetPeriodView.vue:63-83` | – |
| BFF route | B1 | `bff-api/app/modules/finance/budget.py:43-415` | – |
| Router api-python | B1–B3 | `api-python/app/modules/finance/budget/router.py:138-278,311-391` | – |
| Model & parser | B2 | `…/budget/schema.py:71-109,178-186`, `parse.py:30-210` | – |
| Validasi preview/submit | B3.1–B3.5 | `…/budget/service.py:898-1036,1190-1371` | B3.a–B3.h |
| Hold guard | B3.6 | `…/budget/service.py:1067-1151`; `authorization/service.py:104-123` | B3.i–B3.j |
| Submission | B4 | `…/authorization/service.py:540-598`; `…/budget/service.py:1229-1371` | – |
| Import dispatcher | B5.1 | `…/budget/service.py:742-878,1039-1053` | B5.1.a, B3.e' |
| INSERT budgetitem L1/L2, budget | B5.2–B5.4 | `…/budget/service.py:448-536` | B5.2–B5.4 |
| Edit | B5.5 | `…/budget/service.py:541-630,1314-1336` | B5.5.a–f |
| Hapus | B5.6 | `…/budget/service.py:635-684,1374-1380` | B5.6.a–c |
| Revisi batch | B5.7 | `…/budget/service.py:689-737`; `router.py:200-222` | B5.7.a–b |
| Master item | B5.8 | `…/budget/service.py:1595-1656` | B5.8.a–c |
| Master periode | B5.9 | `…/budget/service.py:1686-1716` | B5.9.a–c |
| Registry dispatcher | B5.* | `…/authorization/service.py:60-67` | – |
| Seed `entity_config` | B4 | `infra/db/migrations/seed/seed-entity-config-budget.sql`, `seed-entity-config-budget-import.sql` | – |

## Catatan review

Verifikasi struktur dilakukan read-only ke DB dev `mziss_laz_dev` pada 2026-12-07 (`\d`, `pg_indexes`, `information_schema`, `pg_sequences`, `otorisasi.entity_config`). Tidak ada penulisan; jalur tulis **tidak dieksekusi** sehingga temuan #1 bersifat "terindikasi dari DDL & kode", belum dibuktikan lewat request nyata.

1. ⚠ **PK & kolom NOT NULL tanpa default, tetapi INSERT tidak mengisinya.** DB dev: `budget.budgetid`, `budgetitem.itemid`, `budgetitem.budgetitemname` (varchar(200)), `budgetperiod.periodid`, `budgetrevision.revisionid` bertipe `NOT NULL` **tanpa default**, tidak ada trigger (`information_schema.triggers` kosong untuk tabel-tabel ini), padahal sequence `transaction.seq_budget`, `seq_budgetitem`, `seq_budgetperiod`, `seq_budgetrevision` tersedia. Semua INSERT anggaran (`service.py:474,492,511,710,840,1599,1698,1707`) tidak menyertakan kolom-kolom itu dan tidak memakai `nextval(...)` (berbeda dengan Pemilik Anggaran yang memakai `nextval('transaction.seq_budgetowner')`, dok 12). DDL referensi `docs/reference/datadictionary/ddl_all_schema.sql:2390-2407` juga tanpa default. Konsekuensi yang terindikasi: dispatcher import/tambah, revisi, tambah item, dan tambah periode gagal `NotNullViolation` (dispatcher → submission kembali `PENDING` + `dispatch_error`). Perlu dikonfirmasi ke DB prod apakah default/trigger ada di sana.
2. ⚠ **`otorisasi.entity_config` DB dev belum memuat `budget`, `budget_update`, `budget_delete`, `budget_import`** (28 baris; hanya `bank`, `budget_owner`, `coa`, `kas`, dst.). `save_and_submit` memeriksa `get_entity_config` dan menjawab `400 "entity_type '…' tidak dikenal"` (`authorization/service.py:587-597`). Seed tersedia di `infra/db/migrations/seed/seed-entity-config-budget*.sql` (header seed menegaskan urutan: jalankan **setelah** kode baru). Status di prod tidak diperiksa.
3. ⚠ **Kontrak FE ↔ BE tidak cocok pada Item & Periode** (terbaca dari kode; belum dijalankan):
   - *Item list*: FE membaca `res.rows` + `res.pagination` dan kolom `item_name`, `item_level`, `parent_id`, `parent_name` (`BudgetItemView.vue:52-68,253-263`); BE mengembalikan `{data:[…]}` tanpa pagination dengan kolom `item_description`, `level`, `parent_item_id`, `parent_description` dan **mengabaikan** `page/limit/q` (`router.py:313-321`, `service.py:1555-1592`) → `res.pagination.total` melempar TypeError, layar menampilkan "Gagal memuat item anggaran".
   - *Item simpan*: FE mengirim `{item_code, item_name}`; model BE mewajibkan `item_description` (`schema.py:178-186`) → `422`.
   - *Periode list*: FE membaca `period_year`, `period_status` (`'O'`=Buka), `month_count`; BE mengirim `period_value`, `is_open` (`'T'/'F'`), `child_count` (`schema.py:188-192`).
   - *Periode simpan*: FE mengirim JSON `{period_year}`; BFF dan api-python meminta **query** `?year=` (`budget.py:170-180`, `router.py:383-391`) → `422` (parameter `year` hilang).
4. ⚠ **Revisi nominal inline tidak terjangkau dari UI.** `onAmountChange` hanya didefinisikan (`BudgetReviseListView.vue:240-244`), tidak dipakai di template; kolom Anggaran ditampilkan sebagai teks (`formatIdr`) sehingga `changedItems` selalu kosong dan tombol "Simpan Revisi" (`:460-462`) tidak pernah muncul. Endpoint `POST /revise` tetap aktif di BFF/BE.
5. ⚠ **Tambah anggaran tidak bisa untuk pemilik/tahun tanpa anggaran sebelumnya.** Dropdown Periode di layar Tambah memakai `GET /periods/{owner_id}` yang hanya mengembalikan tahun di mana pemilik **sudah punya** `budget` (`service.py:89-129`, `EXISTS … FROM transaction.budget`). Pemilik baru → daftar kosong (jalur alternatif: Import, yang memakai `/periods` semua tahun).
6. ⚠ **Ketergantungan menu pada lookup:** `owners`, `periods`, `periods/{owner}`, dan list `/` dijaga `finance.budget.inquiry` (`budget.py:46,56,66,211`), padahal dipakai halaman Import (`finance.budget.import`) dan Revisi (`finance.budget.revise`). Role yang hanya memegang menu import/revisi mendapat `403 MENU_DENIED` pada lookup.
7. ⚠ **Revisi batch tulis langsung tanpa maker-checker**, tanpa cek tahun terbuka (`isopen`), tanpa batas terhadap `realization`; Tambah/Edit/Hapus yang nominalnya sama lewat otorisasi. Perbedaan kontrol ini perlu dikonfirmasi sebagai keputusan desain. Hold hanya mencakup `budget_update`/`budget_delete` — `budget` (tambah) dan `budget_import` tidak ikut hold, sehingga dua submission tambah dengan kode sama bisa sama-sama `PENDING` (yang kedua baru gagal saat dispatch).
8. ⚠ **Hapus anggaran meninggalkan data yatim:** hanya `DELETE FROM transaction.budget` (induk + `parentbudgetid`); `budgetitem` grup `GRP_…` dan detail serta `budgetrevision` tidak dihapus (`service.py:678-684`). Edit memperbarui deskripsi grup (L1) — bila grup legacy dipakai bersama beberapa anggaran, semuanya ikut berubah; edit juga tidak mengubah `budgetitem.budgetitemcode` meski `budget.budgetcode` berubah.
9. ⚠ **Nominal disimpan sebagai `double precision`** (`budget.amount`, `realization`, `budgetrevision.amount`) dengan `float(Decimal)` (`service.py:524,595,718,853`) — rawan pembulatan biner untuk 2 desimal; saat dibaca kembali `Decimal(str(float))`.
10. ⚠ **Dispatcher import tidak memvalidasi ulang tahun terbuka** (`import_budgets` tidak memanggil `_validate_period`), berbeda dengan `create_from_payload` yang memanggil `_validate_new`. Tahun ditutup di antara submit dan approve tetap terisi. Pemeriksaan duplikat kode memakai pola check-then-insert tanpa lock dan tanpa unique index `(periodid, ownerid, branchcode, budgetcode)` (`pg_indexes`: hanya `pk_budget`, `pk_budgetitem`).
11. ⚠ **Batas `limit` tidak konsisten:** BFF menerima `limit` hingga 500 (`budget.py:215`) dan api-python mengizinkan 500 (`router.py:90`), tetapi `list_budgets` memaksa `limit = min(100, limit)` (`service.py:143`) sehingga `total_pages` dihitung dengan batas 100 walau klien meminta lebih.
12. ⚠ **Pengecekan realisasi saat hapus:** `_has_realization` memakai `budgettransaction` (tabel nyata; README §7 menyebut `transactionbudget`) dan `realization ≠ 0`; transaksi yang sudah dibatalkan tidak dibedakan. `payload.amount` untuk `budget_delete` diambil dari DB oleh server (aman terhadap manipulasi klien).
13. ⚠ Tanpa kolom audit pada tabel anggaran (`budget`/`budgetitem` tidak punya `userid/tgl ubah`); jejak hanya di `otorisasi.submission`/`approval_log` dan `budgetrevision.userid` (varchar(20)) untuk revisi.
