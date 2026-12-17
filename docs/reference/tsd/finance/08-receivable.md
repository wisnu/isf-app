# TSD Finance — Piutang Pinjam/Bayar & Debitur Non Karyawan (`piutang` · EAR / PEAR)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance 08 · Piutang (Pinjam/Bayar) + daftar Debitur Non Karyawan |
| Fungsi ① | **Piutang Pinjam (`P` → `EAR`)** dan **Bayar (`B` → `PEAR`)** kepada debitur Karyawan (`E`) atau Non Karyawan (`X`), via Kas/Bank (`C`) atau Rekening Ledger/GL (`G`); termasuk **Edit** (batalkan lama + posting pengganti) |
| Fungsi ② | **Debitur Non Karyawan** — daftar *read-only* `transaction.externaldebtor` (tidak ada create/edit/hapus) |
| Portal | Zakat (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | ① `finance.transactions.receivable` · ② `finance.receivable.external_debtors` (`web-vue/src/shared/constants/menu-keys.ts:38,48`) |
| `entity_type` | `piutang` (FROZEN) — hanya ①; ② tidak memakai otorisasi |
| Kode transaksi | Limit: `'EAR'` (`ENTITY_TRANSACTION_CODE`, `monitoring/authorization/service.py:439`) dipakai untuk **Pinjam dan Bayar**. `transaction.transactioncode` yang ditulis: `EAR` (Pinjam) / `PEAR` (Bayar); prefix nomor: `KK` / `KM` |
| File acuan FE | `web-vue/src/modules/finance/views/transaction/receivable/{ReceivableListView,ReceivableCreateView}.vue` · `.../views/inquiry/receivable/ExternalDebtorListView.vue` · `modules/finance/routes.ts:175-179, 291-307` |
| File acuan BFF | `bff-api/app/modules/finance/transaction.py:920-1097` (`receivable_router`) · `bff-api/app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/finance/transaction/receivable/{router,schema,service,posting}.py` · dispatcher `finance/monitoring/authorization/service.py:49-50` |

> Rujukan `file:baris` relatif ke `apps_zakat/`. Mesin maker-checker tidak diulang — lihat [00-authorization.md](00-authorization.md)
> ([#cell-b3](00-authorization.md#cell-b3) save-and-submit · [#cell-b5](00-authorization.md#cell-b5) approve · [#cell-b6](00-authorization.md#cell-b6) dispatch).
> Dokumen terkait: pembatalan umum di [14-transaction-history.md](14-transaction-history.md); uang muka pegawai (akun AR tipe `C`) di [07-cash-advance.md](07-cash-advance.md).

> Verifikasi DB dev (read-only, 2026-12-07): semua kolom yang di-INSERT/UPDATE oleh `receivable/posting.py` **ada** di DB dev dan tipenya cocok. Tidak ada submission `piutang` dan tidak ada `transactionbatch` berdeskripsi `Batch Transaksi Piutang` → jalur posting kode ini **belum pernah dieksekusi** di dev (data EAR/PEAR yang ada = data legacy: 9 EAR, 176 PEAR).

## Ringkasan

- Pinjam (`EAR`) = **debit** akun AR debitur, **kredit** kas/bank (atau GL). Bayar (`PEAR`) = kebalikannya. Akun AR dibuat otomatis (hanya pada Pinjam) bila belum ada: `AR.<cabang>.IDR.<kode>` (Karyawan) atau `EXT.AR.<id:07d>` (Non Karyawan).
- Wajib lewat otorisasi: BFF `POST/PUT` → api-python `_submit_receivable` → `save_and_submit('piutang', …)`. Dispatcher `receivable_service.create_from_payload` → `posting.post_receivable` berjalan dalam **satu `conn.transaction()`**; auto-authorize bila `0 < amount ≤ limit` user (kode `EAR`).
- Satu posting menulis: `transactionbatch` (bila belum ada batch harian), `financialaccount`+`accountreceivable` (bila akun AR baru), `transaction`, `journalblock`, `journal`, 2 `transactionitem`, 1–2 `accounttransactionitem`, 1–2 UPDATE `financialaccount.balance`, 2 `journalitem`, `transhistoryofchanges`.
- **Edit** = `cancel_receivable` (balik saldo, **hapus** jurnal, `authstatus='C'`, riwayat `'E'`) + posting transaksi baru (ID & nomor baru) dalam transaksi DB yang sama.
- Debitur Non Karyawan: hanya `GET /external-debtors` (paging + pencarian); sumber data `transaction.externaldebtor`.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["ReceivableCreateView<br/>jenis P/B · channel C/G · debitur · nominal<br/>[A2 · A3 · A4]"]
        F2["ReceivableListView<br/>daftar + draft/pending + Edit<br/>[A5 · A6]"]
        F3["ExternalDebtorListView<br/>[A7]"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["require_menu(receivable) · session_json(identity=inputer_id, force_branch)<br/>[B1]"]
    end
    subgraph API["api-python"]
        V["_submit_receivable: cek debitur, cek akun AR (Bayar), cek transaksi asal (Edit)<br/>payload.items=[{amount}]<br/>[B2 · B3]"]
        SS["otorisasi_svc.save_and_submit('piutang')<br/>limit kode EAR · tanpa hold guard<br/>[B4]"]
    end
    subgraph F1S["① SEBELUM APPROVE"]
        S1[("INSERT otorisasi.submission<br/>PENDING / (auto) AUTHORIZED")]
    end
    subgraph F2S["② SESUDAH APPROVE — dispatcher (1 transaksi DB)"]
        D0["Edit? cancel_receivable (UPDATE saldo · DELETE journal* · UPDATE transaction 'C' · INSERT history 'E')<br/>[B5.1]"]
        D1["batch harian · debitur · akun AR · akun lawan<br/>[B5.2–B5.4]"]
        D2["nomor · INSERT transaction · journalblock · journal<br/>[B5.5–B5.7]"]
        D3["Leg1 AR · Leg2 Kas/GL · saldo · journalitem<br/>[B5.8–B5.9]"]
        D4["INSERT transhistoryofchanges 'I'<br/>[B5.10]"]
    end
    F1 --> B1 --> V --> SS --> S1
    S1 -- "approve / auto" --> D0 --> D1 --> D2 --> D3 --> D4
    F2 --> B1
    F3 --> B1
```

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (form Input/Edit) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan (POST/PUT) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Daftar, filter, paging | FE | A1 | B1 |
| [A6](#cell-a6) | Aksi submission: Submit draft, Hapus, Revisi, Edit | FE | A5 | B1 / [00](00-authorization.md) |
| [A7](#cell-a7) | Debitur Non Karyawan (list) | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi (`_submit_receivable`) | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Simpan submission & limit | SIMPAN | B3 | [00#cell-b5](00-authorization.md#cell-b5) |
| [B5.1](#cell-b5-1)–[B5.10](#cell-b5-10) | Dispatcher posting per kelompok tabel | DISPATCH | [00#cell-b6](00-authorization.md#cell-b6) | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B4, B5.x | – |
| [B7](#cell-b7) | Query baca (list/detail/lookup/debitur eksternal) | Referensi | A3, A5, A7 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2) / [A5](#cell-a5) / [A7](#cell-a7)

| Route (path) | Route name | `meta.menu_key` | View | Rujukan |
|---|---|---|---|---|
| `/finance/transactions/receivable` | `finance-transactions-receivable` | `finance.transactions.receivable` | `ReceivableListView.vue` | `routes.ts:291-295` |
| `/finance/transactions/receivable/create` | `finance-transactions-receivable-create` | `finance.transactions.receivable` | `ReceivableCreateView.vue` | `routes.ts:296-301` |
| `/finance/transactions/receivable/:id/edit` | `finance-transactions-receivable-edit` | `finance.transactions.receivable` | `ReceivableCreateView.vue` (mode edit) | `routes.ts:302-307` |
| `/finance/receivable/external-debtors` | `finance-receivable-external-debtors` | `finance.receivable.external_debtors` | `inquiry/receivable/ExternalDebtorListView.vue` | `routes.ts:175-179` |

```python
# guard global (app/router/guards.ts:25-28)
if route.meta.menu_key and not auth.hasMenu(route.meta.menu_key):
    redirect('dashboard', query={'denied': menu_key})
# ReceivableListView.vue
v-if auth.hasMenu('finance.transactions.receivable')                       # tombol "Input Baru" (:215)
v-if row.status !== 'CANCELLED' and auth.hasMenu('finance.transactions.receivable')   # tombol "Edit" (:391)
```

Aksi: **create**, **edit** (cancel+replace). Tidak ada hapus transaksi di UI (pembatalan hanya sebagai bagian dari Edit). Hapus hanya untuk *submission* berstatus REJECTED di UI ([A6](#cell-a6)).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen — form Input/Edit

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

`ReceivableCreateView.vue` (satu view untuk Input dan Edit; `editId` dari `route.params.id`, `:81-87`). State `:96-110`; validasi pada `submit()` `:252-266`.

| Label | State | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Jenis Transaksi | `transactionType` (`'P'`/`'B'`, default `P`) | enum | ya | – | `Select` (opsi "Pinjam (EAR)" / "Bayar (PEAR)") |
| Tanggal Transaksi | `txDate` (default `todayIso()`) | ISO `YYYY-MM-DD` | ya | "Tanggal transaksi wajib dipilih" | `DateField` |
| Channel | `channelType` (`'C'`/`'G'`, default `C`) | enum | ya | – | `Select` ("Kas/Bank" / "Rekening Ledger") |
| Rekening Kas/Bank *(bila channel C)* | `cashAccountNo` | `string` | ya bila `C` | "Rekening Kas/Bank wajib dipilih" | `SearchSelect` |
| GL Account Code *(bila channel G)* | `glAccountCode` | `string` | ya bila `G` | "GL Account wajib dipilih" | `SearchSelect` |
| Debitur | `debtorKey` = `"<debtor_type>:<debtor_id>"` | `string` | ya | "Debitur wajib dipilih"; harus `E`/`X` + id integer > 0 ("Data debitur tidak valid") | `SearchSelect` |
| Tipe Debitur | turunan `selectedDebtor.debtor_type` (Karyawan / Non-Karyawan) | readonly | – | – | `Input readonly` |
| Nominal | `amount` | `number\|null` | ya | `> 0` ("Nominal harus lebih dari 0") | `<input type=number v-model.number>` |
| No. Referensi | `refNo` | `string` | tidak | – | `Input` |
| Kasir | `casher` | `string` | tidak | – | `Input` |
| Keterangan | `description` | `string` | tidak | – | `Input` |

Mode Edit: seluruh kontrol `disabled` bila `isCancelled`; banner "Transaksi piutang ini sudah dibatalkan dan tidak dapat diubah." ([A3](#cell-a3)).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `onMounted` (paralel `Promise.all`) | `GET /api/finance/transaction/receivable/debtors?limit=200` | opsi "Debitur" (gabungan Karyawan + Non Karyawan dari view `debtor_all`) | `ReceivableCreateView.vue:159-177, 244-249` |
| idem | `GET …/receivable/cash-accounts` | opsi "Rekening Kas/Bank" | idem |
| idem | `GET …/receivable/gl-accounts` | opsi "GL Account Code" | idem |
| Mode Edit, setelah lookup | `GET /api/finance/transaction/receivable/{id}` | prefill form (`loadDetail`, `:179-242`); bila debitur/rekening tidak ada di opsi → disisipkan manual ke list; `status==='CANCELLED'` / `auth_status==='C'` → `isCancelled=true` | `:179-242` |

Gagal lookup → `errorMsg` + `toast.error`. Pencarian dilakukan **lokal** pada ≤200 debitur (`view debtor_all` di DB dev: 51 `E` + 15 `X`).

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def submit():                                            # ReceivableCreateView.vue:252-315
    if isCancelled: return
    validasi (A2) → errorMsg (bukan toast) bila gagal
    saving = True; errorMsg = None
    try:
        payload = {actual_date: txDate, transaction_type, channel_type, debtor_id, debtor_type,
                   amount: Number(amount), reference_no: refNo.trim(), description: description.trim(), casher: casher.trim()}
        if channel == 'C': payload.cash_account_no = cashAccountNo
        else:              payload.gl_account_code = glAccountCode
        result = PUT  /api/finance/transaction/receivable/{editId}   if editId else
                 POST /api/finance/transaction/receivable
        suffix = f" ({result.transaction_no})" if result.transaction_no else ""
        if result.status == 'AUTHORIZED': toast.success("Piutang{suffix} berhasil disimpan dan disetujui.")   # edit: "... berhasil diperbarui dan disetujui."
        else:                             toast.info("Piutang{suffix} dikirim untuk otorisasi. Status: {status}")
        router.push('finance-transactions-receivable')
    except e:
        errorMsg = e.message or 'Gagal menyimpan piutang'; toast.error(errorMsg)
    finally:
        saving = False
```

Contoh payload request FE → BFF (Pinjam via Kas, debitur Non Karyawan):

```json
{
  "actual_date": "2026-12-07",
  "transaction_type": "P",
  "channel_type": "C",
  "debtor_id": 15,
  "debtor_type": "X",
  "amount": 1000000,
  "reference_no": "",
  "description": "Pinjaman operasional",
  "casher": "",
  "cash_account_no": "BANK0013"
}
```

Contoh Bayar via GL: `"transaction_type":"B","channel_type":"G","gl_account_code":"530101"` (tanpa `cash_account_no`).

| Respons | Penanganan FE |
|---|---|
| 200 `{data:{submission_id, status, transaction_id, transaction_no?, bypassed_auth}}` | `AUTHORIZED` → toast sukses; selain itu `toast.info` + status |
| 401 `UNAUTHORIZED` | handler global `onUnauthorized` |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | `errorMsg` + `toast.error` |
| 400 `HTTP_ERROR`/`VALIDATION_ERROR` (mis. "Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.", "Transaksi piutang sudah dibatalkan") | `errorMsg` + `toast.error` |
| 404 (debitur / transaksi asal tidak ditemukan) | idem |
| 422 (validator pydantic) | idem (pesan gabungan; tidak per-field) |

<a id="cell-a5"></a>
### Cell A5 · Daftar, filter, paging

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1), [B7](#cell-b7)

`ReceivableListView.vue` `load()` `:96-141`:

| Aspek | Nilai |
|---|---|
| Filter | Dari/Sampai (`DateField`, default hari ini), Jenis (`''`/`P`/`B`), Tipe Debitur (`''`/`E`/`X`) |
| Muat data | `onMounted(load)` (`:207`) dan tombol Tampilkan; `limit=25`; `TablePagination` di atas tabel |
| Endpoint | `GET /api/finance/transaction/receivable?date_from&date_to&page&limit[&transaction_type][&debtor_type]` **paralel dengan** `GET /api/finance/monitoring/authorization/my-submissions/?entity_type=piutang` (kegagalan yang kedua ditelan → `rows: []`) |
| Kolom transaksi | No. Transaksi, Tanggal (`dmy()`), Jenis, Debitur, Tipe Debitur, Nominal, Status (`Terotorisasi`/`Dibatalkan`/`Pending`), Aksi |
| Baris submission | `Draft #id` (latar kuning) di atas baris transaksi; jumlah "(+ N draft/pending)" di bar paging |

⚠ `my-submissions/?entity_type=piutang` dijaga BFF dengan `_check_dynamic_menu(request,'piutang','view')`; `piutang` **tidak ada** di `_ENTITY_MENU` (`bff-api/.../monitoring.py:16-41`) → 403 `entity_type tidak diizinkan: 'piutang'`, yang ditelan FE (`.catch(() => ({ rows: [] }))`) sehingga baris draft/pending tidak pernah tampil. Lihat [Catatan review](#catatan-review).

<a id="cell-a6"></a>
### Cell A6 · Aksi submission & Edit

> 🧭 Tahap: FE · Dari: [A5](#cell-a5) · Lanjut: [B1](#cell-b1) / [00-authorization.md](00-authorization.md)

| Aksi | Kondisi tampil | Panggilan | Hasil FE |
|---|---|---|---|
| **Submit** | baris submission `DRAFT` | `POST /api/finance/monitoring/authorization/submission/{id}/submit` (`:143-154`) | toast "Submission berhasil dikirim untuk otorisasi" + `load()` |
| **Hapus** | `REJECTED` | `DELETE /api/finance/monitoring/authorization/submission/{id}` (`:156-167`) | toast "Draft dihapus"; baris dihapus dari state |
| **Revisi** | `REJECTED` | `router.push('finance-transactions-receivable-create')` — **tanpa id/prefill** (`:350`) | membuka form kosong baru |
| Menunggu | `PENDING` | label "Menunggu otorisasi" | – |
| **Edit** transaksi | baris transaksi `status !== 'CANCELLED'` + `hasMenu` | `router.push('finance-transactions-receivable-edit', {id})` → form [A2](#cell-a2) → `PUT` | cancel+replace ([B5.1](#cell-b5-1)) |

Semua aksi memakai `actionLoading`, toast sukses/gagal. Karena `entity_type='piutang'` tidak ada di `_ENTITY_MENU`, endpoint monitoring `submit`/`hapus` oleh maker non-approver kemungkinan 403 (lihat Catatan review).

<a id="cell-a7"></a>
### Cell A7 · Debitur Non Karyawan (list)

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1), [B7](#cell-b7)

`ExternalDebtorListView.vue`: kartu Toolbar (kolom pencarian `Input` "Cari kode atau nama debitur…" + tombol Tampilkan) → paging atas (`TablePagination`, `page-size-options [25,50,100]`) → tabel.

| Aspek | Nilai |
|---|---|
| Muat data | `onMounted(load)` (`:86`) dan Enter/Tampilkan; `limit=25` |
| Endpoint | `GET /api/finance/transaction/receivable/external-debtors?q=<teks>&page&limit` (`:59-84`) |
| Kolom data | `debtor_id`, `debtor_code`, `debtor_name`, `debtor_phone`, `debtor_address`, `description`, `branch_code` |
| Aksi tulis | **tidak ada** (tanpa tombol tambah/edit/hapus; tidak ada endpoint tulis untuk `externaldebtor` di api-python/BFF) |
| Error | `errorMsg` + `toast.error` |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Prefix `receivable_router` = `/api/finance/transaction/receivable` (`transaction.py:920`).

| Method + path | `require_menu` (aksi dari HTTP method) | Cabang | Target api-python (`/api/transaction/receivable…`) | Rujukan |
|---|---|---|---|---|
| `POST ''` | `finance.transactions.receivable` → `tambah` | `session_json(identity=('inputer_id',), force_branch=True)` → `body.branch_code = resolve_branch(...)`, `body.inputer_id = session.user_id` | `POST ''` | `transaction.py:990-997, 943-956` |
| `PUT /{id}` | idem → `edit` | idem + `params=branch_scope(request)` → `scope_branch` | `PUT /{id}` | `:1089-1097` |
| `GET ''` | idem → `view` | `_resolve_receivable_branch`: all → `branch_code` opsional; single → `primary_branch` | `GET ''` | `:959-987` |
| `GET /{id}` | idem → `view` | `branch_scope(request)` → `scope_branch` (cabang lain → 404) | `GET /{id}` | `:1076-1086` |
| `GET /debtors` | idem → `view` | `_resolve_receivable_branch` | `GET /debtors` | `:1000-1018` |
| `GET /cash-accounts` | idem → `view` | `_resolve_receivable_branch` | `GET /cash-accounts` | `:1043-1059` |
| `GET /gl-accounts` | idem → `view` | – | `GET /gl-accounts` | `:1062-1073` |
| `GET /external-debtors` | `finance.receivable.external_debtors` → `view` | `_resolve_receivable_branch` | `GET /external-debtors` | `:1021-1040` |

```python
# _forward_receivable_write (transaction.py:943-956)
body = await session_json(request, identity=('inputer_id',), force_branch=True)
    # apply_session: semua key IDENTITY_FIELDS yang ada di body → diganti user session;
    #                body['inputer_id'] = session.user_id (SELALU);
    #                body['branch_code'] = resolve_branch(request, body.get('branch_code'))
    #                    single-access → primary_branch (branch lain → 403 BRANCH_DENIED);
    #                    all-access    → body.branch_code atau primary_branch atau '001'
resp = await internal_client(timeout=30).request(method, f'{api_python}{path}', json=body, params=params)
return JSONResponse(resp.status_code, resp.json())
```

Field yang **ditimpa/disuntik BFF**: `inputer_id` (user session), `branch_code` (hasil `resolve_branch`). `scope_branch` hanya untuk `PUT`/`GET {id}`.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`receivable/schema.py:11-82` — `ReceivableCreate` dan `ReceivableUpdate` mewarisi `_ReceivablePayloadBase` (identik).

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `debtor_id` | `int` | ya | – | – |
| `debtor_type` | `Optional[str]` | tidak | `None` | `''`→`None`; di-`upper()`; harus `E`/`X` ("debtor_type harus 'E' atau 'X'") |
| `actual_date` | `str` | ya | – | `date.fromisoformat(v)` (format ISO) |
| `transaction_type` | `str` | ya | – | strip+upper; harus `P`/`B` ("transaction_type harus 'P' (Pinjam) atau 'B' (Bayar)") |
| `channel_type` | `str` | ya | – | strip+upper; harus `C`/`G` ("channel_type harus 'C' (Kas/Bank) atau 'G' (Rekening Ledger)") |
| `cash_account_no` | `Optional[str]` | cond. | `None` | wajib bila `channel_type='C'` ("cash_account_no wajib diisi untuk channel_type 'C'") |
| `gl_account_code` | `Optional[str]` | cond. | `None` | wajib bila `channel_type='G'` ("gl_account_code wajib diisi untuk channel_type 'G'") |
| `amount` | `Decimal` | ya | – | `Field(gt=0)` |
| `reference_no` | `Optional[str]` | tidak | `None` | – |
| `description` | `Optional[str]` | tidak | `None` | – |
| `casher` | `Optional[str]` | tidak | `None` | – |
| `inputer_id` | `str` | – | `''` | diisi BFF; wajib terisi saat `require_actor` |
| `branch_code` | `str` | – | `''` | diisi BFF; kosong → `'001'` ([B3](#cell-b3)) |
| `fund_entity` | `Optional[int]` | tidak | `4` | selalu dipaksa `4`; selain `4` → "fund_entity harus 4 (Dana Amil)" |

<a id="cell-b3"></a>
### Cell B3 · Validasi (`_submit_receivable`)

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) (gagal → [B6](#cell-b6))

`receivable/router.py:33-110` (dipanggil oleh `POST ''` `:234-239` dan `PUT /{id}` `:242-` ).

```python
async def _submit_receivable(payload, original_transaction_id=None, enforce_branch=''):
    user_id     = require_actor(payload.inputer_id, 'inputer_id')           # kosong → 400 VALIDATION_ERROR
    branch_code = (payload.branch_code or '').strip() or '001'               # ⚠ fallback '001'
    async with pool.acquire() as db:
        if original_transaction_id is not None:                              # mode Edit
            existing = get_receivable_detail(db, original_transaction_id, scope_branch=enforce_branch or None)   # sql B7.b
            if not existing:                   raise HTTPException(404, 'Transaksi piutang tidak ditemukan')
            if existing.auth_status == 'C':    raise HTTPException(400, 'Transaksi piutang sudah dibatalkan')
        try:    debtor = get_debtor_by_id(db, payload.debtor_id, payload.debtor_type or '')                     # sql B3.a / B3.b
        except ValueError as exc:  raise HTTPException(400, safe_error(exc))   # id ambigu antar tipe
        if not debtor:             raise HTTPException(404, f'Debtor {payload.debtor_id} tidak ditemukan')
        if payload.transaction_type == 'B':                                  # Bayar wajib punya akun AR
            if not has_ar_account(db, debtor.debtor_type, debtor.debtor_id, debtor.debtor_code, branch_code):   # sql B3.c / B3.d
                raise HTTPException(400, 'Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.')
    data = payload.model_dump(exclude={'inputer_id', 'branch_code'})
    data.update(debtor_id=int(debtor.debtor_id), debtor_code=debtor.debtor_code, debtor_name=debtor.debtor_name,
                debtor_type=debtor.debtor_type, fund_entity=4, amount=float(payload.amount),
                items=[{'amount': float(payload.amount)}])                    # items → kompatibel _sum_items_amount
    if original_transaction_id is not None: data['original_transaction_id'] = original_transaction_id
    try:    result = await save_and_submit(entity_type='piutang', module='finance.transactions.receivable',
                                           payload=data, user_id=user_id, branch_code=branch_code)
    except ValueError as exc: raise HTTPException(400, safe_error(exc))
    if result.get('transaction_id'):                                         # auto-authorize → ambil nomor transaksi
        result['transaction_no'] = SELECT transactionno FROM transaction.transaction WHERE transactionid = $1
    return result
```

```sql
-- B3.a  get_debtor_by_id (service.py:259-301) bila debtor_type 'E'/'X'   $1 = debtor_id, $2 = debtor_type
SELECT d.debtorid AS debtor_id, d.debtorcode AS debtor_code, d.debtorname AS debtor_name,
       d.debtortype AS debtor_type, d.branchcode AS branch_code
FROM   transaction.debtor_all d WHERE d.debtorid = $1 AND d.debtortype = $2 LIMIT 1;

-- B3.b  bila debtor_type kosong: cari tanpa tipe (LIMIT 2); >1 baris → ValueError
--       "Debtor ID {id} ditemukan pada lebih dari satu tipe; sertakan debtor_type ('E' atau 'X')"
SELECT d.debtorid AS debtor_id, d.debtorcode AS debtor_code, d.debtorname AS debtor_name,
       d.debtortype AS debtor_type, d.branchcode AS branch_code
FROM   transaction.debtor_all d WHERE d.debtorid = $1 LIMIT 2;

-- B3.c  has_ar_account untuk Karyawan (service.py:498-522)  $1 = debtor_code (str), $2 = branch_code, $3 = 'AR.{branch}.IDR.{debtor_code}'
SELECT ar.accountno
FROM   transaction.accountreceivable ar
LEFT   JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
WHERE  ar.accountreceivabletype = 'E' AND ar.employeeid = $1
  AND  (fa.branchcode = $2 OR ar.accountno = $3)
LIMIT  1;

-- B3.d  untuk Non Karyawan   $1 = debtor_id, $2 = 'EXT.AR.{debtor_id:07d}'
SELECT ar.accountno FROM transaction.accountreceivable ar
WHERE  ar.accountreceivabletype = 'D' AND (ar.debtorid = $1 OR ar.accountno = $2) LIMIT 1;
```

`debtor_all` (view, terverifikasi): UNION `personalia.employee` ⨝ `personalia.individu` (`debtortype='E'`, `debtorcode = employeeid::varchar`) dan `externaldebtor` (`debtortype='X'`).

Cabang: BFF selalu mengisi `branch_code`; fallback `'001'` hanya bila api-python dipanggil langsung tanpa BFF.

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & limit

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [00#cell-b5](00-authorization.md#cell-b5) / [00#cell-b6](00-authorization.md#cell-b6)

Mekanisme umum: [00#cell-b3](00-authorization.md#cell-b3). Spesifik `piutang`:

| Aspek | Nilai |
|---|---|
| `entity_config` (dev) | `module='keuangan'`, `level_required=1`, label "Piutang Pinjam/Bayar", `menu_key='finance.monitoring.authorization'` |
| `module` yang dikirim ke `save_and_submit` | `'finance.transactions.receivable'` |
| Kode limit | `'EAR'` → `enterprise.limittransaksi` ⨝ `transaction.transactiontype` (`EAR`, `jenis_limit='O'`) — **Pinjam dan Bayar memakai limit yang sama** (`PEAR` tidak dipetakan) |
| Ekstraktor total | `_top_level_amount` → `payload['amount']` (selain itu `payload.items` juga ada) |
| Hold guard | **tidak ada** (`piutang` tidak di `_HOLD_GUARD_PROVIDERS`) |
| Edit | memakai `save_and_submit` biasa (bukan `update_and_submit`); `original_transaction_id` ikut di payload |

```python
bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit        # entity tak ber-hold
if bypassed:  # DRAFT→PROCESSING→dispatcher→approval_log(SYSTEM_AUTO)→AUTHORIZED  ⇒ respons {status:'AUTHORIZED', transaction_id, bypassed_auth:true}
else:         # PENDING  ⇒ {status:'PENDING', transaction_id:null, bypassed_auth:false}
```

Contoh `payload` tersimpan di `otorisasi.submission.payload` (Pinjam, Non Karyawan, via Kas):

```json
{
  "debtor_id": 15, "debtor_code": "…", "debtor_name": "Hamida", "debtor_type": "X",
  "actual_date": "2026-12-07", "transaction_type": "P", "channel_type": "C",
  "cash_account_no": "BANK0013", "gl_account_code": null,
  "amount": 1000000.0, "items": [{ "amount": 1000000.0 }],
  "reference_no": "", "description": "Pinjaman operasional", "casher": "", "fund_entity": 4
}
```

Edit menambah `"original_transaction_id": 1817961`. Tabel transaksi **belum disentuh** pada tahap ini.

---

<a id="cell-b5"></a>
## Dispatcher — posting piutang (`service.py:539-554` → `posting.py:327-598`)

```python
async def create_from_payload(payload, user_id, branch_code):          # receivable/service.py:539
    normalized = dict(payload); normalized['debtor_id'] = int(normalized['debtor_id'])
    uid = require_actor(user_id, 'user_id'); branch = (branch_code or '').strip() or '001'
    async with pool.acquire() as conn:
        async with conn.transaction():                                  # ← SATU batas transaksi DB
            return await posting.post_receivable(conn, normalized, uid, branch)   # → transaction_id (result_entity_id)

async def post_receivable(conn, payload, user_id, branch_code):         # posting.py:327
    # ── validasi ulang di dispatcher (ValueError → rollback → PENDING + dispatch_error)
    if fund_entity is not None and int(fund_entity) != 4:  raise ValueError('fund_entity harus 4 (Dana Amil)')
    tx_code = 'EAR' if transaction_type == 'P' else 'PEAR'              # P/B selain itu → ValueError
    if channel_type == 'C' and not cash_account_no: raise ValueError("cash_account_no wajib diisi untuk channel_type 'C'")
    if channel_type == 'G' and not gl_account_code: raise ValueError("gl_account_code wajib diisi untuk channel_type 'G'")
    if Decimal(str(amount)) <= 0:                   raise ValueError('amount harus lebih besar dari 0')
    uid = user_id.upper()[:20]; branch = branch_code[:5]; reference_no[:30]; description[:100]; casher = (casher or uid)[:30]
    if payload.original_transaction_id:  await cancel_receivable(conn, orig_id, uid)                    # B5.1
    batch_id, batch_date = await get_or_create_daily_batch(conn, actual_date, uid, branch)              # B5.2
    debtor  = _resolve_debtor(...); ar_account_no, ar_gl_code = await ensure_ar_account(...)            # B5.3
    counter = _resolve_counter_account(conn, channel_type, cash_account_no, gl_account_code)            # B5.4
    # nomor, header, journalblock, journal, Leg1, Leg2, history                                         # B5.5–B5.10
```

<a id="cell-b5-1"></a>
### Cell B5.1 · Pembatalan transaksi asal (hanya mode Edit) — `cancel_receivable` (`posting.py:148-218`)

> 🧭 Tahap: DISPATCH · Dari: [00#cell-b6](00-authorization.md#cell-b6) · Lanjut: [B5.2](#cell-b5-2) · Ini langkah pertama dalam transaksi DB yang sama dengan posting baru.

```python
tx = sql("B5.1.a", transaction_id)                              # WHERE transactioncode IN ('EAR','PEAR')
if not tx:                    raise ValueError(f'Transaksi piutang {id} tidak ditemukan')
if tx.authstatus == 'C':      raise ValueError(f'Transaksi piutang {id} sudah dibatalkan')
for item in sql("B5.1.b"):                                       # item yang punya accounttransactionitem
    if (item.isupdatebalance or 'T') != 'T': continue
    reverse_delta = -amt if item.mutationtype == 'D' else +amt   # kebalikan dari posting asal
    sql("B5.1.c", reverse_delta, item.accountno)
if tx.journalno:
    sql("B5.1.d"); sql("B5.1.e"); sql("B5.1.f")                  # DELETE journalblock, journalitem, journal
sql("B5.1.g"); sql("B5.1.h")                                     # UPDATE transaction 'C'; INSERT history 'E'
```

```sql
-- B5.1.a  (:154-160)  $1 = original_transaction_id
SELECT transactionid, transactionno, transactioncode, authstatus, isposted, journalno
FROM   transaction.transaction WHERE transactionid = $1 AND transactioncode IN ('EAR','PEAR');

-- B5.1.b  (:166-172)
SELECT ti.transactionitemid, ti.amount, ti.mutationtype, ati.accountno, ati.isupdatebalance
FROM   transaction.transactionitem ti
JOIN   transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE  ti.transactionid = $1;

-- B5.1.c  (:180-185)  per item; $1 = reverse_delta, $2 = ati.accountno
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;

-- B5.1.d–f  (:190-198)  $1 = tx.journalno
DELETE FROM transaction.journalblock WHERE journal_no = $1;
DELETE FROM transaction.journalitem  WHERE fl_journal = $1;
DELETE FROM transaction.journal      WHERE journal_no = $1;

-- B5.1.g  (:200-205)
UPDATE transaction.transaction SET authstatus = 'C', authoperationmode = 'E', isposted = 'F' WHERE transactionid = $1;

-- B5.1.h  (:208-218)  hist_id = nextval('transaction.seq_transhistoryofchanges')
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'E');
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `financialaccount.balance` | `balance + reverse_delta` (D → `−amt`, C → `+amt`) | `transactionitem.amount`/`mutationtype` transaksi asal |
| `transaction.authstatus` / `authoperationmode` / `isposted` | `'C'` / `'E'` / `'F'` | konstanta |
| `transhistoryofchanges.transactionid` / `transactionno` | ID & nomor transaksi **asal** | B5.1.a |
| `transhistoryofchanges.userid` / `processtime` / `changetype` | `uid` / `now_naive` / `'E'` | maker / waktu / konstanta |
| *tidak diisi* | `transhistoryofchanges.newtransactionno` | ⚠ nomor transaksi pengganti tidak dicatat |

> Catatan: `transactionitem`/`accounttransactionitem` transaksi asal **dibiarkan** (hanya header yang diberi `authstatus='C'`); jurnal **dihapus** (bukan jurnal balik). Item kanal `G` tidak punya `accounttransactionitem` → tidak terjangkau JOIN B5.1.b dan memang tidak mengubah saldo.

<a id="cell-b5-2"></a>
### Cell B5.2 · Batch harian — `transactionbatch` (`get_or_create_daily_batch`, `posting.py:23-60`)

> 🧭 Tahap: DISPATCH · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
row = sql("B5.2.a", target_date=actual_date, uid, branch)       # batch milik user+cabang+tanggal
if row: return row.batchid, (row.batchdate or target_date)      # pakai ulang (⚠ tanpa cek isclosed)
batch_id = nextval('transaction.seq_transactionbatch'); sql("B5.2.b"); return batch_id, target_date
```

```sql
-- B5.2.a  (:33-44)  $1 = actual_date, $2 = UPPER(user), $3 = branch
SELECT batchid, batchdate FROM transaction.transactionbatch
WHERE  CAST(batchdate AS DATE) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER  BY batchid DESC LIMIT 1;

-- B5.2.b  (:51-59)
INSERT INTO transaction.transactionbatch (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, 'Batch Transaksi Piutang', $3, $4, 'F', 'F');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `nextval('transaction.seq_transactionbatch')` | sequence |
| `batchdate` | `actual_date` | payload |
| `description` | `'Batch Transaksi Piutang'` | konstanta |
| `inputer` | `uid` (UPPER) | maker |
| `branchcode` | `branch` | cabang submission |
| `isclosed` / `isposted` | `'F'` / `'F'` | konstanta |

`batch_date` hasil fungsi dipakai sebagai `transaction.actualdate`, tahun/bulan nomor, dan tanggal jurnal. Tidak ada lock/unique pada (tanggal, user, cabang) → dua dispatcher paralel dapat membuat dua batch.

<a id="cell-b5-3"></a>
### Cell B5.3 · Debitur & akun AR — `financialaccount`, `accountreceivable` (`ensure_ar_account`, `posting.py:63-145`)

> 🧭 Tahap: DISPATCH · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```python
debtor = sql("B5.3.a", debtor_id, debtor_type)                 # _resolve_debtor: ValueError "Debtor '{id}' tidak ditemukan" / "… ambigu; sertakan debtor_type"
ar_type = 'E' if debtor_type == 'E' else 'D'
if ar_type == 'E':  expected = f"AR.{branch}.IDR.{debtor_code}";  row = sql("B5.3.b")
else:               expected = f"EXT.AR.{debtor_id:07d}";          row = sql("B5.3.c")
if row: return row.accountno, (row.accountcode or '110201')
if tx_code != 'EAR':  raise ValueError('Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.')
sql("B5.3.d")                                                   # INSERT financialaccount
sql("B5.3.e" if ar_type == 'E' else "B5.3.f")                   # INSERT accountreceivable
return expected, '110201'
```

```sql
-- B5.3.a  _resolve_debtor (:221-247)   $1 = debtor_id [, $2 = debtor_type]
SELECT debtorid, debtorcode, debtorname, debtortype FROM transaction.debtor_all
WHERE  debtorid = $1 AND debtortype = $2 LIMIT 1;         -- atau tanpa tipe: WHERE debtorid = $1 LIMIT 2

-- B5.3.b  Karyawan (:79-92)   $1 = debtor_code, $2 = branch, $3 = expected_account_no, $4 = '110201'
SELECT ar.accountno, COALESCE(NULLIF(fa.accountcode, ''), $4) AS ar_gl_code
FROM   transaction.accountreceivable ar
LEFT   JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
WHERE  ar.accountreceivabletype = 'E' AND ar.employeeid = $1 AND (fa.branchcode = $2 OR ar.accountno = $3)
LIMIT  1;

-- B5.3.c  Non Karyawan (:95-105)   $1 = debtor_id, $2 = '110201'
SELECT ar.accountno, COALESCE(NULLIF(fa.accountcode, ''), $2) AS ar_gl_code
FROM   transaction.accountreceivable ar
LEFT   JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
WHERE  ar.accountreceivabletype = 'D' AND ar.debtorid = $1
LIMIT  1;

-- B5.3.d  hanya bila akun belum ada dan tx_code='EAR'  (:116-126)
INSERT INTO transaction.financialaccount
  (accountno, accountname, branchcode, currencycode, financialaccounttype, status, balance, openingdate, accountcode)
VALUES ($1, $2, $3, 'IDR', 'R', 'A', 0, $4, $5);

-- B5.3.e  Karyawan (:129-135)
INSERT INTO transaction.accountreceivable (accountno, accountreceivabletype, employeeid, debtorid)
VALUES ($1, 'E', $2, NULL);
-- B5.3.f  Non Karyawan (:137-143)
INSERT INTO transaction.accountreceivable (accountno, accountreceivabletype, employeeid, debtorid)
VALUES ($1, 'D', NULL, $2);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `financialaccount.accountno` | `AR.{branch}.IDR.{debtor_code}` (E) / `EXT.AR.{debtor_id:07d}` (X) | `debtor_all.debtorcode` / `debtorid` |
| `financialaccount.accountname` | `(debtor_name or accountno)[:50]` | `debtor_all.debtorname` |
| `financialaccount.branchcode` | `branch` | cabang submission |
| `financialaccount.currencycode` / `financialaccounttype` / `status` / `balance` | `'IDR'` / `'R'` / `'A'` / `0` | konstanta |
| `financialaccount.openingdate` | `batch_date` | B5.2 |
| `financialaccount.accountcode` | `'110201'` (`_AR_GL_CODE`) | konstanta |
| `accountreceivable.accountreceivabletype` | `'E'` / `'D'` | konstanta |
| `accountreceivable.employeeid` / `debtorid` | `str(debtor_code)` / `NULL` (E) · `NULL` / `int(debtor_id)` (X) | `debtor_all` |

> Akun AR yang **sudah ada** tidak diubah. `ar_gl_code` = `financialaccount.accountcode` bila terisi, selain itu `'110201'`. Untuk `PEAR` tanpa akun AR → `ValueError` (cadangan dari pra-cek B3.c/B3.d).

<a id="cell-b5-4"></a>
### Cell B5.4 · Akun lawan (kas/bank atau GL) — `_resolve_counter_account` (`posting.py:250-290`)

> 🧭 Tahap: DISPATCH · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5)

```sql
-- B5.4.a  channel 'C'   $1 = payload.cash_account_no
SELECT ca.accountno,
       COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, ca.accountno) AS gl_code,
       COALESCE(fa.accountname, ca.accountno) AS account_name,
       COALESCE(NULLIF(ca.cashcode, ''), 'KAS') AS cash_code
FROM   transaction.cashaccount ca
LEFT   JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE  ca.accountno = $1;                                    -- kosong → ValueError "Rekening kas/bank '{no}' tidak ditemukan"

-- B5.4.b  channel 'G'   $1 = payload.gl_account_code
SELECT account_code, COALESCE(account_name, account_code) AS account_name
FROM   transaction.account
WHERE  account_code = $1 AND is_detail = 'T' LIMIT 1;        -- kosong → ValueError "Akun GL '{kode}' tidak ditemukan atau bukan akun detail"
```

| Variabel | Channel `C` | Channel `G` |
|---|---|---|
| `ref_account_no` | `ca.accountno` | `account_code` |
| `account_name` | `fa.accountname` (atau accountno) | `account_name` |
| `gl_code` (→ `journalitem.fl_account`) | `accountinterface` → `fa.accountcode` → `accountno` | `account_code` |
| `cash_code` (→ nomor transaksi) | `ca.cashcode` atau `'KAS'` | `'GL'` |

<a id="cell-b5-5"></a>
### Cell B5.5 · Nomor transaksi & nomor jurnal

> 🧭 Tahap: DISPATCH · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

```sql
SELECT nextval('transaction.seq_transactionnumber');   -- posting.py:396 → seq
SELECT nextval('transaction.seq_transactionnumber');   -- posting.py:399 → jseq (sequence yang sama)
```

| Nilai | Ekspresi (`posting.py:395-402`) |
|---|---|
| `tx_prefix` | `'KK'` (EAR) / `'KM'` (PEAR) |
| `transaction_no` | `f"{tx_prefix}-{year}-{branch}-{cash_code}-{seq:07d}"`; `year`/`month` = dari `batch_date` |
| `journal_no` | `f"{tx_code}001.{year}.{month:02d}.{jseq:07d}"` (mis. `EAR001.2026.12.0000123`) |
| `paid_to` | EAR: `debtor_name[:30]`; PEAR: `casher[:30]` |
| `received_from` | EAR: `casher[:30]`; PEAR: `debtor_name[:30]` |
| `channel_account_no` | `(cash_account_no atau gl_account_code)[:30]` |

<a id="cell-b5-6"></a>
### Cell B5.6 · Header `transaction`

> 🧭 Tahap: DISPATCH · Dari: [B5.5](#cell-b5-5) · Lanjut: [B5.7](#cell-b5-7)

```sql
-- B5.6  (posting.py:406-433)   transaction_id = nextval('transaction.seq_transaction')
INSERT INTO transaction.transaction
  (transactionid, transactionno, transactioncode, transactiondate, transactiontime,
   actualdate, branchcode, inputer, channelcode, channelaccountno,
   receivedfrom, paidto, donorname, amount, currencycode, rate,
   referenceno, description, authstatus, isposted, batchid, journalno)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
        $11, $12, $13, $14, 'IDR', 1.0, $15, $16, 'T', 'T', $17, $18);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `nextval(seq_transaction)` | sequence |
| `transactionno` | `transaction_no` | B5.5 |
| `transactioncode` | `'EAR'` / `'PEAR'` | `transaction_type` P/B |
| `transactiondate` / `transactiontime` | `now_naive` (keduanya) | waktu server (UTC, tanpa tz) |
| `actualdate` | `batch_date` | B5.2 (= `payload.actual_date`) |
| `branchcode` | `branch` | cabang submission |
| `inputer` | `uid` | maker |
| `channelcode` | `channel_type` (`'C'`/`'G'`) | payload |
| `channelaccountno` | `channel_account_no` | B5.5 |
| `receivedfrom` / `paidto` | lihat B5.5 | payload.casher / `debtor_name` |
| `donorname` | `debtor_name[:150]` | `debtor_all` |
| `amount` | `amount_val` | payload.amount |
| `currencycode` / `rate` | `'IDR'` / `1.0` | konstanta |
| `referenceno` / `description` | `reference_no[:30]` / `description[:100]` | payload |
| `authstatus` / `isposted` | `'T'` / `'T'` | konstanta |
| `batchid` | `batch_id` | B5.2 |
| `journalno` | `journal_no` | B5.5 |

<a id="cell-b5-7"></a>
### Cell B5.7 · `journalblock` + `journal`

> 🧭 Tahap: DISPATCH · Dari: [B5.6](#cell-b5-6) · Lanjut: [B5.8](#cell-b5-8)

```sql
-- B5.7.a  (posting.py:435-444)   block_id = nextval('transaction.seq_journalblock')
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', $4);            -- $4 = tx_code

-- B5.7.b  (posting.py:445-460)
INSERT INTO transaction.journal
  (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
   userid_create, userid_posting, is_posted, status, journal_state, branch_code,
   source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1, $2, $3, $3, $3, $4, $5, $5, 'T', 'C', 'C', $6, 'CORE', 'Transaction', $7, 2);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journalblock.class_id` / `key_id` / `journal_no` | `'Transaction'` / `transaction_id` / `journal_no` | B5.6 |
| `journalblock.subsystemcode` / `transaction_tag` | `'CORE'` / `tx_code` | konstanta / `EAR`\|`PEAR` |
| `journal.journal_type` | `tx_code` | `EAR`\|`PEAR` |
| `journal.journal_date` = `journal_date_posting` = `transaction_date` | `batch_date` | B5.2 |
| `journal.description` | `description[:100]` | payload |
| `journal.userid_create` = `userid_posting` | `uid` | maker |
| `journal.is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `journal.branch_code` | `branch` | cabang |
| `journal.source_app` / `source_app_class` / `source_app_ref` | `'CORE'` / `'Transaction'` / `str(transaction_id)` | konstanta / B5.6 |
| `journal.lastitemno` | `2` | konstanta |

<a id="cell-b5-8"></a>
### Cell B5.8 · Leg 1 — item akun AR (item, saldo, jurnal)

> 🧭 Tahap: DISPATCH · Dari: [B5.7](#cell-b5-7) · Lanjut: [B5.9](#cell-b5-9)

EAR → **Debit** AR (`mutationtype 'D'`); PEAR → **Kredit** AR (`'C'`).

```sql
-- B5.8.a  (posting.py:465-481)   ar_item_id = nextval('transaction.seq_transactionitem')
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
   transactionitemtype, description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'A', $6, $7, $8, $9, $10);
   -- $4 = ar_mutation, $5 = amount, $7 = ar_account_no, $8 = debtor_name[:100], $9 = ar_gl_code, $10 = '10'

-- B5.8.b  (posting.py:482-489)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', $3, 'T');                              -- $2 = ar_account_no, $3 = 4

-- B5.8.c  (posting.py:491-497)   ar_delta = +amount (EAR) / −amount (PEAR)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;

-- B5.8.d  _insert_journal_item (posting.py:293-324, dipanggil :498-511) journalitem_no = 1
INSERT INTO transaction.journalitem
  (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
   journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'IDR', 'V', $8, $9, $10, $11);
   -- $3 = ar_gl_code, debit/kredit = amount (EAR D / PEAR C), $10 = 'AccountTransactionItem', $11 = ar_item_id
```

| Tabel.kolom | EAR (Pinjam) | PEAR (Bayar) | Asal |
|---|---|---|---|
| `transactionitem.mutationtype` | `'D'` | `'C'` | `tx_code` |
| `transactionitem.refaccountno` / `accountcode` | `ar_account_no` / `ar_gl_code` | idem | B5.3 |
| `transactionitem.refaccountname` | `debtor_name[:100]` | idem | `debtor_all` |
| `accounttransactionitem.accounttitype` / `fundentity` / `isupdatebalance` | `'A'` / `4` / `'T'` | idem | konstanta |
| `financialaccount.balance` (AR) | `+ amount` | `− amount` | UPDATE relatif |
| `journalitem.fl_account` | `ar_gl_code` | idem | B5.3 |
| `journalitem.amount_debit` / `amount_credit` | `amount` / `0` | `0` / `amount` | payload.amount |

<a id="cell-b5-9"></a>
### Cell B5.9 · Leg 2 — item akun lawan (Kas/Bank `C` atau GL `G`)

> 🧭 Tahap: DISPATCH · Dari: [B5.8](#cell-b5-8) · Lanjut: [B5.10](#cell-b5-10)

EAR → **Kredit** akun lawan (`'C'`); PEAR → **Debit** (`'D'`). `counter_item_id = nextval('transaction.seq_transactionitem')`.

```python
if channel_type == 'C':                         # posting.py:517-550
    sql("B5.9.a"); sql("B5.9.b"); sql("B5.9.c")  # item + accounttransactionitem + UPDATE saldo kas
    counter_source_class = 'AccountTransactionItem'
else:                                           # channel 'G' (posting.py:551-569)
    sql("B5.9.d")                               # HANYA transactionitem (tanpa accounttransactionitem, tanpa UPDATE saldo)
    counter_source_class = 'TransactionItem'
sql("B5.9.e")                                   # journalitem_no = 2
```

```sql
-- B5.9.a  channel C   (:519-534)
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
   transactionitemtype, description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'A', $6, $7, $8, $9, $10);
   -- $4 = counter_mutation, $7 = counter.ref_account_no, $8 = account_name[:100], $9 = counter.gl_code, $10 = '10'
-- B5.9.b  (:535-541)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');                               -- $2 = counter.ref_account_no
-- B5.9.c  (:543-549)   cash_delta = +amount (PEAR/D) / −amount (EAR/C)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;

-- B5.9.d  channel G   (:553-568)
INSERT INTO transaction.transactionitem
  (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
   transactionitemtype, description, refaccountno, refaccountname, accountcode, parameterjournalid, glnumber, glname)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'G', $6, $7, $8, $7, $9, $7, $8);
   -- $7 = account_code (juga accountcode & glnumber), $8 = account_name[:100] (juga glname), $9 = '10'

-- B5.9.e  (:571-584)   _insert_journal_item, journalitem_no = 2
INSERT INTO transaction.journalitem (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description,
   branch_code, valuta_code, journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, 2, $3, $4, $5, $6, $7, 'IDR', 'V', $8, $9, $10, $11);
   -- $3 = counter.gl_code, $10 = counter_source_class, $11 = counter_item_id
```

| Tabel.kolom | EAR (Pinjam) | PEAR (Bayar) | Asal |
|---|---|---|---|
| `transactionitem.mutationtype` | `'C'` | `'D'` | `counter_mutation` |
| `transactionitem.transactionitemtype` | `'A'` (C) / `'G'` (G) | idem | channel |
| `accounttransactionitem` (channel C) | `'A'` / fundentity `0` / `'T'` | idem | konstanta |
| `financialaccount.balance` (kas; channel C) | `− amount` | `+ amount` | UPDATE relatif |
| `journalitem.fl_account` | `counter.gl_code` | idem | B5.4 |
| `journalitem.amount_debit` / `amount_credit` | `0` / `amount` | `amount` / `0` | payload.amount |
| `journalitem.source_class_id` | `AccountTransactionItem` (C) / `TransactionItem` (G) | idem | channel |

<a id="cell-b5-10"></a>
### Cell B5.10 · Riwayat — `transhistoryofchanges`

> 🧭 Tahap: DISPATCH · Dari: [B5.9](#cell-b5-9) · Lanjut: [B6](#cell-b6)

```sql
-- posting.py:586-596   hist_id = nextval('transaction.seq_transhistoryofchanges')
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');
```

| Kolom | Nilai |
|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` |
| `transactionid` / `transactionno` | transaksi **baru** (B5.6 / B5.5) |
| `userid` / `processtime` / `changetype` | `uid` / `now_naive` / `'I'` |

> Output: `post_receivable` mengembalikan `transaction_id` → `otorisasi.submission.result_entity_id`; submission → `AUTHORIZED`.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B4](#cell-b4), [B5.x](#cell-b5-1)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| `inputer_id` kosong | – | – | 400 `VALIDATION_ERROR` (`MissingIdentityError`) |
| Validator pydantic gagal (tipe `transaction_type`/`channel_type`/`debtor_type`/`fund_entity`, `amount ≤ 0`, rekening/GL wajib, format tanggal) | – | – | 422 `VALIDATION_ERROR` |
| Tanpa menu `receivable:tambah|edit|view` | – | – | 403 `MENU_DENIED` |
| Cabang lain (single-access) | – | – | 403 `BRANCH_DENIED` (POST/PUT body) / 404 (GET/PUT by-id via `scope_branch`) |
| Transaksi asal tidak ada / lain cabang (Edit) | – | – | 404 `HTTP_ERROR` "Transaksi piutang tidak ditemukan" |
| Transaksi asal sudah `C` (Edit) | – | – | 400 `HTTP_ERROR` "Transaksi piutang sudah dibatalkan" |
| Debitur tidak ada | – | – | 404 "Debtor {id} tidak ditemukan" |
| `debtor_id` ada di dua tipe & `debtor_type` kosong | – | – | 400 "Debtor ID … ditemukan pada lebih dari satu tipe; sertakan debtor_type…" |
| Bayar tanpa akun AR | – | – | 400 "Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu." |
| Dalam limit (kode `EAR`) | `AUTHORIZED` (`SYSTEM_AUTO`) | tabel B5.x terisi | 200 `{status:'AUTHORIZED', transaction_id, transaction_no, bypassed_auth:true}` |
| Di atas limit / limit 0 | `PENDING` | 1 baris `otorisasi.submission` | 200 `{status:'PENDING', transaction_id:null}` |
| `ValueError` pada dispatcher (rekening kas/GL tidak ada, `Transaksi piutang … sudah dibatalkan`, dst.) — jalur auto | `DRAFT` (revert) | rollback | `ValueError` → 400 `VALIDATION_ERROR` (handler global `api-python/app/main.py:178-180`) |
| `ValueError` pada dispatcher — jalur approve | `PENDING` + `dispatch_error` | rollback | `approve` sudah `PROCESSING`; error terlihat di layar Otorisasi |

Sweeper/`PERLU_CEK_MANUAL`: [00-authorization.md](00-authorization.md).

<a id="cell-b7"></a>
### Cell B7 · Query baca (referensi)

> 🧭 Tahap: Referensi · Dipakai oleh [A3](#cell-a3), [A5](#cell-a5), [A7](#cell-a7)

Semua read-only (`receivable/service.py`):

| Endpoint api-python | Fungsi | Tabel / view | Catatan |
|---|---|---|---|
| `GET /` | `list_receivable` (`:47-145`) | `transaction.transaction` + `LATERAL _AR_INFO_LATERAL` (`transactionitem` ⨝ `accounttransactionitem` ⨝ `accountreceivable` ⨝ `financialaccount` ⟕ `debtor_all`) | `transactioncode IN ('EAR','PEAR')`; filter cabang/jenis/tipe debitur/tanggal; `status`: `T`→AUTHORIZED, `C`→CANCELLED, lainnya→PENDING; `ORDER BY actualdate DESC, transactionid DESC` |
| `GET /{id}` | `get_receivable_detail` (`:148-256`) | idem + `LATERAL counter_info` (item non-AR) | `add_branch_filter(…, 't.branchcode', scope_branch)`; menurunkan `channel_type`, `cash_account_no`/`gl_account_code`, `casher` (EAR→`receivedfrom`, PEAR→`paidto`) |
| `GET /debtors` | `lookup_debtors` (`:312-355`) | `transaction.debtor_all` | filter `branchcode`, `LIKE` nama/kode; `LIMIT` ≤ 200 |
| `GET /external-debtors` | `list_external_debtors` (`:358-411`) | `transaction.externaldebtor` | lihat SQL di bawah |
| `GET /cash-accounts` | `lookup_cash_accounts` (`:414-458`) | `transaction.cashaccount` ⨝ `financialaccount` | `COALESCE(fa.status,'A')='A'`; `LIMIT 500` |
| `GET /gl-accounts` | `lookup_gl_accounts` (`:461-495`) | `transaction.account` | `is_detail='T'`; `LIMIT 1000` |

```sql
-- list_external_debtors (service.py:386-409)   $1 = branch_code, $2 = search (opsional); LIMIT/OFFSET dari page,limit
SELECT COUNT(*) FROM transaction.externaldebtor ed [WHERE ed.branchcode = $1 AND (LOWER(COALESCE(ed.debtorname,'')) LIKE LOWER('%' || $2 || '%')
                                                                OR LOWER(COALESCE(ed.debtorcode,'')) LIKE LOWER('%' || $2 || '%'))];
SELECT ed.debtorid AS debtor_id, ed.debtorcode AS debtor_code, ed.debtorname AS debtor_name,
       ed.debtorphone AS debtor_phone, ed.debtoraddress AS debtor_address, ed.description,
       COALESCE(ed.branchcode, '') AS branch_code
FROM   transaction.externaldebtor ed [WHERE …]
ORDER  BY ed.debtorname LIMIT $n OFFSET $n+1;
```

Skema `transaction.externaldebtor` (terverifikasi): `debtorid, debtorname, debtorcode, debtoraddress, branchcode, description, debtorphone`; 15 baris di dev. Akun AR non karyawan di data: `EXT.AR.00000nn` (`accountreceivabletype='D'`, `debtorid = n`).

---

## Matriks skenario → data terbentuk

Jumlah baris bila dispatcher lolos. (I = INSERT, U = UPDATE, D = DELETE.)

| Skenario | `transactionbatch` | `financialaccount` + `accountreceivable` | `transaction` | `transactionitem` | `accounttransactionitem` | `journalblock`/`journal`/`journalitem` | UPDATE saldo (`financialaccount`) | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|---|
| **Pinjam (EAR) · C · akun AR sudah ada · batch harian ada** | – | – | 1 | 2 | 2 | 1/1/2 | 2 (AR +, kas −) | 1 (`I`) |
| **Pinjam · C · akun AR baru** | – / 1 | **1 + 1** | 1 | 2 | 2 | 1/1/2 | 2 (AR baru 0→+; kas −) | 1 |
| **Pinjam · G** (Ledger) | – / 1 | – / 1+1 | 1 | 2 (item `'G'`) | **1** (hanya AR) | 1/1/2 (`TransactionItem`) | **1** (AR +; GL tanpa saldo) | 1 |
| **Bayar (PEAR) · C** | – / 1 | – (akun wajib ada; selain itu `ValueError`) | 1 | 2 | 2 | 1/1/2 | 2 (AR −, kas +) | 1 |
| **Bayar · G** | – / 1 | – | 1 | 2 | 1 | 1/1/2 | 1 (AR −) | 1 |
| **Edit** (apa pun di atas) | idem | idem | **1 baru** + 1 U lama (`authstatus='C'`) | 2 baru | 1–2 baru | 1/1/2 baru; **D** 1 jurnalblock + N journalitem + 1 journal lama | saldo lama dibalik (1–2 U) + saldo baru (1–2 U) | **2** (`E` lama + `I` baru) |
| Debitur Karyawan vs Non Karyawan | sama; beda hanya pola `accountno`, kolom `employeeid`/`debtorid`, dan `debtor_type` pada payload | | | | | | | |
| Auto-authorize vs via supervisor | data sama; beda: `approval_log` `SYSTEM_AUTO` vs approver | | | | | | | |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Route & guard | A1 | `routes.ts:175-179, 291-307`; `guards.ts:25-28` | – |
| Form | A2 | `ReceivableCreateView.vue:96-110, 252-266` | – |
| Lookup & prefill | A3 | `ReceivableCreateView.vue:159-249` | B7 |
| Submit POST/PUT | A4 | `ReceivableCreateView.vue:252-315` | – |
| Daftar | A5 | `ReceivableListView.vue:96-141` | B7 |
| Aksi submission | A6 | `ReceivableListView.vue:143-167, 350, 391-395` | – |
| Debitur Non Karyawan | A7 | `ExternalDebtorListView.vue:59-86` | B7 `list_external_debtors` |
| BFF write | B1 | `transaction.py:943-956, 990-997, 1089-1097` | – |
| Model | B2 | `receivable/schema.py:11-82` | – |
| `_submit_receivable` | B3 | `receivable/router.py:33-110`; `service.py:259-301, 498-536` | B3.a–d |
| Limit/submission | B4 | `monitoring/authorization/service.py:439, 482-517, 524-600` | `get_user_limit` |
| Cancel (Edit) | B5.1 | `posting.py:148-218` | B5.1.a–h |
| Batch harian | B5.2 | `posting.py:23-60` | B5.2.a–b |
| Debitur & akun AR | B5.3 | `posting.py:63-145, 221-247` | B5.3.a–f |
| Akun lawan | B5.4 | `posting.py:250-290` | B5.4.a–b |
| Nomor | B5.5 | `posting.py:395-402` | – |
| Header | B5.6 | `posting.py:406-433` | B5.6 |
| journalblock/journal | B5.7 | `posting.py:435-460` | B5.7.a–b |
| Leg 1 | B5.8 | `posting.py:462-511` | B5.8.a–d |
| Leg 2 | B5.9 | `posting.py:513-584` | B5.9.a–e |
| Riwayat | B5.10 | `posting.py:586-596` | B5.10 |
| Batas transaksi | B5 | `service.py:539-554` | – |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode + verifikasi read-only ke DB dev. Skema INSERT/UPDATE piutang cocok dengan DB dev (berbeda dengan Uang Muka — lihat [07-cash-advance.md](07-cash-advance.md#catatan-review)).

1. ⚠ **Entity `piutang` tidak ada di `_ENTITY_MENU` BFF** (`bff-api/app/modules/finance/monitoring.py:16-41`). Akibatnya `GET …/monitoring/authorization/my-submissions/?entity_type=piutang`, `submit` draft, `hapus` draft, dan `PUT` submission REJECTED oleh **maker** (non-approver `finance.monitoring.authorization:edit`) ditolak 403 `entity_type tidak diizinkan: 'piutang'`. Pada daftar piutang error ditelan (`.catch → rows: []`), sehingga draft/pending/REJECTED tidak pernah tampil; tombol Submit/Hapus/Revisi praktis tidak terjangkau. Approver tidak terdampak (gate `_require_decider`).
2. ⚠ **Tombol "Revisi" (REJECTED) tidak membawa data**: `router.push('finance-transactions-receivable-create')` tanpa id/payload (`ReceivableListView.vue:350`) → form kosong baru; tidak ada pemanggilan `PUT /monitoring/.../save-and-submit/{id}` (`update_and_submit`).
3. ⚠ **Edit tidak aman terhadap konkurensi & jejak audit**: `cancel_receivable` membaca header tanpa `FOR UPDATE`; dua dispatcher Edit paralel untuk transaksi yang sama bisa sama-sama lolos cek `authstatus='C'` dan membalik saldo dua kali. `piutang` tanpa hold guard (satu perubahan tertunda per objek) → beberapa submission Edit PENDING untuk transaksi yang sama bisa menumpuk (yang kedua gagal saat dispatch: "sudah dibatalkan"). Jurnal asal **dihapus** (`DELETE journalblock/journalitem/journal`), bukan di-reverse; `transactionitem/accounttransactionitem` asal dibiarkan; `transhistoryofchanges.newtransactionno` tidak diisi sehingga relasi lama→pengganti hilang. Bandingkan pembatalan lewat Histori Transaksi ([14](14-transaction-history.md)).
4. ⚠ **Edit tidak memeriksa dampak bawah-aliran**: membatalkan `EAR` yang sudah punya `PEAR` (atau mengubah nominal) tidak divalidasi; saldo AR bisa negatif. Tidak ada cek saldo kas cukup (Pinjam) maupun saldo AR cukup (Bayar > outstanding). Edit juga dapat menyentuh transaksi legacy (data EAR/PEAR hasil migrasi) dan menghapus jurnal legacy-nya.
5. ⚠ **Limit**: Bayar (`PEAR`) memakai kode limit `EAR` (tidak ada mapping `PEAR`); auto-authorize berlaku untuk `0 < amount ≤ limit` tanpa membedakan debit/kredit kas. Hold guard tidak ada.
6. ⚠ **`transactionbatch` tanpa lock/unique** dan `isclosed` tidak dicek: batch yang sudah `isclosed='T'` tetap dipakai ulang; dua dispatcher paralel bisa membuat dua batch untuk (tanggal, user, cabang) yang sama. Sampai tanggal dokumen, tidak ada batch `Batch Transaksi Piutang` di DB dev.
7. ⚠ **Pembuatan akun AR berisiko ganda**: `ensure_ar_account` = SELECT lalu INSERT tanpa lock; `accountno` deterministik (`AR.{branch}.IDR.{kode}` / `EXT.AR.{id}`) sehingga duplikat tertahan PK `accountno` (INSERT kedua error → dispatch gagal & dapat diulang), tetapi tidak ada penanganan khusus. Untuk Karyawan, pencocokan `ar.employeeid = debtor_code` memakai kode dari `personalia.employee.employeeid` (via `debtor_all`); akun legacy memiliki pola berbeda (`AR.001.IDR.23021975.0`, `AR.001.IDR.087781948114`) — tidak ada jaminan akun legacy ditemukan kembali (bila tidak, dibuat akun baru `AR.{branch}.IDR.{kode}`).
8. ⚠ **`debtor_all` dan sumber karyawan**: view meng-UNION `personalia.employee`⨝`personalia.individu` dengan `externaldebtor` (tanpa kualifikasi skema pada view; ada juga `program.externaldebtor`). `debtor_id` bisa bertabrakan antar tipe (itu sebabnya FE mengirim `debtor_type` dan kunci `"E:id"`/`"X:id"`). Uang Muka memakai `enterprise.employee` (sumber lain) — dua master karyawan berbeda.
9. ⚠ **Validasi & format**: `reference_no` dipotong 30, `description` 100, `casher`/`paid_to`/`received_from` 30, `debtor_name` 150/100 secara **diam-diam** (tanpa error); `uid` dipotong 20, `branch` 5. `transactiondate`/`transactiontime` = waktu server UTC tanpa zona (bukan WIB). `branch_code` kosong → `'001'` di `_submit_receivable` dan `create_from_payload` (hard-coded; BFF selalu mengisi).
10. ⚠ **Data legacy vs kode baru**: `channelcode` pada EAR/PEAR legacy kosong, kode baru menulis `'C'`/`'G'`; `transaction.channelaccountno` diisi nomor rekening; `donorname` diisi nama debitur; `isposted='T'` langsung. Prefix nomor transaksi `KM` untuk PEAR — verifikasi ke kebijakan penomoran legacy (contoh data legacy PEAR: `KM-2026-001-LAZ-0049914`; EAR legacy memakai `KK-…`).
11. E2E: `testing/api-e2e/e2e-receivable.sh` memakai route aktif (`/api/finance/transaction/receivable`); `testing/api-e2e/e2e-piutang.sh` masih memakai path lama (`/api/transaction/piutang/…`, `/debitur/`) sehingga tidak mencerminkan route saat ini.
12. Debitur Non Karyawan hanya baca: tidak ada fungsi tambah/ubah/hapus debitur eksternal pada FE/BFF/api-python — pembuatan data debitur dilakukan di luar modul ini (belum ada sumbernya di repo yang saya baca).
