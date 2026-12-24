# Specs: LPJ / Pengembalian Uang Muka — Parity Legacy
**Portal**: zakat
**Domain**: `finance` (menu key `finance.transactions.cash_advance_lpj` — existing, tidak ada key baru)
**Tipe**: Approval (maker-checker) — custom posting
**Legacy Ref**: `docs/legacy-apps/core/` — `dialogs/Transaksi/fCashAdvanceReturn*`, `fCARProduct*`, `fCARGL*`; `scripts/Transaction/GeneralTransaction.py::CashAdvanceReturn` (L870–1005)
**Input**: `MIGRATION_ANALYSIS.md` (folder ini) — gap #1–#18
**Tanggal**: 2026-12-24

## Konteks

Form LPJ uang muka (`transactioncode='CAR'`) di isf-app baru hanya mendukung pengembalian **penuh** (nominal kas = nominal UM).
Legacy mendukung **LPJ sebagian**: selisih UM dibukukan lewat item Penyaluran (D) dan item Amil/GL (G), sisanya dikembalikan ke kas.
Dokumen ini mendefinisikan parity-nya, menutup celah keamanan (server tidak boleh percaya `ref_amount` / `amount` / `fund_entity` dari klien),
menambah budget return, `paid_to`, dan cetak kwitansi.

## Keputusan User (final)

| # | Keputusan |
|---|---|
| 1 | Ashnaf item D = enum **legacy**: `F` Fakir, `M` Miskin, `G` Gharimin, `H` Hamba Sahaya, `I` Ibnu Sabil, `U` Mualaf, `S` Fisabilillah, `L` Lainnya. Subset `F,G,H,I,M,S,U` ada di `glinterfaceidentifier.ashnaf` (nilai DB: A,F,G,H,I,M,S,U). `L` **otomatis** bila `fund_entity != 1`. |
| 2 | Lookup Kode GL item G = akun detail (`is_detail='T'`) **kecuali** `account_code LIKE '6%'` (`transaction.account`). |
| 3 | Budget return **diimplementasi** (bagian "Budget return"). Kode Budget per item D/G **dihapus** (legacy tidak memakainya). |
| 4 | Masuk scope: `paid_to` → `transaction.paidto` (default user login), `receivedfrom` = nama karyawan, **kwitansi** (dari transaksi AUTHORIZED), **tolak kas amil (`isamilaccount='T'`) + item D** di server & UI. |
| 5 | **Tidak lintas cabang**: item CA & kas harus cabang sesi (`resolve_branch`) walau `branch_access='all'`. |
| 6 | `ref_amount`, `fund_entity`, `amount` kas **dihitung server dari DB**; item CA harus milik `employee_id`; Σ items ≤ ref_amount. |
| 7 | `amount` kas = `ref_amount − Σ items` (≥ 0); item kas **tidak dibuat** bila 0. Fix sementara commit `50641ffb` (amount read-only = ref) digantikan form baru. |

## Alur Data

### Submit → otorisasi → dispatcher

Entity otorisasi: **`uang_muka_pengembalian`** (sudah ada — dispatcher di `monitoring/authorization/service.py:146`,
display resolver `display.py::_w_uang_muka_pengembalian`, renderer FE `components/authorization/payload/CashAdvancePayload.vue`).
Tidak ada `ENTITY_TRANSACTION_CODE` / `ENTITY_AMOUNT_EXTRACTOR` untuk entity ini → tidak pernah auto-AUTHORIZED, **selalu PENDING** (fail-closed; tidak diubah).

