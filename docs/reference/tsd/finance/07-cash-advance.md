# TSD Finance — Uang Muka: Penyerahan & LPJ/Pengembalian (`uang_muka` · `uang_muka_pengembalian` · KK / CA / CAR)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance 07 · Uang Muka (dua sub-fungsi dalam satu dokumen) |
| Fungsi ① | **Penyerahan Uang Muka** — kas/bank keluar, piutang uang muka pegawai (akun AR tipe `C`) bertambah |
| Fungsi ② | **LPJ / Pengembalian Uang Muka** — pengembalian dana ke kas/bank, menutup satu baris penyerahan |
| Portal | Zakat (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | ① `finance.transactions.cash_advance` · ② `finance.transactions.cash_advance_lpj` (`web-vue/src/shared/constants/menu-keys.ts:42-43`) |
| `entity_type` | ① `uang_muka` · ② `uang_muka_pengembalian` (FROZEN) |
| Kode transaksi | Limit: ① `KK` (`ENTITY_TRANSACTION_CODE`, `monitoring/authorization/service.py:438-446`) · ② **tidak ada mapping**. Nilai `transaction.transactioncode` yang ditulis: ① `'CA'` · ② `'CAR'` (⚠ bukan `KK`/`EAR`/`PEAR`; lihat Catatan review) |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/cash-advance/{CashAdvanceListView,CashAdvanceCreateView}.vue` · `.../cash-advance-lpj/{CashAdvanceLPJListView,CashAdvanceLPJCreateView}.vue` · `modules/finance/routes.ts:219-241` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:535-702` (`cash_advance_router`, `cash_advance_settlement_router`) · `bff-api/app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/finance/transaction/cash_advance/{router,schema,service}.py` · `.../cash_advance_settlement/{router,schema,service}.py` · dispatcher terdaftar di `finance/monitoring/authorization/service.py:41-44` |

> Semua rujukan `file:baris` relatif ke `apps_zakat/`. Mekanisme maker-checker umum (save-and-submit, approve, dispatch, sweeper)
> **tidak diulang** di sini — lihat [00-authorization.md](00-authorization.md) ([#cell-b3](00-authorization.md#cell-b3) save-and-submit ·
> [#cell-b5](00-authorization.md#cell-b5) approve · [#cell-b6](00-authorization.md#cell-b6) dispatch).

> ⚠ **Status verifikasi terhadap DB dev (`mziss_laz_dev`, dicek read-only 2026-12-07).** Dispatcher ① dan ② menulis ke kolom/objek yang
> **tidak ada** di DB dev (mis. `transaction.transactionbudget`, `transaction.seq_accountno`, `cashaccount.cashaccountno`, kolom `financialaccount.isactive`, …) dan
> tidak ada satu pun submission `uang_muka` / `uang_muka_pengembalian` di `otorisasi.submission`, sehingga jalur posting **belum pernah dieksekusi** di dev.
> Dokumen ini menjelaskan **perilaku kode apa adanya**; setiap ketidakcocokan ditandai ⚠ pada cell terkait dan dihimpun di [Catatan review](#catatan-review).

## Ringkasan

- Kedua fungsi **wajib lewat otorisasi**: BFF → api-python `POST …` → `otorisasi_svc.save_and_submit(...)`. Tabel transaksi **tidak disentuh** sampai dispatcher berjalan.
- Dispatcher berjalan dalam **satu transaksi DB** (`conn.transaction()`), dipanggil oleh mesin otorisasi: otomatis bila total ≤ limit user, atau lewat BackgroundTask setelah supervisor approve.
- ① Penyerahan membentuk: (bila perlu) akun AR pegawai + header `transaction` + 2 pasang `transactionitem`/`accounttransactionitem`, opsional `transactionbudget` & `cashadvancememoinfo`. **Tidak ada** jurnal, update saldo, batch, maupun riwayat di kode ini.
- ② LPJ membentuk: header `transaction` (`CAR`) + `journalblock`/`journal`/2 `journalitem` + 2 `transactionitem`/`accounttransactionitem` + UPDATE saldo 2 akun + UPDATE `returntransactionitemid` pada item penyerahan + `cashadvancereturninfo` + `transhistoryofchanges`.
- Tidak ada edit/hapus: `PUT`/`DELETE /transaction/cash-advance/{id}` → `501 Not yet implemented`; LPJ tidak punya endpoint ubah/hapus.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["① CashAdvanceCreateView<br/>pilih karyawan, rekening kas, nominal<br/>[A2.1 · A4.1]"]
        F2["② CashAdvanceLPJCreateView<br/>karyawan → uang muka terbuka → rekening kas<br/>[A2.2 · A3.2 · A4.2]"]
        FL["Daftar ①/② (filter + paging)<br/>[A5]"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["require_menu(KEY) · resolve_branch<br/>user_id & branch_code → query<br/>[B1]"]
    end
    subgraph API["api-python"]
        R1["router POST / (CashAdvanceCreate | CashAdvanceSettlementCreate)<br/>[B2 · B3]"]
        SS["otorisasi_svc.save_and_submit<br/>limit KK / (tanpa mapping)<br/>[B4]"]
    end
    subgraph DB1["① SEBELUM APPROVE"]
        S1[("INSERT otorisasi.submission<br/>PENDING (dev: selalu PENDING)")]
    end
    subgraph DB2["② SESUDAH APPROVE — dispatcher (1 transaksi DB)"]
        D1["① create_from_payload (cash_advance)<br/>[B5.1–B5.6]"]
        D2["② create_from_payload (cash_advance_settlement)<br/>[B6.1–B6.10]"]
        W1[("financialaccount* · accountreceivable* · transaction<br/>transactionitem · accounttransactionitem<br/>transactionbudget* · cashadvancememoinfo")]
        W2[("transaction · journalblock · journal · journalitem<br/>transactionitem · accounttransactionitem<br/>financialaccount (UPDATE) · accounttransactionitem (UPDATE)<br/>cashadvancereturninfo · transhistoryofchanges")]
    end
    F1 --> B1
    F2 --> B1
    B1 --> R1 --> SS --> S1
    S1 -- "approve / auto" --> D1 --> W1
    S1 -- "approve / auto" --> D2 --> W2
    FL -. "GET (lihat A5: path FE ≠ BFF)" .-> B1
```

`*` = hanya dibuat bersyarat (pegawai belum punya akun AR / `budget_id>0`). Fase ① = tidak ada perubahan tabel transaksi; fase ② = semua tulisan di bawah satu `conn.transaction()`.

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses (①+②) | FE | – | A2.x |
| [A2.1](#cell-a2-1) · [A2.2](#cell-a2-2) | Layar & komponen ① Penyerahan · ② LPJ | FE | A1 | A3.x |
| [A3.1](#cell-a3-1) · [A3.2](#cell-a3-2) | Lookup & data awal ① · ② | FE | A2.x | A4.x |
| [A4.1](#cell-a4-1) · [A4.2](#cell-a4-2) | Simpan / ajukan ① · ② | FE → SIMPAN | A3.x | B1 |
| [A5](#cell-a5) | Aksi lain: daftar, filter, paging (tanpa edit/hapus) | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route (①+②) | SIMPAN | A4.x | B2.x |
| [B2.1](#cell-b2-1) · [B2.2](#cell-b2-2) | Model input ① · ② | SIMPAN | B1 | B3.x |
| [B3.1](#cell-b3-1) · [B3.2](#cell-b3-2) | Validasi ① · ② | SIMPAN | B2.x | B4 |
| [B4](#cell-b4) | Simpan submission & limit | SIMPAN | B3.x | [00#cell-b5](00-authorization.md#cell-b5) |
| [B5.1](#cell-b5-1)–[B5.6](#cell-b5-6) | Dispatcher ① Penyerahan: akun AR pegawai, nomor, `transaction`, item, budget, memo | DISPATCH | [00#cell-b6](00-authorization.md#cell-b6) | B7 |
| [B6.1](#cell-b6-1)–[B6.10](#cell-b6-10) | Dispatcher ② LPJ: validasi item CA … riwayat | DISPATCH | [00#cell-b6](00-authorization.md#cell-b6) | B7 |
| [B7](#cell-b7) | Hasil & error | HASIL | B4, B5.x, B6.x | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2.1](#cell-a2-1) / [A2.2](#cell-a2-2) / [A5](#cell-a5)

| Route (path) | Route name | `meta.menu_key` | View | Rujukan |
|---|---|---|---|---|
| `/finance/transactions/cash-advance` | `finance-transactions-cash-advance` | `finance.transactions.cash_advance` | `CashAdvanceListView.vue` | `routes.ts:219-223` |
| `/finance/transactions/cash-advance/create` | `finance-transactions-cash-advance-create` | `finance.transactions.cash_advance` | `CashAdvanceCreateView.vue` | `routes.ts:224-229` |
| `/finance/transactions/cash-advance-lpj` | `finance-transactions-cash-advance-lpj` | `finance.transactions.cash_advance_lpj` | `CashAdvanceLPJListView.vue` | `routes.ts:230-235` |
| `/finance/transactions/cash-advance-lpj/create` | `finance-transactions-cash-advance-lpj-create` | `finance.transactions.cash_advance_lpj` | `CashAdvanceLPJCreateView.vue` | `routes.ts:236-241` |

```python
# guard global (app/router/guards.ts:25-28)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})   # akses ditolak di sisi FE
# tombol "Input Baru" di list:
v-if auth.hasMenu('finance.transactions.cash_advance')        # CashAdvanceListView.vue:132
v-if auth.hasMenu('finance.transactions.cash_advance_lpj')    # CashAdvanceLPJListView.vue:125
```

- Hanya aksi **create** yang ada. Tidak ada tombol edit/hapus/cetak pada ① maupun ②.
- Guard FE bersifat kosmetik; penegakan sebenarnya di BFF ([B1](#cell-b1)). Tombol/halaman `create` hanya dicek `hasMenu` (tanpa sub-key aksi `tambah`) — BFF memeriksa aksi `tambah` untuk `POST`.

<a id="cell-a2-1"></a>
### Cell A2.1 · Layar & komponen — ① Penyerahan

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3.1](#cell-a3-1)

`CashAdvanceCreateView.vue` (kartu "Penyerahan Uang Muka"). State `form` pada `:30-39`; validasi `validate()` pada `:80-86`.

| Label | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Tanggal | `form.actual_date` (default `todayIso()`) | ISO `YYYY-MM-DD` | ya | "Tanggal harus diisi" | `DateField` |
| Karyawan | `selectedEmployee` → `form.employee_id`, `form.employee_name` | `number` / `string` | ya | "Karyawan harus dipilih" | `SearchSelect` (`remote`, `@search` → lookup employee) |
| Rekening Kas | `selectedCashAccount` → `form.cash_account_no` | `string` | ya | "Rekening kas harus dipilih" | `SearchSelect` |
| Nominal | `form.amount` | `number\|null` | ya | `> 0` ("Nominal harus lebih dari 0") | `AmountInput` |
| No. Referensi | `form.reference_no` | `string` | tidak | – | `Input` |
| Keterangan | `form.description` | `string` | tidak | – | `Input` |
| Penerima Dari | `form.received_from` | `string` | tidak | – | `Input` |
| *(tersembunyi)* | `budget_id: 0`, `real_memo_id: 0`, `fund_entity: 4` | konstanta | – | ditambahkan saat submit (`:92-97`) | – |

> Opsi `budget_id` dan `real_memo_id` **tidak ada di UI** (selalu `0`), walau lookup budget tersedia di BFF/api-python ([A3.1](#cell-a3-1)).

<a id="cell-a2-2"></a>
### Cell A2.2 · Layar & komponen — ② LPJ / Pengembalian

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3.2](#cell-a3-2)

`CashAdvanceLPJCreateView.vue`. State `:39-52`; `validate()` `:99-106`.

| Label | State | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Tanggal | `actualDate` (default `todayIso()`) | ISO | ya | "Tanggal harus diisi" | `DateField` |
| Karyawan | `selectedEmployee` | `EmployeeLookup` | ya | "Karyawan harus dipilih" | `SearchSelect` (`remote`) |
| Uang Muka (yang di-LPJ) | `selectedOpenCA` (`OpenUangMuka`: `transactionid`, `transaction_no`, `actual_date`, `description`, `amount`, `transactionitemid`) | objek | ya | "Pilih transaksi uang muka yang akan di-LPJ"; `disabled` bila karyawan belum dipilih | `SearchSelect` |
| Rekening Kas | `selectedCashAccount` | objek | ya | "Rekening kas harus dipilih" | `SearchSelect` |
| Nominal | `amount` — **diisi otomatis** dari `selectedOpenCA.amount` (watcher `:95-97`), tetap bisa diubah | `number\|null` | ya | `> 0` | `AmountInput` |
| No. Referensi | `referenceNo` | `string` | tidak | – | `Input` |
| Keterangan | `description` — diisi otomatis dari `selectedOpenCA.description` | `string` | tidak | – | `Input` |

<a id="cell-a3-1"></a>
### Cell A3.1 · Lookup & data awal — ① Penyerahan

> 🧭 Tahap: FE · Dari: [A2.1](#cell-a2-1) · Lanjut: [A4.1](#cell-a4-1)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `onMounted` | `GET /api/finance/transaction/cash-advance/lookup/cash-account` | Opsi "Rekening Kas" | `CashAdvanceCreateView.vue:57-62, 107` |
| Mengetik di "Karyawan" (query tidak kosong) | `GET /api/finance/transaction/cash-advance/lookup/employee?search=<q>` | Opsi "Karyawan" | `:47-55` |
| *(tidak dipanggil dari FE)* | `GET …/lookup/budget?search=&actual_date=` | disiapkan BFF/api-python, belum dipakai UI | `transaction.py:573-583` |

Error lookup ditelan (`catch { options = [] }` / `/* silent */`) — tidak ada toast. ⚠ Karena query SQL lookup employee memakai kolom yang tidak ada di DB dev ([B3.1](#cell-b3-1)), dropdown Karyawan akan selalu kosong tanpa pesan.

<a id="cell-a3-2"></a>
### Cell A3.2 · Lookup & data awal — ② LPJ

> 🧭 Tahap: FE · Dari: [A2.2](#cell-a2-2) · Lanjut: [A4.2](#cell-a4-2)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `onMounted` | `GET /api/finance/transaction/cash-advance/lookup/cash-account` (endpoint ①, dipakai bersama) | Opsi "Rekening Kas" | `CashAdvanceLPJCreateView.vue:78-88, 135` |
| Mengetik di "Karyawan" | `GET /api/finance/transaction/cash-advance/lookup/employee?search=<q>` (endpoint ①) | Opsi "Karyawan" | `:54-62` |
| `watch(selectedEmployee)` | `GET /api/finance/transaction/cash-advance-settlement/lookup/open-cash-advance?employee_id=<id>` | Daftar penyerahan yang belum di-LPJ; bila kosong → toast "Tidak ada uang muka yang belum di-LPJ untuk karyawan ini" | `:64-76, 90-93` |

<a id="cell-a4-1"></a>
### Cell A4.1 · Simpan / ajukan — ① Penyerahan

> 🧭 Tahap: SIMPAN · Dari: [A3.1](#cell-a3-1) · Lanjut: [B1](#cell-b1)

```python
async def submit():                                   # CashAdvanceCreateView.vue:88-105
    if not validate(): return                         # A2.1
    loading = True
    try:
        await api.post('/api/finance/transaction/cash-advance',
                       {**form, 'budget_id': 0, 'real_memo_id': 0, 'fund_entity': 4})
        toast.success('Transaksi uang muka berhasil disimpan')   # selalu, TANPA melihat result.status
        router.push('finance-transactions-cash-advance')
    except e:
        toast.error(e.message or 'Gagal menyimpan transaksi')    # 401/403/422/500 → pesan dari BFF
    finally:
        loading = False
```

Contoh payload request FE → BFF:

```json
{
  "actual_date": "2026-12-07",
  "employee_id": 1234,
  "employee_name": "MUHAMAD SAHIDIN RAI",
  "cash_account_no": "BANK0013",
  "amount": 3850000,
  "reference_no": "CHK-2026-001",
  "description": "Uang muka kegiatan workshop",
  "received_from": "",
  "budget_id": 0,
  "real_memo_id": 0,
  "fund_entity": 4
}
```

| Respons | Penanganan FE |
|---|---|
| 200 `{data: {submission_id, status: 'PENDING'\|'AUTHORIZED', transaction_id, bypassed_auth}}` | toast sukses generik (tidak membedakan PENDING vs AUTHORIZED) lalu kembali ke daftar |
| 401 `UNAUTHORIZED` | `onUnauthorized` handler global (`shared/api/client.ts`) → login |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `toast.error(message)` |
| 422 / 400 | `toast.error(message)` (hanya pesan; tidak ada error per-field) |

<a id="cell-a4-2"></a>
### Cell A4.2 · Simpan / ajukan — ② LPJ

> 🧭 Tahap: SIMPAN · Dari: [A3.2](#cell-a3-2) · Lanjut: [B1](#cell-b1)

```python
async def submit():                                   # CashAdvanceLPJCreateView.vue:108-133
    if not validate(): return
    ca, emp = selectedOpenCA, selectedEmployee
    await api.post('/api/finance/transaction/cash-advance-settlement', {
        'actual_date': actualDate, 'ref_transaction_no': ca.transaction_no,
        'ref_transaction_item_id': ca.transactionitemid, 'ref_amount': ca.amount,
        'employee_id': emp.employee_id, 'employee_name': emp.employee_name,
        'cash_account_no': selectedCashAccount.cash_account_no, 'amount': amount,
        'reference_no': referenceNo, 'description': description})
    toast.success('Pengembalian uang muka berhasil disimpan'); router.push('finance-transactions-cash-advance-lpj')
    # except → toast.error(e.message or 'Gagal menyimpan pengembalian'); finally loading=False
```

```json
{
  "actual_date": "2026-12-07",
  "ref_transaction_no": "KK-2026-001-LAZ-0001874",
  "ref_transaction_item_id": 3694452,
  "ref_amount": 3850000,
  "employee_id": 1234,
  "employee_name": "MUHAMAD SAHIDIN RAI",
  "cash_account_no": "BANK0013",
  "amount": 3850000,
  "reference_no": "KWT-001",
  "description": "Pengembalian uang muka"
}
```

> `fund_entity` dan `paid_to` **tidak dikirim FE** (default model `4` / `""`). `ref_amount` dan `amount` dikirim terpisah; FE mengisi `amount` = `ref_amount` tetapi pengguna boleh mengubahnya ([B3.2](#cell-b3-2) tidak membatasi).

<a id="cell-a5"></a>
### Cell A5 · Aksi lain — daftar, filter, paging

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET)

| Aspek | ① `CashAdvanceListView.vue` | ② `CashAdvanceLPJListView.vue` |
|---|---|---|
| Filter | Dari/Sampai (`DateField`, default hari ini), Karyawan (`SearchSelect` remote) | sama |
| Muat data | `onMounted(load)` (`:125`) dan tombol "Tampilkan"; paging `limit=25` | `onMounted(load)` (`:114`) |
| Endpoint yang **dipanggil FE** | `GET /api/transaction/cash-advance?date_from&date_to&page&limit[&employee_id]` (`:112`) | `GET /api/transaction/cash-advance-settlement?…` (`:101`) |
| Endpoint yang **ada di BFF** | `GET /api/finance/transaction/cash-advance/` (`transaction.py:586`) | `GET /api/finance/transaction/cash-advance-settlement/` (`:666`) |
| Kolom | No. Transaksi, Tanggal (`dmy()`), Karyawan, Nominal, Status (`StatusBadge`: `auth_status==='T'` → AUTHORIZED, selain itu PENDING), Input Oleh | idem (+ interface `reference_no`) |
| Edit / hapus / cetak / revisi REJECTED | **tidak ada** | **tidak ada** |

⚠ Path FE (`/api/transaction/...`, tanpa `/finance`) **tidak cocok** dengan prefix router BFF (`/api/finance/transaction/...`); tidak ditemukan route/proxy BFF untuk path tanpa `/finance` (`grep` pada `bff-api/app`). ⚠ Interface FE membaca `row.transaction_id`, sedangkan api-python mengembalikan `transactionid` (`cash_advance/service.py:85`) → `:key` list `undefined`. Detail pada [Catatan review](#catatan-review).

Submission yang masih DRAFT/PENDING/REJECTED **tidak ditampilkan** di daftar ① maupun ② (hanya transaksi yang sudah masuk tabel `transaction`); statusnya dilihat di layar Otorisasi/Riwayat ([00-authorization.md](00-authorization.md)).

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4.x](#cell-a4-1) · Lanjut: [B2.x](#cell-b2-1)

| Method + path BFF | `require_menu` (aksi diturunkan dari HTTP method) | Cabang | Diteruskan ke api-python | Rujukan |
|---|---|---|---|---|
| `POST /api/finance/transaction/cash-advance/` | `finance.transactions.cash_advance` → `tambah` | `resolve_branch(request, body.get('branch_code'))` | `POST /api/transaction/cash-advance?user_id=<session>&branch_code=<resolved>` | `transaction.py:626-636` |
| `GET  …/cash-advance/` | idem → `view` | single → `branch_code=primary_branch`; all → tanpa filter | `GET /api/transaction/cash-advance` | `:586-610` |
| `GET  …/cash-advance/{id}` | idem → `view` | `branch_scope(request)` → `scope_branch` | `GET /api/transaction/cash-advance/{id}` | `:613-623` |
| `GET  …/cash-advance/lookup/{employee,cash-account,budget}` | idem → `view` | employee: `branch_code` bila single; cash-account: `resolve_branch(...)`; budget: tanpa cabang | `GET /api/transaction/cash-advance/lookup/*` | `:548-583` |
| `POST /api/finance/transaction/cash-advance-settlement/` | `finance.transactions.cash_advance_lpj` → `tambah` | `resolve_branch(request, body.get('branch_code'))` | `POST /api/transaction/cash-advance-settlement?user_id&branch_code` | `:690-702` |
| `GET  …/cash-advance-settlement/` | idem → `view` | single → `branch_code=primary_branch` | `GET /api/transaction/cash-advance-settlement` | `:666-687` |
| `GET  …/cash-advance-settlement/lookup/open-cash-advance` | idem → `view` | single → `branch_code=primary_branch` | `GET …/lookup/open-cash-advance?employee_id` | `:652-663` |

```python
# create_cash_advance / create_pengembalian  (transaction.py:626-636, 690-702)
s    = _session(request)                      # {'user_id': session.user_id, 'branch': '' bila branch_access='all' else primary_branch}
body = await session_json(request)            # tanpa identity=, tanpa force_branch → hanya key IDENTITY_FIELDS yang sudah ada di body ditimpa
params = {'user_id': s['user_id'],            # identitas maker SELALU dari session (bukan body)
          'branch_code': resolve_branch(request, body.get('branch_code'))}
    # single-access: selalu primary_branch; body.branch_code ≠ primary → 403 BRANCH_DENIED
    # all-access : body.branch_code, fallback primary_branch, fallback '001'
resp = await internal_client(timeout=30).post(f'{api_python}/api/transaction/cash-advance', json=body, params=params)
return JSONResponse(resp.status_code, resp.json())
```

- BFF **tidak** menyuntik field ke body JSON; identitas & cabang dikirim sebagai **query** (`user_id`, `branch_code`). `branch_code` di body diabaikan oleh pydantic api-python (field tidak dikenal) dan hanya dipakai BFF untuk `resolve_branch`.
- Detail & aksi decision (approve/reject) pada layar Otorisasi memakai route `monitoring` (lihat 00).
- ⚠ `_MENU` dan `_session` di `transaction.py` didefinisikan ulang di tiap blok router (`:537`, `:641`, `:705`, `:794`). Aman hanya karena `Depends(require_menu(_MENU))` dievaluasi saat definisi fungsi; rapuh bila ada pemakaian `_MENU` saat runtime.

<a id="cell-b2-1"></a>
### Cell B2.1 · Model input — ① `CashAdvanceCreate`

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3.1](#cell-b3-1)

`cash_advance/schema.py:9-21`

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `actual_date` | `str` | ya | – | **tidak ada** (format ISO tidak divalidasi saat simpan) |
| `employee_id` | `int` | ya | – | – |
| `employee_name` | `str` | ya | – | – |
| `cash_account_no` | `str` | ya | – | – |
| `amount` | `float` | ya | – | `Field(gt=0)` |
| `reference_no` | `str` | tidak | `""` | – |
| `description` | `str` | tidak | `""` | – |
| `received_from` | `str` | tidak | `""` | – (tidak dipakai dispatcher) |
| `budget_id` | `int` | tidak | `0` | – (`0` = tidak ada) |
| `real_memo_id` | `int` | tidak | `0` | – |
| `fund_entity` | `int` | tidak | `4` | – (komentar "do NOT change"; **tidak divalidasi** dan tidak dipakai dispatcher) |

<a id="cell-b2-2"></a>
### Cell B2.2 · Model input — ② `CashAdvanceSettlementCreate`

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3.2](#cell-b3-2)

`cash_advance_settlement/schema.py:8-21`

| Field | Tipe | Wajib | Default | Validator / catatan |
|---|---|---|---|---|
| `actual_date` | `str` | ya | – | tidak ada validator |
| `ref_transaction_no` | `str` | ya | – | dikirim tetapi **tidak dipakai** dispatcher |
| `ref_transaction_item_id` | `int` | ya | – | `transactionitemid` baris D akun AR pada penyerahan |
| `ref_amount` | `float` | ya | – | nominal penyerahan menurut **client**; dipakai sebagai nilai kredit AR ([B6.6](#cell-b6-6)) |
| `employee_id` | `int` | ya | – | tidak dipakai dispatcher |
| `employee_name` | `str` | ya | – | tidak dipakai dispatcher |
| `cash_account_no` | `str` | ya | – | dicari di `cashaccount` ([B6.2](#cell-b6-2)) |
| `amount` | `float` | ya | – | `Field(gt=0)`; nominal kas masuk |
| `reference_no` | `str` | tidak | `""` | – |
| `description` | `str` | tidak | `""` | – |
| `paid_to` | `str` | tidak | `""` | tidak dipakai |
| `fund_entity` | `int` | tidak | `4` | dipakai ke `accounttransactionitem.fundentity` ([B6.6](#cell-b6-6)); **tidak divalidasi** |

<a id="cell-b3-1"></a>
### Cell B3.1 · Validasi — ① Penyerahan

> 🧭 Tahap: SIMPAN · Dari: [B2.1](#cell-b2-1) · Lanjut: [B4](#cell-b4) (gagal → [B7](#cell-b7))

Validasi saat simpan sangat tipis; validasi bisnis baru muncul saat dispatcher berjalan ([B5.x](#cell-b5-1)).

```python
def create_uang_muka(payload, user_id, branch_code):          # cash_advance/router.py:108-130
    user_id     = require_actor(user_id, 'user_id')           # kosong → MissingIdentityError → 400 VALIDATION_ERROR
    branch_code = require_actor(branch_code, 'branch_code')
    # pydantic CashAdvanceCreate: tipe field + amount > 0   → 422 bila gagal
    # TIDAK ADA: cek karyawan ada/aktif, cek rekening kas ada/aktif/sesuai cabang, cek format actual_date,
    #            cek budget/memo, cek saldo kas cukup.
    return ok(await save_and_submit(entity_type='uang_muka',
                                    module='keuangan.transaksi.uang-muka-penyerahan',
                                    payload=payload.model_dump(), user_id=user_id, branch_code=branch_code))
```

SQL lookup yang tersedia (dipakai UI/BFF; dijalankan tanpa tulis DB) — rujukan `cash_advance/service.py`:

```sql
-- lookup_employee (:359-393)  -- $1 = search (opsional), $2 = branch_code (opsional)
SELECT e.employeeid AS employee_id, e.employeename AS employee_name, e.employeenumber AS employee_number
FROM   enterprise.employee e
WHERE  e.isactive = true
  AND  LOWER(e.employeename) LIKE LOWER('%' || $1 || '%')      -- bila search
  AND  e.branchcode = $2                                        -- bila branch_code
ORDER  BY e.employeename LIMIT 50;

-- lookup_cash_account (:396-425)  -- $1 = branch_code (opsional)
SELECT ca.accountno AS cash_account_no, fa.accountname AS cash_account_name, ca.accountno AS account_no
FROM   transaction.cashaccount ca
JOIN   transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE  fa.status = 'A' AND fa.branchcode = $1                   -- filter cabang bila ada
ORDER  BY fa.accountname LIMIT 100;

-- lookup_budget (:428-457)  -- $1 = search (opsional)
SELECT b.budgetid AS budget_id, b.budgetcode AS budget_code, b.description, bo.ownername AS owner_name
FROM   transaction.budget b
LEFT   JOIN transaction.budgetowner bo ON bo.budgetownerid = b.budgetownerid
WHERE  b.isactive = true AND LOWER(b.budgetcode) LIKE LOWER('%' || $1 || '%')
ORDER  BY b.budgetcode LIMIT 50;
```

> ⚠ **Terverifikasi di DB dev (SELECT read-only):** `enterprise.employee` tidak punya `employeename`/`employeenumber`/`isactive`/`branchcode` (kolom: `nama_lengkap`, `namaemployee`, `nomor_karyawan`, `kode_cabang`, …); `transaction.budgetowner` tidak punya `budgetownerid` (kolom: `ownerid`); `transaction.budget` tidak punya `isactive`/`description`. Ketiganya error `undefined column` → lookup employee & budget gagal di dev. Lookup cash-account kolomnya ada.

<a id="cell-b3-2"></a>
### Cell B3.2 · Validasi — ② LPJ

> 🧭 Tahap: SIMPAN · Dari: [B2.2](#cell-b2-2) · Lanjut: [B4](#cell-b4) (gagal → [B7](#cell-b7))

```python
def create_pengembalian(payload, user_id, branch_code):       # cash_advance_settlement/router.py:45-65
    user_id     = require_actor(user_id, 'user_id')
    branch_code = require_actor(branch_code, 'branch_code')
    # pydantic: amount > 0 saja.
    # TIDAK ADA di simpan: cek item CA ada/terbuka, cek ref_amount == nilai di DB, cek amount <= ref_amount,
    #                      cek karyawan cocok dengan pemilik akun AR, cek cabang item CA.
    return ok(await save_and_submit(entity_type='uang_muka_pengembalian',
                                    module='keuangan.transaksi.uang-muka-pengembalian',
                                    payload=payload.model_dump(), user_id=user_id, branch_code=branch_code))
```

SQL lookup "uang muka terbuka" (`cash_advance_settlement/service.py:88-124`; `$1 = employee_id`, `$2 = branch_code` bila ada):

```sql
SELECT t.transactionid, t.transactionno AS transaction_no, CAST(t.actualdate AS VARCHAR) AS actual_date,
       t.description, ti.amount, ti.transactionitemid
FROM   transaction.transaction t
JOIN   transaction.transactionitem ti ON ti.transactionid = t.transactionid
JOIN   transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
JOIN   transaction.accountreceivable ar ON ar.accountno = ati.accountno
WHERE  t.transactioncode = 'CA' AND t.authstatus = 'T'
  AND  ati.accounttitype = 'C' AND ati.cattype = 'D'
  AND  ar.accountreceivabletype = 'C'
  AND  ar.employeeid = $1
  AND  ati.returntransactionitemid IS NULL
  AND  t.branchcode = $2                       -- bila single-branch
ORDER  BY t.actualdate DESC LIMIT 50;
```

> ⚠ `accountreceivable.employeeid` bertipe `character varying` (terverifikasi), sedangkan parameter `employee_id` bertipe `int` (router: `employee_id: int`) → ketidakcocokan tipe (`varchar = integer`) pada query ini dan pada filter karyawan di daftar ①/②. Nilai `employeeid` di data legacy berupa string (mis. `087781948114`), bukan `enterprise.employee.employeeid` integer.

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & limit

> 🧭 Tahap: SIMPAN · Dari: [B3.x](#cell-b3-1) · Lanjut: [00#cell-b5](00-authorization.md#cell-b5) (approve) atau [00#cell-b6](00-authorization.md#cell-b6) (auto)

Detail mesin: lihat [00#cell-b3](00-authorization.md#cell-b3). Hal yang spesifik untuk dua entity ini:

| Aspek | ① `uang_muka` | ② `uang_muka_pengembalian` |
|---|---|---|
| `entity_config` (dev) | `module='keuangan'`, `level_required=1`, label "Penyerahan Uang Muka", `menu_key='finance.monitoring.authorization'` | idem, label "Pengembalian Uang Muka (LPJ)" |
| Kode limit (`ENTITY_TRANSACTION_CODE`) | `'KK'` | **tidak terdaftar** → `get_user_limit_for_entity` = `0.0` |
| Ekstraktor total (`ENTITY_AMOUNT_EXTRACTOR`) | `_top_level_amount` → `payload['amount']` | tidak terdaftar → default `_sum_items_amount` → payload tanpa `items` → `None` |
| Hold guard (`_HOLD_GUARD_PROVIDERS`) | tidak ada | tidak ada |
| Dispatcher | `cash_advance_service.create_from_payload` | `cash_advance_settlement_service.create_from_payload` |

```python
nilai_limit = repo.get_user_limit(user_id, 'KK')      # ① ; ② → 0.0 tanpa query
total       = compute_total_amount(entity_type, payload)
bypassed    = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit and entity_type not in HOLD_GUARDED_ENTITIES
if bypassed:  # DRAFT → PROCESSING (atomik) → dispatcher() → approval_log SYSTEM_AUTO → AUTHORIZED
    ...
else:         # submit_submission → PENDING, menunggu supervisor
    ...
```

```sql
-- repo.get_user_limit  (authorization/repo.py:217-231)  $1 = user_id, $2 = 'KK'
SELECT lt.nilai_limit
FROM   enterprise.limittransaksi lt
JOIN   transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE  lt.id_user = UPPER($1) AND tt.transactioncode = $2
LIMIT  1;
```

> ⚠ Di DB dev `transaction.transactiontype` berisi `CA`, `CAR`, `EAR`, `PEAR` (jenis_limit `O`) tetapi **tidak ada `KK`** → ① tidak pernah auto-authorize; ② tidak pernah (tidak ada mapping). Keduanya selalu `PENDING` sampai supervisor approve. Approve memakai gate `finance.monitoring.authorization:edit` ([00](00-authorization.md)).

> Output: 1 baris `otorisasi.submission` (`status='PENDING'`, `payload` = hasil `model_dump()`); respons `{submission_id, status:'PENDING', transaction_id:null, bypassed_auth:false}`. Tabel transaksi belum disentuh.

Contoh `payload` tersimpan ② (sama dengan A4.2). Contoh ① = A4.1 (tanpa `branch_code`).

---

<a id="cell-b5"></a>
## Dispatcher ① — Penyerahan Uang Muka (`cash_advance/service.py:161-355`)

Pemanggil: dispatcher registry (`dispatcher(payload=…, user_id=submitted_by, branch_code=…)`). Seluruh langkah di bawah berada di `pool.acquire()` + `conn.transaction()` (`:188-189`). Hasil: `transaction_id` → `otorisasi.submission.result_entity_id`.

```python
async def create_from_payload(payload, user_id, branch_code):
    actual_date = date.fromisoformat(payload['actual_date'])     # ValueError bila format salah → dispatch gagal
    year = actual_date.year
    async with conn.transaction():
        ar_acc = sql("B5.1.a", employee_id)                       # akun AR 'C' milik pegawai
        if not ar_acc:
            seq = sql("B5.1.b"); ar_acc = f"CA-{employee_id}-{seq:05d}"
            sql("B5.1.c"); sql("B5.1.d")                          # INSERT financialaccount + accountreceivable
        seq  = nextval('transaction.seq_transactionnumber'); cash_code = sql("B5.2.a") or 'KAS'
        transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{seq:07d}"    # ⚠ tidak disimpan ke tabel
        journal_no     = f"KK001.{year}.{month:02d}.{jseq:07d}"              # hanya disimpan sebagai string di transaction.journalno
        transaction_id = nextval('transaction.seq_transaction'); sql("B5.3")
        item1 = nextval('transaction.seq_transactionitem'); sql("B5.4.a"); sql("B5.4.b")   # AR   (debit)
        item2 = nextval('transaction.seq_transactionitem'); ca_account = sql("B5.4.c"); sql("B5.4.d"); sql("B5.4.e")  # Kas (kredit)
        if budget_id > 0:    sql("B5.5")
        if real_memo_id > 0: sql("B5.6")
    return transaction_id
```

<a id="cell-b5-1"></a>
### Cell B5.1 · Akun AR uang muka pegawai (`financialaccount`, `accountreceivable`)

> 🧭 Tahap: DISPATCH · Dari: [00#cell-b6](00-authorization.md#cell-b6) · Lanjut: [B5.2](#cell-b5-2)

```sql
-- B5.1.a  (service.py:191-199)   $1 = payload.employee_id (int)
SELECT accountno FROM transaction.accountreceivable
WHERE  employeeid = $1 AND accountreceivabletype = 'C'
LIMIT  1;

-- B5.1.b  (service.py:204-206)   hanya bila B5.1.a kosong
SELECT nextval('transaction.seq_accountno');

-- B5.1.c  (service.py:210-221)   hanya bila akun belum ada; accountno = f"CA-{employee_id}-{seq:05d}"
INSERT INTO transaction.financialaccount
  (accountno, accountname, description, accounttype, isactive, createddate, createdby)
VALUES ($1, $2, $3, 'CA', true, $4, $5);

-- B5.1.d  (service.py:224-234)
INSERT INTO transaction.accountreceivable
  (accountno, employeeid, accountreceivabletype, isactive, createddate, createdby)
VALUES ($1, $2, 'C', true, $3, $4);
```

| Tabel.kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `financialaccount.accountno` | `"CA-{employee_id}-{nextval(seq_accountno):05d}"` | payload.employee_id + sequence |
| `financialaccount.accountname` | `"Cash Advance - {employee_name}"` | payload.employee_name |
| `financialaccount.description` | `"Employee cash advance for {employee_name}"` | payload.employee_name |
| `financialaccount.accounttype` | `'CA'` | konstanta |
| `financialaccount.isactive` | `true` | konstanta |
| `financialaccount.createddate` | `now_naive` (UTC tanpa tz) | `datetime.now(timezone.utc)` |
| `financialaccount.createdby` | `user_id.upper()` | argumen dispatcher (maker) |
| `accountreceivable.accountno` | sama dengan di atas | – |
| `accountreceivable.employeeid` | `payload.employee_id` (int) | payload |
| `accountreceivable.accountreceivabletype` | `'C'` | konstanta |
| `accountreceivable.isactive/createddate/createdby` | `true` / `now_naive` / `user_id.upper()` | konstanta / waktu / maker |

> ⚠ **Terverifikasi DB dev:** `transaction.seq_accountno` **tidak ada**; `financialaccount` **tidak punya** `description`, `accounttype`, `isactive`, `createddate`, `createdby` (kolom aktual: `accountno, accountname, balance, branchcode, currencycode, financialaccounttype, status, openingdate, accountcode, lastdaybalance, lastdailybalanceid, balancedeposit`); `accountreceivable` **tidak punya** `isactive/createddate/createdby` (aktual: `accountno, accountreceivabletype, employeeid(varchar), employeeidnumber, externaldebtorid, debtorid, partnerid`). Selain itu `employeeid` bertipe `varchar` sementara parameter `int`. Pola nomor akun legacy: `CA.<cabang>.IDR.<employeeid>` (mis. `CA.001.IDR.087781948114`), bukan `CA-<id>-<seq>`. Akun legacy bertipe `financialaccounttype='R'`, `accountcode` kosong.
> ⚠ Tidak ada `FOR UPDATE`/unique constraint selain PK `accountno`; dua dispatcher bersamaan untuk pegawai yang sama dapat membuat dua akun AR (nomor berbeda karena sequence).

<a id="cell-b5-2"></a>
### Cell B5.2 · Nomor transaksi & nomor jurnal

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```sql
-- B5.2.a  (service.py:237)  nomor transaksi (sequence global bersama dengan LPJ/Piutang/…)
SELECT nextval('transaction.seq_transactionnumber');
-- B5.2.b  (service.py:239-242)  $1 = payload.cash_account_no
SELECT cashcode FROM transaction.cashaccount WHERE accountno = $1;   -- kosong → 'KAS'
-- B5.2.c  (service.py:249)  nomor jurnal (memakai sequence yang SAMA, nextval kedua)
SELECT nextval('transaction.seq_transactionnumber');
```

| Nilai | Ekspresi | Catatan |
|---|---|---|
| `transaction_no` | `f"KK-{year}-{branch_code}-{cash_code}-{seq:07d}"` (`:246`) | `year` = tahun `actual_date`; **tidak di-INSERT** (⚠ B5.3) |
| `journal_no` | `f"KK001.{year}.{actual_date.month:02d}.{jseq:07d}"` (`:250`) | disimpan di `transaction.journalno`; **tidak ada** baris `journal` dengan nomor ini |

<a id="cell-b5-3"></a>
### Cell B5.3 · Header `transaction`

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```sql
-- B5.3  (service.py:253-272)
-- transaction_id = nextval('transaction.seq_transaction')
INSERT INTO transaction.transaction
  (transactionid, transactiondate, transactiontime, actualdate,
   referenceno, description, inputer, transactioncode, channelcode,
   branchcode, authstatus, isposted, journalno, amount, currencycode)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'CA', '10', $8, 'T', false, $9, $10, 'IDR');
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `transactionid` | `nextval('transaction.seq_transaction')` | sequence |
| `transactiondate` | `now_naive.date()` | waktu server (UTC) |
| `transactiontime` | `now_naive.time()` | waktu server (UTC) |
| `actualdate` | `date.fromisoformat(payload.actual_date)` | payload |
| `referenceno` | `payload.reference_no` (default `''`) | payload |
| `description` | `payload.description` (default `''`) | payload |
| `inputer` | `user_id.upper()` | maker (BFF session → submitted_by) |
| `transactioncode` | `'CA'` | konstanta |
| `channelcode` | `'10'` | konstanta |
| `branchcode` | `branch_code` | argumen dispatcher (cabang submission) |
| `authstatus` | `'T'` | konstanta (langsung "terotorisasi") |
| `isposted` | `false` | literal boolean ⚠ (konvensi `'T'`/`'F'`, kolom `varchar`) |
| `journalno` | `journal_no` | B5.2 |
| `amount` | `float(payload.amount)` | payload |
| `currencycode` | `'IDR'` | konstanta |
| *tidak diisi* | `transactionno`, `batchid`, `receivedfrom`, `paidto`, `channelaccountno`, `rate`, `authuser`, `authdate`, `journalblockid` | ⚠ lihat Catatan review |

> ⚠ `payload.received_from` ("Penerima Dari") **tidak ditulis** ke `receivedfrom`; `transaction_no` tidak ditulis ke `transactionno` → baris tidak punya nomor transaksi, daftar ① menampilkan `-`, dan LPJ `ca_transactionno` kosong. `transactiontime` bertipe `timestamp` sedangkan nilai `now_naive.time()` bertipe `time` (asyncpg menolak `time` untuk `timestamp` — diperkirakan error saat dispatch; belum dieksekusi di dev).

<a id="cell-b5-4"></a>
### Cell B5.4 · `transactionitem` + `accounttransactionitem` (2 sisi)

> 🧭 Tahap: DISPATCH · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5)

Sisi 1 = akun AR pegawai (debit); sisi 2 = kas (kredit).

```sql
-- B5.4.a  (service.py:277-287)  item_id_1 = nextval('transaction.seq_transactionitem')
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, sequenceno, accountno, debitamount, creditamount)
VALUES ($1, $2, 1, $3, $4, 0);        -- $3 = employee_ca_account, $4 = amount

-- B5.4.b  (service.py:289-298)
INSERT INTO transaction.accounttransactionitem
  (transactionitemid, accountno, accounttitype, cattype, amount, basecurrencyamount, exchangerate)
VALUES ($1, $2, 'C', 'D', $3, $3, 1.0);

-- B5.4.c  (service.py:302-305)  $1 = payload.cash_account_no
SELECT accountno FROM transaction.cashaccount WHERE accountno = $1;     -- tidak ada → ca_account = NULL (tanpa error)

-- B5.4.d  (service.py:306-316)  item_id_2 = nextval(...)
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, sequenceno, accountno, debitamount, creditamount)
VALUES ($1, $2, 2, $3, 0, $4);        -- $3 = ca_account, $4 = amount

-- B5.4.e  (service.py:318-327)
INSERT INTO transaction.accounttransactionitem
  (transactionitemid, accountno, accounttitype, cattype, amount, basecurrencyamount, exchangerate)
VALUES ($1, $2, 'A', '', $3, $3, 1.0);
```

| Tabel.kolom | Sisi 1 (AR) | Sisi 2 (Kas) | Asal |
|---|---|---|---|
| `transactionitem.transactionitemid` | `item_id_1` | `item_id_2` | `seq_transactionitem` |
| `transactionitem.transactionid` | `transaction_id` | `transaction_id` | B5.3 |
| `transactionitem.sequenceno` / `accountno` / `debitamount` / `creditamount` | `1` / `employee_ca_account` / `amount` / `0` | `2` / `ca_account` / `0` / `amount` | B5.1 / B5.4.c / payload.amount |
| `accounttransactionitem.accounttitype` | `'C'` | `'A'` | konstanta |
| `accounttransactionitem.cattype` | `'D'` | `''` | konstanta |
| `accounttransactionitem.amount` / `basecurrencyamount` / `exchangerate` | `amount` / `amount` / `1.0` | idem | payload.amount |

> ⚠ **Terverifikasi DB dev:** `transactionitem` **tidak punya** `sequenceno`, `accountno`, `debitamount`, `creditamount` (aktual: `mutationtype`, `amount`, `refaccountno`, `accountcode`, `parameterjournalid`, …); `accounttransactionitem` **tidak punya** `amount`, `basecurrencyamount`, `exchangerate` (aktual: `fundentity`, `isupdatebalance`, `returntransactionitemid`, `catransactionid`, …). Pola yang dipakai transaksi `CA` legacy: 2 `transactionitem` (D `refaccountno`=akun AR `accountcode` `110602`; C `refaccountno`=kas `accountcode` `110113`, `parameterjournalid='10'`) dan `accounttransactionitem` D bertipe `'C'`/`cattype 'D'`/`fundentity 4`/`isupdatebalance 'T'`. Dengan INSERT di atas, **tidak ada** `UPDATE financialaccount.balance` sehingga saldo AR & kas tidak berubah.
> ⚠ Bila `cash_account_no` tidak ada di `cashaccount`, `ca_account=NULL` dan item kas tetap dibuat dengan `accountno` NULL (tanpa validasi).

<a id="cell-b5-5"></a>
### Cell B5.5 · `transactionbudget` (opsional)

> 🧭 Tahap: DISPATCH · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

```python
if budget_id > 0:                       # service.py:330
    sql("B5.5", transaction_id, budget_id)
```

```sql
-- B5.5  (service.py:331-340)
INSERT INTO transaction.transactionbudget (transactionid, budgetid)
VALUES ($1, $2) ON CONFLICT DO NOTHING;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `transaction_id` | B5.3 |
| `budgetid` | `payload.budget_id` | payload (FE selalu `0` → langkah ini **tidak pernah jalan dari UI**) |

> ⚠ Relasi `transaction.transactionbudget` **tidak ada** di DB dev (`relation does not exist`). Jika `budget_id>0` dikirim, seluruh dispatcher rollback.

<a id="cell-b5-6"></a>
### Cell B5.6 · `cashadvancememoinfo` (opsional)

> 🧭 Tahap: DISPATCH · Dari: [B5.5](#cell-b5-5) · Lanjut: [B7](#cell-b7)

```python
if real_memo_id > 0:                    # service.py:343
    sql("B5.6", transaction_id, real_memo_id)
```

```sql
-- B5.6  (service.py:344-353)
INSERT INTO transaction.cashadvancememoinfo (transactionid, memoid)
VALUES ($1, $2) ON CONFLICT DO NOTHING;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `transaction_id` | B5.3 |
| `memoid` | `payload.real_memo_id` | payload (FE selalu `0`) |

> ⚠ Kolom aktual tabel: `transactionid, transactionitemid, realmemoid` — **tidak ada `memoid`**. Bila `real_memo_id>0` → `undefined column`, rollback. `transactionitemid` tidak diisi.

**Yang TIDAK dilakukan dispatcher ①** (fakta dari kode): tidak membuat `transactionbatch`, `journalblock`, `journal`, `journalitem`; tidak meng-UPDATE saldo (`financialaccount.balance`); tidak menulis `transhistoryofchanges`; tidak memotong/mengikat anggaran (hanya relasi `transactionbudget`); tidak memeriksa saldo kas.

---

<a id="cell-b6"></a>
## Dispatcher ② — LPJ / Pengembalian (`cash_advance_settlement/service.py:127-326`)

Satu `conn.transaction()` (`:152`). Alur ringkas:

```python
async def create_from_payload(payload, user_id, branch_code):
    ref_item_id = int(payload['ref_transaction_item_id']); ref_amount = float(payload['ref_amount']); amount = float(payload['amount'])
    fund_entity = int(payload.get('fund_entity', 4))
    async with conn.transaction():
        ca_item = sql("B6.1")                                        # item penyerahan D (akun AR)
        if not ca_item:                           raise ValueError(f'CA item {ref_item_id} tidak ditemukan')
        if ca_item.returntransactionitemid is not None:
                                                  raise ValueError('Uang muka ini sudah memiliki pengembalian (LPJ)')
        cash = sql("B6.2", cash_account_no)       # ⚠ WHERE ca.cashaccountno = $1
        if not cash:                              raise ValueError(f'Rekening kas {cash_account_no} tidak ditemukan')
        transaction_no = f"KK-{year}-{branch}-{cash.cashcode or 'LAZ'}-{nextval(seq_transactionnumber):07d}"
        journal_no     = f"CAR.{year}.{month:02d}.{nextval(seq_transactionnumber):07d}"
        desc = description or f"Pengembalian {ca_item.ca_transactionno}"
        transaction_id = nextval(seq_transaction); sql("B6.4")                       # header CAR
        sql("B6.5.a"); sql("B6.5.b")                                                 # journalblock, journal
        car_item = nextval(seq_transactionitem); sql("B6.6.a"); sql("B6.6.b"); sql("B6.6.c"); sql("B6.6.d")   # kredit AR
        cash_item = nextval(seq_transactionitem); sql("B6.7.a"); sql("B6.7.b"); sql("B6.7.c"); sql("B6.7.d")  # debit kas
        sql("B6.8"); sql("B6.9"); sql("B6.10")
    return transaction_id
```

<a id="cell-b6-1"></a>
### Cell B6.1 · Validasi item penyerahan (CA)

> 🧭 Tahap: DISPATCH · Dari: [00#cell-b6](00-authorization.md#cell-b6) · Lanjut: [B6.2](#cell-b6-2)

```sql
-- B6.1  (service.py:153-168)   $1 = payload.ref_transaction_item_id
SELECT ati.transactionitemid, ati.accountno AS employee_accountno, ati.returntransactionitemid,
       ti.transactionid AS ca_transactionid, t.transactionno AS ca_transactionno
FROM   transaction.accounttransactionitem ati
JOIN   transaction.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
JOIN   transaction.transaction t ON t.transactionid = ti.transactionid
WHERE  ati.transactionitemid = $1 AND ati.accounttitype = 'C' AND ati.cattype = 'D';
```

| Hasil | Perlakuan | Pesan |
|---|---|---|
| tidak ada baris | `ValueError` → rollback | `CA item {id} tidak ditemukan` |
| `returntransactionitemid IS NOT NULL` | `ValueError` | `Uang muka ini sudah memiliki pengembalian (LPJ)` |
| ada | simpan `employee_accountno`, `ca_transactionid`, `ca_transactionno or ''` | – |

> Tanpa `FOR UPDATE`; tanpa pemeriksaan `t.authstatus`, `t.transactioncode='CA'`, cabang, atau kecocokan karyawan. Idempotensi per-submission dijamin mesin otorisasi (claim dispatch), tetapi dua submission berbeda untuk `ref_transaction_item_id` yang sama tidak saling mengunci (⚠ lihat Catatan review).

<a id="cell-b6-2"></a>
### Cell B6.2 · Akun kas

> 🧭 Tahap: DISPATCH · Dari: [B6.1](#cell-b6-1) · Lanjut: [B6.3](#cell-b6-3)

```sql
-- B6.2  (service.py:279-285)   $1 = payload.cash_account_no
SELECT ca.accountno, ca.cashcode, COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM   transaction.cashaccount ca
WHERE  ca.cashaccountno = $1;
```

| Variabel | Ekspresi |
|---|---|
| `cash_financial_accountno` | `ca.accountno` |
| `cash_code` | `ca.cashcode or 'LAZ'` |
| `cash_interface_accountno` | `COALESCE(ca.accountinterface, ca.accountno)` → dipakai sebagai `journalitem.fl_account` sisi kas |

> ⚠ **Terverifikasi DB dev:** `transaction.cashaccount` **tidak punya** kolom `cashaccountno` (kolom: `bankname, bankaccountno, accountcurrency, cashaccounttype, username, accountno, bankcode, accountinterface, cashcode, …`). Query ini `undefined column` → dispatcher ② gagal pada langkah ini (setelah B6.1 lolos). Lookup FE mengirim `cash_account_no = cashaccount.accountno` ([A3.1](#cell-a3-1)), bukan kolom yang dicari di sini.

<a id="cell-b6-3"></a>
### Cell B6.3 · Nomor transaksi & jurnal

> 🧭 Tahap: DISPATCH · Dari: [B6.2](#cell-b6-2) · Lanjut: [B6.4](#cell-b6-4)

```sql
SELECT nextval('transaction.seq_transactionnumber');   -- service.py:195 → seq
SELECT nextval('transaction.seq_transactionnumber');   -- service.py:199 → jseq
```

| Nilai | Ekspresi |
|---|---|
| `transaction_no` | `f"KK-{year}-{branch_code}-{cash_code}-{seq:07d}"` (komentar kode: "same KK- prefix as CA"); `year` = tahun `actual_date` |
| `journal_no` | `f"CAR.{year}.{actual_date.month:02d}.{jseq:07d}"` |
| `desc` | `description` atau `f"Pengembalian {ca_transactionno}"` |
| `journal_code` | `'10'` (→ `parameterjournalid`) |

<a id="cell-b6-4"></a>
### Cell B6.4 · Header `transaction` (CAR)

> 🧭 Tahap: DISPATCH · Dari: [B6.3](#cell-b6-3) · Lanjut: [B6.5](#cell-b6-5)

```sql
-- B6.4  (service.py:206-217)   transaction_id = nextval('transaction.seq_transaction')
INSERT INTO transaction.transaction
  (transactionid, transactiondate, transactiontime, actualdate,
   referenceno, description, inputer, transactioncode, channelcode,
   branchcode, authstatus, isposted, journalno, amount, currencycode, transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CAR','10',$8,'T',false,$9,$10,'IDR',$11);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `nextval(seq_transaction)` | sequence |
| `transactiondate` | `actual_date` | payload (⚠ berbeda dengan ①: `now`) |
| `transactiontime` | `now_naive.time()` | waktu server |
| `actualdate` | `actual_date` | payload |
| `referenceno` | `payload.reference_no` | payload |
| `description` | `desc` | B6.3 |
| `inputer` | `user_id.upper()` | maker |
| `transactioncode` / `channelcode` | `'CAR'` / `'10'` | konstanta |
| `branchcode` | `branch_code` | argumen dispatcher |
| `authstatus` / `isposted` | `'T'` / `false` | konstanta (⚠ boolean literal) |
| `journalno` | `journal_no` | B6.3 |
| `amount` | `payload.amount` | payload |
| `currencycode` | `'IDR'` | konstanta |
| `transactionno` | `transaction_no` | B6.3 |

> ⚠ `transactiontime` bertipe `timestamp` tapi diisi `time` (sama seperti B5.3). Tidak mengisi `batchid` (tidak ada `transactionbatch` untuk LPJ).

<a id="cell-b6-5"></a>
### Cell B6.5 · `journalblock` + `journal`

> 🧭 Tahap: DISPATCH · Dari: [B6.4](#cell-b6-4) · Lanjut: [B6.6](#cell-b6-6)

```sql
-- B6.5.a  (service.py:220-226)   block_id = nextval('transaction.seq_journalblock')
INSERT INTO transaction.journalblock
  (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE','CAR');

-- B6.5.b  (service.py:227-238)
INSERT INTO transaction.journal
  (journal_no, journal_type, journal_date, journal_date_posting,
   transaction_date, description, userid_create, userid_posting,
   is_posted, status, journal_state, branch_code,
   source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1,'CAR',$2,$2,$2,$3,$4,$4,'T','C','C',$5,'CORE','Transaction',$6,2);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.id_journalblock` | `block_id` | `seq_journalblock` |
| `journalblock.class_id` / `key_id` / `journal_no` | `'Transaction'` / `transaction_id` / `journal_no` | konstanta / B6.4 / B6.3 |
| `journalblock.subsystemcode` / `transaction_tag` | `'CORE'` / `'CAR'` | konstanta |
| `journal.journal_no` / `journal_type` | `journal_no` / `'CAR'` | B6.3 / konstanta |
| `journal.journal_date`, `journal_date_posting`, `transaction_date` | `actual_date` (ketiganya) | payload |
| `journal.description` | `desc` | B6.3 |
| `journal.userid_create` = `userid_posting` | `user_id.upper()` | maker |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `branch_code` | argumen |
| `journal.source_app` / `source_app_class` / `source_app_ref` | `'CORE'` / `'Transaction'` / `str(transaction_id)` | konstanta / B6.4 |
| `journal.lastitemno` | `2` | konstanta (jumlah item) |

<a id="cell-b6-6"></a>
### Cell B6.6 · Sisi kredit: akun AR pegawai (item, saldo, jurnal)

> 🧭 Tahap: DISPATCH · Dari: [B6.5](#cell-b6-5) · Lanjut: [B6.7](#cell-b6-7)

```sql
-- B6.6.a  (service.py:242-249)   car_item_id = nextval('transaction.seq_transactionitem')
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, branchcode, currencycode,
   mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
   description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$6,$7);
   -- $4 = ref_amount, $5 = desc, $6 = employee_accountno (refaccountno = accountcode), $7 = '10'

-- B6.6.b  (service.py:251-254)
INSERT INTO transaction.accounttransactionitem
  (transactionitemid, accounttitype, accountno, cattype, fundentity, isupdatebalance)
VALUES ($1,'C',$2,'C',$3,'T');                   -- $2 = employee_accountno, $3 = fund_entity

-- B6.6.c  (service.py:257-259)  saldo piutang berkurang sebesar ref_amount
UPDATE transaction.financialaccount
SET    balance = COALESCE(balance, 0) - $2 WHERE accountno = $1;     -- $1 = employee_accountno, $2 = ref_amount

-- B6.6.d  (service.py:261-268)  journalitem_no = 1
INSERT INTO transaction.journalitem
  (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
   description, branch_code, valuta_code, journalitemtype,
   userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,0,$4,$5,$6,'IDR','V',$7,$8,'AccountTransactionItem',$9);
   -- $3 = employee_accountno, $4 = ref_amount, $8 = block_id, $9 = car_item_id
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.mutationtype` | `'C'` | konstanta |
| `transactionitem.amount` = `ekuivalenamount` | `ref_amount` | **payload.ref_amount (client)** |
| `transactionitem.refaccountno` = `accountcode` | `employee_accountno` | B6.1 |
| `transactionitem.transactionitemtype` / `rate` / `currencycode` / `parameterjournalid` | `'A'` / `1.0` / `'IDR'` / `'10'` | konstanta |
| `accounttransactionitem.accounttitype` / `cattype` | `'C'` / `'C'` | konstanta |
| `accounttransactionitem.fundentity` / `isupdatebalance` | `payload.fund_entity` (default 4) / `'T'` | payload / konstanta |
| `financialaccount.balance` | `balance − ref_amount` | UPDATE relatif |
| `journalitem.fl_account` | `employee_accountno` (nomor akun AR) | B6.1 ⚠ (legacy memakai kode GL `110602`) |
| `journalitem.amount_debit` / `amount_credit` | `0` / `ref_amount` | payload.ref_amount |
| `journalitem.source_class_id` / `source_key_id` | `'AccountTransactionItem'` / `car_item_id` | konstanta / sequence |

<a id="cell-b6-7"></a>
### Cell B6.7 · Sisi debit: kas/bank (item, saldo, jurnal)

> 🧭 Tahap: DISPATCH · Dari: [B6.6](#cell-b6-6) · Lanjut: [B6.8](#cell-b6-8)

```sql
-- B6.7.a  (service.py:275-281)   cash_item_id = nextval('transaction.seq_transactionitem')
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, branchcode, currencycode,
   mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
   description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','D',$4,1.0,$4,'A',$5,$6,$6,$7);
   -- $4 = amount, $6 = cash_financial_accountno

-- B6.7.b  (service.py:283-287)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');                              -- $2 = cash_financial_accountno

-- B6.7.c  (service.py:289-292)
UPDATE transaction.financialaccount
SET    balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;   -- kas bertambah sebesar amount

-- B6.7.d  (service.py:294-301)  journalitem_no = 2
INSERT INTO transaction.journalitem
  (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
   description, branch_code, valuta_code, journalitemtype,
   userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,0,$5,$6,'IDR','V',$7,$8,'AccountTransactionItem',$9);
   -- $3 = cash_interface_accountno, $4 = amount, $9 = cash_item_id
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.mutationtype` / `amount` | `'D'` / `amount` | konstanta / payload.amount |
| `transactionitem.refaccountno` = `accountcode` | `cash_financial_accountno` | B6.2 |
| `accounttransactionitem.accountno` / `isupdatebalance` | `cash_financial_accountno` / `'T'` | B6.2 / konstanta (kolom lain NULL) |
| `financialaccount.balance` | `balance + amount` | UPDATE relatif |
| `journalitem.fl_account` | `cash_interface_accountno` | B6.2 |
| `journalitem.amount_debit` / `amount_credit` | `amount` / `0` | payload.amount |

> ⚠ Jurnal tidak seimbang bila `amount ≠ ref_amount`: kredit = `ref_amount` (B6.6.d), debit = `amount` (B6.7.d); tidak ada baris selisih/biaya/reimburse dan tidak ada validasi `amount == ref_amount`.

<a id="cell-b6-8"></a>
### Cell B6.8 · Tandai penyerahan sudah di-LPJ

> 🧭 Tahap: DISPATCH · Dari: [B6.7](#cell-b6-7) · Lanjut: [B6.9](#cell-b6-9)

```sql
-- B6.8  (service.py:305-308)   $1 = ref_item_id (item D penyerahan), $2 = car_item_id
UPDATE transaction.accounttransactionitem SET returntransactionitemid = $2 WHERE transactionitemid = $1;
```

Efek: baris penyerahan hilang dari lookup "uang muka terbuka" ([B3.2](#cell-b3-2)) dan ditolak pada dispatch ② berikutnya (B6.1). `catransactionid` (kolom penghubung sisi kebalikan) **tidak diisi**.

<a id="cell-b6-9"></a>
### Cell B6.9 · `cashadvancereturninfo`

> 🧭 Tahap: DISPATCH · Dari: [B6.8](#cell-b6-8) · Lanjut: [B6.10](#cell-b6-10)

```sql
-- B6.9  (service.py:311-314)
INSERT INTO transaction.cashadvancereturninfo
  (sourcetransactionid, returntransactionid, branchcode, returnamount, reimburseamount)
VALUES ($1,$2,$3,$4,0);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `sourcetransactionid` | `ca_transactionid` | B6.1 (`ti.transactionid` penyerahan) |
| `returntransactionid` | `transaction_id` | B6.4 |
| `branchcode` | `branch_code` | argumen dispatcher |
| `returnamount` | `payload.amount` | payload |
| `reimburseamount` | `0` | konstanta |

PK tabel `pk_cashadvancereturninfo` (terverifikasi).

<a id="cell-b6-10"></a>
### Cell B6.10 · Riwayat perubahan

> 🧭 Tahap: DISPATCH · Dari: [B6.9](#cell-b6-9) · Lanjut: [B7](#cell-b7)

```sql
-- B6.10  (service.py:319-323)   hist_id = nextval('transaction.seq_transhistoryofchanges')
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
```

| Kolom | Nilai |
|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` |
| `transactionid` / `transactionno` | `transaction_id` / `transaction_no` |
| `userid` | `user_id.upper()` |
| `processtime` | `now_naive` |
| `changetype` | `'I'` |

> Output dispatcher ②: 1 `transaction` (CAR), 1 `journalblock`, 1 `journal`, 2 `journalitem`, 2 `transactionitem`, 2 `accounttransactionitem`, 2 UPDATE `financialaccount`, 1 UPDATE `accounttransactionitem`, 1 `cashadvancereturninfo`, 1 `transhistoryofchanges`; mengembalikan `transaction_id`.

---

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5.x](#cell-b5-1), [B6.x](#cell-b6-1)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| `user_id`/`branch_code` kosong | – | – | 400 `VALIDATION_ERROR` (`MissingIdentityError`) |
| `amount ≤ 0` / tipe field salah | – | – | 422 `VALIDATION_ERROR` |
| User tanpa menu `…:tambah` | – | – | 403 `MENU_DENIED` (BFF) |
| `body.branch_code` ≠ `primary_branch` (single-access) | – | – | 403 `BRANCH_DENIED` |
| `entity_type` tak ada di `otorisasi.entity_config` | – | – | 400 `entity_type '…' tidak dikenal` |
| Normal (dev: tanpa limit) | `PENDING` | 1 baris `otorisasi.submission` | 200 `{status:'PENDING', transaction_id:null, bypassed_auth:false}` |
| Auto-authorize (limit tersedia & total ≤ limit) | `AUTHORIZED` | tabel B5.x / B6.x terisi | 200 `{status:'AUTHORIZED', transaction_id, bypassed_auth:true}` |
| Dispatcher error pada jalur auto | kembali `DRAFT` | rollback seluruh transaksi dispatcher | `revert_processing(...,'DRAFT')` lalu `raise`: `ValueError` → 400 `VALIDATION_ERROR` (handler global `api-python/app/main.py:178-180`); error DB lain → 500 |
| Dispatcher error setelah approve | `PENDING` + `dispatch_error` (pesan dipendekkan oleh `safe_error`) | rollback | approve sudah mengembalikan `PROCESSING`; UI memperlihatkan `dispatch_error` di Otorisasi |
| ② `ValueError` "CA item … tidak ditemukan" / "sudah memiliki pengembalian (LPJ)" / "Rekening kas … tidak ditemukan" | `PENDING` + `dispatch_error` | rollback | idem |
| ⚠ Error DB (undefined column/relation, tipe) pada ①/② di DB dev | `PENDING` + `dispatch_error` | rollback | idem (kondisi nyata di dev saat ini) |

Detail sweeper/`PERLU_CEK_MANUAL`/recovery: [00-authorization.md](00-authorization.md).

---

## Matriks skenario → data terbentuk

**① Penyerahan** (jumlah baris bila dispatcher lolos; "–" = tidak dibuat):

| Skenario | `financialaccount` | `accountreceivable` | `transaction` | `transactionitem` | `accounttransactionitem` | `transactionbudget` | `cashadvancememoinfo` | `journal*` | UPDATE saldo | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|---|---|
| Pegawai sudah punya akun AR `C`, tanpa budget/memo (default FE) | – | – | 1 (`CA`) | 2 | 2 | – | – | – | – | – |
| Pegawai belum punya akun AR `C` | **1** (I) | **1** (I) | 1 | 2 | 2 | – | – | – | – | – |
| `budget_id > 0` (tidak dari UI) | – / 1 | – / 1 | 1 | 2 | 2 | **1** | – | – | – | – |
| `real_memo_id > 0` (tidak dari UI) | – / 1 | – / 1 | 1 | 2 | 2 | – | **1** | – | – | – |
| Auto-authorize vs. via supervisor | sama; beda hanya waktu & `otorisasi.approval_log` (`SYSTEM_AUTO`) | | | | | | | | | |

**② LPJ:**

| Skenario | `transaction` (CAR) | `journalblock`/`journal`/`journalitem` | `transactionitem` / `accounttransactionitem` | UPDATE `financialaccount` | UPDATE `accounttransactionitem.returntransactionitemid` | `cashadvancereturninfo` | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|
| `amount == ref_amount` | 1 | 1 / 1 / 2 | 2 / 2 | 2 (AR −, kas +) | 1 | 1 | 1 |
| `amount != ref_amount` | 1 | 1 / 1 / 2 (⚠ debit ≠ kredit) | 2 / 2 | 2 (AR −`ref_amount`, kas +`amount`) | 1 | 1 (`returnamount=amount`) | 1 |
| Item CA tidak ada / sudah di-LPJ / kas tidak ditemukan | 0 (rollback) | 0 | 0 | 0 | 0 | 0 | 0 |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `routes.ts:219-241`; `guards.ts:25-28` | – |
| Form ① / ② | A2.1 / A2.2 | `CashAdvanceCreateView.vue:30-86`; `CashAdvanceLPJCreateView.vue:39-106` | – |
| Lookup | A3.1 / A3.2 | `CashAdvanceCreateView.vue:47-62`; `CashAdvanceLPJCreateView.vue:54-93` | `lookup_*`, `open-cash-advance` |
| Submit ① / ② | A4.1 / A4.2 | `CashAdvanceCreateView.vue:88-105`; `CashAdvanceLPJCreateView.vue:108-133` | – |
| Daftar | A5 | `CashAdvanceListView.vue:100-125`; `CashAdvanceLPJListView.vue:90-114` | – |
| BFF POST ① / ② | B1 | `transaction.py:626-636` / `:690-702` | – |
| Router api-python ① / ② | B3.1 / B3.2 | `cash_advance/router.py:108-130` / `cash_advance_settlement/router.py:45-65` | – |
| save-and-submit & limit | B4 | `monitoring/authorization/service.py:524-600`; `repo.py:217-231` | `get_user_limit` |
| Akun AR pegawai | B5.1 | `cash_advance/service.py:190-234` | B5.1.a–d |
| Nomor | B5.2 | `service.py:236-250` | B5.2.a–c |
| Header CA | B5.3 | `service.py:252-272` | B5.3 |
| Item CA | B5.4 | `service.py:274-327` | B5.4.a–e |
| Budget / memo | B5.5 / B5.6 | `service.py:329-353` | B5.5 / B5.6 |
| Validasi item CA | B6.1 | `cash_advance_settlement/service.py:152-176` | B6.1 |
| Akun kas | B6.2 | `service.py:178-191` | B6.2 |
| Nomor LPJ | B6.3 | `service.py:193-203` | – |
| Header CAR | B6.4 | `service.py:205-217` | B6.4 |
| journalblock/journal | B6.5 | `service.py:219-238` | B6.5.a–b |
| Kredit AR | B6.6 | `service.py:240-270` | B6.6.a–d |
| Debit kas | B6.7 | `service.py:272-303` | B6.7.a–d |
| Tandai LPJ | B6.8 | `service.py:304-308` | B6.8 |
| `cashadvancereturninfo` | B6.9 | `service.py:310-315` | B6.9 |
| Riwayat | B6.10 | `service.py:317-324` | B6.10 |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode + verifikasi read-only ke DB dev (`information_schema`, `SELECT` uji, tanpa tulis). Urut dari yang paling berdampak.

1. ⚠ **Dispatcher ① menulis ke skema yang tidak ada** (`cash_advance/service.py:204-352`). Tidak ada: `seq_accountno`, relasi `transactionbudget`; kolom `financialaccount.{description,accounttype,isactive,createddate,createdby}`, `accountreceivable.{isactive,createddate,createdby}`, `transactionitem.{sequenceno,accountno,debitamount,creditamount}`, `accounttransactionitem.{amount,basecurrencyamount,exchangerate}`, `cashadvancememoinfo.memoid`. Selain itu `accountreceivable.employeeid` = `varchar` tetapi diisi/dibanding `int`; `transactiontime` (`timestamp`) diisi `time`. Pola data CA legacy (2 `transactionitem` dengan `mutationtype`/`refaccountno`/`accountcode`, jurnal `CA.*`) sangat berbeda. Belum ada submission `uang_muka` di dev → belum teruji. Perlu keputusan: ditulis ulang mengikuti pola `receivable/posting.py` (yang kolomnya cocok dengan DB) atau dikonfirmasi bahwa DB target punya skema lain.
2. ⚠ **Dispatcher ② merujuk `cashaccount.cashaccountno`** (`cash_advance_settlement/service.py:283`) — kolom tidak ada di DB dev; ditambah `transactiontime` diisi `time`. Kolom lain yang ditulisnya (`transaction`, `journal*`, `transactionitem`, `accounttransactionitem`, `cashadvancereturninfo`, `transhistoryofchanges`) cocok dengan DB. E2E `testing/api-e2e/e2e-uang-muka-pengembalian.sh` masih memakai path lama berbahasa Indonesia (`/api/transaksi/uang-muka-pengembalian/…`) sehingga tidak mencerminkan route saat ini.
3. ⚠ **Dispatcher ① tidak membuat jurnal, tidak update saldo, tidak mengisi `transactionno`/`receivedfrom`.** `journalno` hanya string di `transaction`; tidak ada `journalblock/journal/journalitem`; saldo AR & kas tidak berubah (bandingkan ②, yang melakukan keduanya). `transaction_no` dihitung tetapi tidak disimpan. Transaksi `CA` legacy memiliki jurnal 2 item (110602 D / bank C) dan `isupdatebalance='T'`.
4. ⚠ **Integritas LPJ**: (a) nilai kredit AR memakai `ref_amount` dari **client** (`:249`, `:259`, `:267`), bukan dibaca dari DB; (b) tidak ada validasi `amount == ref_amount` atau `amount ≤ ref_amount` → jurnal bisa tak seimbang; (c) `fl_account` jurnal sisi AR = nomor akun AR (`CA.…`) padahal data legacy memakai kode GL (`110602`/`110113`); (d) item penyerahan dibaca tanpa `FOR UPDATE`, tanpa cek `authstatus`, cabang, atau pemilik karyawan; (e) LPJ legacy memuat baris biaya/realisasi (item D ke akun `530xxx`, kelas `GLTransactionItem`) — kode baru hanya mengembalikan kas penuh.
5. ⚠ **FE ↔ BE tidak konsisten pada daftar**: FE memanggil `GET /api/transaction/cash-advance` & `…/cash-advance-settlement` (tanpa `/finance`), BFF hanya punya `/api/finance/transaction/…`; interface FE `transaction_id` vs respons `transactionid`; `status` badge hanya `T`/non-`T`. Lookup employee & budget gagal (kolom tidak ada, lihat B3.1) dan error ditelan tanpa toast; `ar.employeeid` (varchar) dibanding `int` pada filter karyawan.
6. ⚠ **Limit otorisasi**: `uang_muka` dipetakan ke kode `KK` yang tidak ada di `transaction.transactiontype` (hanya `CA`, `CAR`, `EAR`, `PEAR`); `uang_muka_pengembalian` tidak dipetakan sama sekali dan tidak punya ekstraktor total → keduanya selalu `PENDING`. `module` submission berbahasa Indonesia legacy (`keuangan.transaksi.uang-muka-*`). Entity ini tidak ada di `_ENTITY_MENU` BFF (`bff-api/.../monitoring.py:16-41`) sehingga **maker** (non-approver) mendapat 403 `entity_type tidak diizinkan` untuk melihat detail/submit-draft/hapus-draft lewat route monitoring; approver (`finance.monitoring.authorization:edit`) tidak terdampak. Tidak ada renderer payload khusus di drawer Otorisasi (`components/authorization/payload/`).
7. ⚠ **Validasi lemah di simpan**: `actual_date` tanpa validator (format salah baru gagal saat dispatch → jalur auto: `ValueError` → handler global `main.py:178-180` → 400 `VALIDATION_ERROR`, submission kembali DRAFT; error DB (asyncpg) tidak ditangani → 500; jalur approve: `PENDING`+`dispatch_error`); `fund_entity` tidak divalidasi (② menuliskannya ke `accounttransactionitem.fundentity`); `employee_id/employee_name` dipercaya dari client (tidak diverifikasi ke master); `cash_account_no` tidak ada → item kas ① tetap dibuat dengan `accountno NULL`.
8. ⚠ **Konvensi flag**: `isposted` diisi literal `false` (kolom `varchar`; konvensi `'T'`/`'F'`). `transactiondate` ① = `now`, ② = `actual_date` (tidak konsisten).
9. **Tanpa lock/batch**: tidak ada `transactionbatch` (① maupun ②), tidak ada lock akun AR/kas; UPDATE saldo relatif (`balance ± x`) sehingga atomik per statement, tetapi pembuatan akun AR pegawai (B5.1) berisiko ganda pada eksekusi paralel.
10. Tidak ada fitur ubah/hapus/pembatalan: `PUT/DELETE` ① → 501; pembatalan LPJ/penyerahan harus lewat menu Histori Transaksi ([14-transaction-history.md](14-transaction-history.md)).
