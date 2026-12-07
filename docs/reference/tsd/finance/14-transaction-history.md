# TSD Finance — Histori Transaksi: Inquiry, Hapus & Re-post Jurnal (tanpa otorisasi submission · semua kode transaksi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance · 14 |
| Fungsi | Pencarian & detail transaksi (`transaction.transaction`) lintas jenis; **Hapus** transaksi (dua jalur: hapus fisik atau tandai antre-hapus); **Re-post jurnal** untuk transaksi belum ter-posting; export XLSX |
| Portal | Zakat (`mziss_laz`; dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.transactions.history` (view/search/export/detail), aksi `hapus` (delete), aksi `edit` (repost) |
| `entity_type` | – (**tidak** lewat mesin otorisasi [00](00-authorization.md); aksi langsung ke DB) |
| Kode transaksi | semua (tidak difilter oleh endpoint ini) |
| File acuan FE | `web-vue/src/modules/finance/views/inquiry/transaction-history/{TransactionHistoryListView,TransactionHistoryDetailView}.vue`, `components/finance/TransactionDeleteDialog.vue` |
| File acuan BFF | `bff-api/app/modules/finance/inquiry.py:1-200` (+ `_forward.py`, `app/services/session_ctx.py`) |
| File acuan api-python | `api-python/app/modules/finance/inquiry/transaction_history/{router,service,repo,delete,export,schema}.py` |

> **Penting untuk reviewer:** kode **tidak membuat jurnal balik (reversal)**. Hapus jalur langsung **menghapus fisik** baris jurnal, item, dan header
> transaksi (setelah membalik saldo), lalu mencatat 1 baris `transhistoryofchanges` (`changetype='D'`). Jalur kedua hanya **menandai** `authoperationmode='D'`; tidak ada
> kode di repo ini yang kemudian memproses penandaan itu (lihat [Catatan C-2](#catatan-review)). Pseudo-code hanya notasi alur; SQL dikutip dari kode.

Tabel yang ditulis:

| Tabel | Operasi | Cell |
|---|---|---|
| `transaction.transaction` | D (hapus langsung) · U `authstatus='F', authoperationmode='D'` (antre-hapus) · U `journalno, is_posted` (repost — ⚠ nama kolom salah, lihat C-1) | B5, B6 |
| `transaction.transactionitem` | D | B5.3 |
| `transaction.accounttransactionitem` | D | B5.3 |
| `transaction.financialaccount` | U `balance = balance − amount` | B5.1 |
| `fund.donortotalfund` | U `totalamount = totalamount − amount` | B5.2 |
| `transaction.journalblock` / `journalitem` / `journal` | D (hapus) · I (repost) | B5.4, B6 |
| `transaction.transhistoryofchanges` | I (`changetype='D'`) | B5.5 |

---

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        L["TransactionHistoryListView<br/>Tampilkan / Hapus / Export [A2·A5]"]
        D["TransactionHistoryDetailView<br/>Re-post Jurnal / Hapus [A2·A6]"]
    end
    subgraph BFF["BFF · inquiry.py"]
        B1["require_menu('finance.transactions.history', aksi)<br/>_inject (is_spv, user_id, branch) · _action_branch [B1]"]
    end
    subgraph API["api-python · transaction_history"]
        S["search / detail [B3]"]
        X["export.xlsx [B4]"]
        DEL["delete_transaction [B5]"]
        RP["repost_journal [B6]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T1[("transaction.transaction")]
        T2[("transactionitem / accounttransactionitem")]
        T3[("financialaccount · fund.donortotalfund")]
        T4[("journalblock / journalitem / journal")]
        T5[("transhistoryofchanges")]
    end
    subgraph P1["Baca (read-only)"]
        L --> B1 --> S --> T1
        S --> T4
        L --> X
    end
    subgraph P2["Hapus — satu transaksi DB, FOR UPDATE"]
        L --> B1 --> DEL
        D --> B1
        DEL --> K{"authstatus = 'F'?"}
        K -- "Ya (Case A)" --> A1[("balik saldo · hapus jurnal ·<br/>hapus item & header")]
        A1 --> T3
        A1 --> T4
        A1 --> T2
        A1 --> T1
        A1 --> T5
        K -- "Tidak (Case B)" --> A2[("UPDATE authstatus='F', authoperationmode='D'")]
        A2 --> T1
    end
    subgraph P3["Re-post jurnal (isposted ≠ 'T')"]
        D --> B1 --> RP --> N[("INSERT journal · journalitem · journalblock")]
        N --> T4
        RP --> U[("UPDATE transaction (⚠ kolom salah)")]
    end
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar & komponen (list + filter) | FE | [A1](#cell-a1) | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal | FE | [A2](#cell-a2) | [A4](#cell-a4) |
| [A4](#cell-a4) | Pencarian / paging | FE | [A3](#cell-a3) | [B1](#cell-b1) |
| [A5](#cell-a5) | Hapus (list) & Export | FE | [A4](#cell-a4) | [B1](#cell-b1) |
| [A6](#cell-a6) | Detail, Re-post, Hapus (detail) | FE | [A4](#cell-a4) | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route, gate menu, SPV & cabang | BFF | A4–A6 | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input | SIMPAN | [B1](#cell-b1) | B3–B6 |
| [B3](#cell-b3) | Pencarian & detail (SELECT) | BACA | [B2](#cell-b2) | – |
| [B4](#cell-b4) | Export XLSX | BACA | [B2](#cell-b2) | – |
| [B5](#cell-b5) · B5.1–B5.5 | **Hapus transaksi** (Case A / Case B) | TULIS | [B2](#cell-b2) | [B7](#cell-b7) |
| [B6](#cell-b6) | **Re-post jurnal** | TULIS | [B2](#cell-b2) | [B7](#cell-b7) |
| [B7](#cell-b7) | Hasil & error | HASIL | B3–B6 | – |
| [M](#matriks) · [K](#keterlacakan) · [C](#catatan-review) | Matriks, keterlacakan, catatan | Referensi | – | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Layar | Path | Route name | `meta.menu_key` | Rujukan |
|---|---|---|---|---|
| List / pencarian | `/finance/transactions/history` | `finance-transactions-history` | `finance.transactions.history` | `web-vue/src/modules/finance/routes.ts:149-154` |
| Detail | `/finance/transactions/history/:id` | `finance-transactions-history-detail` | `finance.transactions.history` | `routes.ts:155-160` |

Key terdaftar di `shared/constants/menu-keys.ts:39`. Guard navigasi memeriksa `meta.menu_key` terhadap `auth.menus[]`.
Tidak ada `v-if` berbasis role di FE untuk tombol Hapus/Re-post — hanya berdasarkan data baris; penegakan hak aksi (`hapus` / `edit`) dilakukan **BFF** ([B1](#cell-b1)).

```python
# TransactionHistoryListView.vue:142  canDelete(row) ; DetailView.vue:70-74
canDelete = not (row.external_transaction_id is not None)             # transaksi eksternal tak bisa dihapus (list)
            and not (row.auth_status == 'F' and row.auth_operation_mode == 'D')    # sudah antre-hapus
# DetailView: hasActions = detail.external_transaction_id is None ; canRepost = detail.is_posted == 'F'
```

> `canRepost` memakai `is_posted === 'F'` tepat, padahal API menganggap "belum posted" = `isposted != 'T'` (termasuk NULL) — baris dengan `isposted` NULL tidak menampilkan tombol Re-post.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

`TransactionHistoryListView.vue` memakai `CrudLayout`, `FilterPanel`/`FilterGroup`, `DataPanel`, `TablePagination`, `DateField`, `Select`, `Input`, `Button`, `Alert`,
`TransactionDeleteDialog`. Pagination di atas tabel; default `pageSize` 25 (BFF membatasi 1–200).

| Label | v-model | Tipe / default | Wajib | Validasi FE | Komponen | Param request |
|---|---|---|---|---|---|---|
| Periode Dari | `begin` | ISO, default `todayIso()` | ya | – | `DateField` | `begin` |
| Periode Sampai | `end` | ISO, default `todayIso()` | ya | – | `DateField` | `end` |
| Tipe Tanggal | `dateType` | `'actual'` \| `'transaction'`, default `actual` | – | tombol pill | `<button>` | `date_type` |
| Urut Berdasar | `sortBy` | `actual_date` (default), `transaction_date`, `transaction_no`, `donor_no`, `donor_name`, `channel_name` | – | – | `Select` | `sort_by` |
| Cari — kategori | `searchCategory` | `none` (default), `transno`, **`donor_no`**, **`donor_name`**, `description`, `refno` | – | – | `Select` | `search_category` |
| Cari — kata kunci | `searchText` | string; `disabled` bila kategori `none` | – | hanya dikirim bila kategori ≠ `none` | `Input` | `search_text` |
| Rekening Kas/Bank | `cashAccountNo` | string bebas (bukan SearchSelect) | – | – | `Input` | `cash_account_no` |

> ⚠ Nilai FE `donor_no` / `donor_name` tidak sama dengan kunci BE `donorno` / `donorname` — lihat [Catatan C-3](#catatan-review).

Kolom tabel: No Transaksi, Rekening (`channel_name`), Tgl Aktual & Tgl Trans (`dmy()`), Nominal, Nama Donatur, Keterangan, Inputer, Status (`auth_status` `T`→"Terotorisasi", selain itu "Pending"),
Posted (`is_posted` `T`→"Posted", selain itu "Belum"), Aksi (tombol Hapus). Klik baris/Enter → detail.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| # | Endpoint BFF | Kapan | Dipakai untuk |
|---|---|---|---|
| 1 | `GET /api/finance/inquiry/transaction-history/search?…` | klik **Tampilkan**; ganti halaman/ukuran halaman; setelah hapus sukses; `onMounted` → `restoreState()` memuat ulang **hanya bila** `sessionStorage['histori-transaksi-state'].hasLoaded` | isi tabel |
| 2 | `GET /api/finance/inquiry/transaction-history/transactions/{id}` | `onMounted` halaman detail | header + `journal_items` |

Tidak ada lookup master (rekening kas/bank diketik manual). Halaman **tidak auto-load** pada kunjungan pertama (prompt "Atur filter lalu klik Tampilkan"); state filter disimpan di `sessionStorage` (`saveState`) agar kembali dari detail tetap pada filter semula.

<a id="cell-a4"></a>
### Cell A4 · Pencarian / paging

> 🧭 Tahap: FE · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```ts
// load() — ListView.vue:177
loading = true; errorMsg = null
const d = await api.get<SearchResult>(`/api/finance/inquiry/transaction-history/search?${buildParams()}`)
// params: begin,end,date_type,sort_by,search_category,page,page_size[,search_text][,cash_account_no]
rows = d.rows; total = d.total; totalPages = d.total_pages; page = d.page; hasLoaded = true; saveState()
// catch → errorMsg (Alert destructive); finally loading = false      (tanpa toast untuk gagal-muat)
```

Respons dipakai apa adanya (`SearchPage`: `rows[]`, `total`, `page`, `page_size`, `total_pages`). Pagination: `TablePagination` di atas tabel, tampil bila `totalPages > 1`.

<a id="cell-a5"></a>
### Cell A5 · Hapus (list) & Export

> 🧭 Tahap: FE · Dari: [A4](#cell-a4) · Lanjut: [B1](#cell-b1)

```ts
// confirmDelete() — ListView.vue:220   (dialog: TransactionDeleteDialog)
deleting = true
await api.post(`/api/finance/inquiry/transaction-history/transactions/${id}/delete`, {})     // body kosong; identitas/cabang/SPV diisi BFF
toast.success('Transaksi berhasil dihapus'); deleteConfirmId = null; await load()
// catch → deleteMsg (Alert di dialog);  finally deleting = false
// Teks dialog: "Transaksi #id akan dihapus. Jika sudah terotorisasi, akan masuk antrean approval supervisor."

// exportXlsx() — ListView.vue:195
await api.downloadBlob('/api/finance/inquiry/transaction-history/search/export.xlsx', `histori-transaksi-${begin}-${end}.xlsx`, buildParams(true))
// buildParams(true) tanpa page/page_size; tombol tampil bila hasLoaded && rows.length
```

> Toast sukses selalu "Transaksi berhasil dihapus", **walau respons `pending_approval=true`** (Case B) — FE tidak membaca `deleted`/`pending_approval` ([C-5](#catatan-review)). Error 401 → redirect login (client.ts); 403/404/409/400 → pesan error BFF/api-python di dialog.

<a id="cell-a6"></a>
### Cell A6 · Detail, Re-post, Hapus (detail)

> 🧭 Tahap: FE · Dari: [A4](#cell-a4) · Lanjut: [B1](#cell-b1)

`TransactionHistoryDetailView.vue`: kartu header (no transaksi, rekening, tgl, nominal, inputer, donatur, ref, keterangan, cabang, Auth Status, Posted, Sub-sistem bila `title_subsystem`), tabel "Jurnal Items" (`journal_items`).

| Aksi | Syarat tampil | Request | Toast |
|---|---|---|---|
| Re-post Jurnal | `hasActions && canRepost` (`is_posted === 'F'`) | `POST …/transactions/{id}/repost` body `{}` → reload detail | sukses "Jurnal berhasil di-repost"; error di Alert dialog |
| Hapus Transaksi | `hasActions && canDelete` | `POST …/transactions/{id}/delete` body `{}` → `router.push` ke list | sukses "Transaksi berhasil dihapus" |
| Teks "Jurnal sudah ada" | `!canRepost && is_posted === 'T'` | – | – |

`doDelete` / `doRepost`: `deleting|reposting = true` → panggil → toast → `finally` reset flag. Tombol dialog `disabled` selama proses.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route, gate menu, SPV & cabang

> 🧭 Tahap: BFF · Dari: A4–A6 · Lanjut: [B2](#cell-b2)

Prefix BFF `/api/finance/inquiry/transaction-history` → api-python `/api/finance/inquiry/transaction-history` (`inquiry.py:11, 15`).

| Method + path BFF | Gate | Param yang BFF isi | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /search` | `require_menu('finance.transactions.history')` (GET→`view`) | `is_spv`, `user_id`, `branch` (kosong bila `branch_access='all'`) | `GET /search` | `inquiry.py:45` |
| `GET /search/export.xlsx` | idem | idem | `GET /search/export.xlsx` (stream) | `:77` |
| `GET /transactions/{id}` | idem | `scope_branch` (`branch_scope`) | `GET /transactions/{id}` | `:114` |
| `POST /transactions/{id}/delete` | `require_menu(_MENU, action='hapus')` | body: `user_id`, `branch_code`, `is_spv`; `scope_branch` (`forward_scoped`) | `POST /transactions/{id}/delete` | `:167` |
| `POST /transactions/{id}/repost` | `require_menu(_MENU, action='edit')` | idem | `POST /transactions/{id}/repost` | `:179` |

```python
# is_finance_spv (inquiry.py:30): SPV bila salah satu role session ∈ {'SPVKEU','SPVACC'}  (FINANCE_SPV_ROLES, keputusan 2026-12-04; SPVADM bukan SPV)
# _inject (inquiry.py:35): is_spv, user_id=session_user_id(request), branch = '' bila branch_access=='all' else primary_branch
#   → is_spv / user_id dari client TIDAK pernah dibaca (S7)

# _action_branch (inquiry.py:127)  — branch_code untuk delete/repost; nilai dari client diabaikan
if not is_finance_spv(request):
    primary = session.primary_branch
    if not primary: tolak(403, 'BRANCH_DENIED', 'User tidak memiliki cabang utama')
    return primary                                  # non-SPV (single maupun all) dikunci ke cabangnya
tx_branch = None
if session.branch_access == 'all':
    detail = GET /transactions/{id} (scope kosong)
    if detail.status != 200: return detail error
    tx_branch = detail.data.branch_code
return resolve_branch(request, tx_branch)           # SPV all → cabang transaksi; SPV single → primary_branch (cabang lain → 403 BRANCH_DENIED)
```

`forward_scoped` (`_forward.py`) menambahkan `branch_scope(request)` sebagai query `scope_branch` (single → cabang sendiri, api-python 404 untuk cabang lain; all → tanpa filter) lalu meneruskan status+body api-python apa adanya.
Auditing: aksi delete/repost **tidak** menulis `isf_auth.audit_log` dari BFF (tidak ada pemanggilan audit di route ini).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: B3–B6

Rujukan: `router.py:22-31, 34-47`.

| Model / endpoint | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `DeleteRequest`, `RepostRequest` | `user_id` | `str` | ya | – | `Field(min_length=1)` (cegah filter inputer terlewati) |
| | `branch_code` | `str` | ya | – | – |
| | `is_spv` | `bool` | tidak | `False` | – |
| `GET /search` | `begin`, `end` | `str` (ISO) | ya | – | `date.fromisoformat` di `build_search_where` (format salah → `ValueError` → 500) |
| | `date_type` | `str` | tidak | `'actual'` | selain `'actual'` dianggap `transaction` |
| | `sort_by` | `str` | tidak | `'actual_date'` | allowlist `_SORT_MAP`; tak dikenal → `t.actualdate` |
| | `search_category` / `search_text` | `str` / `str\|None` | tidak | `'none'` / – | kategori ∈ `_SEARCH_COL` (6 kunci) agar filter aktif |
| | `cash_account_no`, `branch` | `str\|None` | tidak | – | – |
| | `page`, `page_size` | `int` | tidak | `1`, `50` | `ge=1`; `1 ≤ page_size ≤ 200` |
| | `is_spv`, `user_id` | `bool`, `str` | `user_id` ya | `False` | `user_id` `min_length=1` (diisi BFF) |
| `GET/POST …/transactions/{id}` | `scope_branch` | `str\|None` | tidak | – | `ScopeBranch` (diisi BFF) |

<a id="cell-b3"></a>
### Cell B3 · Pencarian & detail (SELECT)

> 🧭 Tahap: BACA · Dari: [B2](#cell-b2)

```python
# router.search → service.search (service.py:33) — router.py:34 (503 DB_UNAVAILABLE bila ping gagal)
page_size = clamp(page_size, 1, 200); page = max(1, page)
where, args = build_search_where(...)                           # repo.py:40
total, rows = await gather(count_transactions(...), search_transactions(...))
total_pages = max(1, ceil(total / page_size))

# build_search_where — repo.py:40-76
date_col = 't.actualdate' if date_type == 'actual' else 't.transactiondate'
conds = [f'{date_col} >= $1', f'{date_col} <= $2']; args = [date(begin), date(end)]
if branch:                    conds += ['t.branchcode = $n']                           # BFF: cabang user single
if not is_spv and user_id:    conds += ["UPPER(COALESCE(t.inputer,'')) = $n"]          # non-SPV hanya transaksi inputer-nya sendiri
if search_category != 'none' and search_text and search_category in _SEARCH_COL:
    conds += [f"UPPER(COALESCE({kolom}, '')) LIKE $n"]                                 # '%TEXT%'
if cash_account_no:           conds += ['t.channelaccountno = $n']
```

`_SEARCH_COL` (`repo.py:15`): `transno`→`t.transactionno`, `donorno`→`t.donorno`, `donorname`→`t.donorname`, `description`→`t.description`, `refno`→`t.referenceno`.
`_SORT_MAP` (`repo.py:6`): `actual_date`→`t.actualdate`, `transaction_date`→`t.transactiondate`, `transaction_no`→`t.transactionno`, `donor_no`→`t.donorno`, `donor_name`→`t.donorname`, `channel_name`→`f.accountname`.

```sql
-- B3.a  hitung (repo.py:94)
SELECT COUNT(*)::int AS n FROM transaction.transaction t WHERE {where};

-- B3.b  daftar (repo.py:23-37, 121) — ORDER BY selalu ASC; LIMIT/OFFSET diinterpolasi dari int ter-clamp
SELECT t.transactionid, t.transactionno,
       to_char(t.transactiondate, 'YYYY-MM-DD') AS transactiondate,
       to_char(t.actualdate,      'YYYY-MM-DD') AS actualdate,
       t.amount::float, t.donorno, t.donorname, t.referenceno,
       t.description, t.inputer, t.authstatus, t.isposted,
       t.branchcode, t.authoperationmode, t.channelaccountno,
       f.accountname AS channelname,
       e.exttransactionid, s.titlesubsystem
FROM transaction.transaction t
LEFT JOIN transaction.financialaccount    f ON f.accountno = t.channelaccountno
LEFT JOIN transaction.externaltransaction e ON e.transactionid = t.transactionid
LEFT JOIN transaction.accsubsystem        s ON s.subsystemcode = e.subsystemcode
WHERE {where} ORDER BY {order_col} ASC LIMIT {page_size} OFFSET {offset};

-- B3.c  detail header (repo.py:127) — kolom sama + t.journalno; filter cabang: AND t.branchcode = $2 bila scope_branch
... WHERE t.transactionid = $1;

-- B3.d  item jurnal (repo.py:150; service.py:72) — hanya bila header.journalno terisi
SELECT ji.journalitem_no, ji.fl_account, a.account_name, ji.branch_code, ji.valuta_code,
       COALESCE(ji.amount_debit, 0)::float AS amount_debit, COALESCE(ji.amount_credit, 0)::float AS amount_credit,
       ji.description, ji.subaccountcode, ji.subaccountname
FROM transaction.journalitem ji LEFT JOIN transaction.account a ON a.account_code = ji.fl_account
WHERE ji.fl_journal = $1 ORDER BY ji.journalitem_no;
```

Pemetaan kolom → JSON (`service._to_row`, `service.py:10-30`): `transactionid→transaction_id`, `transactionno→transaction_no`, `transactiondate→transaction_date`, `actualdate→actual_date`, `amount→amount`,
`donorno→donor_no`, `donorname→donor_name`, `referenceno→reference_no`, `description`, `inputer`, `authstatus→auth_status`, `isposted→is_posted`, `authoperationmode→auth_operation_mode`,
`branchcode→branch_code`, `channelaccountno→channel_account_no`, `channelname→channel_name`, `exttransactionid→external_transaction_id`, `titlesubsystem→title_subsystem`.
`GET /transactions/{id}`: tidak ada / di luar `scope_branch` → 404 `NOT_FOUND` "Transaksi {id} tidak ditemukan".

> `detail()` **tidak** menerapkan filter inputer non-SPV (hanya `scope_branch`) — non-SPV yang mengetahui id bisa melihat detail transaksi inputer lain di cabangnya ([C-6](#catatan-review)).

<a id="cell-b4"></a>
### Cell B4 · Export XLSX

> 🧭 Tahap: BACA · Dari: [B2](#cell-b2)

```python
# router.search_export (router.py:60-87)
rows = await service.search(begin=..., end=..., ..., cash_account_no=..., limit=500, branch=..., is_spv=..., user_id=...)   # ⚠ service.search() tidak punya parameter `limit`
xlsx = build_histori_xlsx(rows, begin, end)             # export.py: iterasi `rows` sebagai list[TransactionRow]
return Response(xlsx, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                headers={'Content-Disposition': f'attachment; filename="histori-transaksi-{begin}-{end}.xlsx"'})
```

Kolom XLSX (`export.py`): No Transaksi, Rekening, Tgl Transaksi, Tgl Aktual (DD-MM-YYYY), Nominal, No Donatur, Nama Donatur, No Ref, Keterangan, Inputer, Auth Status, Posted, Cabang; sel dilewatkan `safe_cell`.
BFF meneruskan stream dan menimpa `Content-Disposition` (`inquiry.py:77-110`). Tidak ada SQL baru (memakai B3.a/B3.b).

> ⚠ Dari pembacaan kode: `service.search(..., limit=500)` akan `TypeError` (parameter tidak ada) dan hasilnya `SearchPage` (bukan list) — export berpotensi gagal 500. Unit test `test_export_returns_bytes` memanggil `build_histori_xlsx` langsung dengan list, sehingga tidak menangkap ini ([C-4](#catatan-review)). Belum dieksekusi (dilarang menjalankan endpoint di brief ini).

<a id="cell-b5"></a>
### Cell B5 · Hapus transaksi (`delete_transaction`)

> 🧭 Tahap: TULIS · Dari: [B2](#cell-b2) · Lanjut: [B7](#cell-b7)

Seluruh cek + penghapusan dalam **satu transaksi DB** (`pool.acquire()` → `conn.transaction()`, `delete.py:12-24`), di bawah `SELECT … FOR UPDATE` pada baris header
(permintaan kedua yang bersamaan menunggu lock lalu melihat transaksi hilang → 404, atau sudah antre-hapus → 409; saldo tidak dibalik dua kali).

```python
# delete._delete_locked (delete.py:27-153)
tx = sql("B5.0", transaction_id)                                       # FOR UPDATE
if not tx or (scope_branch and trim(tx.branchcode) != scope_branch):
    raise LookupError('Transaksi {id} tidak ditemukan')                # → 404 NOT_FOUND
if not is_spv and trim(tx.branchcode) != trim(branch_code):
    raise PermissionError('BRANCH_FORBIDDEN')                          # → 403 BRANCH_DENIED
if not is_spv and upper(trim(tx.inputer)) != upper(trim(user_id)):
    raise PermissionError('INPUTER_FORBIDDEN')                         # → 403 FORBIDDEN 'Anda hanya dapat menghapus transaksi yang Anda input sendiri'
if sql("B5.0b", transaction_id):                                       # ada di externaltransaction
    raise ValueError('EXTERNAL_TX')                                    # → 400 EXTERNAL_TX
if (tx.authstatus or 'F') == 'F' and (tx.authoperationmode or '') == 'D':
    raise ValueError('ALREADY_PENDING_DELETE')                         # → 409

if (tx.authstatus or 'F') == 'F':                                      # ── Case A: belum terotorisasi → hapus langsung
    if (tx.isposted or 'F') == 'T' and tx.journalno:
        items = sql("B5.1a", transaction_id)
        for item in items:
            sql("B5.1", item.amount, item.accountno)                   # saldo semua akun item −= amount
            if item.accounttitype == 'D' and item.donorid and item.fundentity:
                existing = sql("B5.2a", item.donorid, item.fundentity)
                if existing: sql("B5.2", item.amount, existing.totalfundid)
        sql("B5.4a", jno); sql("B5.4b", jno); sql("B5.4c", jno)        # hapus jurnal fisik
    sql("B5.3a"); sql("B5.3b"); sql("B5.3c")                           # hapus accounttransactionitem, transactionitem, transaction
    hist_id = nextval('transaction.seq_transhistoryofchanges')
    sql("B5.5", hist_id, transaction_id, tx.transactionno, user_id, now(UTC))
    return DeleteResult(deleted=True, pending_approval=False, message='Transaksi berhasil dihapus')
else:                                                                  # ── Case B: sudah terotorisasi (authstatus ≠ 'F') → hanya tandai
    sql("B5.6", transaction_id)
    return DeleteResult(deleted=False, pending_approval=True,
                        message='Transaksi ditandai untuk dihapus, menunggu otorisasi supervisor')
```

#### B5.0 · Kunci & pra-cek

```sql
-- B5.0  (delete.py:34)
SELECT transactionid, transactionno, branchcode, inputer, authstatus, authoperationmode, isposted, journalno
FROM transaction.transaction WHERE transactionid = $1 FOR UPDATE;

-- B5.0b  (delete.py:52)
SELECT exttransactionid FROM transaction.externaltransaction WHERE transactionid = $1;
```

#### B5.1 · Balik saldo rekening (UPDATE) — hanya Case A & transaksi sudah posted

```sql
-- B5.1a  item untuk dibalik (delete.py:68)
SELECT CAST(ti.amount AS float) AS amount, ati.accounttitype, ati.accountno, ati.fundentity, ati.donorid
FROM transaction.transactionitem ti
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1;

-- B5.1  (delete.py:80) — dijalankan untuk SETIAP item (baik tipe 'D' produk maupun 'A' rekening)
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) - $1 WHERE accountno = $2;
-- $1 = item.amount   $2 = item.accountno
```

| Kolom | Ekspresi | Asal |
|---|---|---|
| `financialaccount.balance` | `COALESCE(balance,0) − item.amount` | `transactionitem.amount` (cast float) |
| `financialaccount` (baris) | `accountno = ati.accountno` | `accounttransactionitem.accountno` |

> Arah pembalikan **selalu minus** tanpa melihat `transactionitem.mutationtype` (kolom ada di DB; `get_transaction_items_for_ops` di repo.py:166 memilihnya tetapi **tidak dipakai** — dead code). Komentar kode: "both product and bank were +amount" → benar untuk Penghimpunan; belum tentu untuk jenis lain ([C-7](#catatan-review)).

#### B5.2 · Balik total dana donatur (UPDATE) — item tipe `'D'` dengan `donorid` & `fundentity`

```sql
-- B5.2a  (delete.py:87)
SELECT totalfundid FROM fund.donortotalfund WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1;
-- B5.2   (delete.py:94)
UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount,0) - $1 WHERE totalfundid = $2;
-- $1 = item.amount   $2 = existing.totalfundid
```

#### B5.3 · Hapus item & header

```sql
-- B5.3a  (delete.py:113)
DELETE FROM transaction.accounttransactionitem
WHERE transactionitemid IN (SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid = $1);
-- B5.3b  (delete.py:120)
DELETE FROM transaction.transactionitem WHERE transactionid = $1;
-- B5.3c  (delete.py:124)
DELETE FROM transaction.transaction WHERE transactionid = $1;
```

Urutan anak → induk. Tidak ada FK terhadap `transaction.transaction` / `transactionitem` / `journal` di DB dev (query `pg_constraint` tipe `f` kosong), sehingga DB tidak menolak hapus; tabel anak lain yang merujuk `transactionid`/`transactionitemid` (mis. `transactionbudget`, `transactionbatch`, `accountreceivable`, `cashadvance*`) **tidak** disentuh ([C-8](#catatan-review)).

#### B5.4 · Hapus jurnal (fisik) — hanya Case A & `isposted='T'` & `journalno` terisi

```sql
-- B5.4a  (delete.py:101)  $1 = tx.journalno
DELETE FROM transaction.journalblock WHERE journal_no = $1;
-- B5.4b  (delete.py:104)
DELETE FROM transaction.journalitem  WHERE fl_journal = $1;
-- B5.4c  (delete.py:107)
DELETE FROM transaction.journal      WHERE journal_no = $1;
```

> Bukan jurnal balik: jejak akuntansi hilang dari `journal*`; satu-satunya jejak adalah `transhistoryofchanges`. Jika `isposted != 'T'` atau `journalno` kosong, blok B5.1–B5.4 dilewati (saldo tidak disentuh).

#### B5.5 · Riwayat perubahan

```sql
-- B5.5  (delete.py:132)
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'D');
-- $1 = nextval('transaction.seq_transhistoryofchanges')   $2 = transaction_id   $3 = tx.transactionno
-- $4 = user_id (dari BFF; TIDAK di-UPPER)                $5 = datetime.now(timezone.utc)  — aware datetime
```

| Kolom | Nilai | Asal |
|---|---|---|
| `historyid` | `nextval('transaction.seq_transhistoryofchanges')` | sequence |
| `transactionid` | id transaksi yang dihapus | path |
| `transactionno` | nomor transaksi | `tx.transactionno` (B5.0) |
| `newtransactionno` | **tidak diisi** (NULL) | – |
| `userid` | pelaku | `DeleteRequest.user_id` (session BFF) |
| `processtime` | waktu UTC | `datetime.now(timezone.utc)` ⚠ kolom `timestamp without time zone` ([C-9](#catatan-review)) |
| `changetype` | `'D'` | konstanta |

#### B5.6 · Case B — tandai antre-hapus

```sql
-- B5.6  (delete.py:145)
UPDATE transaction.transaction SET authstatus='F', authoperationmode='D' WHERE transactionid=$1;
```

> Efek: baris tampil "Pending" di list; FE menyembunyikan tombol Hapus (`auth_status==='F' && auth_operation_mode==='D'`); `delete` ulang → 409 `ALREADY_PENDING_DELETE`. **Tidak** ada pencatatan `transhistoryofchanges`, tidak ada submission, dan tidak ada pembalikan saldo/jurnal pada tahap ini.

<a id="cell-b6"></a>
### Cell B6 · Re-post jurnal (`repost_journal`)

> 🧭 Tahap: TULIS · Dari: [B2](#cell-b2) · Lanjut: [B7](#cell-b7)

```python
# service.repost_journal (service.py:96-183) — router.py:140
tx = sql("B6.a", transaction_id)                          # TANPA FOR UPDATE
if not tx or (scope_branch and trim(tx.branchcode) != scope_branch): raise LookupError(...)           # 404
if not is_spv and trim(tx.branchcode) != trim(branch_code):          raise PermissionError(...)       # 403 BRANCH_DENIED
if (tx.isposted or 'F') == 'T':                                      raise ValueError('ALREADY_POSTED')   # 409 ALREADY_POSTED
items = sql("B6.b", transaction_id)
year = tx.transactiondate.year ; branch = (tx.branchcode or branch_code or '001').strip()
async with conn.transaction():
    seq = nextval('transaction.seq_transactionnumber')
    journal_no = f'J{branch}-{year}-{seq:07d}'
    sql("B6.c", journal_no, tx.transactiondate, tx.transactionno, user_id, branch)         # INSERT journal
    item_no = 1
    for item in items:
        if item.accounttitype == 'D':   sql("B6.d1", journal_no, item_no, item.accountno, item.amount, branch, user_id)   # KREDIT
        elif item.accounttitype == 'A': sql("B6.d2", journal_no, item_no, item.accountno, item.amount, branch, user_id)   # DEBIT
        item_no += 1                                                                      # naik juga untuk tipe lain (tanpa baris)
    jblock_id = nextval('transaction.seq_journalblock')
    sql("B6.e", jblock_id, journal_no, transaction_id)
    sql("B6.f", journal_no, transaction_id)                                               # ⚠ kolom salah
return RepostResult(journal_no=journal_no, success=True)
```

```sql
-- B6.a  (service.py:105)
SELECT transactionid, transactionno, transactiondate, branchcode, isposted FROM transaction.transaction WHERE transactionid = $1;
-- B6.b  (service.py:119)
SELECT ti.transactionitemid, ti.amount::float, ati.accounttitype, ati.accountno
FROM transaction.transactionitem ti JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1;
-- B6.c  (service.py:140)
INSERT INTO transaction.journal (journal_no, journal_date, journal_date_posting, description, userid_create, branch_code, is_posted, status, source_app)
VALUES ($1,$2,$2,$3,$4,$5,'T','A','isf-app');
-- B6.d1 (service.py:151) item tipe 'D' (produk) → kredit
INSERT INTO transaction.journalitem (fl_journal, journalitem_no, fl_account, amount_credit, amount_debit, branch_code, valuta_code, userid_create)
VALUES ($1,$2,$3,$4,0,$5,'IDR',$6);
-- B6.d2 (service.py:160) item tipe 'A' (rekening) → debit
INSERT INTO transaction.journalitem (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, branch_code, valuta_code, userid_create)
VALUES ($1,$2,$3,$4,0,$5,'IDR',$6);
-- B6.e  (service.py:173)
INSERT INTO transaction.journalblock (id_journalblock, journal_no, system_id, class_id, key_id)
VALUES ($1,$2,'TRANS','Transaction',$3);
-- B6.f  (service.py:178)
UPDATE transaction.transaction SET journalno=$1, is_posted='T' WHERE transaction_id=$2;
```

Tabel kolom → sumber nilai:

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `journal.journal_no` | `J{branch}-{year}-{seq:07d}` | `tx.branchcode` (fallback `branch_code` request → `'001'`), tahun `tx.transactiondate`, `nextval('transaction.seq_transactionnumber')` |
| `journal.journal_date` = `journal_date_posting` | `tx.transactiondate` | header |
| `journal.description` | `tx.transactionno` | header |
| `journal.userid_create` | `user_id` | session BFF |
| `journal.branch_code` | `branch` | lihat atas |
| `journal.is_posted` / `status` / `source_app` | `'T'` / `'A'` / `'isf-app'` | konstanta |
| `journalitem.fl_journal` / `journalitem_no` | `journal_no` / 1..n | counter berurutan per item (termasuk item tipe lain) |
| `journalitem.fl_account` | `ati.accountno` | `accounttransactionitem` |
| `journalitem.amount_credit` (tipe D) / `amount_debit` (tipe A) | `item.amount` | `transactionitem.amount` (float); lawan = `0` |
| `journalitem.branch_code` / `valuta_code` / `userid_create` | `branch` / `'IDR'` / `user_id` | konstanta (mata uang selalu IDR) |
| `journalblock.id_journalblock` | `nextval('transaction.seq_journalblock')` | sequence |
| `journalblock.journal_no` / `system_id` / `class_id` / `key_id` | `journal_no` / `'TRANS'` / `'Transaction'` / `transaction_id` | konstanta + path |
| `transaction.journalno` / `is_posted` | `journal_no` / `'T'` | ⚠ lihat C-1 |

Batas transaksi: INSERT jurnal & UPDATE header berada dalam `conn.transaction()`, tetapi **pembacaan `isposted` (B6.a) dilakukan di luar transaksi tanpa lock** — dua repost bersamaan sama-sama lolos `ALREADY_POSTED` dan menghasilkan dua jurnal (sequence berbeda) bila UPDATE tidak gagal.
Repost tidak mengubah saldo (`financialaccount.balance`) dan tidak membuat baris `transhistoryofchanges`.

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B6

| Kondisi | HTTP / kode | Data DB | Rujukan |
|---|---|---|---|
| DB tidak siap (`ping` gagal) | 503 `DB_UNAVAILABLE` "Database not ready" | – | `router.py:49, 73, 92` |
| Detail: tidak ada / cabang lain | 404 `NOT_FOUND` "Transaksi {id} tidak ditemukan" | – | `router.py:95-99` |
| Delete/Repost: tidak ada / cabang lain (scope) | 404 `NOT_FOUND` | – | `router.py:110, 147` |
| Delete: non-SPV cabang lain | 403 `BRANCH_DENIED` "Anda tidak dapat menghapus transaksi milik cabang lain" | – | `router.py:118` |
| Delete: non-SPV bukan inputer | 403 `FORBIDDEN` "Anda hanya dapat menghapus transaksi yang Anda input sendiri" | – | `router.py:113` |
| Delete: transaksi eksternal | 400 `EXTERNAL_TX` "Transaksi dari sistem eksternal tidak dapat dihapus" | – | `router.py:124` |
| Delete: sudah antre-hapus | 409 `ALREADY_PENDING_DELETE` "Transaksi sudah dalam antrean hapus" | – | `router.py:129` |
| Delete Case A sukses | 200 `{deleted:true, pending_approval:false, message}` | saldo dibalik (bila posted), jurnal & item & header terhapus, +1 `transhistoryofchanges` | `delete.py:138` |
| Delete Case B sukses | 200 `{deleted:false, pending_approval:true, message}` | `authstatus='F'`, `authoperationmode='D'` | `delete.py:150` |
| Delete: error lain dalam transaksi | 500 `SERVER_ERROR` (`safe_error`); transaksi DB rollback | tidak berubah | `router.py:135` |
| Repost: non-SPV cabang lain | 403 `BRANCH_DENIED` "Anda tidak dapat memproses transaksi milik cabang lain" | – | `router.py:149` |
| Repost: sudah posted | 409 `ALREADY_POSTED` "Transaksi sudah di-posting" | – | `router.py:155` |
| Repost: `ValueError` lain | 400 `REPOST_ERROR` | – | `router.py:160` |
| Repost: exception DB (mis. kolom tidak ada) | 500 `SERVER_ERROR`; rollback (INSERT jurnal ikut batal) | tidak berubah | `router.py:161` |
| Repost sukses | 200 `{journal_no, success:true}` | +journal, +journalitem(n), +journalblock, UPDATE header | `service.py:183` |
| Tanpa hak menu (`hapus`/`edit`/`view`) | 403 `MENU_DENIED` (BFF) | – | `inquiry.py:167, 179` |

---

<a id="matriks"></a>
## Matriks skenario → data terbentuk

| # | Skenario | `transaction` | `transactionitem` / `accounttransactionitem` | `financialaccount` | `fund.donortotalfund` | `journal*` | `transhistoryofchanges` |
|---|---|---|---|---|---|---|---|
| 1 | Hapus, `authstatus='F'`, `isposted='T'`, ada `journalno` | D 1 | D n / D n | U n (−amount tiap item) | U (item `'D'` ber-donor & fundentity, bila baris ada) | D `journalblock` + `journalitem` (n baris) + `journal` | I 1 (`'D'`) |
| 2 | Hapus, `authstatus='F'`, `isposted≠'T'` atau tanpa `journalno` | D 1 | D n / D n | – | – | – | I 1 (`'D'`) |
| 3 | Hapus, `authstatus≠'F'` (mis. `'T'`) | U 1 (`authstatus='F'`, `authoperationmode='D'`) | – | – | – | – | – |
| 4 | Hapus, sudah `F`+`D` | – (409) | – | – | – | – | – |
| 5 | Hapus, transaksi eksternal | – (400) | – | – | – | – | – |
| 6 | Hapus oleh non-SPV (cabang/inputer tak cocok) | – (403) | – | – | – | – | – |
| 7 | Repost, `isposted≠'T'` | U 1 (⚠ kolom salah → gagal, rollback; rencana: `journalno`, `isposted='T'`) | – | – | – | I `journal` 1 + `journalitem` (jumlah item tipe `D`/`A`) + `journalblock` 1 (rollback bila UPDATE gagal) | – |
| 8 | Repost, `isposted='T'` | – (409) | – | – | – | – | – |
| 9 | Search / detail / export | – (SELECT) | – | – | – | – | – |

---

<a id="keterlacakan"></a>
## Keterlacakan

| Langkah | Cell | `file:baris` (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & menu key FE | A1 | `web-vue/src/modules/finance/routes.ts:149-160`; `shared/constants/menu-keys.ts:39` | – |
| List / filter / paging | A2–A4 | `TransactionHistoryListView.vue:158-193` | B3.a, B3.b |
| Hapus (list) / Export | A5 | `TransactionHistoryListView.vue:195-235` | B5.*, B3.b |
| Detail / Re-post / Hapus (detail) | A6 | `TransactionHistoryDetailView.vue:70-125` | B3.c–d, B5.*, B6.* |
| Gate menu, SPV, cabang | B1 | `bff-api/app/modules/finance/inquiry.py:24-200` | – |
| Model input | B2 | `api-python/.../transaction_history/router.py:22-47` | – |
| Search | B3 | `service.py:33-69`; `repo.py:40-124` | B3.a, B3.b |
| Detail | B3 | `service.py:72-93`; `repo.py:127-163` | B3.c, B3.d |
| Export | B4 | `router.py:60-87`; `export.py` | B3.b |
| Hapus — lock & pra-cek | B5 | `delete.py:34-61` | B5.0, B5.0b |
| Hapus — saldo | B5.1/B5.2 | `delete.py:68-99` | B5.1a, B5.1, B5.2a, B5.2 |
| Hapus — jurnal | B5.4 | `delete.py:100-109` | B5.4a–c |
| Hapus — item & header | B5.3 | `delete.py:112-127` | B5.3a–c |
| Hapus — riwayat | B5.5 | `delete.py:128-137` | B5.5 |
| Hapus — Case B | B5.6 | `delete.py:143-153` | B5.6 |
| Repost | B6 | `service.py:96-183` | B6.a–f |
| Pemetaan error | B7 | `router.py:103-163` | – |

---

<a id="catatan-review"></a>
## Catatan review

| # | Temuan | Rujukan |
|---|---|---|
| ⚠ C-1 | **Repost memakai nama kolom yang tidak ada**: `UPDATE transaction.transaction SET journalno=$1, is_posted='T' WHERE transaction_id=$2`, padahal kolom di DB (`\d`/information_schema, dev) adalah `isposted` dan `transactionid`. Statement ini akan gagal (`UndefinedColumn`) → seluruh `conn.transaction()` rollback → repost selalu 500 `SERVER_ERROR`. Dari pembacaan kode + skema; belum dieksekusi. | `service.py:178-181` |
| ⚠ C-2 | **Case B (antre-hapus) tidak punya konsumen**: `authoperationmode='D'` hanya ditulis di `delete.py:147`; tidak ada kode (api-python/BFF/FE) yang menyetujui/memproses/membatalkan tanda itu (grep `authoperationmode` hanya menemukan delete.py, repo/service search, dan `receivable/posting.py:202` yang memakai mode `'E'`). Transaksi terotorisasi yang "dihapus" hanya berubah menjadi `F`/`D` (tampil Pending) dan data/jurnal/saldo tetap. Di DB dev terdapat 15 baris `authstatus='T'`+`authoperationmode='D'` (data legacy) — pola legacy berbeda dari yang ditulis kode baru (`F`+`D`). | `delete.py:143-153`; query agregat `transaction.transaction` (dev) |
| ⚠ C-3 | **Pencarian per Donatur tidak berfungsi dari FE**: FE mengirim `search_category=donor_no` / `donor_name`, BE hanya mengenal `donorno` / `donorname` (`_SEARCH_COL`); kategori tak dikenal diabaikan **diam-diam** (filter dilewati, semua baris periode kembali). Kategori `transno`, `description`, `refno` cocok. | `ListView.vue:315-318` vs `repo.py:15-21, 68` |
| ⚠ C-4 | **Export XLSX berpotensi gagal**: `router.search_export` memanggil `service.search(..., limit=500, ...)` tetapi `service.search` tidak punya parameter `limit` (TypeError), dan hasilnya `SearchPage` sedangkan `build_histori_xlsx` mengiterasi `rows` sebagai `list[TransactionRow]`. Test hanya menguji `build_histori_xlsx` langsung. Juga tidak ada batas baris yang efektif (maksud `limit=500`). | `router.py:75-81`; `service.py:33-45`; `tests/test_histori_transaksi.py:94` |
| ⚠ C-5 | FE menampilkan toast "Transaksi berhasil dihapus" untuk kedua jalur (A dan B); respons `pending_approval` tidak dibaca. Dialog menjanjikan "antrean approval supervisor" yang tidak ada (C-2). Halaman list/detail tidak memberi indikasi antre-hapus selain badge "Pending". | `ListView.vue:225-229`; `DetailView.vue:88-98` |
| ⚠ C-6 | `detail()` / `GET /transactions/{id}` hanya memfilter `scope_branch`, **tidak** filter inputer non-SPV (search memfilter). Non-SPV all-access (`scope_branch` kosong) bisa membuka transaksi cabang/inputer lain bila tahu `transaction_id`. Delete/repost memeriksa cabang (non-SPV) tetapi **repost tidak memeriksa inputer** (delete memeriksa). | `service.py:72-93`; `router.py:90-100`; `service.py:96-118` vs `delete.py:49-50` |
| ⚠ C-7 | Pembalikan saldo di hapus mengurangi `balance` **semua** akun item dengan `− amount` tanpa melihat `mutationtype`/`isupdatebalance`; `donortotalfund` hanya dibalik untuk item `'D'`. Benar untuk Penghimpunan (komentar kode), tetapi endpoint ini tidak membatasi kode transaksi (penyaluran, transfer, uang muka, dsb. dapat dihapus lewat jalur yang sama) — arah mutasi saldo bisa salah. Saldo `lastdaybalance`/`balancedeposit` dan tabel turunan (`accountreceivable`, `transactionbudget`, `cashadvance*`) tidak disentuh. | `delete.py:78-99`; skema `financialaccount`; `repo.py:166-176` (tidak terpakai) |
| ⚠ C-8 | Hapus fisik tanpa jejak jurnal balik (`journal*` dihapus); satu-satunya jejak `transhistoryofchanges` (tanpa `newtransactionno`, tanpa nominal/alasan). Tidak ada FK di DB dev sehingga DB tidak mencegah yatim pada tabel anak lain. Tidak ada cek periode akuntansi tertutup / `isclosed`. Reversal saldo + hapus jurnal berlaku untuk transaksi yang sudah dilaporkan. | `delete.py:100-141` |
| ⚠ C-9 | `processtime` diisi `datetime.now(timezone.utc)` (aware) ke kolom `timestamp without time zone`; modul lain di repo (`zis_multi_bank/commit.py:184, 609`) memakai `now.replace(tzinfo=None)` sebelum insert ke tabel yang sama. Perlu diverifikasi apakah asyncpg menolak aware datetime untuk kolom ini (bila ya, seluruh hapus Case A rollback). Modul `fundraising/donation_confirm_service.py:270` memakai pola aware yang sama. | `delete.py:132-137`; `zis_multi_bank/commit.py:464-469` |
| ⚠ C-10 | Repost: baca `isposted` di luar transaksi tanpa `FOR UPDATE` (race → jurnal ganda); arah D/K di-hardcode (`'D'`→kredit, `'A'`→debit — pola Penghimpunan), mata uang `'IDR'`, tipe item selain `D`/`A` tidak dibuatkan baris (nomor `journalitem_no` tetap naik → ada lubang nomor); tidak dicek keseimbangan debit = kredit; tidak menulis `transhistoryofchanges` dan tidak mengubah saldo. | `service.py:105-167` |
| ⚠ C-11 | Pencarian: `ORDER BY … ASC` tetap (tidak ada arah menurun) dan tanpa tie-break (`transactionid`) → paging bisa tidak stabil untuk nilai kunci sama. `date_type != 'actual'` apa pun → `transactiondate`. `begin`/`end` tidak valid → `ValueError` tak tertangkap → 500. Filter `t.actualdate <= $2` dengan kolom `timestamp`: transaksi pada tanggal `end` dengan jam > 00:00 **tidak ikut** (batas atas `end` 00:00). | `repo.py:53-58, 121-123` |
| ⚠ C-12 | BFF `_inject` hanya meneruskan `branch` untuk user single; user `all` non-SPV tetap difilter inputer; SPV (`SPVKEU`, `SPVACC`) melihat semua inputer. Daftar role SPV di-hardcode di BFF (`FINANCE_SPV_ROLES`), terpisah dari matriks `role_menu`. | `inquiry.py:27-42` |