```mermaid
sequenceDiagram
  actor Maker as Inputer (KEU/ACC)
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant OTO as otorisasi.submission
  actor Checker as Supervisor
  participant DB as mziss_laz

  Maker->>Vue: Buka Input LPJ, pilih karyawan → UM open → kas
  Vue->>BFF: GET /api/finance/transaction/cash-advance-settlement/lookup/open-cash-advance?employee_id
  Note over BFF: branch = resolve_branch(session) — SELALU, termasuk branch_access='all'
  BFF->>API: proxy (branch_code wajib)
  API->>DB: SELECT item CA (authstatus 'T', belum LPJ, cabang = branch)
  Maker->>Vue: Tambah item D / G, lihat "Nilai dikembalikan" = ref − Σ items
  Maker->>Vue: Simpan
  Vue->>BFF: POST /api/finance/transaction/cash-advance-settlement {payload §Endpoint}
  Note over BFF: require_menu(cash_advance_lpj) · user_id & branch dari session, bukan body
  BFF->>API: POST ?user_id&branch_code (proxy)
  API->>API: normalize_payload(): hitung ulang ref_amount, amount, fund_entity UM dari DB; validasi §Aturan Validasi
  API->>OTO: save_and_submit(entity='uang_muka_pengembalian') → PENDING (hold guard: 1 pengajuan/UM)
  OTO-->>Vue: {id, status:'PENDING'}
  Vue-->>Maker: Toast "Diajukan, menunggu otorisasi" (BUKAN nomor transaksi)

  Checker->>BFF: POST /monitoring/authorization/.../approve
  BFF->>API: approve → status PROCESSING (<1s)
  API-->>Checker: PROCESSING
  Note over API: BackgroundTask
  API->>API: create_from_payload(payload, user_id=maker, branch_code)
  API->>DB: 1 conn.transaction(): re-validasi + INSERT transaction/items/ati/journal/info/budget return
  DB-->>API: transaction_id
  API->>OTO: status AUTHORIZED, result_entity_id = transaction_id
  Note over Maker,Vue: Nomor KK-... baru ada di sini → kwitansi dicetak dari daftar LPJ (Fase B)
```

### Jurnal per kasus

Semua item: `parameterjournalid='10'`, journal type/tag `CAR`, `transaction.amount = ref_amount` (bukan nominal kas — parity legacy).
Kredit UM selalu `ref_amount`; Σ Debit = kas + Σ D + Σ G = `ref_amount` (dijaga `assert_balanced`).

```mermaid
flowchart TB
  subgraph A["Kasus A — Penuh (Σ items = 0)"]
    A1["Cr UM karyawan = ref"] --- A2["Dr Kas = ref"]
  end
  subgraph B["Kasus B — Sebagian + G (0 < Σ < ref)"]
    B1["Cr UM = ref"] --- B2["Dr Kas = ref − ΣG"] --- B3["Dr GL (G) = ΣG, per item, type 'G', tanpa ati"]
  end
  subgraph C["Kasus C — Habis dibelanjakan (Σ = ref)"]
    C1["Cr UM = ref"] --- C2["Dr item D/G = ref"] --- C3["TANPA item kas, TANPA budget return, returnamount = 0"]
  end
  subgraph D["Kasus D — Ada item Penyaluran (D)"]
    D1["Cr UM = ref"] --- D2["Dr Kas = ref − Σ"] --- D3["Dr Z = amount, GL = gl_for_distribution(fund_account_no, produk, ashnaf), ati accounttitype='Z', saldo produk − amount"]
  end
```

| Kasus | Item `transactionitem` (urutan insert) | `accounttransactionitem` | Saldo `financialaccount` | `cashadvancereturninfo.returnamount` |
|---|---|---|---|---|
| A | C UM (type 'A'), D kas (type 'A') | UM: `accounttitype='C', cattype='C', fundentity=<CA asal>`; kas: hanya `accountno` | UM −ref, kas +ref | = ref |
| B | + D G (type 'G'): `glnumber=accountcode=refaccountno=kode GL`, `refaccountname=nama akun` | G: **tidak ada** baris ati | UM −ref, kas +(ref−ΣG) | = ref − ΣG |
| C | C UM, D item saja | — | UM −ref | **0** |
| D | + D produk (type 'A'): `refaccountno=product_account_no`, `accountcode=GL distribusi` | `accounttitype='Z'`, `cattype=NULL`, `ashnaf` (= item bila fund_entity=1, else 'L'), `fundentity`, `fundaccountno`, `distributionitemaccount`, `isupdatebalance='T'` | produk −amount | = kas |

