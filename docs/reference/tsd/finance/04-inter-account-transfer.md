# TSD Finance — Transfer Antar Rekening (transfer_antar_rekening · TI)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Finance** · review DB & alur proses |
| Fungsi | Pemindahan dana antar rekening kas/bank/kas kecil (1 sumber → 1 tujuan, 1 nominal) lewat maker-checker |
| Portal | Zakat (`mziss_laz`; dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key (FE & BFF) | `finance.transactions.fund_transfer` (`view` = GET, `tambah` = POST) |
| `entity_type` otorisasi | `transfer_antar_rekening` |
| Kode transaksi | `TI` (`transaction.transactioncode`; `journal_type` / `parameterjournalid` / `transaction_tag` = `TI`) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/fund-transfer/{FundTransferCreateView,FundTransferListView}.vue`; `routes.ts:242-253` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:703-789` (`inter_account_transfer_router`) |
| File acuan api-python | `api-python/app/modules/finance/transaction/inter_account_transfer/{router,service,schema}.py`; otorisasi: `finance/monitoring/authorization/service.py` |

Form transfer mengirim `save-and-submit` ke mesin otorisasi ([00-authorization.md](00-authorization.md)); tabel transaksi baru terisi oleh dispatcher
`inter_account_transfer.service.create_from_payload` setelah approve. Satu transaksi DB membuat: 1 header `transaction`, 1 `journalblock`, 1 `journal`,
2 `transactionitem` (sumber **Kredit**, tujuan **Debet**), 2 `accounttransactionitem`, 2 UPDATE `financialaccount` (sumber `−`, tujuan `+`), 2 `journalitem`, 1 `transhistoryofchanges`.

> ⚠ Temuan penting (rinci di [Catatan review](#catatan-review)): (1) di DB dev tidak ada baris `otorisasi.entity_config` untuk `transfer_antar_rekening` → submit
> ditolak 400 "entity_type … tidak dikenal"; (2) entity tidak terdaftar di `_ENTITY_MENU` BFF dan `ENTITY_TRANSACTION_CODE` (tidak ada limit auto-authorize → selalu `PENDING`);
> (3) tidak ada validasi saldo sumber / kecocokan cabang rekening.

---

## Peta alur

```mermaid
flowchart TD
    subgraph F1["① SEBELUM APPROVE — tabel transaksi belum disentuh"]
        subgraph FE1["FE · web-vue :5173"]
            A1["Cell A1 route + guard"] --> A2["Cell A2 form transfer"]
            A2 --> A3["Cell A3 lookup rekening kas/bank"]
            A3 --> A4["Cell A4 POST /api/finance/transaction/inter-account-transfer/"]
        end
        subgraph BFF1["BFF · bff-api :7000"]
            B1["Cell B1 require_menu(tambah)<br/>query user_id + branch_code (resolve_branch)"]
        end
        subgraph API1["api-python :8000"]
            B2["Cell B2 InterAccountTransferCreate"] --> B3["Cell B3 validasi (amount>0)"]
            B3 --> B4["Cell B4 save_and_submit('transfer_antar_rekening')"]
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
        PR -. BackgroundTask execute_dispatch .-> D1["Cell B5.1 resolve rekening sumber & tujuan"]
        D1 --> D2["Cell B5.2 nomor transaksi & jurnal"]
        D2 --> D3["Cell B5.3 INSERT transaction"]
        D3 --> D4["Cell B5.4 INSERT journalblock + journal"]
        D4 --> D5["Cell B5.5 INSERT transactionitem ×2"]
        D5 --> D6["Cell B5.6 INSERT accounttransactionitem ×2"]
        D6 --> D7["Cell B5.7 UPDATE financialaccount ×2"]
        D7 --> D8["Cell B5.8 INSERT journalitem ×2"]
        D8 --> D9["Cell B5.9 INSERT transhistoryofchanges"]
        D9 --> OK[("submission AUTHORIZED<br/>result_entity_id = transactionid")]
        D1 -. ValueError .-> ER[("rollback · PENDING + dispatch_error")]
    end
```

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 / A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE→SIMPAN | A2, A3 | B1 |
| [A5](#cell-a5) | Daftar transfer | FE | A1 | – |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | APPROVE (00) |
| [B5](#cell-b5) · [B5.1](#cell-b5-1)–[B5.9](#cell-b5-9) | Dispatch / posting | DISPATCH | 00 `#cell-b6` | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Daftar | `/finance/transactions/fund-transfer` · name `finance-transactions-fund-transfer` · `FundTransferListView.vue` | `web-vue/src/modules/finance/routes.ts:242-247` |
| Input | `/finance/transactions/fund-transfer/create` · name `finance-transactions-fund-transfer-create` · `FundTransferCreateView.vue` | `routes.ts:248-253` |
| `meta.menu_key` | `finance.transactions.fund_transfer` (terdaftar di `MENU_KEYS`) | `routes.ts:246,252`; `shared/constants/menu-keys.ts:44` |
| Guard | `beforeEach`: tanpa `auth.hasMenu(menu_key)` → redirect `dashboard?denied=<key>` | `app/router/guards.ts:25-27` |
| `v-if` role | Tombol "Input Baru" hanya tampil bila `auth.hasMenu('finance.transactions.fund_transfer')` | `FundTransferListView.vue:109-111` |
| Aksi | create (POST), list & detail (GET). **Tidak ada** edit/hapus/cetak di layar | – |

> Output: user tanpa menu dialihkan; hak `tambah` untuk POST dicek lagi di BFF ([B1](#cell-b1)).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3) → [A4](#cell-a4)

`FundTransferCreateView.vue` — satu kartu form (`PageHeader` "Input Transfer Antar Rekening").

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Tanggal Transaksi | `formDate` (default `todayIso()`) | string ISO | ya (default) | – | `DateField.vue` |
| Rekening Sumber | `sourceSelectedValue` (= `cash_account_no`) | string | **ya** | kosong → "Rekening Sumber wajib dipilih" | `SearchSelect.vue` (opsi `"<no>  <nama>"`) |
| Rekening Tujuan | `destSelectedValue` | string | **ya** | kosong → "Rekening Tujuan wajib dipilih" | `SearchSelect.vue` |
| Nominal (Rp) | `formAmount` | number | **ya** | `!formAmount || <= 0` → "Nominal transfer harus lebih dari 0"; `min=1 step=1` | `<input type="number">` native (bukan `AmountInput`) |
| Keterangan | `formDescription` | string | tidak | `maxlength=100` (HTML) | `Input.vue` |
| No. Referensi | `formRefNo` | string | tidak | `maxlength=30` (HTML) | `Input.vue` |

Validasi sumber ≠ tujuan: `sourceAccount.cash_account_no === destAccount.cash_account_no` → "Rekening Sumber dan Tujuan tidak boleh sama" (`:89-92`).
Di bawah tiap pilihan rekening ditampilkan `cash_account_no` dan "Saldo: …" dari data lookup (informasi saja; **tidak** divalidasi terhadap nominal).

> Output: state form di memori. Belum ada panggilan simpan.
> ⚠ Interface `CashAccountOption` mendeklarasikan `accountno` padahal API mengirim `account_no` (`:17-24`); field tidak dipakai sehingga tidak berdampak.

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Pemicu | Endpoint BFF (GET) | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `onMounted` layar input | `/api/finance/transaction/inter-account-transfer/lookup/cash-accounts?search=` | memuat **seluruh** rekening kas/bank untuk dua `SearchSelect` + saldo; kegagalan → daftar kosong (tanpa toast) | `FundTransferCreateView.vue:72-83` |
| Klik "Tampilkan" (list) | `/api/finance/transaction/inter-account-transfer/?date_from&date_to&page&limit` | lihat [A5](#cell-a5) | `FundTransferListView.vue:72-93` |

Filtering opsi dilakukan di sisi FE (`SearchSelect`); `search` selalu kosong. SQL lookup di [B3](#cell-b3).

---

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submit():
    if not sourceAccount:                      tolak("Rekening Sumber wajib dipilih")
    if not destAccount:                        tolak("Rekening Tujuan wajib dipilih")
    if source.cash_account_no == dest.cash_account_no:
                                               tolak("Rekening Sumber dan Tujuan tidak boleh sama")
    if not formAmount or formAmount <= 0:      tolak("Nominal transfer harus lebih dari 0")
    saving = True; formError = None            # loading
    try:
        result = api.post('/api/finance/transaction/inter-account-transfer/', {
            actual_date, source_account_no=source.cash_account_no, dest_account_no=dest.cash_account_no,
            amount=formAmount, description, reference_no })
        if result.status == 'AUTHORIZED': toast.success('Transfer berhasil. No. Transaksi tersimpan.')
        else:                             toast.info(f'Transfer dikirim untuk otorisasi. Status: {result.status}')
        router.push('finance-transactions-fund-transfer')
    except e:
        formError = e.message or 'Gagal menyimpan transfer'     # hanya Alert, tanpa toast.error
    finally:
        saving = False
```

Contoh payload (nilai ilustratif; nomor rekening bukan data aktual):

```json
{
  "actual_date": "2026-12-07",
  "source_account_no": "BANK0054",
  "dest_account_no": "BANK0027",
  "amount": 5000000,
  "description": "Pemindahan dana operasional",
  "reference_no": "TRF-001"
}
```

| Respons | Tampilan |
|---|---|
| 200 `{data:{submission_id,status,transaction_id,bypassed_auth}}` | `status` `PENDING` → toast info; `AUTHORIZED` → toast sukses (cabang ini tidak dapat terjadi, lihat [B4](#cell-b4)) |
| 401 `UNAUTHORIZED` | redirect login via `unauthorizedHandler` |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `formError` berisi pesan BFF |
| 400 `HTTP_ERROR` (mis. "entity_type 'transfer_antar_rekening' tidak dikenal") / `VALIDATION_ERROR` (identitas kosong) | `formError` |
| 422 (pydantic: `amount ≤ 0`, field wajib hilang) | ⚠ body `{"detail":[…]}` tanpa `error.message` → `statusText` generik (api-python tidak punya handler `RequestValidationError`, `api-python/app/main.py:157-180`) |
| 409 | tidak ada jalur 409 pada entity ini |

> Output: 1 request `POST`; tombol "Simpan Transfer" disabled selama `saving` (`:203`).
> ⚠ Error hanya muncul sebagai `Alert` (tanpa `toast.error`), tidak sesuai aturan feedback async proyek.

---

<a id="cell-a5"></a>
### Cell A5 · Daftar transfer

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

`FundTransferListView.vue` — **tidak auto-load** (menunggu klik "Tampilkan"; teks awal "Pilih periode dan klik Tampilkan"). Filter: Dari/Sampai tanggal (default hari ini). Pagination `limit=25`, tampil bila `totalPages > 1`, teks "Showing X–Y of Z records".

```python
def load():
    loading = True
    res = GET '/api/finance/transaction/inter-account-transfer/?date_from&date_to&page&limit=25'
    rows, totalRec, totalPages = res.rows, res.pagination.total, res.pagination.total_pages
    hasLoaded = True
except: errorMsg = e.message ; toast.error('Gagal memuat data transfer')
```

Kolom: No. Transaksi, `dmy(actual_date)`, Rekening Sumber (`source_cash_account_no` + nama), Rekening Tujuan, Nominal, Status (`auth_status === 'T'` → "Disetujui", selain itu "Menunggu"), Input Oleh.

> ⚠ List hanya membaca `transaction.transaction` (posted). Submission `PENDING`/`REJECTED` **tidak** ditampilkan di layar ini (tidak memanggil `my-submissions`); user tidak punya cara melihat status submit-nya dari menu Transfer. Tidak ada detail/hapus/revisi di FE walau BE menyediakan `GET /{id}`.

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

| Method + path BFF | Dependency | Target api-python | Rujukan |
|---|---|---|---|
| `GET /api/finance/transaction/inter-account-transfer/lookup/cash-accounts` | `require_menu('finance.transactions.fund_transfer')` → `view` | `/api/finance/transaction/inter-account-transfer/lookup/cash-accounts` (+`search`, `branch_code` bila single-access) | `transaction.py:716-729` |
| `GET …/` | idem | `/api/finance/transaction/inter-account-transfer` (+`page,limit,date_from,date_to`, `branch_code` bila single) | `:732-750` |
| `GET …/{transaction_id}` | idem | `/…/{id}` + `scope_branch` (`branch_scope`) | `:753-764` |
| `POST …/` | `require_menu(...)` → `tambah` (`METHOD_ACTION['POST']`, `services/auth.py:106-114`) | `POST /api/finance/transaction/inter-account-transfer?user_id=&branch_code=` | `:767-780` |

```python
# POST (transaction.py:767-780)
s    = _session(request)                                 # user_id session; branch = '' bila access='all', else primary_branch
body = session_json(request)                             # TANPA identity=..., TANPA force_branch
#       apply_session: key di IDENTITY_FIELDS yang ADA di body ditimpa user_id; branch_code hanya di-resolve bila ADA di body
resp = POST f"{api_python_base_url}/api/finance/transaction/inter-account-transfer",
            json=body,
            params={'user_id': s['user_id'],
                    'branch_code': resolve_branch(request, body.get('branch_code'))}
#       resolve_branch: access='all' → body.branch_code atau primary_branch atau '001'
#                       single      → primary_branch; meminta cabang lain → 403 BRANCH_DENIED; tanpa primary → 403
```

Pembatasan cabang baca: user `single` → `branch_code=<primary_branch>` ditambahkan ke lookup & list (`_session`, `:707-713`); user `all` tanpa filter.

> Output: identitas (`user_id`) dan cabang efektif dikirim sebagai **query param** (bukan body); body berisi field form apa adanya.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`InterAccountTransferCreate` (`inter_account_transfer/schema.py:8-15`); field ekstra (mis. `branch_code` dari client) diabaikan (`extra='ignore'`).

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | `str` (ISO) | ya | – | tidak ada (format baru di-parse saat dispatch) |
| `source_account_no` | `str` | ya | – | tidak ada |
| `dest_account_no` | `str` | ya | – | tidak ada |
| `amount` | `float` | ya | – | `Field(gt=0)` |
| `description` | `str` | tidak | `""` | tidak ada |
| `reference_no` | `str` | tidak | `""` | tidak ada |

Query param router: `user_id: str = ''`, `branch_code: str = ''` (`router.py:79-80`).

> Output: objek tervalidasi, atau 422 FastAPI bila `amount ≤ 0`/field wajib hilang.

---

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.py:76-100
user_id     = require_actor(user_id, 'user_id')          # kosong → 400 VALIDATION_ERROR
branch_code = require_actor(branch_code, 'branch_code')
# validasi bisnis TIDAK dilakukan di tahap simpan; baru saat dispatch (Cell B5.1):
#   rekening sumber/tujuan harus ada di transaction.cashaccount, sumber ≠ tujuan.
```

Tidak ada validasi BE saat simpan untuk: keberadaan rekening, sumber ≠ tujuan, saldo sumber ≥ nominal, kecocokan cabang rekening dengan `branch_code`, validitas `actual_date`, panjang `description` (≤100) / `reference_no` (≤30).

SQL lookup rekening (dipakai FE [A3](#cell-a3)):

```sql
-- inter_account_transfer/service.py:127-139  lookup_cash_accounts  (B3.a)
SELECT ca.accountno AS cash_account_no, ca.accountno AS account_no, fa.accountname AS account_name,
       COALESCE(fa.branchcode, '') AS branch_code, CAST(fa.balance AS FLOAT) AS balance,
       COALESCE(ca.cashaccounttype, '') AS cash_account_type
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
[WHERE (LOWER(COALESCE(fa.accountname,'')) LIKE $1 OR LOWER(COALESCE(ca.accountno,'')) LIKE $1)]   -- bila search
[AND fa.branchcode = $2]                                                                            -- branch_code (single-access)
ORDER BY fa.accountname
LIMIT 100;
```

> Output: payload valid → B4; atau 422 / 400.
> ⚠ Skema docstring menyebut `cash_account_type`: `'A'=bank, 'K'=petty cash, 'L'=cash` (`schema.py:24`), sedangkan data dev `transaction.cashaccount.cashaccounttype` bernilai `A` (43), `P` (2), `R` (1).

---

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: APPROVE ([00-authorization.md#cell-b5](00-authorization.md#cell-b5))

Mekanisme umum `save_and_submit` → [00-authorization.md#cell-b3](00-authorization.md#cell-b3). Khusus TI:

```python
data = payload.model_dump()
data['items'] = [{'amount': payload.amount}]                  # supaya extractor default Σ items[*].amount bekerja (router.py:90-91)
result = otorisasi_svc.save_and_submit(
    entity_type='transfer_antar_rekening',
    module='keuangan.transaksi.transfer-antar-rekening',      # konstanta _MENU di router (kunci menu lama, bukan 'keuangan')
    payload=data, user_id=user_id, branch_code=branch_code)
#   config = repo.get_entity_config('transfer_antar_rekening')
#   if not config: raise HTTPException(400, "entity_type 'transfer_antar_rekening' tidak dikenal")
#        └─ DB dev: baris TIDAK ADA (28 entity_config, tanpa transfer_antar_rekening)
#   nilai_limit = get_user_limit_for_entity(user_id, 'transfer_antar_rekening')   # tidak ada di ENTITY_TRANSACTION_CODE → 0.0
#   _submit_guard → nullcontext (tidak ada hold guard)
#   sub_id = repo.create_submission(...)
#   total  = Σ items[*].amount = amount ; bypassed = nilai_limit > 0 and … → False
#   → repo.submit_submission(sub_id) → PENDING
return ok(result)    # {submission_id, status:'PENDING', transaction_id:None, bypassed_auth:False}
```

```sql
-- authorization/repo.py:200-203  get_entity_config  (B4.a)
SELECT * FROM otorisasi.entity_config WHERE entity_type = $1;      -- $1 = 'transfer_antar_rekening'

-- authorization/repo.py:9-23  create_submission  (B4.b)
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5) RETURNING id;
-- $1='transfer_antar_rekening' $2='keuangan.transaksi.transfer-antar-rekening' $3=branch_code (query BFF) $4=json(data) $5=user_id (query BFF)
```

Payload tersimpan:

```json
{
  "actual_date": "2026-12-07", "source_account_no": "BANK0054", "dest_account_no": "BANK0027",
  "amount": 5000000.0, "description": "Pemindahan dana operasional", "reference_no": "TRF-001",
  "items": [ { "amount": 5000000.0 } ]
}
```

> Output: 1 baris `otorisasi.submission` `PENDING` (bila `entity_config` ada). Tabel transaksi belum tersentuh.
> ⚠ **Seed hilang di DB dev**: baris `transfer_antar_rekening` hanya ada di `infra/db/migrations/seed/seed-otorisasi-entity-config.sql:11` (dengan `menu_key='keuangan.monitoring.otorisasi'`, kunci menu lama); `otorisasi.entity_config` di `mziss_laz_dev` tidak memuatnya → POST selalu gagal 400. Perlu pastikan produksi sudah punya baris ini.
> ⚠ Entity ini juga **tidak** ada di `_ENTITY_MENU` BFF (`monitoring.py:16-34`) → `my-submissions?entity_type=transfer_antar_rekening` / hapus draft ditolak `403 MENU_DENIED "entity_type tidak diizinkan"` (`_check_dynamic_menu`, `monitoring.py:141-157`).
> ⚠ Tidak ada limit: `transfer_antar_rekening` tidak ada di `ENTITY_TRANSACTION_CODE` (`authorization/service.py:433-441`), padahal `transaction.transactiontype` memuat `TI` (`jenis_limit='O'`). Konsekuensi: selalu `PENDING`; cabang FE `status==='AUTHORIZED'` tak terjangkau.

---

<a id="cell-b5"></a>
### Cell B5 · Dispatch / posting

> 🧭 Tahap: DISPATCH · Dari: [00-authorization.md#cell-b6](00-authorization.md#cell-b6) · Sub: B5.1 → B5.9 · Lanjut: [B6](#cell-b6)

Registrasi: `authorization/service.py:47` (`register_dispatcher('transfer_antar_rekening', …create_from_payload)`). Dipanggil `execute_dispatch` (BackgroundTask pasca-approve) sebagai
`dispatcher(payload, user_id=submitted_by, branch_code=submission.branch_code)` — `user_id` = **maker** (`authorization/router.py:213-221`).

Seluruh B5.1–B5.9 dalam satu `async with pool.acquire() as conn: async with conn.transaction():` (`inter_account_transfer/service.py:168-169`) → rollback total bila ada exception.
Tidak ada `SELECT … FOR UPDATE`; `UPDATE financialaccount` mengunci baris saat dieksekusi. Idempotensi oleh mesin otorisasi (`claim_dispatch`).

```python
def create_from_payload(payload, user_id, branch_code):
    actual_date = date.fromisoformat(payload['actual_date'])
    source_account_no, dest_account_no = payload['source_account_no'], payload['dest_account_no']
    amount      = float(payload['amount'])
    description = payload.get('description','') or '' ; reference_no = payload.get('reference_no','') or ''
    with transaction():
        B5.1 resolve src + dst cashaccount ; if not found / src == dst: raise ValueError
        B5.2 nomor → B5.3 transaction → B5.4 journalblock + journal
        # SUMBER (Kredit)
        B5.5 transactionitem(C) → B5.6 accounttransactionitem → B5.7 UPDATE balance − amount → B5.8 journalitem(kredit, no=1)
        # TUJUAN (Debet)
        B5.5 transactionitem(D) → B5.6 accounttransactionitem → B5.7 UPDATE balance + amount → B5.8 journalitem(debet, no=2)
        B5.9 transhistoryofchanges
    return transaction_id
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · Resolve rekening sumber & tujuan

```python
src = fetchrow(B5.1.a, source_account_no)
if not src: raise ValueError(f'Rekening sumber {source_account_no} tidak ditemukan')
dst = fetchrow(B5.1.b, dest_account_no)
if not dst: raise ValueError(f'Rekening tujuan {dest_account_no} tidak ditemukan')
if src.accountno == dst.accountno: raise ValueError('Rekening sumber dan tujuan tidak boleh sama')
```

```sql
-- service.py:172-178  (B5.1.a)
SELECT ca.accountno, COALESCE(ca.cashcode, '000') AS cashcode,
       COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM transaction.cashaccount ca WHERE ca.accountno = $1;       -- $1 = payload.source_account_no

-- service.py:187-192  (B5.1.b)
SELECT ca.accountno, COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM transaction.cashaccount ca WHERE ca.accountno = $1;       -- $1 = payload.dest_account_no
```

| Variabel | Ekspresi | Asal |
|---|---|---|
| `src_financial_accountno` / `dst_financial_accountno` | `cashaccount.accountno` | lookup |
| `src_cash_code` | `COALESCE(cashcode,'000')` | lookup sumber |
| `src_interface_accountno` / `dst_interface_accountno` | `COALESCE(accountinterface, accountno)` | lookup (dipakai di `journalitem.fl_account`) |

> Output: dua baris `cashaccount`. `ValueError` → rollback, dispatch gagal (submission kembali `PENDING` + `dispatch_error`).
> ⚠ Data dev: seluruh 46 baris `cashaccount` memiliki `cashcode` NULL → `src_cash_code` selalu `'000'`; `accountinterface` terisi untuk semua baris.

<a id="cell-b5-2"></a>
#### Cell B5.2 · Nomor transaksi & nomor jurnal

```sql
SELECT nextval('transaction.seq_transactionnumber');   -- B5.2.a  service.py:203
SELECT nextval('transaction.seq_transactionnumber');   -- B5.2.b  service.py:207  (sequence yang sama)
SELECT nextval('transaction.seq_transaction');         -- B5.2.c  service.py:213
```

| Nilai | Ekspresi | Asal |
|---|---|---|
| `transaction_no` | `TI-{tahun actual_date}-{branch_code}-{src_cash_code}-{seq:07d}` | sequence + submission.branch_code + B5.1 |
| `journal_no` | `TI001.{tahun}.{bulan:02d}.{jseq:07d}` | sequence kedua |
| `transactionid` | `nextval('transaction.seq_transaction')` | sequence |

> Output: tiga angka sequence. Panjang kolom `transactionno`/`journalno`/`journal_no` = 30 (contoh `TI-2026-001-000-0000728` = 23 karakter).

<a id="cell-b5-3"></a>
#### Cell B5.3 · Header `transaction.transaction`

```sql
-- service.py:215-224
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate, referenceno, description, inputer,
  transactioncode, channelcode, branchcode, authstatus, isposted, journalno, amount, currencycode, transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'TI','10',$8,'T',false,$9,$10,'IDR',$11);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `$1` | `seq_transaction` |
| `transactiondate`, `actualdate` | `$2`, `$4` = `actual_date` | payload |
| `transactiontime` | `$3` = `now_naive.time()` | jam server (UTC) |
| `referenceno` | `$5` | payload.reference_no (kolom `varchar(30)`) |
| `description` | `$6` | payload.description (kolom `varchar(100)`) |
| `inputer` | `$7` = `user_id.upper()` | submitted_by (maker) |
| `transactioncode` / `channelcode` | `'TI'` / `'10'` | konstanta |
| `branchcode` | `$8` | submission.branch_code |
| `authstatus` | `'T'` | konstanta |
| `isposted` | literal `false` | konstanta (kolom `varchar`) |
| `journalno` | `$9` | B5.2 |
| `amount` | `$10` = `amount` | payload.amount |
| `currencycode` | `'IDR'` | konstanta |
| `transactionno` | `$11` | B5.2 |

> Output: 1 baris `transaction.transaction`.
> ⚠ `description`>100 / `reference_no`>30 karakter (tidak dicegah BE, FE hanya `maxlength` HTML) → error "value too long" saat INSERT → dispatch gagal. `isposted` `false` → teks `'false'` (bukan `'T'/'F'`); `authuser`/`authdate` NULL.

<a id="cell-b5-4"></a>
#### Cell B5.4 · `journalblock` + `journal`

```sql
-- service.py:228-233
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','TI');           -- $1 = nextval('transaction.seq_journalblock')  $2 = transaction_id  $3 = journal_no

-- service.py:234-243
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
  userid_create, userid_posting, is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'TI',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,2);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.class_id` / `subsystemcode` / `transaction_tag` | `'Transaction'` / `'CORE'` / `'TI'` | konstanta |
| `journalblock.key_id` / `journal_no` | `transaction_id` / `journal_no` | B5.2 |
| `journal.journal_type` | `'TI'` | konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `$2` = `actual_date` | payload |
| `journal.description` | `$3` | payload.description |
| `journal.userid_create`, `userid_posting` | `$4` = `user_id.upper()` | maker |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `$5` | submission.branch_code |
| `journal.source_app` / `source_app_class` | `'CORE'` / `'Transaction'` | konstanta |
| `journal.source_app_ref` | `$6` = `str(transaction_id)` | B5.2 |
| `journal.lastitemno` | `2` | literal |

> Output: 1 `journalblock` + 1 `journal` (posted). `transaction.journalblockid` tidak diisi.

<a id="cell-b5-5"></a>
#### Cell B5.5 · `transactionitem` ×2 (sumber Kredit, tujuan Debet)

`item_id = nextval('transaction.seq_transactionitem')` per sisi (`:248`, `:280`).

```sql
-- B5.5.src  service.py:250-254
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
  transactionitemtype, description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$6,$7);
-- B5.5.dst  service.py:282-286  → identik, mutationtype literal 'D'
```

| Kolom | Sumber (C) | Tujuan (D) | Asal |
|---|---|---|---|
| `transactionitemid` | `src_item_id` | `dst_item_id` | `seq_transactionitem` |
| `transactionid` | `$2` | `$2` | B5.2 |
| `branchcode` | `$3` | `$3` | submission.branch_code |
| `currencycode` | `'IDR'` | `'IDR'` | konstanta |
| `mutationtype` | `'C'` | `'D'` | literal |
| `amount` / `ekuivalenamount` | `$4` = amount | idem | payload |
| `rate` | `1.0` | `1.0` | konstanta |
| `transactionitemtype` | `'A'` | `'A'` | konstanta |
| `description` | `$5` = header description | idem | payload (kolom `varchar(100)`) |
| `refaccountno` / `accountcode` | `$6` = `src_financial_accountno` | `dst_financial_accountno` | B5.1 |
| `parameterjournalid` | `$7` = `'TI'` | `'TI'` | `journal_code` |

Tidak diisi: `refaccountname`, `glnumber`, `glname`, `rc_code`.

> Output: 2 baris `transactionitem` (1 C, 1 D). Menjadi dasar `JOIN` pada list [A5](#cell-a5) (`ti_src` = `C`, `ti_dst` = `D`).

<a id="cell-b5-6"></a>
#### Cell B5.6 · `accounttransactionitem` ×2

```sql
-- service.py:259-263 (sumber) dan :291-295 (tujuan)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
-- $1 = src_item_id / dst_item_id ; $2 = src_financial_accountno / dst_financial_accountno
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionitemid` | item_id sisi | B5.5 |
| `accountno` | nomor rekening finansial | B5.1 |
| `isupdatebalance` | `'T'` | konstanta |
| `accounttitype`, `fundentity`, `donorid`, `ashnaf`, … | tidak diisi (NULL) | – |

> Output: 2 baris. ⚠ Berbeda dengan GT (B) yang mengisi `accounttitype='A'`, `fundentity=0`.

<a id="cell-b5-7"></a>
#### Cell B5.7 · UPDATE saldo `financialaccount` ×2

```sql
-- service.py:264-267  sumber (Kredit)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1;   -- $1 = src_financial_accountno, $2 = amount
-- service.py:296-299  tujuan (Debet)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;   -- $1 = dst_financial_accountno, $2 = amount
```

| Sisi | Efek | Urutan |
|---|---|---|
| Sumber | `balance − amount` | 1 (setelah INSERT item sumber) |
| Tujuan | `balance + amount` | 2 |

Atomik dengan seluruh transaksi; baris `financialaccount` terkunci mulai UPDATE hingga commit. Tidak ada cek saldo cukup, tidak ada cek `rowcount`.

> Output: 2 baris `financialaccount` ter-UPDATE (total saldo konstan).
> ⚠ Urutan kunci tetap sumber→tujuan (bukan berurutan nomor rekening): dua transfer bersamaan A→B dan B→A dapat deadlock; PostgreSQL membatalkan salah satu → dispatch gagal (submission kembali `PENDING`).
> ⚠ Tidak ada pencegahan saldo sumber menjadi negatif.

<a id="cell-b5-8"></a>
#### Cell B5.8 · `journalitem` ×2

```sql
-- service.py:270-276 (sumber, kredit, journalitem_no = 1)
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
  journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,0,$4,$5,$6,'IDR','V',$7,$8,'AccountTransactionItem',$9);
-- service.py:302-308 (tujuan, debet, journalitem_no = 2): VALUES ($1,$2,$3,$4,0,$5,…) → amount_debit = $4, amount_credit = 0
```

| Kolom | Sumber | Tujuan | Asal |
|---|---|---|---|
| `fl_journal` | `journal_no` | `journal_no` | B5.2 |
| `journalitem_no` | 1 | 2 | counter lokal |
| `fl_account` | `src_interface_accountno` | `dst_interface_accountno` | B5.1 (`accountinterface` atau `accountno`) |
| `amount_debit` | 0 | `amount` | payload |
| `amount_credit` | `amount` | 0 | payload |
| `description` | header description | idem | payload (`varchar(200)`) |
| `branch_code` | `$6` | `$6` | submission.branch_code |
| `valuta_code` / `journalitemtype` | `'IDR'` / `'V'` | idem | konstanta |
| `userid_create` | `user_id.upper()` | idem | maker |
| `id_journalblock` | `block_id` | `block_id` | B5.4 |
| `source_class_id` / `source_key_id` | `'AccountTransactionItem'` / `src_item_id` | / `dst_item_id` | B5.5 |

> Output: 2 baris `journalitem`; Σ debit = Σ kredit = `amount` (jurnal selalu balance).

<a id="cell-b5-9"></a>
#### Cell B5.9 · Riwayat `transhistoryofchanges`

```sql
-- service.py:313-317
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
-- $1 = nextval('transaction.seq_transhistoryofchanges')  $2 = transaction_id  $3 = transaction_no  $4 = user_id.upper()  $5 = now_naive
```

> Output: 1 baris riwayat. `return transaction_id` → `submission.result_entity_id`.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Simpan sukses | `PENDING` | 1 `otorisasi.submission` | 200 `status:'PENDING'`, `bypassed_auth:false` |
| `entity_config` tidak ada (kondisi DB dev saat ini) | – | – | **400** `HTTP_ERROR` "entity_type 'transfer_antar_rekening' tidak dikenal" |
| `user_id`/`branch_code` kosong | – | – | 400 `VALIDATION_ERROR` |
| `amount ≤ 0` / field wajib hilang | – | – | 422 `{detail:[…]}` (tanpa envelope `error`) |
| Cabang di luar hak (single-access) | – | – | BFF 403 `BRANCH_DENIED` |
| Tanpa hak `tambah` | – | – | BFF 403 `MENU_DENIED` |
| Approve → dispatch sukses | `PROCESSING` → `AUTHORIZED`, `result_entity_id=transactionid` | transaction, journalblock, journal, transactionitem×2, accounttransactionitem×2, UPDATE financialaccount×2, journalitem×2, transhistoryofchanges | – |
| Dispatch: rekening sumber/tujuan tidak ada, sumber = tujuan, `actual_date` tidak valid | kembali `PENDING` + `dispatch_error` | rollback (tidak ada baris) | – |
| Dispatch: `description`>100 / `reference_no`>30 | `PENDING` + `dispatch_error` | rollback | – |
| Deadlock / koneksi putus | `PENDING` atau `PROCESSING` + `PERLU_CEK_MANUAL` (sweeper) | rollback (atomik) | rujuk [00-authorization.md](00-authorization.md) |

---

## Matriks skenario → data terbentuk

| Skenario | `submission` | `transaction` | `journalblock` / `journal` | `transactionitem` | `accounttransactionitem` | UPDATE `financialaccount` | `journalitem` | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|
| Submit (entity_config ada) | 1 `PENDING` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Submit (entity_config tidak ada — dev) | 0 (400) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Submit `amount ≤ 0` | 0 (422) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Approve + dispatch sukses (sumber ≠ tujuan, dua rekening ada) | `AUTHORIZED` | 1 (`authstatus='T'`, `amount`) | 1 / 1 (`lastitemno=2`) | 2 (C sumber, D tujuan) | 2 | 2 (`−`, `+`) | 2 (kredit 1, debet 2) | 1 |
| Sumber = tujuan (payload manipulasi) | `PENDING` + `dispatch_error` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Rekening tak ditemukan | `PENDING` + `dispatch_error` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Reject | `REJECTED` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Auto-authorize (dalam limit) | – | tidak dapat terjadi (limit tidak terpetakan) | | | | | | |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard | A1 | `web-vue/src/modules/finance/routes.ts:242-253`; `app/router/guards.ts:25-27` | – |
| Form & validasi FE | A2 / A4 | `…/fund-transfer/FundTransferCreateView.vue:86-120` | – |
| Lookup rekening | A3 / B3 | `FundTransferCreateView.vue:72-83`; `inter_account_transfer/service.py:105-142` | B3.a |
| Daftar | A5 | `FundTransferListView.vue:72-93`; `inter_account_transfer/service.py:14-79` | list SELECT (`_LIST_SELECT`) |
| BFF POST | B1 | `bff-api/app/modules/finance/transaction.py:767-780`; `services/session_ctx.py` (`resolve_branch`) | – |
| Model | B2 | `inter_account_transfer/schema.py:8-15` | – |
| Router & submission | B3 / B4 | `inter_account_transfer/router.py:76-100`; `authorization/service.py:587-599`; `authorization/repo.py:9-23,200-203` | B4.a, B4.b |
| Resolve rekening | B5.1 | `inter_account_transfer/service.py:172-200` | B5.1.a/b |
| Nomor | B5.2 | `service.py:203-213` | B5.2.a–c |
| Header | B5.3 | `service.py:215-224` | B5.3 |
| Journal block/header | B5.4 | `service.py:228-243` | B5.4 |
| Transactionitem | B5.5 | `service.py:248-257, 280-289` | B5.5.src/dst |
| Accounttransactionitem | B5.6 | `service.py:258-263, 290-295` | B5.6 |
| Saldo | B5.7 | `service.py:264-267, 296-299` | B5.7 |
| Journalitem | B5.8 | `service.py:269-277, 301-309` | B5.8 |
| Riwayat | B5.9 | `service.py:312-318` | B5.9 |
| Registrasi dispatcher | B5 | `authorization/service.py:47` | – |

---

<a id="catatan-review"></a>
## Catatan review

| # | Temuan ⚠ | Rujukan | Dampak |
|---|---|---|---|
| 1 | `otorisasi.entity_config` DB dev tidak berisi `transfer_antar_rekening` (28 baris, tanpa entity ini). `save_and_submit` melempar 400 sebelum membuat submission. Seed hanya di file seed dengan `menu_key='keuangan.monitoring.otorisasi'` (kunci lama). | `authorization/service.py:592-594`; `infra/db/migrations/seed/seed-otorisasi-entity-config.sql:11` | Transfer tidak dapat diajukan di dev; pastikan data produksi dan menu_key sesuai (entity lain memakai `finance.monitoring.authorization`). |
| 2 | Entity tidak ada di `_ENTITY_MENU` BFF → `my-submissions`/hapus draft untuk `transfer_antar_rekening` ditolak 403; tidak ada renderer/menu untuk melihat status pengajuan; daftar FE hanya transaksi posted. | `bff-api/…/monitoring.py:16-34,140-150`; `FundTransferListView.vue:72-93` | Maker tidak bisa melihat/menghapus draft atau alasan penolakan. |
| 3 | Tidak ada pemetaan limit (`ENTITY_TRANSACTION_CODE`) → tidak pernah auto-authorize; FE memiliki cabang `AUTHORIZED` yang tak terjangkau. | `authorization/service.py:433-441`; `FundTransferCreateView.vue:112` | Semua transfer harus di-approve; kode FE mati. |
| 4 | Tidak ada validasi saldo sumber (tampilan saldo FE hanya informatif) dan saldo bisa menjadi negatif. | `service.py:264-267` | Risiko saldo kas/bank minus. |
| 5 | Tidak ada validasi BE bahwa rekening sumber/tujuan berada di cabang yang sama dengan `branch_code` / hak user; lookup FE membatasi cabang hanya untuk user single-access. Payload manipulasi dapat memindahkan dana rekening cabang lain. | `router.py:76-100`; `service.py:172-200` | Celah otorisasi data (lintas cabang) pada jalur tulis. |
| 6 | `actual_date` tidak divalidasi saat simpan (parse di dispatch); `description`/`reference_no` tidak dibatasi panjang di BE (`varchar(100)`/`varchar(30)`). Kegagalan baru muncul setelah approve. | `schema.py:10-16`; DB `transaction.transaction` | Submission lolos tetapi dispatch gagal → bolak-balik `PENDING`. |
| 7 | `isposted=false` literal ke kolom `varchar` → kemungkinan tersimpan `'false'`; `authuser`/`authdate` NULL. | `service.py:220`; DB `transaction.transaction.isposted` | Filter berbasis `'T'/'F'` bisa melewatkan baris; verifikasi hasil dispatch nyata. |
| 8 | Urutan UPDATE saldo tidak berurutan nomor rekening → potensi deadlock transfer silang; tidak ada `FOR UPDATE` eksplisit. | `service.py:264-267,296-299` | Dispatch gagal acak (kembali `PENDING`). |
| 9 | `_LIST_SELECT` memakai `LEFT JOIN` ke `transactionitem` per `mutationtype` 'C' dan 'D'; transaksi TI legacy dengan >1 item per sisi akan menghasilkan baris ganda sementara `total` memakai `COUNT(DISTINCT)`. | `service.py:14-38,70-78` | Ketidaksesuaian jumlah baris dan pagination pada data legacy. |
| 10 | Error FE hanya `Alert` (tanpa `toast.error`); 422 pydantic tanpa pesan terbaca; `CashAccountOption.accountno` salah nama field. | `FundTransferCreateView.vue:115-117,17-24`; `api-python/app/main.py:157-180` | UX & konsistensi aturan feedback. |
| 11 | `module` submission diisi `'keuangan.transaksi.transfer-antar-rekening'` (kunci menu lama, konstanta `_MENU` router), sedangkan entity lain memakai `'keuangan'`. | `router.py:14,95-96` | Filter submission berbasis `module` tidak seragam. |
| 12 | `transactionitem.refaccountname` tidak diisi untuk TI (GT mengisi) dan `accounttransactionitem.accounttitype/fundentity` NULL (GT mengisi). | `service.py:250-254,259-262` | Laporan yang bergantung pada kolom tsb. perlu penanganan NULL. |
| 13 | `schema.CashAccountLookupRow.cash_account_type` mendokumentasikan `A/K/L`, data dev bernilai `A/P/R`. | `schema.py:24`; DB `transaction.cashaccount` | Dokumentasi schema tidak sesuai data. |
