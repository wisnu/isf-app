# TSD Finance — Penerimaan Amil (amil_income · CI)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Finance · [README](README.md) |
| Fungsi | Penerimaan Amil — pencatatan penerimaan dana amil (pendapatan akun 430xxx) ke rekening kas/bank amil, lewat maker-checker |
| Portal | Zakat (`mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.transactions.amil_income` (aksi: `view` untuk GET, `tambah` untuk POST — turunan HTTP method, `bff-api/app/services/auth.py:106-119`) |
| entity_type | `amil_income` (module `keuangan`, `level_required=1`, menu otorisasi `finance.monitoring.authorization`) — seed `infra/db/migrations/seed/seed-entity-config-amil-income.sql` |
| Kode transaksi | `CI` (`transaction.transactiontype`: `vouchercode='KM'`, `jenis_limit='O'` — dicek read-only di DB dev) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/amil-income/AmilIncomeCreateView.vue`, `AmilIncomeListView.vue`; `routes.ts:267-277`; `menu.ts:68` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:206-357` (`amil_income_router`) |
| File acuan api-python | `api-python/app/modules/finance/transaction/amil_income/{router,schema,service}.py`; otorisasi: `finance/monitoring/authorization/service.py` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Mesin otorisasi (submission, approve, dispatcher, sweeper) **tidak diulang** di sini → lihat [00-authorization.md](00-authorization.md) ([#cell-b3 save-and-submit](00-authorization.md#cell-b3), [#cell-b5 approve](00-authorization.md#cell-b5), [#cell-b6 dispatch](00-authorization.md#cell-b6)).

**Ringkasan.** Operator ACC mengisi header (tanggal, jenis pembayaran, rekening tujuan amil, referensi, keterangan) dan ≥ 1 baris akun pendapatan amil (430xxx) + jumlah, lalu *Simpan & Submit*. BFF mengunci cabang & identitas inputer dari session lalu meneruskan ke api-python, yang **hanya** membuat baris `otorisasi.submission` (payload JSON) — tabel transaksi belum disentuh. Bila total ≤ limit user untuk kode `CI` → auto-AUTHORIZED saat itu juga; selain itu `PENDING` menunggu supervisor. Saat dispatcher `create_from_payload` berjalan (satu transaksi DB) terbentuk: 1 `transaction` (CI), 1 `journalblock`, 1 `journal`, `transactionitem` per baris pendapatan (kredit, tipe `G`) + 1 `transactionitem` rekening tujuan (debit, tipe `A`) + `accounttransactionitem`, `UPDATE financialaccount.balance`, `journalitem` per leg, dan 1 `transhistoryofchanges`. Ada leg opsional "rekening sumber" (C20) per baris yang **tidak dapat diisi dari UI** saat ini.

---

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1(["/finance/transactions/amil-income<br/>List + detail [A5]"])
        F2(["/finance/transactions/amil-income/create<br/>Form header + grid [A2]"])
        F3["Lookup: kas-account, gl-account, branches [A3]"]
        F4["submitForm() → POST save-and-submit [A4]"]
    end
    subgraph BFF["BFF · bff-api (transaction.py)"]
        B1["require_menu('finance.transactions.amil_income')<br/>resolve_branch · session_json(force_branch) [B1]"]
    end
    subgraph API["api-python"]
        B2["AmilIncomeCreate (pydantic) [B2]"]
        B3["otorisasi.save_and_submit('amil_income') [B4]"]
        B4{"total ≤ limit(CI)?"}
        D["create_from_payload() [B5.1–B5.7]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T0[("otorisasi.submission / approval_log")]
        T1[("transaction.transaction")]
        T2[("journalblock · journal · journalitem")]
        T3[("transactionitem · accounttransactionitem")]
        T4[("financialaccount (UPDATE balance)")]
        T5[("transhistoryofchanges")]
    end
    F2 --> F3 --> F4 --> B1 --> B2 --> B3 --> T0
    B3 --> B4
    subgraph P1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        B4 -- "Tidak (PENDING)" --> Q(["Antrian Otorisasi — 00-authorization"])
    end
    subgraph P2["② SESUDAH APPROVE / AUTO — satu conn.transaction()"]
        D --> T1 --> T2 --> T3 --> T4 --> T5
    end
    B4 -- "Ya (auto)" --> D
    Q -- "Approve → PROCESSING → BackgroundTask" --> D
    D -. "gagal" .-> E(["PENDING + dispatch_error / DRAFT (auto-path)"])
    F1 -. "GET list/detail [B7]" .-> T1
```

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen form | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE → SIMPAN | A2/A3 | B1 |
| [A5](#cell-a5) | List, filter & detail | FE | A1 | B7 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN / DISPATCH | B2 | B4 |
| [B4](#cell-b4) | Simpan submission & keputusan limit | SIMPAN | B3 | B5 (auto) / Otorisasi |
| [B5.1](#cell-b5-1) | Persiapan: resolve rekening, nomor | DISPATCH | B4 / approve | B5.2 |
| [B5.2](#cell-b5-2) | `transaction.transaction` | DISPATCH | B5.1 | B5.3 |
| [B5.3](#cell-b5-3) | `journalblock` + `journal` | DISPATCH | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | Item pendapatan (`transactionitem` G + `journalitem`) | DISPATCH | B5.3 | B5.5 / B5.6 |
| [B5.5](#cell-b5-5) | Leg sumber C20 (opsional) | DISPATCH | B5.4 | B5.6 |
| [B5.6](#cell-b5-6) | Leg tujuan (`transactionitem` A + `accounttransactionitem` + saldo + `journalitem`) | DISPATCH | B5.4/5 | B5.7 |
| [B5.7](#cell-b5-7) | `transhistoryofchanges` | DISPATCH | B5.6 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |
| [B7](#cell-b7) | Endpoint baca (list, detail, lookup, next-number) | Referensi | A3, A5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2), [A5](#cell-a5)

| Path | Route name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/finance/transactions/amil-income` | `finance-transactions-amil-income` | `AmilIncomeListView.vue` | `finance.transactions.amil_income` |
| `/finance/transactions/amil-income/create` | `finance-transactions-amil-income-create` | `AmilIncomeCreateView.vue` | `finance.transactions.amil_income` |

Rujukan: `web-vue/src/modules/finance/routes.ts:267-277`; key terdaftar di `shared/constants/menu-keys.ts:46`; sidebar `modules/finance/menu.ts:68`.

```python
# guards.ts:25-28 (beforeEach)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})
# Tidak ada v-if per aksi (tambah/edit/hapus) di kedua view — tombol "Tambah Penerimaan Amil" selalu tampil.
# Penegakan aksi hanya di BFF: GET→'view', POST→'tambah' (lihat B1).
```

| Aksi | Ada? | Catatan |
|---|---|---|
| Create | Ya | `Simpan & Submit` (A4) |
| Edit / Delete | **Tidak** | BFF & api-python tidak punya PUT/DELETE; koreksi lewat Otorisasi (REJECTED → revisi, lihat [00](00-authorization.md)) |
| Cetak / export | Tidak ada | – |

Seed menu & role: `infra/db/migrations/seed/seed-menu-amil-income.sql` (role `ACC` di baris 28).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen form

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Layout dua kolom: kiri kartu **Header Penerimaan Amil** + **Ringkasan** (Total = Σ `amount`), kanan tabel **Detail Penerimaan** (`AmilIncomeCreateView.vue`).

**Header**

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Cabang (hanya `branch_access='all'`) | `formBranch` (default `primary_branch`) | string | Ya (tampil bila boleh pilih) | kosong → kembali ke `primaryBranch` (watch, :102-106); ganti cabang mereset rekening & akun baris (:107-120) | `BranchSelect` (endpoint `/amil-income/lookup/branches`) |
| Tanggal Transaksi | `formDate` (default `todayIso()`) | ISO `YYYY-MM-DD` | Ya | `!formDate` → "Tanggal transaksi wajib diisi" | `DateField` |
| Jenis Pembayaran | `formPaymentType` (`'B'` default) | `'B'\|'C'\|'K'` | – | – | `Select` (Bank / Kas Cabang / Kas Kecil) |
| Rekening Tujuan | `bankAccountSelectedValue` → `formBankAccountNo` | string | Ya | `!formBankAccountNo` → "Rekening tujuan wajib dipilih" | `SearchSelect` |
| No. Referensi | `formReferenceNo` | string | Tidak | trim | `Input` |
| Penerima | `formPaidTo` (default `auth.user.username`) | string | Tidak | trim | `Input` |
| Dari Pihak | `formReceivedFrom` | string | Tidak | trim | `Input` |
| Keterangan | `formDescription` | string | Tidak | trim | `<textarea>` |
| Kurs | *(tidak ada input)* — payload `rate: 1.0` hard-coded (:226) | – | – | – | – |

**Grid item** (`formItems`, min 1 baris, tombol hapus hanya bila > 1 baris)

| Kolom | Field | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Akun Pendapatan (430xxx) | `account_code` (+`account_name` terisi saat pilih) | string | Ya | `!item.account_code` → "Baris N: Akun pendapatan wajib dipilih" | `<input>` pencarian + daftar hasil (bukan `SearchSelect`) |
| Deskripsi | `description` | string | Tidak | – | `Input` |
| Jumlah | `amount` | number\|null | Ya | `!amount \|\| amount <= 0` → "Baris N: Jumlah harus lebih dari 0" | `AmountInput` |
| *(tidak ada kolomnya)* | `cash_account_no`, `fund_account_no` | string `''` | – | – | **Tidak ada input** — selalu dikirim `''` (:11-18, :174-176, :232-233) |

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF (via `api.get`) | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` + setelah ganti cabang | `GET /api/finance/transaction/amil-income/lookup/kas-account?search=&branch_code=<cabang>` | Opsi `Rekening Tujuan` (`account_no  account_name`). Param `search` kosong dan **diabaikan** backend; `payment_type` tidak dikirim | `AmilIncomeCreateView.vue:127-139, 253-255` |
| Mengetik di kolom akun (watch `glAccountSearchInput`, tanpa debounce; kosong → tidak memanggil) | `GET …/lookup/gl-account?search=<teks>&branch_code=<cabang>` | Hasil pencarian akun pendapatan (`account_code`, `account_name`) | `:141-162` |
| Render `BranchSelect` (hanya all-access) | `GET …/lookup/branches` | Daftar cabang aktif (single-branch difilter ke `primary_branch` di BFF) | `transaction.py:232-245` |

`next-number` ada di BFF/api-python tetapi **tidak dipanggil** FE (lihat [B7](#cell-b7)). Error lookup → `toast.error('Gagal memuat daftar rekening kas')` / `'Gagal mencari akun pendapatan'`.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: SIMPAN · Dari: [A2](#cell-a2)/[A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
# AmilIncomeCreateView.vue:185-251 submitForm()
formError = None
if not formDate:                       tolak("Tanggal transaksi wajib diisi")
if not formBankAccountNo:              tolak("Rekening tujuan wajib dipilih")
if len(formItems) == 0:                tolak("Minimal 1 detail penerimaan")
for i, item in enumerate(formItems):
    if not item.account_code:          tolak(f"Baris {i+1}: Akun pendapatan wajib dipilih")
    if not item.amount or item.amount <= 0: tolak(f"Baris {i+1}: Jumlah harus lebih dari 0")
saving = True                          # tombol disabled
try:
    res = api.post('/api/finance/transaction/amil-income/save-and-submit', payload)
    toast.success(f"Penerimaan Amil {res.transaction_no} berhasil disubmit untuk otorisasi")   # ⚠ lihat Catatan #1
    router.push('finance-transactions-amil-income')
except e:
    formError = toast.error(e.message or 'Gagal menyimpan penerimaan amil')
finally:
    saving = False
```

Contoh payload yang dikirim FE (2 baris):

```json
{
  "actual_date": "2026-12-07",
  "branch_code": "001",
  "payment_type": "B",
  "bank_account_no": "1100010001",
  "reference_no": "TRF-0099",
  "paid_to": "RAIS",
  "received_from": "PT Contoh",
  "description": "Penerimaan amil Des-2026",
  "rate": 1.0,
  "items": [
    {"account_code": "430101", "account_name": "PENERIMAAN AMIL ZAKAT", "amount": 1500000, "description": "", "cash_account_no": "", "fund_account_no": ""},
    {"account_code": "430201", "account_name": "PENERIMAAN AMIL INFAQ", "amount": 500000, "description": "bagi hasil", "cash_account_no": "", "fund_account_no": ""}
  ]
}
```

> Nilai kode akun/rekening di atas ilustrasi; nama field sesuai kode. `branch_code` hanya dikirim bila `formBranch` terisi; BFF menimpanya ([B1](#cell-b1)).

Penanganan error (via `shared/api/client.ts`): 401 `UNAUTHORIZED` → handler global (redirect login); 403 `MENU_DENIED` / `BRANCH_DENIED` → pesan dari BFF tampil di `Alert` + toast; 422/400 → `message` dari respons; tidak ada penanganan khusus 409. Tidak ada `alert()/confirm()/console.log`.

---

<a id="cell-a5"></a>
### Cell A5 · List, filter & detail

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B7](#cell-b7)

`AmilIncomeListView.vue`: toolbar `DateField` Dari/Sampai (default hari ini) + tombol *Tampilkan*; baris "Showing X–Y of Z records" + `TablePagination` (di atas tabel, `pageSize=25`, tampil bila `totalPages > 1`); kolom No. Transaksi, Tanggal (`dmy()`), Rekening, Total, Status (`StatusBadge`), Aksi (mata).

```python
# onMounted(load) — list dimuat otomatis saat mount (:116)
GET /api/finance/transaction/amil-income/?page=&limit=25&date_from=&date_to=     # :76-100
rows = res.rows; total = res.pagination.total; total_pages = res.pagination.total_pages
# klik baris / ikon mata:
GET /api/finance/transaction/amil-income/{id}  → res.items  → modal "Detail Penerimaan Amil"   # :102-114
```

Detail modal menampilkan item tipe `G` saja (akun, deskripsi, jumlah); leg kas/bank internal tidak ditampilkan.

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Router `amil_income_router`, prefix `/api/finance/transaction/amil-income`, `_MENU='finance.transactions.amil_income'`, target api-python `_AMIL_INCOME_BASE='/api/finance/transaction/amil-income'` (`transaction.py:216-221`).

| Method + path BFF | Dependency | Cabang | Diteruskan ke api-python | Baris |
|---|---|---|---|---|
| `GET /` | `require_menu(_MENU)` → `view` | single → `branch_code=primary_branch`; all-access → **tanpa filter** (semua cabang) | `GET /` + page, limit, date_from, date_to | 248-267 |
| `GET /lookup/kas-account` | idem | `resolve_branch(request, branch_code)` — single: selain primary → 403 `BRANCH_DENIED`; all: diminta → primary → `'001'` | `GET /lookup/kas-account` | 270-285 |
| `GET /lookup/gl-account` | idem | `resolve_branch` | `GET /lookup/gl-account` | 288-303 |
| `GET /lookup/branches` | idem | single → hanya `primary_branch` | `GET /api/finance/master/bank/lookup/branches` | 306-312, 232-245 |
| `GET /next-number` | idem | `resolve_branch` | `GET /next-number` | 315-330 |
| `GET /{transaction_id}` | idem | `branch_scope(request)` → `scope_branch` (single) | `GET /{id}` | 333-343 |
| `POST /save-and-submit` | `require_menu(_MENU)` → `tambah` | `session_json(request, identity=('inputer_id',), force_branch=True)` | `POST /save-and-submit` (`internal_client(timeout=30.0)`, header `X-Internal-Token`) | 346-356 |

```python
# POST /save-and-submit (transaction.py:346-356) + session_ctx.apply_session (session_ctx.py:82-109)
user_id = session['user_id']                       # 401 UNAUTHORIZED bila kosong
body = await request.json()                        # 422 VALIDATION_ERROR "Body JSON tidak valid" bila bukan JSON
for key in IDENTITY_FIELDS: if key in body: body[key] = user_id   # menimpa field identitas dari client
body['inputer_id']  = user_id                      # SELALU di-set (identity=('inputer_id',))
body['branch_code'] = resolve_branch(request, body.get('branch_code'))   # force_branch=True
    # single: = primary_branch (cabang lain → 403 BRANCH_DENIED); all: diminta → primary → '001'
resp = POST api-python /api/finance/transaction/amil-income/save-and-submit  json=body
return JSONResponse(status_code=resp.status_code, content=resp.json())   # respons api-python diteruskan apa adanya
```

Field yang di-inject/ditimpa BFF: `inputer_id` (= user session), `branch_code` (= hasil `resolve_branch`). `paid_to`/`received_from` **tidak** ditimpa (nilai dari client).

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Rujukan: `api-python/app/modules/finance/transaction/amil_income/schema.py:8-77`.

`AmilIncomeCreate` (body):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | str | Ya | – | – (tidak divalidasi format di pydantic; `date.fromisoformat` baru di dispatcher) |
| `payment_type` | str | Ya | – | `upper()` ∈ {`K`,`C`,`B`} else `ValueError("payment_type harus 'K' (Kas Kecil), 'C' (Kas Cabang), atau 'B' (Bank)")` |
| `cash_type` | str? | Tidak | `None` | – (tidak dipakai dispatcher) |
| `bank_account_no` | str? | **Tidak** | `None` | – (dicek di dispatcher) |
| `reference_no` / `description` / `paid_to` / `received_from` | str? | Tidak | `None` | – |
| `rate` | float | Tidak | `1.0` | `> 0` else `'rate harus lebih dari 0'` |
| `items` | list[`AmilIncomeItemCreate`] | Ya | – | `len ≥ 1` else `'Minimal 1 item GL account wajib'` |
| `inputer_id`, `branch_code` | str | – | `''` | diinjeksi BFF |

`AmilIncomeItemCreate`:

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `account_code` | str | Ya | – | – (boleh `''`) |
| `account_name` | str | Ya | – | – |
| `amount` | float | Ya | – | `Field(gt=0)` + `'amount harus lebih dari 0'` |
| `currency_code` | str | Tidak | `'IDR'` | – |
| `rate` | float | Tidak | `1.0` | `> 0` |
| `ekuivalen_amount` | float? | Tidak | `None` | – (tidak dipakai; dihitung ulang `amount*rate`) |
| `description` | str? | Tidak | `None` | – |
| `cash_account_no`, `cash_account_name`, `fund_account_no`, `fund_product_code`, `fund_product_name` | str? | Tidak | `None` | – (leg C20 bila `cash_account_no` terisi) |
| `budget_id`, `budget_code`, `budget_owner` | int?/str? | Tidak | `None` | – (tidak dipakai di CI) |

Kegagalan validasi pydantic → HTTP 422 (format default FastAPI `{"detail":[…]}`; tidak ada handler khusus `RequestValidationError` di `main.py:157-180` ⚠ — BFF meneruskan apa adanya, FE menampilkan `message` generik).

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN (pydantic) + DISPATCH (service) · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.create_amil_income (router.py:98-124)
payload = body.model_dump()
user_id = require_actor(payload.pop('inputer_id',''), 'inputer_id')   # kosong → MissingIdentityError → 400 VALIDATION_ERROR
branch_code = payload.pop('branch_code','') or '001'                 # fallback '001'

# otorisasi.save_and_submit (service.py:587-599)
config = sql("SELECT ... FROM otorisasi.entity_config WHERE entity_type='amil_income'")
if not config: tolak(400, "entity_type 'amil_income' tidak dikenal")
# → validasi bisnis TIDAK dilakukan di sini; hanya di dispatcher (di bawah)

# amil_income.service.create_from_payload (service.py:181-194) — dijalankan saat DISPATCH
actual_date = date.fromisoformat(payload['actual_date'])             # ValueError bila format salah / key hilang (KeyError)
if not items:                       raise ValueError('Minimal 1 item GL account wajib')
if not dest_account_no:             raise ValueError('Rekening kas/bank tujuan (bank_account_no) wajib diisi')
# ValueError → handler api-python: 400 VALIDATION_ERROR (main.py:178-180) pada jalur auto-AUTHORIZED;
# pada jalur approve → submission kembali PENDING + dispatch_error (lihat B6)
```

SQL lookup yang dipakai validasi/resolusi:

```sql
-- B3.a  Konfigurasi entity (otorisasi.repo.get_entity_config) — lihat 00-authorization.md
-- B3.b  Limit user (otorisasi/repo.py:217-231) — dipakai B4
SELECT lt.nilai_limit
FROM enterprise.limittransaksi lt
JOIN transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE lt.id_user = UPPER($1) AND tt.transactioncode = $2   -- $1 = user_id, $2 = 'CI'
LIMIT 1;
```

> Tidak ada validasi server-side bahwa: `account_code` ada di COA / berawalan `43` / `account_type='I'`; `bank_account_no` ada di `cashaccount`, `isamilaccount='T'`, atau sekabupaten cabang; tanggal tidak di periode tertutup. Semua itu hanya dibatasi oleh daftar lookup di FE. Lihat Catatan review.

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1) (auto) atau Otorisasi → [00 #cell-b5](00-authorization.md#cell-b5)

Mekanisme umum: [00 #cell-b3](00-authorization.md#cell-b3). Spesifik `amil_income`:

| Aspek | Nilai | Rujukan |
|---|---|---|
| `entity_type` / `module` | `'amil_income'` / `'keuangan'` | `router.py:110-116` |
| Kode limit | `ENTITY_TRANSACTION_CODE['amil_income']='CI'` | `authorization/service.py:440` |
| Total untuk limit | `ENTITY_AMOUNT_EXTRACTOR['amil_income']=_sum_items_amount` → Σ `items[*].amount` (tidak dikali `rate`); `None` bila ada item tanpa/NaN/negatif → fail-closed | `service.py:502`, `:444-458` |
| Hold/duplicate guard | **Tidak ada** (`amil_income` ∉ `_HOLD_GUARD_PROVIDERS`) | `service.py:105-123` |
| Dispatcher | `register_dispatcher('amil_income', amil_income_service.create_from_payload)` | `service.py:55-56` |
| `user_id` ke dispatcher | `submitted_by` (inputer) — bukan approver; `branch_code` = cabang submission | `service.py:323-327`, `:562-564` |

```python
nilai_limit = get_user_limit('CI')                      # 0.0 bila belum diset
sub_id = INSERT otorisasi.submission(entity_type='amil_income', payload, submitted_by=user_id, branch_code)
total = sum(items.amount)
if nilai_limit > 0 and 0 < total <= nilai_limit:         # entity tidak hold-guarded
    claim DRAFT→PROCESSING; create_from_payload(payload, user_id, branch_code)   # → B5.x
    insert_approval_log(sub_id, 0, 'SYSTEM_AUTO', 'APPROVED', 'Dalam limit')
    → status AUTHORIZED, transaction_id = hasil dispatcher
else:
    submit_submission(sub_id)  → status PENDING          # menunggu supervisor
```

> Output: 1 baris `otorisasi.submission` (+ 1 baris `approval_log` bila auto). Tabel transaksi **belum** terbentuk pada jalur PENDING.

Respons (`router.py:117-124`):

```json
{"data": {"submission_id": 123, "status": "PENDING", "transaction_id": null,
          "message": "Transaksi disimpan dan menunggu persetujuan", "entity_type": "amil_income"},
 "meta": {"request_id": "…"}}
```

---

<a id="cell-b5-1"></a>
### Cell B5.1 · Persiapan: resolve rekening & nomor

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4)/approve ([00 #cell-b6](00-authorization.md#cell-b6)) · Lanjut: [B5.2](#cell-b5-2)

Seluruh B5.x berjalan di dalam **satu** `async with conn.transaction():` (`service.py:201-202`) pada satu koneksi; exception ⇒ rollback penuh (tidak ada baris transaksi yang tertinggal).

```python
actual_date   = date.fromisoformat(payload['actual_date'])
payment_type  = (payload.get('payment_type') or 'B').upper()          # 'K'|'C'|'B'
paid_to       = payload.get('paid_to') or user_id.upper()
received_from = payload.get('received_from') or ''
dest_account_no = payload.get('bank_account_no') or ''
rate          = float(payload.get('rate', 1.0) or 1.0)
channel_code  = 'P' if payment_type == 'K' else 'R'                   # C dan B sama-sama 'R'
total_amount  = sum(float(i.get('amount', 0)) for i in items)

dest = sql("B5.1.a", dest_account_no)       # gl_code, account_name, currency_code, cash_code
dest_gl, currency = dest.gl_code, dest.currency_code or 'IDR'
cash_code = dest.cash_code or dest_account_no
voucher_code = sql("B5.1.b") or 'KM'
seq  = nextval('transaction.seq_transactionnumber')                    # 1
transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{seq:07d}"      # year = actual_date.year
jseq = nextval('transaction.seq_transactionnumber')                    # 2 (sequence SAMA dipakai untuk nomor jurnal)
journal_no = f"CI001.{year}.{actual_date.month:02d}.{jseq:07d}"
```

```sql
-- B5.1.a  _resolve_account (service.py:149-167)  -- $1 = payload.bank_account_no
SELECT COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, '') AS gl_code,
       COALESCE(fa.accountname, '')   AS account_name,
       COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
       COALESCE(NULLIF(ca.cashcode, ''), '') AS cash_code
FROM transaction.cashaccount ca
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;
-- tidak ketemu → dict default {gl_code:'', account_name:'', currency_code:'IDR', cash_code:''} (tanpa error) ⚠

-- B5.1.b  voucher
SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CI';   -- 'KM'
```

| Nilai | Ekspresi | Asal |
|---|---|---|
| `transaction_no` | `KM-<tahun actual_date>-<branch_code>-<cash_code>-<seq 7 digit>` | `vouchercode` + `branch_code` (submission) + `cashaccount.cashcode` (fallback `accountno`) + `seq_transactionnumber` |
| `journal_no` | `CI001.<tahun>.<bulan 2 digit>.<jseq 7 digit>` | `actual_date` + `seq_transactionnumber` (nextval kedua) |
| `transaction_id` | `nextval('transaction.seq_transaction')` (B5.2) | sequence |

Sequence yang terpakai per dispatch: `seq_transactionnumber` ×2, `seq_transaction` ×1, `seq_journalblock` ×1, `seq_transactionitem` ×(n + s + 1), `seq_transhistoryofchanges` ×1 (n = jumlah item, s = jumlah leg sumber). Sequence tidak di-rollback bila transaksi gagal → nomor bisa loncat.

---

<a id="cell-b5-2"></a>
### Cell B5.2 · Header `transaction.transaction`

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
transaction_id = nextval('transaction.seq_transaction')
sql("B5.2", ...)       # authstatus langsung 'T' (karena otorisasi sudah dilakukan di mesin submission)
```

```sql
-- B5.2  (service.py:218-230)
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno, channelaccountno, paidto, receivedfrom, rate)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CI',$8,$9,'T','F',$10,$11,$12,$13,$14,$15,$16,$17);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `$1` | `nextval('transaction.seq_transaction')` |
| `transactiondate`, `transactiontime` | `$2`,`$3` = `now_naive` | `datetime.now(timezone.utc)` tanpa tz (**UTC**, bukan WIB) |
| `actualdate` | `$4` | `payload.actual_date` |
| `referenceno` | `$5` | `payload.reference_no` ('' bila kosong) |
| `description` | `$6` | `payload.description` |
| `inputer` | `$7` | `user_id.upper()` (= `submitted_by`) |
| `transactioncode` | `'CI'` | konstanta |
| `channelcode` | `$8` | `'P'` bila `payment_type='K'`, selain itu `'R'` |
| `branchcode` | `$9` | `branch_code` submission |
| `authstatus` | `'T'` | konstanta |
| `isposted` | `'F'` | konstanta ⚠ (jurnal `is_posted='T'`; lihat Catatan) |
| `journalno` | `$10` | `journal_no` (B5.1) |
| `amount` | `$11` | Σ `items.amount` (tidak dikali rate) |
| `currencycode` | `$12` | `cashaccount/financialaccount` tujuan (`dest.currency_code`) |
| `transactionno` | `$13` | B5.1 |
| `channelaccountno` | `$14` | `payload.bank_account_no` |
| `paidto` | `$15` | `payload.paid_to` atau `user_id.upper()` |
| `receivedfrom` | `$16` | `payload.received_from` |
| `rate` | `$17` | `payload.rate` (FE selalu 1.0) |
| `authuser`, `authdate` | *tidak diisi (NULL)* | – (approver hanya tercatat di `otorisasi.approval_log`) |

> Output: 1 baris `transaction.transaction` (`transactioncode='CI'`).

---

<a id="cell-b5-3"></a>
### Cell B5.3 · `journalblock` + `journal`

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```sql
-- B5.3.a  (service.py:233-239)  $1 = nextval('transaction.seq_journalblock'), $2 = transaction_id, $3 = journal_no
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','CI');

-- B5.3.b  (service.py:240-249)
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting,
  transaction_date, description, userid_create, userid_posting,
  is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'CI',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,$7);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.class_id` / `subsystemcode` / `transaction_tag` | `'Transaction'` / `'CORE'` / `'CI'` | konstanta |
| `journalblock.key_id` | `transaction_id` | B5.2 |
| `journal.journal_type` | `'CI'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `$2` | `payload.actual_date` (`$2` dipakai 3×) |
| `journal.description` | `$3` | `payload.description` |
| `journal.userid_create`, `userid_posting` | `$4` | `user_id.upper()` |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `$5` | `branch_code` |
| `journal.source_app`, `source_app_class` | `'CORE'`, `'Transaction'` | konstanta |
| `journal.source_app_ref` | `$6` | `str(transaction_id)` |
| `journal.lastitemno` | `$7` | `len(items) + 1` ⚠ (tidak menghitung leg sumber) |

---

<a id="cell-b5-4"></a>
### Cell B5.4 · Item pendapatan (kredit): `transactionitem` tipe `G` + `journalitem`

> 🧭 Tahap: DISPATCH · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5) (bila `cash_account_no`) → [B5.6](#cell-b5-6)

Helper jurnal (`service.py:253-264`) — dipanggil untuk setiap leg, penomoran `jline` naik 1 dari 1 secara global di transaksi:

```sql
-- J  _journal_item  (service.py:257-263)  $1=journal_no, $2=jline, $3=fl_account, $4=debit, $5=credit, $6=desc,
--                                          $7=branch_code, $8=user_id.upper(), $9=block_id, $10=item_id
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
  description, branch_code, valuta_code, journalitemtype,
  userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,'IDR','V',$8,$9,'TransactionItem',$10);
```

```python
for item in items:                                    # urutan sesuai payload
    amount = float(item.amount); item_rate = float(item.rate or 1.0)
    account_code = item.account_code; account_name = item.account_name or ''
    item_desc = item.description or description       # fallback ke keterangan header
    item_currency = item.currency_code or 'IDR'
    gl_item_id = nextval('transaction.seq_transactionitem')
    sql("B5.4.a")                                       # transactionitem G, mutationtype 'C'
    _journal_item(account_code, debit=0.0, credit=amount, desc=item_desc, item_id=gl_item_id)   # KREDIT akun pendapatan
    if item.cash_account_no:  → B5.5
```

```sql
-- B5.4.a  (service.py:276-286)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode,
  parameterjournalid, glnumber, glname)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'G',$8,$9,$10,$9,'10',$9,$10);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionitemid` | `$1` | `nextval('transaction.seq_transactionitem')` |
| `transactionid` / `branchcode` | `$2` / `$3` | B5.2 / `branch_code` |
| `currencycode` | `$4` | `item.currency_code` (default `'IDR'`) |
| `mutationtype` | `'C'` | konstanta (kredit pendapatan) |
| `amount` / `rate` | `$5` / `$6` | `item.amount` / `item.rate` (default 1.0) |
| `ekuivalenamount` | `$7` | `amount * item_rate` (bukan `item.ekuivalen_amount`) |
| `transactionitemtype` | `'G'` | konstanta (GL) |
| `description` | `$8` | `item.description` atau header description |
| `refaccountno`, `accountcode`, `glnumber` | `$9` (3×) | `item.account_code` |
| `refaccountname`, `glname` | `$10` (2×) | `item.account_name` |
| `parameterjournalid` | `'10'` | konstanta |
| `journalitem` | `fl_account=account_code, amount_debit=0, amount_credit=amount` | `valuta_code='IDR'`, `journalitemtype='V'`, `source_key_id=gl_item_id` |

Tidak ada `accounttransactionitem` untuk tipe `G`.

---

<a id="cell-b5-5"></a>
### Cell B5.5 · Leg sumber C20 (opsional per item): `transactionitem` A + `accounttransactionitem` + saldo + `journalitem`

> 🧭 Tahap: DISPATCH · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

Aktif hanya bila `item.cash_account_no` tidak kosong. **FE tidak mengirim nilai ini** (selalu `''`), sehingga cell ini hanya terjadi bila API dipanggil langsung / klien lain.

```python
source_no = item.get('cash_account_no') or ''
if source_no:
    src = sql("B5.1.a", source_no)                       # _resolve_account(sumber)
    fund_account_no = item.fund_account_no or ''
    src_item_id = nextval('transaction.seq_transactionitem')
    sql("B5.5.a"); sql("B5.5.b"); sql("B5.5.c")
    _journal_item(src.gl_code, debit=0.0, credit=amount, desc=item_desc, item_id=src_item_id)   # KREDIT akun sumber
```

```sql
-- B5.5.a  (service.py:296-304)  $11 = src.gl_code, $9 = source_no, $10 = src.account_name
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,'C20');

-- B5.5.b  (service.py:306-310)  $2 = source_no, $3 = item.fund_account_no
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance, fundaccountno)
VALUES ($1, $2, 'A', 0, 'T', $3);

-- B5.5.c  (service.py:313-316)  saldo sumber berkurang  ($1 = amount, $2 = source_no)
UPDATE transaction.financialaccount SET balance = balance - $1 WHERE accountno = $2;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.mutationtype` / `transactionitemtype` / `parameterjournalid` | `'C'` / `'A'` / `'C20'` | konstanta |
| `transactionitem.refaccountno` / `refaccountname` / `accountcode` | `source_no` / `src.account_name` / `src.gl_code` | `item.cash_account_no` + lookup B5.1.a |
| `transactionitem.amount`, `rate`, `ekuivalenamount`, `currencycode`, `description` | sama dengan item pendapatan | item |
| `accounttransactionitem.accountno` | `source_no` | `item.cash_account_no` |
| `accounttransactionitem.accounttitype` / `fundentity` / `isupdatebalance` | `'A'` / `0` / `'T'` | konstanta |
| `accounttransactionitem.fundaccountno` | `$3` | `item.fund_account_no` ('' bila kosong) |
| `financialaccount.balance` | `balance - amount` | relatif (atomik di baris itu) |

> ⚠ Jurnal tidak seimbang bila leg ini aktif — lihat Catatan #2.

---

<a id="cell-b5-6"></a>
### Cell B5.6 · Leg tujuan (debit total): `transactionitem` A + `accounttransactionitem` + saldo + `journalitem`

> 🧭 Tahap: DISPATCH · Dari: [B5.4](#cell-b5-4)/[B5.5](#cell-b5-5) · Lanjut: [B5.7](#cell-b5-7)

```python
dest_item_id = nextval('transaction.seq_transactionitem')
sql("B5.6.a")                       # transactionitem A, mutationtype 'D', amount = total_amount
sql("B5.6.b")                       # accounttransactionitem
sql("B5.6.c")                       # saldo tujuan +total
_journal_item(dest_gl, debit=total_amount, credit=0.0, desc=description, item_id=dest_item_id)   # DEBIT kas/bank amil
```

```sql
-- B5.6.a  (service.py:322-330)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'A',$8,$9,$10,$11,'10');

-- B5.6.b  (service.py:332-335)  $2 = dest_account_no
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');

-- B5.6.c  (service.py:338-341)  $1 = total_amount, $2 = dest_account_no
UPDATE transaction.financialaccount SET balance = balance + $1 WHERE accountno = $2;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.currencycode` | `$4` | `dest.currency_code` (bukan currency item) |
| `transactionitem.mutationtype` / `transactionitemtype` / `parameterjournalid` | `'D'` / `'A'` / `'10'` | konstanta |
| `transactionitem.amount` | `$5` | `total_amount` = Σ item.amount |
| `transactionitem.rate` / `ekuivalenamount` | `$6` / `$7` | header `rate` / `total_amount * rate` |
| `transactionitem.description` | `$8` | header description |
| `transactionitem.refaccountno` / `refaccountname` / `accountcode` | `$9` / `$10` / `$11` | `bank_account_no` / `dest.account_name` / `dest.gl_code` |
| `accounttransactionitem.accountno` | `$2` | `payload.bank_account_no` |
| `accounttransactionitem.accounttitype` / `fundentity` / `isupdatebalance` | `'A'` / `0` / `'T'` | konstanta (`fundaccountno` tidak diisi) |
| `financialaccount.balance` | `balance + total_amount` | relatif; tidak ada `SELECT … FOR UPDATE` (UPDATE relatif sudah mengunci baris sampai commit) |
| `journalitem` | `fl_account=dest_gl, amount_debit=total_amount, amount_credit=0` | `dest.gl_code` = `cashaccount.accountinterface` |

---

<a id="cell-b5-7"></a>
### Cell B5.7 · Riwayat `transhistoryofchanges`

> 🧭 Tahap: DISPATCH · Dari: [B5.6](#cell-b5-6) · Lanjut: [B6](#cell-b6)

```sql
-- B5.7  (service.py:346-350)  $1 = nextval('transaction.seq_transhistoryofchanges'), $4 = user_id.upper(), $5 = now_naive
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `historyid` | `$1` | sequence |
| `transactionid` / `transactionno` | `$2` / `$3` | B5.2 / B5.1 |
| `userid` | `$4` | inputer (`submitted_by`), bukan approver |
| `processtime` | `$5` | `now_naive` (UTC) |
| `changetype` | `'I'` | konstanta |

Setelah blok `conn.transaction()` commit, fungsi `return transaction_id` → dipakai mesin otorisasi sebagai `result_entity_id` ([00 #cell-b6](00-authorization.md#cell-b6)).

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5.x](#cell-b5-1)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Pydantic gagal (amount ≤ 0, payment_type salah, items kosong, rate ≤ 0) | – | tidak ada | 422 |
| `inputer_id` kosong | – | tidak ada | 400 `VALIDATION_ERROR` |
| BFF: menu tidak punya aksi `tambah` | – | tidak ada | 403 `MENU_DENIED` |
| BFF: cabang ≠ `primary_branch` (single) | – | tidak ada | 403 `BRANCH_DENIED` |
| `entity_type` belum di `entity_config` | – | tidak ada | 400 HTTP_ERROR "entity_type 'amil_income' tidak dikenal" |
| Total > limit / limit 0 / total tak valid | `PENDING` | 1 submission | 200 `status=PENDING`, `transaction_id=null` |
| Total ≤ limit, dispatcher sukses | `AUTHORIZED` | transaksi lengkap (B5.x) + `approval_log` SYSTEM_AUTO | 200 `status=AUTHORIZED`, `transaction_id` |
| Total ≤ limit, dispatcher `ValueError` (mis. `bank_account_no` kosong) | revert ke `DRAFT` | rollback penuh | 400 `VALIDATION_ERROR` (pesan ValueError) |
| Total ≤ limit, error DB lain | revert ke `DRAFT` | rollback penuh | 500 (exception diteruskan) |
| Approve → dispatcher gagal | `PENDING` + `dispatch_error` (≤500) | rollback penuh | lihat [00 #cell-b6](00-authorization.md#cell-b6) |
| Approve → dispatcher sukses | `AUTHORIZED`, `result_entity_id=transaction_id` | transaksi lengkap | – |
| Approver = pembuat | – | – | 403 "Pembuat submission tidak boleh mengotorisasi submission sendiri" (`service.py:214-215`) |

---

<a id="cell-b7"></a>
### Cell B7 · Endpoint baca (read-only)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

| Endpoint api-python (`router.py`) | Service | Inti SQL | Catatan |
|---|---|---|---|
| `GET /lookup/kas-account` (:18-28) | `get_kas_accounts_lookup` (`service.py:356-390`) | `FROM transaction.cashaccount ca LEFT JOIN transaction.financialaccount fa … WHERE ca.isamilaccount='T' AND COALESCE(fa.status,'A')='A' [AND fa.branchcode=$1] ORDER BY account_name` | `payment_type` diterima tetapi tidak dipakai |
| `GET /lookup/gl-account` (:31-41) | `get_gl_accounts_lookup` (`:393-429`) | `FROM transaction.account c LEFT JOIN transaction.account p ON p.account_code=c.fl_parent_account WHERE c.account_type='I' AND c.is_detail='T' AND c.account_code LIKE '43%' [AND (lower(code) LIKE $1 OR lower(name) LIKE $1)]` | `branch_code` diterima tetapi tidak dipakai; konstanta `_GL_AMIL_PREFIX='43'` |
| `GET /next-number` (:44-56) | `get_next_transaction_number` (`:432-457`) | `SELECT vouchercode …'CI'`; `SELECT last_value FROM transaction.seq_transactionnumber` | Pratinjau `KM-<tahun sekarang>-<branch>-<cashcode>-<last_value+1>`; tidak mengonsumsi sequence; **tidak dipanggil FE** |
| `GET /` (:59-83) | `list_amil_income` (`:24-86`) | `FROM transaction.transaction t LEFT JOIN financialaccount fa ON fa.accountno=t.channelaccountno WHERE t.transactioncode='CI' [AND t.branchcode=$ AND CAST(t.actualdate AS DATE) >= / <=] ORDER BY t.actualdate DESC, t.transactionid DESC LIMIT/OFFSET` | `limit` ≤ 100; status = `'AUTHORIZED'` jika `authstatus='T'` else `'PENDING'` |
| `GET /{id}` (:86-95) | `get_amil_income` (`:89-146`) | header (filter `scope_branch` via `add_branch_filter`) + `transactionitem WHERE transactionid=$1 AND transactionitemtype='G'` | 404 `NOT_FOUND` "Transaksi penerimaan amil {id} tidak ditemukan" |

---

## Matriks skenario → data terbentuk

n = jumlah baris item; s = jumlah item dengan `cash_account_no` terisi (0 ≤ s ≤ n; dari UI selalu 0).

| Skenario | submission | approval_log | transaction | journalblock / journal | transactionitem | accounttransactionitem | journalitem | UPDATE financialaccount | transhistoryofchanges |
|---|---|---|---|---|---|---|---|---|---|
| `payment_type='B'`, n=1, s=0, PENDING (belum approve) | 1 | 0 | 0 | 0 / 0 | 0 | 0 | 0 | 0 | 0 |
| `payment_type='B'`, n=2, s=0, auto-AUTHORIZED (≤ limit) | 1 | 1 (SYSTEM_AUTO) | 1 (`channelcode='R'`) | 1 / 1 | 3 (2 G + 1 A) | 1 | 3 | 1 (tujuan +total) | 1 |
| `payment_type='C'`, n=2, s=0, approve manual | 1 | ≥1 (APPROVED supervisor) | 1 (`'R'`) | 1 / 1 | 3 | 1 | 3 | 1 | 1 |
| `payment_type='K'`, n=2, s=0, approve manual | 1 | ≥1 | 1 (`channelcode='P'`) | 1 / 1 | 3 | 1 | 3 | 1 | 1 |
| n=2, s=2 (sumber C20, via API langsung) | 1 | – | 1 | 1 / 1 | 2 + 2 + 1 = 5 | 2 + 1 = 3 | 5 | 3 (2 sumber −, 1 tujuan +) | 1 |
| Ditolak supervisor | 1 (REJECTED) | 1 (REJECTED) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Dispatcher gagal (mis. `bank_account_no` kosong) | 1 (PENDING+`dispatch_error` / DRAFT) | – | 0 (rollback) | 0 | 0 | 0 | 0 | 0 | 0 |

Rumus umum (sukses): `transactionitem = n + s + 1`, `accounttransactionitem = s + 1`, `journalitem = n + s + 1`, `UPDATE financialaccount = s + 1`.

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard menu | A1 | `web-vue/src/modules/finance/routes.ts:267-277`; `web-vue/src/app/router/guards.ts:25-28` | – |
| Validasi & payload FE | A2/A4 | `…/amil-income/AmilIncomeCreateView.vue:185-251` | – |
| Lookup | A3 | `AmilIncomeCreateView.vue:127-162` | B7 |
| Menu & cabang di BFF | B1 | `bff-api/app/modules/finance/transaction.py:346-356`; `bff-api/app/services/session_ctx.py:56-136` | – |
| Model input | B2 | `api-python/.../amil_income/schema.py:8-77` | – |
| Router save | B3/B4 | `api-python/.../amil_income/router.py:98-124` | – |
| Limit & keputusan | B4 | `api-python/.../authorization/service.py:433-441, 444-458, 499-502, 540-585, 587-599`; `authorization/repo.py:217-231` | B3.b |
| Resolve rekening & nomor | B5.1 | `amil_income/service.py:149-167, 203-215` | B5.1.a, B5.1.b |
| Header transaksi | B5.2 | `service.py:217-230` | B5.2 |
| Jurnal header | B5.3 | `service.py:232-249` | B5.3.a, B5.3.b |
| Item pendapatan | B5.4 | `service.py:266-287` | B5.4.a, J |
| Leg sumber C20 | B5.5 | `service.py:289-317` | B5.5.a–c |
| Leg tujuan | B5.6 | `service.py:319-342` | B5.6.a–c |
| Riwayat | B5.7 | `service.py:344-351` | B5.7 |
| Register dispatcher | B4 | `authorization/service.py:55-56` | – |

---

## Catatan review

1. ⚠ **Toast FE membaca field yang tidak ada.** `AmilIncomeCreateView.vue:236-240` memakai `res.transaction_no`, padahal respons berisi `submission_id`, `status`, `transaction_id`, `message`, `entity_type` (`router.py:117-124`). Toast menjadi "Penerimaan Amil undefined berhasil disubmit untuk otorisasi". (Nomor transaksi baru ada setelah dispatch.)
2. ⚠ **Jurnal tidak seimbang jika leg sumber C20 aktif.** Per item, kredit akun pendapatan (`service.py:287`) **dan** kredit akun sumber (`:317`) dicatat, sementara debit hanya total tujuan (`:342`). Dengan s = n: debit = T, kredit = 2T. Dari UI saat ini tidak terjadi (field tidak ada), tetapi API menerimanya; perlu keputusan bisnis semantik C20 (bank-in antar rekening) sebelum dipakai.
3. ⚠ `journal.lastitemno = len(items) + 1` (`:248`) tidak sama dengan jumlah `journalitem` (n + s + 1). Verifikasi apakah kolom ini dibaca proses lain.
4. ⚠ **Validasi hanya saat dispatch.** `bank_account_no` opsional di pydantic; baru ditolak di `service.py:193-194`. Pada jalur PENDING, submission lolos dan baru gagal saat supervisor approve (→ PENDING + `dispatch_error`). FE mewajibkannya, jadi risiko hanya pada klien lain. Hal serupa untuk `actual_date` (`date.fromisoformat`, `:181`).
5. ⚠ **Tidak ada validasi server-side** atas `account_code` (COA pendapatan 43xxxx), `bank_account_no` (ada? `isamilaccount='T'`? cabang sama?), maupun tanggal/periode tertutup. `_resolve_account` mengembalikan nilai kosong bila rekening tak ada (`:165-167`) → `journalitem.fl_account=''`, `UPDATE financialaccount` mengenai 0 baris tanpa error.
6. ⚠ **Mata uang & kurs.** FE hard-code `rate: 1.0` (`:226`); `currency_code` item default `'IDR'` tidak mengikuti mata uang rekening; `journalitem.valuta_code` selalu `'IDR'` dan nominal jurnal tanpa dikali kurs; `transactionitem.ekuivalenamount` bertipe `double precision` (hasil `amount*rate`).
7. ⚠ **Presisi.** Jumlah diproses sebagai `float` Python (`sum(float(...))`) lalu disimpan ke `numeric(38,2)` (header/item) dan `numeric(36,10)` (`journalitem`) — jurnal dapat menyimpan derau floating (mis. `0.3000000000000000444`). `ekuivalenamount`/`rate` bertipe `double precision`.
8. ⚠ **Waktu.** `transactiondate/transactiontime/processtime` memakai `datetime.now(timezone.utc)` tanpa tz (UTC, bukan WIB); `actualdate` kolom `timestamp` menerima `date` dari payload.
9. ⚠ `transaction.isposted='F'` sedangkan `journal.is_posted='T'` (`:225`, `:246`); `authuser`/`authdate` NULL walau `authstatus='T'` — approver hanya terlacak di `otorisasi.approval_log`. Perlu konfirmasi bahwa laporan/DWH tidak bergantung pada `isposted`/`authuser` untuk CI.
10. ⚠ **Pembeda `payment_type`** hanya `channelcode` (`'P'` untuk K; `'R'` untuk C dan B). Lookup rekening tidak difilter jenis pembayaran (param `payment_type` diabaikan, `service.py:356-390`); `cash_type` tidak dipakai.
11. ⚠ **`next-number` tidak dipanggil FE** dan pratinjaunya memakai tahun saat ini + `last_value+1` (`:439-456`), sedangkan nomor aktual memakai `actual_date.year` dan `nextval` — bisa berbeda (tanggal lintas tahun, transaksi paralel). Satu sequence (`seq_transactionnumber`) dipakai untuk nomor transaksi **dan** nomor jurnal sehingga nomor transaksi loncat 2.
12. ⚠ **List hanya menampilkan transaksi yang sudah terposting** (`authstatus='T'` selalu bernilai `T`, jadi status `PENDING/REJECTED/DRAFT` di tipe FE tidak pernah muncul). Setelah *Simpan & Submit*, FE redirect ke list yang belum memuat transaksi sampai disetujui; progres submission hanya terlihat di layar Otorisasi/Riwayat. List juga dimuat otomatis saat mount (`onMounted(load)`, `:116`) dengan default tanggal hari ini.
13. ⚠ **Tanpa guard duplikat/idempotensi** (`amil_income` bukan hold-guarded entity): submit ganda dengan `reference_no` sama membentuk dua submission/transaksi. Tombol FE hanya nonaktif selama `saving`.
14. ⚠ Aksi `tambah` ditegakkan hanya di BFF (POST); layar create dapat dibuka user dengan aksi `view` karena lookup (GET) hanya memerlukan `view`.
15. `_MENU` di `transaction.py` di-*rebind* per bagian file (:218, :371, …); aman hanya karena `Depends(require_menu(_MENU))` dievaluasi saat definisi fungsi. Menambah route baru di bagian lain tanpa memperhatikan urutan berisiko memakai menu key yang salah.
16. Lookup GL mengabaikan `branch_code` (parameter diterima, tidak masuk WHERE, `service.py:393-429`); lookup rekening menyaring `fa.branchcode` hanya bila `branch_code` terisi.