Journal item `source_class_id`: UM `CAReturnTransactItem`, kas `AccountTransactionItem`, D `ZakahDistTransactItem`, G `GLTransactionItem`.
GL UM = `gl_for_receivable`; GL kas = `gl_for_cash_account`; GL D = `gl_for_distribution` (fundcategory 'T'→'I' sudah di helper).
Mutasi `parameterjournalid='10'`; `JournalCodeCredit='PAK-I'` legacy = dead code → tidak dimigrasi.

### Budget return (kasus kas > 0)

```mermaid
flowchart LR
  S["CA asal: SELECT budgetid FROM budgettransaction WHERE transactionitemid = ref_item_id"] -->|"tidak ada / budgetid ≤ 0"| N["skip"]
  S -->|"budgetid > 0 DAN cash_amount > 0"| I["INSERT budgettransaction(transactionitemid = item kas CAR, budgetid, budgettranstype='R', transactionid=NULL)"]
  I --> U["UPDATE transaction.budget SET realization = realization − cash_amount WHERE budgetid"]
```
Nilai pengurang = **nominal kas saja** (parity `CreateBudgetTransactionReturn`), bukan ref_amount dan bukan Σ items.
Item D/G **tidak** membuat `budgettransaction` (terverifikasi data dev: 38 baris CAR semuanya type 'A' pada item kas).
`budgettransaction` PK = `transactionitemid` → satu baris per item kas, aman dari duplikat. `UPDATE budget` memakai `FOR UPDATE` pada baris budget (urut ID) bila ada kontensi.

## Endpoint Contract

Prefix BFF: `/api/finance/transaction/cash-advance-settlement` · prefix api-python: `/api/transaction/cash-advance-settlement` · menu key semua: `finance.transactions.cash_advance_lpj`.
Nama field English snake_case. Aksi sub-key (`.tambah/.detail`) **tidak** ditambah (satu key, pola existing).

### POST `/` (BFF) → POST `` (api-python) — submit LPJ
**Auth**: `require_menu("finance.transactions.cash_advance_lpj")`
**Body**:
```json
{
  "actual_date": "2026-12-24",
  "employee_id": "E0012",
  "employee_name": "Budi Santoso",
  "ref_transaction_no": "KK-2026-001-LAZ-0001888",
  "ref_transaction_item_id": 123456,
  "cash_account_no": "1101.001",
  "fund_account_no": "C02021.001.000",
  "reference_no": "KWT-001",
  "description": "LPJ kegiatan X",
  "paid_to": "RAIS",
  "items": [
    { "item_type": "D", "product_account_no": "C02021.002.000", "ashnaf": "S", "fund_entity": 1, "amount": 2163000, "description": "Penyaluran fisabilillah" },
    { "item_type": "G", "gl_code": "530310", "amount": 5981800, "description": "Biaya perjalanan" }
  ]
}
```
Catatan field:
- **Dihapus dari kontrak**: `fund_entity` (header), `ref_amount`, `amount`, `total_amount`. Bila klien lama tetap mengirim, **diabaikan** (tidak ditolak) — server menimpa dengan nilai hitungan sebelum disimpan ke `submission.payload` agar tampilan supervisor memakai angka sebenarnya.
- `employee_name` hanya display (resolver otorisasi memeriksa `nameMismatch`); `receivedfrom` diisi dari **nama karyawan DB**, bukan body.
- `paid_to`: kosong → `user_id` sesi (uppercase). Maks 100 char.
- `fund_account_no`: wajib bila ada item D; abaikan/`null` bila tanpa D.
- `items` boleh kosong (= Kasus A). Maks 100 item.
- `item_type='D'` → wajib `product_account_no`, `fund_entity` (1–5), `ashnaf` (wajib hanya bila `fund_entity=1`; selainnya diabaikan & disimpan `'L'`).
- `item_type='G'` → wajib `gl_code`. `ashnaf`/`fund_entity`/`product_account_no` diabaikan.
- **Tidak ada** `branch_code` per item; `branch_code` body hanya dibaca BFF `resolve_branch` (single-access: ≠ primary → 403 `BRANCH_DENIED`).

