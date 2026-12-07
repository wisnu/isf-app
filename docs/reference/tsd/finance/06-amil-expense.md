# TSD Finance — Pengeluaran Amil (amil_expense · CO)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Finance · [README](README.md) |
| Fungsi | Pengeluaran Amil — pencatatan beban amil (akun 310301-* / beban amil) yang dibayar dari rekening kas kecil / kas cabang / bank, lewat maker-checker |
| Portal | Zakat (`mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.transactions.amil_expense` (aksi: `view` untuk GET, `tambah` untuk POST — `bff-api/app/services/auth.py:106-119`) |
| entity_type | `amil_expense` (module `keuangan`, `level_required=1`, menu otorisasi `finance.monitoring.authorization`) — seed `infra/db/migrations/seed/seed-entity-config-amil-expense.sql` |
| Kode transaksi | `CO` (`transaction.transactiontype`: `vouchercode='KK'`, `jenis_limit='O'` — dicek read-only di DB dev) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/amil-expense/AmilExpenseCreateView.vue`, `AmilExpenseListView.vue`; `routes.ts:279-289`; `menu.ts:69` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:359-533` (`amil_expense_router`) |
| File acuan api-python | `api-python/app/modules/finance/transaction/amil_expense/{router,schema,service}.py`; otorisasi: `finance/monitoring/authorization/service.py` |

> Path `file:baris` relatif ke `apps_zakat/`. Mekanisme otorisasi umum → [00-authorization.md](00-authorization.md) ([#cell-b3](00-authorization.md#cell-b3) save-and-submit, [#cell-b5](00-authorization.md#cell-b5) approve, [#cell-b6](00-authorization.md#cell-b6) dispatch). Dokumen ini adalah **kembaran** [05-amil-income.md](05-amil-income.md) dengan *delta*: arah jurnal dibalik (GL = Debit beban, kas/bank = Kredit), akun `account_type='X'`, rekening kas/bank tidak difilter `isamilaccount`, grid memuat Budget, default `payment_type='K'`, **tidak ada leg sumber C20**, dan (penting) **`amil_expense` tidak punya pemetaan kode limit** sehingga tidak pernah auto-AUTHORIZED.

**Ringkasan.** Operator mengisi header (tanggal, jenis pembayaran Kas Kecil / Kas Cabang / Bank, rekening pembayar, referensi, kurs, keterangan, dibayarkan kepada / diterima dari) dan ≥ 1 baris akun beban + jumlah (+ budget opsional), lalu *Simpan & Submit*. BFF mengunci cabang & inputer; api-python hanya membuat `otorisasi.submission` (payload JSON). Karena `amil_expense` tidak terdaftar di `ENTITY_TRANSACTION_CODE`, limit user selalu 0 ⇒ **selalu `PENDING`** hingga supervisor approve. Dispatcher `create_from_payload` (satu transaksi DB) membentuk 1 `transaction` (CO), 1 `journalblock`, 1 `journal`, `transactionitem` tipe `G` per baris beban (mutasi `D`) + 1 `transactionitem` tipe `A` rekening pembayar (mutasi `C`) + 1 `accounttransactionitem`, `UPDATE financialaccount.balance - total`, `journalitem` per leg, dan 1 `transhistoryofchanges`.

---

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1(["/finance/transactions/amil-expense<br/>List + detail [A5]"])
        F2(["/finance/transactions/amil-expense/create<br/>Header (tab K/C/B) + grid + budget [A2]"])
        F3["Lookup: bank-account, petty-cash-account,<br/>gl-account, budget, branches [A3]"]
        F4["submitForm() → POST save-and-submit [A4]"]
    end
    subgraph BFF["BFF · bff-api (transaction.py)"]
        B1["require_menu('finance.transactions.amil_expense')<br/>resolve_branch · session_json(force_branch) [B1]"]
    end
    subgraph API["api-python"]
        B2["AmilExpenseCreate (pydantic) [B2]"]
        B3["otorisasi.save_and_submit('amil_expense') [B4]"]
        B4{"limit(CO) = 0 → selalu PENDING"}
        D["create_from_payload() [B5.1–B5.6]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T0[("otorisasi.submission / approval_log")]
        T1[("transaction.transaction")]
        T2[("journalblock · journal · journalitem")]
        T3[("transactionitem · accounttransactionitem")]
        T4[("financialaccount (UPDATE balance −)")]
        T5[("transhistoryofchanges")]
    end
    F2 --> F3 --> F4 --> B1 --> B2 --> B3 --> T0
    B3 --> B4
    subgraph P1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        B4 --> Q(["Antrian Otorisasi — 00-authorization"])
    end
    subgraph P2["② SESUDAH APPROVE — satu conn.transaction()"]
        D --> T1 --> T2 --> T3 --> T4 --> T5
    end
    Q -- "Approve → PROCESSING → BackgroundTask" --> D
    Q -- Reject --> RJ(["REJECTED → revisi"])
    D -. "gagal" .-> E(["PENDING + dispatch_error"])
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
| [B4](#cell-b4) | Simpan submission & keputusan limit | SIMPAN | B3 | Otorisasi |
| [B5.1](#cell-b5-1) | Persiapan: resolve rekening, nomor | DISPATCH | approve | B5.2 |
| [B5.2](#cell-b5-2) | `transaction.transaction` | DISPATCH | B5.1 | B5.3 |
| [B5.3](#cell-b5-3) | `journalblock` + `journal` | DISPATCH | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | Item beban (`transactionitem` G + `journalitem`) | DISPATCH | B5.3 | B5.5 |
| [B5.5](#cell-b5-5) | Leg pembayar (`transactionitem` A + `accounttransactionitem` + saldo + `journalitem`) | DISPATCH | B5.4 | B5.6 |
| [B5.6](#cell-b5-6) | `transhistoryofchanges` | DISPATCH | B5.5 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |
| [B7](#cell-b7) | Endpoint baca (list, detail, lookup, next-number) | Referensi | A3, A5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2), [A5](#cell-a5)

| Path | Route name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/finance/transactions/amil-expense` | `finance-transactions-amil-expense` | `AmilExpenseListView.vue` | `finance.transactions.amil_expense` |
| `/finance/transactions/amil-expense/create` | `finance-transactions-amil-expense-create` | `AmilExpenseCreateView.vue` | `finance.transactions.amil_expense` |

Rujukan: `web-vue/src/modules/finance/routes.ts:279-289`; `shared/constants/menu-keys.ts:47`; sidebar `modules/finance/menu.ts:69`; seed menu `infra/db/migrations/seed/seed-menu-amil-expense.sql` (role `ACC`).

```python
# guards.ts:25-28 (beforeEach)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})
# Tidak ada v-if per aksi di view — tombol "Tambah Pengeluaran Amil" selalu tampil.
# Penegakan aksi di BFF: GET→'view', POST→'tambah' (B1).
```

| Aksi | Ada? | Catatan |
|---|---|---|
| Create | Ya | `Simpan & Submit` (A4) |
| Edit / Delete | **Tidak** | `transaction.py:531-533`: tidak ada PUT/DELETE; koreksi via Otorisasi (REJECTED → revisi, [00](00-authorization.md)) |
| Cetak / export | Tidak ada | – |

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen form

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Layout dua kolom (kiri: header + ringkasan, kanan: grid) seperti 05. Perbedaan: **tab** Jenis Pembayaran (tombol) dan field bergantung tab (`AmilExpenseCreateView.vue`).

**Header**

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Cabang (hanya all-access) | `formBranch` (default `primary_branch`) | string | Ya | kosong → kembali ke `primaryBranch`; ganti cabang mereset kas/bank & akun baris, memuat ulang lookup (:141-162) | `BranchSelect` (`/amil-expense/lookup/branches`) |
| Tanggal Transaksi | `formDate` (default hari ini) | ISO | Ya | "Tanggal transaksi wajib diisi" | `DateField` |
| Jenis Pembayaran | `formPaymentType` (default **`'K'`**) | `'K'\|'C'\|'B'` | – | – | 3 tombol tab: Kas Kecil / Kas Cabang / Bank (`@click` juga set `formCashType` `'K'`/`'C'`) |
| Kas Kecil / Kas Cabang (tab K, C) | `pettyCashAccountSelectedValue` → `formPettyCashAccountNo` | string | Ya bila K/C | K: "Kas kecil wajib dipilih"; C: "Kas cabang wajib dipilih" | `SearchSelect` |
| No. Kwitansi (tab K, C) / No. Cek / Referensi (tab B) | `formReferenceNo` | string | Tidak | trim | `Input` |
| Rekening Bank (tab B) | `bankAccountSelectedValue` → `formBankAccountNo` | string | Ya bila B | "Rekening bank wajib dipilih" | `SearchSelect` |
| Nilai Kurs (**hanya tab B**) | `formRate` (default `1.0`) | number | Tidak | – | `Input type=number step=0.0001` (:495-503) |
| Keterangan Umum | `formDescription` | string | Tidak | trim | `<textarea>` |
| Dibayarkan Kepada | `formPaidTo` (default `''`) | string | Tidak | trim | `Input` |
| Diterima Dari | `formReceivedFrom` (default `auth.user.username`) | string | Tidak | trim | `Input` |

**Grid item** (`formItems`, min 1 baris)

| Kolom | Field | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Akun Beban (31xxxx) | `account_code`, `account_name` | string | Ya | "Baris N: Akun beban wajib dipilih" | `<input>` pencarian + daftar (bukan `SearchSelect`) |
| Deskripsi | `description` | string | Tidak | – | `Input` |
| Budget | `budget_code`, `budget_owner` | string | Tidak | – | `<input>` pencarian + daftar; setelah pilih tampil "✓ kode" |
| Jumlah | `amount` | number\|null | Ya | `!amount \|\| amount <= 0` → "Baris N: Jumlah harus lebih dari 0" | `AmountInput` |

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF (`api.get`) | Dipakai untuk | Rujukan |
|---|---|---|---|
| `onMounted` + ganti cabang | `GET /api/finance/transaction/amil-expense/lookup/bank-account?search=&branch_code=` | Opsi `Rekening Bank` (tab B) | `AmilExpenseCreateView.vue:169-181, 354-357` |
| `onMounted` + ganti cabang | `GET …/lookup/petty-cash-account?search=&branch_code=` | Opsi `Kas Kecil/Kas Cabang` (tab K/C) | `:183-195` |
| Mengetik di kolom akun (watch, tanpa debounce) | `GET …/lookup/gl-account?search=<teks>&branch_code=` | Hasil akun beban | `:197-213, 233-235` |
| Mengetik / fokus kolom budget | `GET …/lookup/budget?search=<teks>` | Hasil kode budget + pemilik; error **disenyapkan** (catch kosong) | `:215-231, 237-239` |
| Render `BranchSelect` (all-access) | `GET …/lookup/branches` | Daftar cabang | `transaction.py:473-480` |

Param `search` pada bank/petty-cash dikirim kosong dan tidak dikenal backend (diabaikan). `next-number` tidak dipanggil FE. Error lookup bank/kas/akun → `toast.error('Gagal memuat daftar rekening bank' / 'Gagal memuat daftar kas kecil' / 'Gagal mencari akun beban')`.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: SIMPAN · Dari: [A2](#cell-a2)/[A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
# AmilExpenseCreateView.vue:273-352 submitForm()
if not formDate:                                   tolak("Tanggal transaksi wajib diisi")
if formPaymentType == 'K' and not formPettyCashAccountNo: tolak("Kas kecil wajib dipilih")
if formPaymentType == 'C' and not formPettyCashAccountNo: tolak("Kas cabang wajib dipilih")
if formPaymentType == 'B' and not formBankAccountNo:      tolak("Rekening bank wajib dipilih")
if len(formItems) == 0:                            tolak("Minimal 1 detail pengeluaran")
for i, item in enumerate(formItems):
    if not item.account_code:                      tolak(f"Baris {i+1}: Akun beban wajib dipilih")
    if not item.amount or item.amount <= 0:        tolak(f"Baris {i+1}: Jumlah harus lebih dari 0")
saving = True
try:
    res = api.post('/api/finance/transaction/amil-expense/save-and-submit', payload)
    toast.success(f"Pengeluaran Amil {res.transaction_no} berhasil disubmit untuk otorisasi")   # ⚠ Catatan #1
    router.push('finance-transactions-amil-expense')
except e:
    formError = toast.error(e.message or 'Gagal menyimpan pengeluaran amil')
finally:
    saving = False
```

Contoh payload (tab Kas Kecil, 2 baris):

```json
{
  "actual_date": "2026-12-07",
  "branch_code": "001",
  "payment_type": "K",
  "bank_account_no": null,
  "cash_type": "K",
  "petty_cash_account_no": "1100020001",
  "reference_no": "KW-0123",
  "description": "ATK dan konsumsi rapat",
  "paid_to": "Toko Maju",
  "received_from": "RAIS",
  "rate": 1,
  "items": [
    {"account_code": "530101", "account_name": "BEBAN ATK", "amount": 250000, "description": "ATK", "budget_code": "BUD-2026-01", "budget_owner": "Divisi Umum"},
    {"account_code": "530102", "account_name": "BEBAN KONSUMSI", "amount": 150000, "description": "Konsumsi", "budget_code": null, "budget_owner": null}
  ]
}
```

> Kode akun/rekening/budget di atas ilustrasi; nama field sesuai kode FE (:318-336). Tab Bank: `bank_account_no` terisi, `cash_type` & `petty_cash_account_no` = `null`.

Penanganan error (`shared/api/client.ts`): 401 `UNAUTHORIZED` → handler global; 403 `MENU_DENIED`/`BRANCH_DENIED` → pesan di `Alert` + toast; 400/422 → `message` respons; tidak ada penanganan khusus 409.

---

<a id="cell-a5"></a>
### Cell A5 · List, filter & detail

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B7](#cell-b7)

`AmilExpenseListView.vue` identik dengan list 05 (toolbar tanggal Dari/Sampai default hari ini, *Tampilkan*, "Showing X–Y of Z records", `TablePagination` di atas tabel, `pageSize=25`), kecuali kolom Rekening memakai `bank_account_name || petty_cash_account_name || '—'` (API hanya mengembalikan `bank_account_name` dari `channelaccountno`, jadi berlaku juga untuk kas).

```python
onMounted(load)                                     # :116 — dimuat otomatis saat mount
GET /api/finance/transaction/amil-expense/?page=&limit=25&date_from=&date_to=     # :87
klik baris → GET /api/finance/transaction/amil-expense/{id} → res.items → modal "Detail Pengeluaran Amil"   # :107
```

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Router `amil_expense_router`, prefix `/api/finance/transaction/amil-expense`, `_MENU='finance.transactions.amil_expense'`, `_AMIL_EXPENSE_BASE='/api/finance/transaction/amil-expense'` (`transaction.py:369-372`).

| Method + path BFF | Dependency | Cabang | Diteruskan ke api-python | Baris |
|---|---|---|---|---|
| `GET /` | `require_menu(_MENU)` → `view` | single → `branch_code=primary_branch`; all-access → tanpa filter | `GET /` (+page, limit, date_from, date_to) | 383-402 |
| `GET /lookup/bank-account` | idem | `resolve_branch` | `GET /lookup/bank-account` | 405-420 |
| `GET /lookup/petty-cash-account` | idem | `resolve_branch` | `GET /lookup/petty-cash-account` | 423-435 |
| `GET /lookup/gl-account` | idem | `resolve_branch` | `GET /lookup/gl-account` | 438-456 |
| `GET /lookup/budget` | idem | **tanpa** cabang | `GET /lookup/budget` | 459-470 |
| `GET /lookup/branches` | idem | single → hanya `primary_branch` | `GET /api/finance/master/bank/lookup/branches` | 473-480 (+`_amil_branch_options` :232-245) |
| `GET /next-number` | idem | `resolve_branch` | `GET /next-number` (default `payment_type='K'`) | 482-501 |
| `GET /{transaction_id}` | idem | `branch_scope(request)` → `scope_branch` (single) | `GET /{id}` | 504-514 |
| `POST /save-and-submit` | `require_menu(_MENU)` → `tambah` | `session_json(identity=('inputer_id',), force_branch=True)` | `POST /save-and-submit` (`internal_client(timeout=30.0)`, `X-Internal-Token`) | 517-528 |

```python
# POST /save-and-submit (transaction.py:518-528) + session_ctx.apply_session (session_ctx.py:82-109)
body = await request.json()                          # 422 VALIDATION_ERROR bila bukan JSON
for key in IDENTITY_FIELDS: if key in body: body[key] = session.user_id
body['inputer_id']  = session.user_id                # 401 UNAUTHORIZED bila session tanpa user
body['branch_code'] = resolve_branch(request, body.get('branch_code'))
    # single: primary_branch (cabang lain → 403 BRANCH_DENIED; tanpa primary → 403); all: diminta → primary → '001'
resp = POST api-python …/save-and-submit json=body
return JSONResponse(status_code=resp.status_code, content=resp.json())
```

Di-inject/ditimpa BFF: `inputer_id`, `branch_code`. `paid_to`, `received_from` tidak ditimpa.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Rujukan: `api-python/app/modules/finance/transaction/amil_expense/schema.py:8-73`.

`AmilExpenseCreate`:

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | str | Ya | – | – (`date.fromisoformat` baru di dispatcher) |
| `payment_type` | str | Ya | – | `upper()` ∈ {`K`,`C`,`B`} else `ValueError("payment_type harus 'K' (Kas Kecil), 'C' (Kas Cabang), atau 'B' (Bank)")` |
| `cash_type` | str? | Tidak | `None` | – (tidak dipakai dispatcher) |
| `petty_cash_account_no` | str? | **Tidak** | `None` | – (fallback rekening K/C) |
| `bank_account_no` | str? | **Tidak** | `None` | – |
| `reference_no`, `description`, `paid_to`, `received_from` | str? | Tidak | `None` | – |
| `rate` | float | Tidak | `1.0` | `> 0` else `'rate harus lebih dari 0'` |
| `items` | list[`AmilExpenseItemCreate`] | Ya | – | `len ≥ 1` else `'Minimal 1 item GL account wajib'` |
| `inputer_id`, `branch_code` | str | – | `''` | diinjeksi BFF |

`AmilExpenseItemCreate`:

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `account_code` | str | Ya | – | – (boleh `''`) |
| `account_name` | str | Ya | – | – |
| `amount` | float | Ya | – | `Field(gt=0)` + `'amount harus lebih dari 0'` |
| `currency_code` | str | Tidak | `'IDR'` | – |
| `rate` | float | Tidak | `1.0` | `> 0` |
| `ekuivalen_amount` | float? | Tidak | `None` | – (tidak dipakai) |
| `description` | str? | Tidak | `None` | – |
| `budget_id`, `budget_code`, `budget_owner` | int?/str? | Tidak | `None` | – (**hanya tersimpan di `submission.payload`**, tidak diposting; lihat Catatan #3) |

Kegagalan pydantic → 422 format default FastAPI (`{"detail":[…]}`; tidak ada handler `RequestValidationError` di `main.py:157-180` ⚠).

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN (pydantic) + DISPATCH (service) · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.create_amil_expense (router.py:116-142)
payload = body.model_dump()
user_id = require_actor(payload.pop('inputer_id',''), 'inputer_id')    # kosong → 400 VALIDATION_ERROR
branch_code = payload.pop('branch_code','') or '001'

# otorisasi.save_and_submit (service.py:587-599)
if not entity_config('amil_expense'): tolak(400, "entity_type 'amil_expense' tidak dikenal")

# amil_expense.service.create_from_payload (service.py:188-201) — saat DISPATCH
actual_date = date.fromisoformat(payload['actual_date'])               # ValueError / KeyError bila salah
payment_type = (payload.get('payment_type') or 'K').upper()
dest_account_no = payload.get('bank_account_no') or payload.get('petty_cash_account_no') or ''
if not items:           raise ValueError('Minimal 1 item GL account wajib')
if not dest_account_no: raise ValueError('Rekening kas/bank pengeluaran wajib diisi')
# ValueError → 400 VALIDATION_ERROR (jalur auto) / submission kembali PENDING + dispatch_error (jalur approve)
```

SQL limit (dipakai B4; `otorisasi/repo.py:217-231`):

```sql
SELECT lt.nilai_limit
FROM enterprise.limittransaksi lt
JOIN transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE lt.id_user = UPPER($1) AND tt.transactioncode = $2   -- $2 = ENTITY_TRANSACTION_CODE[entity_type]
LIMIT 1;
-- untuk 'amil_expense' $2 TIDAK PERNAH dijalankan: get_user_limit_for_entity mengembalikan 0.0 bila tidak ada mapping (service.py:532-537)
```

> Tidak ada validasi server-side bahwa `account_code` adalah akun beban amil (`account_type='X'`, `fl_cpa_accountcode='310301'`), bahwa rekening pembayar ada / aktif / satu cabang, saldo mencukupi, atau tanggal tidak di periode tertutup. Lihat Catatan review.

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: Otorisasi → [00 #cell-b5](00-authorization.md#cell-b5)

Mekanisme umum: [00 #cell-b3](00-authorization.md#cell-b3). Spesifik `amil_expense`:

| Aspek | Nilai | Rujukan |
|---|---|---|
| `entity_type` / `module` | `'amil_expense'` / `'keuangan'` | `router.py:128-134` |
| Kode limit | **tidak ada** — `amil_expense` ∉ `ENTITY_TRANSACTION_CODE` (hanya `amil_income: 'CI'`) | `authorization/service.py:433-441` |
| Total untuk limit | `ENTITY_AMOUNT_EXTRACTOR` tidak memuat `amil_expense` → default `_sum_items_amount` = Σ `items[*].amount` | `service.py:444-458, 499-502, 524-529 (compute_total_amount)` |
| Keputusan | `get_user_limit_for_entity` → `0.0` ⇒ `bypassed = (nilai_limit > 0 and …)` = **False** ⇒ selalu `submit_submission` → `PENDING` | `service.py:549-553, 577-584` |
| Hold/duplicate guard | Tidak ada (`amil_expense` ∉ `_HOLD_GUARD_PROVIDERS`) | `service.py:104-123` |
| Dispatcher | `register_dispatcher('amil_expense', amil_expense_service.create_from_payload)` | `service.py:58-59` |
| `user_id` ke dispatcher | `submitted_by` (inputer); `branch_code` submission | `service.py:323-327` |

```python
sub_id = INSERT otorisasi.submission(entity_type='amil_expense', payload, submitted_by=user_id, branch_code)
nilai_limit = 0.0                      # tidak ada mapping kode transaksi
submit_submission(sub_id)              # → PENDING (selalu)
return {submission_id, status:'PENDING', transaction_id:None, bypassed_auth:False}
# Approve supervisor → PROCESSING → BackgroundTask → create_from_payload (B5.x) → AUTHORIZED  (00 #cell-b5/#cell-b6)
```

> Output: 1 baris `otorisasi.submission` status `PENDING`. Tabel transaksi **belum** terbentuk.

Respons (`router.py:135-142`): `{"data": {"submission_id": …, "status": "PENDING", "transaction_id": null, "message": "Transaksi disimpan dan menunggu persetujuan", "entity_type": "amil_expense"}, "meta": {…}}`. (Cabang pesan "otomatis disetujui (amount <= limit)" tidak dapat tercapai untuk entity ini.)

---

<a id="cell-b5-1"></a>
### Cell B5.1 · Persiapan: resolve rekening & nomor

> 🧭 Tahap: DISPATCH · Dari: approve ([00 #cell-b6](00-authorization.md#cell-b6)) · Lanjut: [B5.2](#cell-b5-2)

Seluruh B5.x berjalan dalam **satu** `async with conn.transaction():` (`service.py:208-209`); exception ⇒ rollback penuh.

```python
actual_date   = date.fromisoformat(payload['actual_date'])
payment_type  = (payload.get('payment_type') or 'K').upper()
paid_to       = payload.get('paid_to') or ''
received_from = payload.get('received_from') or user_id.upper()
dest_account_no = payload.get('bank_account_no') or payload.get('petty_cash_account_no') or ''
rate          = float(payload.get('rate', 1.0) or 1.0)
channel_code  = 'P' if payment_type == 'K' else 'R'                 # C dan B sama-sama 'R'
total_amount  = sum(float(i.get('amount', 0)) for i in items)

dest = sql("B5.1.a", dest_account_no)            # gl_code, account_name, currency_code, cash_code
dest_gl, currency = dest.gl_code, dest.currency_code or 'IDR'
cash_code = dest.cash_code or dest_account_no
voucher_code = sql("B5.1.b") or 'KK'
seq  = nextval('transaction.seq_transactionnumber')
transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{seq:07d}"     # year = actual_date.year
jseq = nextval('transaction.seq_transactionnumber')                                  # sequence yang sama
journal_no = f"CO001.{year}.{actual_date.month:02d}.{jseq:07d}"
```

```sql
-- B5.1.a  _resolve_account (service.py:156-174)  -- $1 = bank_account_no / petty_cash_account_no
SELECT COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, '') AS gl_code,
       COALESCE(fa.accountname, '')   AS account_name,
       COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
       COALESCE(NULLIF(ca.cashcode, ''), '') AS cash_code
FROM transaction.cashaccount ca
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;
-- tidak ketemu → default {gl_code:'', account_name:'', currency_code:'IDR', cash_code:''} tanpa error ⚠

-- B5.1.b  voucher (service.py:216-218)
SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CO';    -- 'KK'
```

| Nilai | Ekspresi | Asal |
|---|---|---|
| `transaction_no` | `KK-<tahun actual_date>-<branch_code>-<cash_code>-<seq 7 digit>` | `vouchercode`, `branch_code` (submission), `cashaccount.cashcode` (fallback `accountno`), `seq_transactionnumber` |
| `journal_no` | `CO001.<tahun>.<bulan>.<jseq 7 digit>` | `actual_date`, `seq_transactionnumber` (nextval kedua) |

Sequence per dispatch: `seq_transactionnumber` ×2, `seq_transaction` ×1, `seq_journalblock` ×1, `seq_transactionitem` ×(n+1), `seq_transhistoryofchanges` ×1.

---

<a id="cell-b5-2"></a>
### Cell B5.2 · Header `transaction.transaction`

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```sql
-- B5.2  (service.py:225-237)
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno, channelaccountno, paidto, receivedfrom, rate)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CO',$8,$9,'T','F',$10,$11,$12,$13,$14,$15,$16,$17);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `$1` | `nextval('transaction.seq_transaction')` |
| `transactiondate`, `transactiontime` | `$2`,`$3` | `now_naive` (UTC tanpa tz) |
| `actualdate` | `$4` | `payload.actual_date` |
| `referenceno` / `description` | `$5` / `$6` | `payload.reference_no` / `payload.description` |
| `inputer` | `$7` | `user_id.upper()` (= `submitted_by`) |
| `transactioncode` | `'CO'` | konstanta |
| `channelcode` | `$8` | `'P'` bila `payment_type='K'`, selain itu `'R'` |
| `branchcode` | `$9` | `branch_code` submission |
| `authstatus` / `isposted` | `'T'` / `'F'` | konstanta |
| `journalno` | `$10` | B5.1 |
| `amount` | `$11` | Σ `items.amount` |
| `currencycode` | `$12` | `dest.currency_code` |
| `transactionno` | `$13` | B5.1 |
| `channelaccountno` | `$14` | `bank_account_no` atau `petty_cash_account_no` |
| `paidto` | `$15` | `payload.paid_to` ('' bila kosong) |
| `receivedfrom` | `$16` | `payload.received_from` atau `user_id.upper()` |
| `rate` | `$17` | `payload.rate` |
| `authuser`, `authdate` | NULL (tidak diisi) | approver hanya di `otorisasi.approval_log` |

---

<a id="cell-b5-3"></a>
### Cell B5.3 · `journalblock` + `journal`

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```sql
-- B5.3.a  (service.py:241-245)  $1 = nextval('transaction.seq_journalblock'), $2 = transaction_id, $3 = journal_no
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','CO');

-- B5.3.b  (service.py:248-255)
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting,
  transaction_date, description, userid_create, userid_posting,
  is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'CO',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,$7);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.class_id` / `subsystemcode` / `transaction_tag` | `'Transaction'` / `'CORE'` / `'CO'` | konstanta |
| `journalblock.key_id` | `transaction_id` | B5.2 |
| `journal.journal_type` | `'CO'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `$2` | `payload.actual_date` |
| `journal.description` | `$3` | `payload.description` |
| `journal.userid_create`, `userid_posting` | `$4` | `user_id.upper()` |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `$5` | `branch_code` |
| `journal.source_app` / `source_app_class` / `source_app_ref` | `'CORE'` / `'Transaction'` / `str(transaction_id)` | konstanta / B5.2 |
| `journal.lastitemno` | `$7` | `len(items) + 1` (= jumlah `journalitem` yang terbentuk, konsisten untuk CO) |

---

<a id="cell-b5-4"></a>
### Cell B5.4 · Item beban (debit): `transactionitem` tipe `G` + `journalitem`

> 🧭 Tahap: DISPATCH · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5)

Helper jurnal (`service.py:260-271`), `jline` naik dari 1 secara global:

```sql
-- J  _journal_item  $1=journal_no, $2=jline, $3=fl_account, $4=debit, $5=credit, $6=desc,
--                   $7=branch_code, $8=user_id.upper(), $9=block_id, $10=item_id
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
  description, branch_code, valuta_code, journalitemtype,
  userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,'IDR','V',$8,$9,'TransactionItem',$10);
```

```python
for item in items:
    amount = float(item.amount); item_rate = float(item.rate or 1.0)
    account_code = item.account_code; account_name = item.account_name or ''
    item_desc = item.description or description
    item_currency = item.currency_code or 'IDR'
    gl_item_id = nextval('transaction.seq_transactionitem')
    sql("B5.4.a")                                                   # mutationtype 'D'  (DELTA vs CI: 'C')
    _journal_item(account_code, debit=amount, credit=0.0, desc=item_desc, item_id=gl_item_id)   # DEBIT beban
# budget_code / budget_owner / budget_id TIDAK dipakai di sini
```

```sql
-- B5.4.a  (service.py:284-292)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode,
  parameterjournalid, glnumber, glname)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'G',$8,$9,$10,$9,'10',$9,$10);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionitemid` | `$1` | `nextval('transaction.seq_transactionitem')` |
| `transactionid` / `branchcode` | `$2` / `$3` | B5.2 / `branch_code` |
| `currencycode` | `$4` | `item.currency_code` (default `'IDR'`) |
| `mutationtype` | `'D'` | konstanta |
| `amount` / `rate` | `$5` / `$6` | `item.amount` / `item.rate` (default 1.0) |
| `ekuivalenamount` | `$7` | `amount * item_rate` |
| `transactionitemtype` | `'G'` | konstanta |
| `description` | `$8` | `item.description` atau header description |
| `refaccountno`, `accountcode`, `glnumber` | `$9` (3×) | `item.account_code` |
| `refaccountname`, `glname` | `$10` (2×) | `item.account_name` |
| `parameterjournalid` | `'10'` | konstanta |
| `journalitem` | `fl_account=account_code, amount_debit=amount, amount_credit=0` | `valuta_code='IDR'`, `journalitemtype='V'`, `source_key_id=gl_item_id` |

Tidak ada `accounttransactionitem` untuk tipe `G`.

---

<a id="cell-b5-5"></a>
### Cell B5.5 · Leg pembayar (kredit total): `transactionitem` A + `accounttransactionitem` + saldo + `journalitem`

> 🧭 Tahap: DISPATCH · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

```python
dest_item_id = nextval('transaction.seq_transactionitem')
sql("B5.5.a")       # transactionitem A, mutationtype 'C', amount = total_amount
sql("B5.5.b")       # accounttransactionitem
sql("B5.5.c")       # saldo pembayar −total   (TANPA cek saldo cukup)
_journal_item(dest_gl, debit=0.0, credit=total_amount, desc=description, item_id=dest_item_id)   # KREDIT kas/bank
```

```sql
-- B5.5.a  (service.py:299-308)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,'10');

-- B5.5.b  (service.py:309-313)  $2 = dest_account_no
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');

-- B5.5.c  (service.py:316-319)  $1 = total_amount, $2 = dest_account_no
UPDATE transaction.financialaccount SET balance = balance - $1 WHERE accountno = $2;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.currencycode` | `$4` | `dest.currency_code` |
| `transactionitem.mutationtype` / `transactionitemtype` / `parameterjournalid` | `'C'` / `'A'` / `'10'` | konstanta |
| `transactionitem.amount` | `$5` | `total_amount` |
| `transactionitem.rate` / `ekuivalenamount` | `$6` / `$7` | header `rate` / `total_amount * rate` |
| `transactionitem.description` | `$8` | header description |
| `transactionitem.refaccountno` / `refaccountname` / `accountcode` | `$9` / `$10` / `$11` | `dest_account_no` / `dest.account_name` / `dest.gl_code` |
| `accounttransactionitem.accountno` | `$2` | `dest_account_no` |
| `accounttransactionitem.accounttitype` / `fundentity` / `isupdatebalance` | `'A'` / `0` / `'T'` | konstanta (`fundaccountno` tidak diisi) |
| `financialaccount.balance` | `balance - total_amount` | UPDATE relatif; tidak ada `FOR UPDATE` terpisah / cek saldo |
| `journalitem` | `fl_account=dest.gl_code, amount_debit=0, amount_credit=total_amount` | `dest.gl_code` = `cashaccount.accountinterface` |

Jurnal seimbang: Σ debit (item beban) = total = kredit pembayar.

---

<a id="cell-b5-6"></a>
### Cell B5.6 · Riwayat `transhistoryofchanges`

> 🧭 Tahap: DISPATCH · Dari: [B5.5](#cell-b5-5) · Lanjut: [B6](#cell-b6)

```sql
-- B5.6  (service.py:325-329)
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `historyid` | `$1` | `nextval('transaction.seq_transhistoryofchanges')` |
| `transactionid` / `transactionno` | `$2` / `$3` | B5.2 / B5.1 |
| `userid` | `$4` | `user_id.upper()` (inputer) |
| `processtime` | `$5` | `now_naive` (UTC) |
| `changetype` | `'I'` | konstanta |

Setelah commit, `return transaction_id` → `result_entity_id` submission ([00 #cell-b6](00-authorization.md#cell-b6)).

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5.x](#cell-b5-1)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Pydantic gagal (amount ≤ 0, payment_type salah, items kosong, rate ≤ 0) | – | tidak ada | 422 |
| `inputer_id` kosong | – | tidak ada | 400 `VALIDATION_ERROR` |
| BFF: tanpa aksi `tambah` | – | tidak ada | 403 `MENU_DENIED` |
| BFF: cabang ≠ `primary_branch` (single) | – | tidak ada | 403 `BRANCH_DENIED` |
| `entity_type` belum di `entity_config` | – | tidak ada | 400 HTTP_ERROR "entity_type 'amil_expense' tidak dikenal" |
| Submit normal | `PENDING` (selalu) | 1 submission | 200 `status=PENDING`, `transaction_id=null` |
| Approver = pembuat | tetap `PENDING` | – | 403 "Pembuat submission tidak boleh mengotorisasi submission sendiri" |
| Approve → dispatcher sukses | `PROCESSING` → `AUTHORIZED`, `result_entity_id=transaction_id` | transaksi lengkap (B5.x) | – |
| Approve → dispatcher `ValueError` ('Rekening kas/bank pengeluaran wajib diisi') atau error DB | kembali `PENDING` + `dispatch_error` (≤ 500) | rollback penuh | – ([00 #cell-b6](00-authorization.md#cell-b6)) |
| Reject supervisor | `REJECTED` | tidak ada | revisi → `DRAFT` ([00](00-authorization.md)) |

---

<a id="cell-b7"></a>
### Cell B7 · Endpoint baca (read-only)

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

| Endpoint api-python (`router.py`) | Service | Inti SQL | Catatan |
|---|---|---|---|
| `GET /lookup/bank-account` (:18-26) | `get_bank_accounts_lookup` (`service.py:335-370`) | `FROM transaction.cashaccount ca LEFT JOIN transaction.financialaccount fa ON fa.accountno=ca.accountno WHERE COALESCE(fa.status,'A')='A' [AND fa.branchcode=$1] ORDER BY account_name` | **Tanpa** filter `isamilaccount` (DELTA vs 05) |
| `GET /lookup/petty-cash-account` (:29-37) | `get_petty_cash_accounts_lookup` (`:373-404`) | Query **identik** dengan bank-account (tanpa filter jenis kas kecil) ⚠ | dipakai tab K & C |
| `GET /lookup/gl-account` (:40-50) | `get_gl_accounts_lookup` (`:407-449`) | `FROM transaction.account c LEFT JOIN transaction.account p ON p.account_code=c.fl_parent_account WHERE c.account_type='X' AND c.is_detail='T' AND c.fl_cpa_accountcode='310301' [AND (lower(code) LIKE $1 OR lower(name) LIKE $1)]` | `branch_code` diterima, tidak dipakai; `_GL_AMIL_PREFIX='31'` (:27) tidak dipakai |
| `GET /lookup/budget` (:53-59) | `lookup_budget` (`:452-487`) | `SELECT b.budgetcode AS budget_code, COALESCE(bo.ownername,'') AS budget_owner FROM transaction.budget b LEFT JOIN transaction.budgetowner bo ON bo.ownerid=b.ownerid WHERE b.budgettype='Y' [AND LOWER(b.budgetcode) LIKE $1] ORDER BY b.budgetcode LIMIT 50` | tanpa filter cabang / periode |
| `GET /next-number` (:62-74) | `get_next_transaction_number` (`:490-515`) | `SELECT vouchercode … 'CO'`; `SELECT last_value FROM transaction.seq_transactionnumber` | Pratinjau `KK-<tahun sekarang>-<branch>-<cashcode>-<last_value+1>`; **tidak dipanggil FE**; fallback `cash_code='IDR'` bila rekening kosong |
| `GET /` (:77-101) | `list_amil_expense` (`:30-92`) | `FROM transaction.transaction t LEFT JOIN financialaccount fa ON fa.accountno=t.channelaccountno WHERE t.transactioncode='CO' [AND t.branchcode=$ AND CAST(t.actualdate AS DATE) >= / <=] ORDER BY t.actualdate DESC, t.transactionid DESC LIMIT/OFFSET` | `limit` ≤ 100; status `'AUTHORIZED'` bila `authstatus='T'` |
| `GET /{id}` (:104-113) | `get_amil_expense` (`:95-153`) | header (filter `scope_branch`) + `transactionitem WHERE transactionid=$1 AND transactionitemtype='G'` (kolom `accountcode`, `COALESCE(refaccountname, glname,'')`) | 404 `NOT_FOUND` "Transaksi pengeluaran amil {id} tidak ditemukan" |

---

## Matriks skenario → data terbentuk

n = jumlah baris item. Rumus (sukses): `transactionitem = n + 1`, `accounttransactionitem = 1`, `journalitem = n + 1`, `UPDATE financialaccount = 1` (saldo −total).

| Skenario | submission | approval_log | transaction | journalblock / journal | transactionitem | accounttransactionitem | journalitem | UPDATE financialaccount | transhistoryofchanges |
|---|---|---|---|---|---|---|---|---|---|
| Setelah *Simpan & Submit* (semua `payment_type`; belum approve) | 1 `PENDING` | 0 | 0 | 0 / 0 | 0 | 0 | 0 | 0 | 0 |
| `K`, n=2, approve | 1 → `AUTHORIZED` | ≥ 1 (APPROVED supervisor) | 1 (`channelcode='P'`) | 1 / 1 | 3 (2 G `D` + 1 A `C`) | 1 | 3 | 1 (−total) | 1 |
| `C`, n=2, approve | idem | idem | 1 (`channelcode='R'`) | 1 / 1 | 3 | 1 | 3 | 1 | 1 |
| `B`, n=1, approve | idem | idem | 1 (`'R'`) | 1 / 1 | 2 | 1 | 2 | 1 | 1 |
| Reject supervisor | 1 `REJECTED` | 1 (REJECTED) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Approve → dispatcher gagal | 1 `PENDING` + `dispatch_error` | 1 (APPROVED) | 0 (rollback) | 0 | 0 | 0 | 0 | 0 | 0 |
| Auto-AUTHORIZED (≤ limit) | **tidak tercapai** (limit = 0 untuk `amil_expense`) | – | – | – | – | – | – | – | – |

> `budget_code` / `budget_owner` per item tidak menghasilkan baris apa pun di tabel mana pun (tidak ada `transactionbudget` untuk CO).

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard | A1 | `web-vue/src/modules/finance/routes.ts:279-289`; `web-vue/src/app/router/guards.ts:25-28` | – |
| Validasi & payload FE | A2/A4 | `…/amil-expense/AmilExpenseCreateView.vue:273-352` | – |
| Lookup | A3 | `AmilExpenseCreateView.vue:169-239` | B7 |
| Menu & cabang di BFF | B1 | `bff-api/app/modules/finance/transaction.py:517-528`; `bff-api/app/services/session_ctx.py:56-136` | – |
| Model input | B2 | `api-python/.../amil_expense/schema.py:8-73` | – |
| Router save | B3/B4 | `api-python/.../amil_expense/router.py:116-142` | – |
| Limit & keputusan | B4 | `api-python/.../authorization/service.py:433-441, 444-458, 499-502, 540-591`; `authorization/repo.py:217-231` | limit SQL (B3) |
| Resolve rekening & nomor | B5.1 | `amil_expense/service.py:156-174, 210-222` | B5.1.a, B5.1.b |
| Header transaksi | B5.2 | `service.py:224-237` | B5.2 |
| Jurnal header | B5.3 | `service.py:239-256` | B5.3.a, B5.3.b |
| Item beban | B5.4 | `service.py:273-295` | B5.4.a, J |
| Leg pembayar | B5.5 | `service.py:297-321` | B5.5.a–c |
| Riwayat | B5.6 | `service.py:323-330` | B5.6 |
| Register dispatcher | B4 | `authorization/service.py:58-59` | – |

---

## Catatan review

1. ⚠ **Toast FE membaca field yang tidak ada.** `AmilExpenseCreateView.vue:337-341` memakai `res.transaction_no`, padahal respons hanya memuat `submission_id`, `status`, `transaction_id`, `message`, `entity_type` (`router.py:135-142`) → "Pengeluaran Amil undefined berhasil disubmit untuk otorisasi".
2. ⚠ **`amil_expense` tidak punya pemetaan limit.** `ENTITY_TRANSACTION_CODE` hanya memuat `amil_income: 'CI'` (`authorization/service.py:433-441`); `get_user_limit_for_entity` mengembalikan `0.0` ⇒ pengeluaran amil **tidak pernah** auto-AUTHORIZED, bahkan untuk nominal kecil dan user dengan `limittransaksi` jenis `'O'`. Kode `CO` (`jenis_limit='O'`) sudah ada di `transaction.transactiontype`. Konfirmasi apakah ini disengaja (selalu maker-checker) atau kelalaian; pesan "otomatis disetujui (amount <= limit)" di `router.py:139-140` menyiratkan sebaliknya.
3. ⚠ **Data Budget tidak diposting.** FE mengirim `budget_code`/`budget_owner` per item (`:332-333`), pydantic menerimanya (`schema.py:17-19`), namun dispatcher tidak membacanya: tidak ada kolom budget di `transactionitem` yang diisi dan tidak ada INSERT ke `transaction.transactionbudget` (berbeda dengan Uang Muka — [07](07-cash-advance.md)). Informasi budget hanya tersimpan di `otorisasi.submission.payload`. Realisasi anggaran CO tidak terhitung dari jalur ini.
4. ⚠ **Tidak ada cek kecukupan saldo.** `UPDATE financialaccount SET balance = balance - $1` (`service.py:316-319`) bisa membuat saldo kas/bank negatif; tidak ada `SELECT … FOR UPDATE` / validasi saldo, dan antar approve simultan hanya relatif-atomik per baris.
5. ⚠ **Lookup Kas Kecil = Bank.** `get_petty_cash_accounts_lookup` (`:373-404`) dan `get_bank_accounts_lookup` (`:335-370`) menjalankan filter yang sama (semua `cashaccount` aktif; tanpa `isamilaccount`, tanpa jenis kas). Pembedaan K/C/B hanya di tab FE dan `channelcode` (`'P'` vs `'R'`); server tidak memeriksa bahwa rekening yang dipilih sesuai jenisnya, aktif, atau satu cabang dengan transaksi.
6. ⚠ **Validasi hanya di dispatcher.** `petty_cash_account_no`/`bank_account_no` opsional di pydantic; `ValueError('Rekening kas/bank pengeluaran wajib diisi')` baru muncul saat approve (`:200-201`) → submission sudah PENDING dan gagal saat diotorisasi. Hal sama untuk `actual_date`.
7. ⚠ **Tidak ada validasi server-side** bahwa `account_code` adalah akun beban amil (`account_type='X'`, `fl_cpa_accountcode='310301'`) — filter hanya di lookup. Rekening tak ada ⇒ `_resolve_account` mengembalikan `gl_code=''` (`:172-174`) → `journalitem.fl_account=''`, UPDATE saldo 0 baris tanpa error.
8. ⚠ **Kurs tidak konsisten.** Input Kurs hanya tampil di tab **Bank** (`:495`) tetapi `formRate` dikirim untuk semua tab; hanya mempengaruhi `transaction.rate` dan `ekuivalenamount` leg pembayar (`total*rate`), sedangkan `ekuivalenamount` item beban memakai `item.rate` (default 1.0, tidak dikirim FE). Jurnal selalu `valuta_code='IDR'` tanpa konversi kurs; `currencycode` item default `'IDR'` terlepas dari mata uang rekening.
9. ⚠ **Presisi.** Jumlah dihitung sebagai `float` (`sum(float(...))`, `amount*rate`) lalu disimpan ke `numeric(38,2)` (header/item/saldo) dan `numeric(36,10)` (`journalitem`); `ekuivalenamount`/`rate` `double precision`.
10. ⚠ `isposted='F'` pada header sementara `journal.is_posted='T'`; `authuser`/`authdate` NULL walau `authstatus='T'`; waktu memakai UTC (`datetime.now(timezone.utc)` tanpa tz). Pastikan laporan (DWH/`report-api`) tidak mengandalkan kolom-kolom itu untuk CO.
11. ⚠ **Semantik `paid_to`/`received_from`.** Default dispatcher: `paid_to=''`, `received_from=user_id.upper()` (`:192-193`) — kebalikan CI. Label FE "Dibayarkan Kepada" → `paid_to`, "Diterima Dari" → `received_from` (default username inputer). Perlu konfirmasi bahwa "Diterima Dari = inputer" sesuai maksud bisnis.
12. ⚠ **`next-number` tidak dipakai FE**; pratinjaunya memakai tahun sekarang + `last_value+1`, sedangkan nomor aktual memakai `actual_date.year` dan satu sequence (`seq_transactionnumber`) yang juga dipakai nomor jurnal (loncat 2 per transaksi).
13. ⚠ **List hanya menampilkan transaksi yang sudah terposting** (baris `transaction` baru ada setelah dispatch; `authstatus` selalu `'T'`). Karena CO selalu PENDING, setelah *Simpan & Submit* FE mengarahkan ke list yang tidak memuat transaksi itu sampai supervisor approve; status `PENDING/REJECTED/DRAFT` di tipe FE tidak pernah muncul. List juga di-load otomatis saat mount (`:116`).
14. ⚠ **Tanpa guard duplikat/idempotensi** (`amil_expense` ∉ `_HOLD_GUARD_PROVIDERS`): submit ganda dengan `reference_no` sama membentuk dua submission/transaksi.
15. ⚠ Aksi `tambah` hanya ditegakkan di BFF (POST); layar create dapat dibuka user ber-aksi `view` karena lookup (GET) hanya butuh `view`. Lookup budget tidak memakai `resolve_branch` dan error-nya disenyapkan di FE.
16. `_MENU` di `transaction.py` di-*rebind* per bagian file (:218, :371, :537); aman hanya karena `Depends(require_menu(_MENU))` dievaluasi saat definisi fungsi. Lookup GL mengabaikan `branch_code`; konstanta `_GL_AMIL_PREFIX='31'` (`service.py:27`) tidak dipakai (filter memakai `fl_cpa_accountcode='310301'`), dan docstring router menyebut `parent='310301'` (`router.py:45`) — tidak sinkron dengan query.