**Response 200** (submission, bukan transaksi):
```json
{ "data": { "id": 981, "status": "PENDING", "preview": { "ref_amount": 18200000, "total_items": 8144800, "cash_amount": 10055200 } }, "meta": { "request_id": "..." } }
```
`preview` hasil hitung server (untuk konfirmasi UI). **Error**: 422 `VALIDATION_ERROR` (pesan Indonesia, lihat §Aturan Validasi), 403 `BRANCH_DENIED`/`MENU_DENIED`, 409 (hold: UM sudah punya pengajuan PENDING/PROCESSING).

### GET `/lookup/open-cash-advance?employee_id=` — (extend)
Cabang **wajib** (`resolve_branch`) → api-python `branch_code` wajib (422 bila kosong). Tambahan response: tidak ada kolom baru; filter `t.branchcode = $branch`, `authstatus='T'`, `returntransactionitemid IS NULL` (existing) + **tidak ada pengajuan PENDING/PROCESSING** untuk item yang sama (`otorisasi.submission.payload->>'ref_transaction_item_id'`).
```json
{ "data": { "rows": [ { "transactionid": 1, "transaction_no": "KK-...", "actual_date": "2026-12-01", "description": "...", "amount": 18200000, "transactionitemid": 123456 } ] } }
```

### GET `/lookup/cash-account?search=` — (baru, menggantikan pemakaian `cash-advance/lookup/cash-account` di form LPJ)
Filter: `fa.status='A'`, `fa.branchcode = $branch`, `fa.currencycode='IDR'`. LIMIT 100. FE memakai ini untuk Kas/Bank + auto-isi Sumber Dana.
```json
{ "data": { "rows": [ { "cash_account_no": "1101.001", "cash_account_name": "Kas Operasional", "fund_category": "T", "is_amil_account": false, "fund_account_no": "C02021.001.000", "fund_account_name": "Infaq Tidak Terikat" } ] } }
```
`is_amil_account = (cashaccount.isamilaccount = 'T')`; `fund_account_no` = `productaccount` dari `cashaccount.productid` (cabang + IDR), `null` bila tak ada.

### GET `/lookup/fund-product-account?cash_account_no=` — (baru) "Sumber Dana"
Padanan legacy `lookupFundProductAccount`: `productaccount`+`product`, `product.status='A'`, `financialaccount.branchcode=$branch`, `currencycode='IDR'`, `producttype IN ('C','Z')` dan `fundcategory` = kategori kas (I↔T ekuivalen) **atau** `fundcategory IS NULL`. Kategori diturunkan server dari `cash_account_no` (bukan param klien — hindari manipulasi filter).
```json
{ "data": { "rows": [ { "account_no": "C02021.001.000", "account_name": "...", "product_code": "...", "fund_category": "T" } ] } }
```

### GET `/lookup/dist-product?search=` — (baru) "Produk" item D
Padanan legacy `VProduct`: `product.status='A'`, `financialaccount.branchcode=$branch`, `((currencycode='IDR' AND producttype='G') OR producttype='J')`. LIMIT 100.
```json
{ "data": { "rows": [ { "account_no": "C02021.002.000", "account_name": "Program X", "product_id": 7, "product_code": "...", "fund_category": "Z", "suggested_fund_entity": 1 } ] } }
```
`suggested_fund_entity`: Z→1, I/T→2, W→3, A→4, N→5 (reuse `FUND_ENTITY_MAP` di `fund_distribution/schema.py`; hanya saran UI — user boleh ubah seperti legacy).

### GET `/lookup/gl-account?search=` — (baru) "Kode GL" item G
`transaction.account` `is_detail='T' AND account_code NOT LIKE '6%'`; `search` pada code/name (LOWER LIKE, parameterized); LIMIT 100 (≥2 karakter di FE; kosong → 100 pertama). **Bukan** reuse `amil_expense/lookup/gl-account` (filter beda: `account_type='X'`, `fl_cpa_accountcode='310301'`); fungsi baru di modul ini, SQL meniru `receivable/service.py::lookup_gl_accounts` + filter `NOT LIKE '6%'`.
```json
{ "data": { "rows": [ { "account_code": "530310", "account_name": "Biaya ..." } ] } }
```
Data dev: 368 dari 435 akun lolos filter.

### GET `/{transaction_id}` — detail LPJ (Fase B, untuk kwitansi)
`branch_scope(request)` → `scope_branch` (single-access: cabang lain → 404). Hanya `transactioncode='CAR'`.

### GET `/{transaction_id}/receipt` — data kwitansi (Fase B)
Hanya `authstatus='T'` (belum authorized → 404). Pola sama dengan `fundraising/donation_confirm_service.py::get_receipt` (JSON; FE `window.print`).
```json
{
  "data": {
    "transaction_no": "KK-2026-001-LAZ-0001888",
    "received_from": "Budi Santoso",
    "paid_to": "RAIS",
    "ref_transaction_no": "KK-2026-001-LAZ-0001800",
    "amount": 6000000, "amount_in_words": "enam juta rupiah",
    "organization_name": "<transaction.parameterglobal COMPNAME>",
    "printed_by": "RAIS", "printed_at": "2026-12-24T10:00:00+07:00",
    "paid_date": "2026-12-24", "description": "...", "currency_symbol": "Rp",
    "lines": [ { "line": 1, "account_code": "530310", "account_name": "...", "description": "...", "amount": 5981800 } ],
    "cash_amount": 18200, "total": 6000000
  }
}
```
`amount` = `transaction.amount` (= ref_amount, parity `Voucher.GetKwitansiVoucherKredit`: `Total = oTran.Amount`). Terbilang: `app/shared/terbilang.py`. Tanpa PII selain nama karyawan & `paid_to`.

## Aturan Validasi

Server = sumber kebenaran (dijalankan dua kali: `normalize_payload` saat submit, lalu ulang di `create_from_payload`). Client hanya UX.

| # | Aturan | Client | Server | Pesan |
|---|---|:-:|:-:|---|
| V1 | `actual_date` wajib, ISO, periode terbuka (`assert_posting_date_open`) | ✔ | ✔ (dispatcher) | "Tanggal harus diisi" / pesan periode existing |
| V2 | `employee_id`, `ref_transaction_item_id`, `cash_account_no` wajib | ✔ | ✔ | "Karyawan/UM/Kas harus dipilih" |
| V3 | Item CA ada: `accounttitype='C'`, `cattype='D'`, transaction `CA`, `authstatus='T'` | — | ✔ | "Uang muka tidak ditemukan" |
| V4 | Item CA milik `employee_id`: `accountreceivable.employeeid = employee_id` (type 'C') | — | ✔ | "Uang muka milik karyawan lain" |
| V5 | **Cabang**: `ca.branchcode = branch_code` sesi; kas `financialaccount.branchcode = branch_code` | — | ✔ (submit + dispatcher) | "Uang muka/Kas bukan milik cabang Anda" |
| V6 | Belum LPJ: `returntransactionitemid IS NULL` & tak ada submission PENDING/PROCESSING utk item yang sama | ✔ (lookup) | ✔ (+ hold guard 409) | "Uang muka ini sudah memiliki pengembalian (LPJ)" |
| V7 | `ref_amount := transactionitem.amount` item CA (DB). Nilai klien diabaikan | — | ✔ | — |
| V8 | Tiap item `amount > 0`, maks 2 desimal | ✔ | ✔ | "Nilai transaksi tidak boleh negatif atau 0" |
| V9 | **Σ items ≤ ref_amount** (Decimal, 2 desimal) | ✔ | ✔ | "Nilai transaksi melebihi outstanding pemberian" |
| V10 | `cash_amount = ref_amount − Σ items` ≥ 0 (dihitung server; nilai klien diabaikan) | ✔ (read-only) | ✔ | — |
| V11 | Tombol tambah item D/G aktif hanya bila UM (ref) sudah dipilih | ✔ | — | "Pilih / isi dahulu Ref. Transaksi Penyerahan" |
| V12 | Item D: `product_account_no` ada & lolos filter dist-product (cabang, IDR, G/J, status A) | ✔ | ✔ | "Rekening produk %s tidak ditemukan" |
| V13 | Item D: `fund_entity ∈ {1..5}`; `ashnaf ∈ {F,M,G,H,I,U,S}` bila `fund_entity=1`; selain itu `ashnaf` dipaksa `'L'` | ✔ | ✔ | "Ashnaf tidak valid" |
| V14 | Ada item D ⇒ `fund_account_no` wajib, ada di `productaccount`, cabang sesi, IDR, kategori sesuai kas (I↔T) atau NULL | ✔ | ✔ | "Akun produk Sumber Dana tidak ditemukan" |
| V15 | **Kas amil (`isamilaccount='T'`) + ada item D ⇒ ditolak** (legacy NameError) | ✔ (D disembunyikan/disabled) | ✔ | "Kas amil tidak dapat dipakai untuk LPJ dengan item penyaluran" |
| V16 | Item G: `gl_code` ada di `transaction.account`, `is_detail='T'`, tidak berawalan '6' | ✔ | ✔ | "Kode GL tidak valid" |
| V17 | Karyawan punya rekening UM (`accountreceivable` type 'C' di cabang) = rekening item CA asal | — | ✔ | "Karyawan Belum Memiliki Rekening Uang Muka" |
| V18 | Bila `cash_amount = 0` ⇒ item kas, `returnamount`, budget return di-skip; `cash_account_no` tetap wajib (nomor transaksi memakai `cashcode`) | ✔ | ✔ | — |
| V19 | Identitas pelaku `inputer = user_id.upper()` dari sesi BFF, tak pernah dari body | — | ✔ (`require_actor`) | — |

Urutan pengecekan server: V3 → V4 → V5 → V6 → V7 → V8/V9/V10 → V12–V16 → V1 (periode) — pesan paling spesifik muncul dulu; semua `ValueError` → 422 via `safe_error` (tanpa bocor SQL).

## Database

**Tabel**: semua **sudah ada** — tidak ada migrasi, tidak ada DWH view, tidak ada seed baru.
`transaction.transaction`, `transactionitem`, `accounttransactionitem`, `cashadvancereturninfo`, `budgettransaction`, `budget`, `financialaccount`, `transhistoryofchanges`, `journalblock`, + journal via `app.shared.accounting.write_journal`.

**Kolom kunci (INSERT/UPDATE baru atau berubah)**:
| Kolom | Type | Keterangan |
|---|---|---|
| `transaction.paidto` | VARCHAR | **baru diisi**: `paid_to` (default `inputer`) |
| `transaction.receivedfrom` | VARCHAR | **baru diisi**: nama karyawan dari DB |
| `transaction.batchid` | INTEGER | (opsional, gap #17) reuse pola `_get_or_create_batch` — **keputusan desain D6** |
| `transaction.amount` | NUMERIC | = `ref_amount` (DB), bukan nominal kas |
| `accounttransactionitem.fundentity` (item UM) | INTEGER | dari `ati.fundentity` item CA asal (bukan hardcode 4) |
| `accounttransactionitem.accounttitype='Z'` + `ashnaf, fundaccountno, distributionitemaccount` | — | item D |
| `cashadvancereturninfo.returnamount` | double | = nominal kas (0 pada Kasus C) |
| `budgettransaction`, `budget.realization` | — | budget return bersyarat |

**Discriminators** (hardcoded di query):
- `transactioncode = 'CAR'`, `channelcode = '10'`, `authstatus = 'T'` (diset dispatcher saat AUTHORIZED), `parameterjournalid = '10'`
- `transactionitemtype = 'A'` (UM/kas/produk) | `'G'` (GL amil)
- UM kredit: `ati.accounttitype='C' AND cattype='C'`; CA asal: `accounttitype='C' AND cattype='D'`; item D: `accounttitype='Z'`, `cattype NULL`
- `budgettranstype = 'R'` (return) — `'A'` = realisasi CA
- `accountreceivable.accountreceivabletype = 'C'`
- Nomor: `KK-{yyyy}-{branch}-{cashcode}-{seq7}`; jurnal `CAR.{yyyy}.{mm}.{seq7}` (existing)

## Menu Key

| Key | Label | Roles |
|---|---|---|
| `finance.transactions.cash_advance_lpj` | `LPJ Uang Muka` | KEU, ACC, SPVKEU (seed existing; tidak diubah, AllowedGroups `.mnu` tak diverifikasi ulang) |
| `finance.monitoring.authorization` | `Otorisasi` | supervisor approver (existing) |

Endpoint baru (lookup, detail, receipt) **memakai key yang sama**. Tidak ada seed baru; `menu-keys.ts` & route `meta.menu_key` tidak berubah kecuali route kwitansi (Fase B) yang memakai key existing.

## Keamanan

- **Menu key & aksi**: satu key `finance.transactions.cash_advance_lpj`; approve = `finance.monitoring.authorization` aksi `edit`.
- **Scope cabang** (keputusan 5 — mengubah perilaku lama): BFF router ini **tidak lagi** memakai `_session()['branch']=''` untuk all-access. Semua lookup & POST memakai `resolve_branch(request, …)`; api-python menerima `branch_code` **wajib** dan memfilter item CA, kas, produk, sumber dana, serta memvalidasi ulang di dispatcher (`branch_code` submission). Detail/kwitansi by-id: `branch_scope(request)` → `scope_branch`. List `GET /` tidak berubah (read-only, scope existing).
- **Maker-checker**: `save-and-submit` entity `uang_muka_pengembalian`; tanpa extractor limit → selalu PENDING (tidak auto-approve). Tambah **hold guard** `uang_muka_pengembalian` di `_HOLD_GUARD_PROVIDERS` (`modul:fungsi`): kunci baris item CA `FOR UPDATE`, pre-validasi payload (V3–V16), tolak 409 bila ada submission PENDING/PROCESSING lain pada `ref_transaction_item_id`. Dispatcher memvalidasi ulang di dalam `conn.transaction()` + `SELECT … FOR UPDATE` pada item CA ⇒ approve ganda / race tidak double-post (`returntransactionitemid` diset dalam transaksi yang sama). Self-approve: kebijakan existing otorisasi (tidak diubah).
- **Anti-manipulasi payload** (celah #10, #11 analisis): `ref_amount`/`amount`/`fund_entity` header **dibuang**; dihitung server dari DB pada submit dan dispatcher. Payload di `submission.payload` ditimpa nilai server agar supervisor menyetujui angka sebenarnya (renderer `CashAdvancePayload.vue` ditambah rincian items).
- **Identitas pelaku**: `user_id` dari session BFF → query → `require_actor`; `inputer = user_id.upper()`; `paid_to` hanya data tampilan/kwitansi (bukan identitas).
- **SQL**: semua SQL parameterized; pencarian `search` via param, bukan interpolasi; `CAST()` bukan `::`.
- **PII / export**: tanpa export. Kwitansi memuat nama karyawan, `paid_to`, nominal, nama lembaga — tanpa NIK/alamat/rekening. Log/audit: jangan log payload penuh.
- Dokumen & E2E tanpa password/DSN/token.

## Komponen FE yang terdampak

- `CashAdvanceLPJCreateView.vue` — rombak: header + grid item D/G + modal tambah/koreksi/hapus (reuse `Modal.vue`, `SearchSelect`, `AmountInput`, `DateField`).
- **`components/modals/CashAdvanceLPJFormModal.vue` = kode mati** (277 baris; grep `CashAdvanceLPJFormModal` di `web-vue/src` = 0 import, hanya disebut di `docs/todos/2026-06-21-001-modular-src-refactor/specs.md`) → **hapus** pada Layer 5.
- `CashAdvancePayload.vue` (renderer otorisasi) — tampilkan items & `cash_amount`; hilangkan banner "berbeda dari nominal awal" (kini normal).
- `CashAdvanceLPJListView.vue` — tombol "Cetak Kwitansi" pada baris authorized (Fase B).

## Kwitansi (Fase B — terpisah, boleh dikerjakan belakangan)

**Temuan pola existing**:
- `fundraising/donation_confirm_service.py::get_receipt` + `DonationReceiptPage.vue` — JSON + `window.print` (Lucide `Printer`), terbilang `app/shared/terbilang.py`, nama lembaga `parameterglobal COMPNAME`. **Dipakai sebagai pola.**
- `generalaffair/stationery` — `report-api` export; `fundraising/bsz/BszPrintPage.vue` — halaman print.
- Legacy: `Transaction.GetKwitansi()` → `Voucher.GetKwitansiVoucherKredit` (template RTF `KwitansiVoucherKredit`, stream "Kwitansi", dokumen Word).

**Desain minimal**: endpoint JSON `GET /{id}/receipt` (api-python + BFF proxy, `branch_scope`) + halaman `CashAdvanceLPJReceiptView.vue` (route `finance-transactions-cash-advance-lpj-receipt`, `/finance/transactions/cash-advance-lpj/:id/receipt`, `meta.menu_key` existing) dengan CSS `@media print`. Tidak butuh report-api / DWH / PDF server-side.
Dicetak dari **daftar LPJ** (baris `auth_status='T'`) dan detail — bukan saat submit (nomor transaksi belum ada). Fase A (posting parity) tidak bergantung pada Fase B.

## Out of scope / Follow-up

1. **`fund_distribution/schema.py::ASHNAF_LIST` bermasalah** (temuan terpisah): memuat `A` Amil, `K` Mualaf, `R` Riqab, tetapi `transaction.glinterfaceidentifier.ashnaf` hanya berisi `A,F,G,H,I,M,S,U` → `K`/`R` tidak punya GL interface (kemungkinan gagal/GL salah saat posting penyaluran biasa); `H`(Hamba Sahaya)/`U`(Mualaf legacy) tidak ada di daftar itu. **Jangan di-reuse** di fitur ini; buat issue/tugas terpisah untuk menyelaraskan Penyaluran.
2. `CARR` (Pengembalian UM RAK) dan `CARB` — tidak dimigrasi.
3. Mode edit legacy (`UpdateTransaction`) — digantikan revisi DRAFT/REJECTED otorisasi.
4. Scope cabang pada list `GET /` untuk all-access, tidak diubah.
5. Template Word/RTF kwitansi legacy tidak dimigrasi (diganti print view HTML).
6. Batch harian `transactionbatch` (gap #17) — lihat keputusan desain D6 (diisi bila reuse murah; tidak memblok).

## Catatan Implementasi

- **Presisi**: hitung dengan `Decimal(str(x))`, quantize `0.01`; simpan `float` hanya saat INSERT (kolom `ekuivalenamount`/`balance` double, `amount` numeric — pola existing `service.py:258-261`). Bandingkan `ref == Σ + kas` dengan `Decimal`.
- **Urutan lock** dispatcher (hindari deadlock): item CA → rekening UM → rekening kas → rekening produk (urut `accountno`) → `budget`.
- **Jurnal**: `build_lines` + `write_journal` dengan `source_class_id` per item; `assert_balanced` bawaan. Σ Debit selalu = `ref_amount` secara konstruksi (kas = ref − Σ), jadi timpang hanya bila bug.
- **`transaction.amount = ref_amount`** walau kas lebih kecil (parity legacy; `list_pengembalian` menampilkan nilai ini). Kolom "Nilai dikembalikan" di list sebaiknya `returnamount` (join `cashadvancereturninfo`) — evaluasi UI Layer 5, bukan blocker.
- **Kasus C** (`cash_amount=0`): tanpa item kas ⇒ `cashadvancereturninfo` tetap dibuat (`returnamount=0`), penanda LPJ (`ati.returntransactionitemid`) tetap diset.
- **Submit guard hanya cek**, tak menulis; DRAFT/REJECTED revisi melewati guard yang sama (`exclude_submission_id`).
- **Test data parity** (dev): `KK-2026-001-LAZ-0001888/0001889` (kas + G 530310), `KK-2024-001-BPZIS-0003191` (D, ashnaf 'S', fundentity 2, fundaccountno `C02021.001.000`, GL 520204).
- **Fix sementara** `service.py:164-168` (tolak `ref != amount`) dan `fund_entity` default 4 — dihapus bersama rombakan.
- Restart `api-python bff-api web-vue` setelah semua layer; backend memakai bind-mount (reload) tetapi BFF router baru perlu restart.
