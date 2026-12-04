# Inventaris scoping branch route by-id — domain FINANCE (S1, S16)

**Dibuat**: 2026-12-04 · **Branch**: `fix/fase2-finance` · **Portal**: zakat
**Plan**: [`plan.md`](plan.md) Fase 2 · **Analisis**: [`analysis.md`](analysis.md) S1, S16

## Aturan

- BFF: setiap route by-id meneruskan `branch_scope(request)` (`app/services/session_ctx.py`) sebagai
  query param → user single-branch `scope_branch=<primary_branch>`, all-access tanpa param.
  Route dengan body memakai `app/modules/finance/_forward.py::forward_scoped`
  (karena `proxy.post_api_python` belum menerima `params`).
- api-python: endpoint by-id menerima `scope_branch: ScopeBranch = None` (`app/shared/scope.py`) dan
  memfilter SELECT header (`add_branch_filter`), atau mengecek header terfilter sebelum UPDATE/DELETE/
  submit. Di luar scope = **404 `NOT_FOUND`**, sama dengan ID yang tidak ada; tidak ada tulis.
- Status: ✅ di-scope · ➖ tidak perlu (master global / sudah difilter) · ⚠️ catatan.

## Tabel

| # | Route BFF (`/api/finance/...`) | Endpoint api-python | Tabel · kolom branch | Status |
|---|---|---|---|---|
| 1 | GET `transaction/fund-collection/{id}` | GET `/api/finance/fund-collection/{id}` (router `upload/collection`) | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki¹ |
| 2 | GET `transaction/fund-distribution/{id}` | GET `/api/finance/fund-distribution/{id}` (router `upload/collection`) | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki¹ |
| 3 | GET `transaction/amil-income/{id}` | GET `/api/finance/transaction/amil-income/{id}` | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 4 | GET `transaction/amil-expense/{id}` | GET `/api/finance/transaction/amil-expense/{id}` | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 5 | GET `transaction/cash-advance/{id}` | GET `/api/transaction/cash-advance/{id}` | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 6 | GET `transaction/inter-account-transfer/{id}` | GET `/api/finance/transaction/inter-account-transfer/{id}` | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 7 | GET `transaction/general/{id}` | GET `/api/transaction/general/{id}` | `transaction.transaction` · `branchcode` | ✅ |
| 8 | GET `transaction/receivable/{id}` | GET `/api/transaction/receivable/{id}` | `transaction.transaction` · `branchcode` | ✅ (dulu 403 via `branch_code`, kini 404) |
| 9 | PUT `transaction/receivable/{id}` | PUT `/api/transaction/receivable/{id}` (cancel + submit baru) | `transaction.transaction` · `branchcode` | ✅ cek header terfilter sebelum submit |
| 10 | GET `inquiry/transaction-history/transactions/{id}` | GET `/api/finance/inquiry/transaction-history/transactions/{id}` | `transaction.transaction` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 11 | POST `.../transactions/{id}/delete` | POST `.../transactions/{id}/delete` | `transaction.transaction` · `branchcode` | ✅ scope berlaku juga untuk SPV; `branch_code` = `resolve_branch(<branch transaksi>)`⁸ |
| 12 | POST `.../transactions/{id}/repost` | POST `.../transactions/{id}/repost` | `transaction.transaction` · `branchcode` | ✅ scope berlaku juga untuk SPV; idem⁸ |
| 13 | GET `budget/{id}` | GET `/api/finance/budget/{id}` | `transaction.budget` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 14 | GET `budget/{id}/transactions` | GET `/api/finance/budget/{id}/transactions` | `transaction.budget` · `branchcode` (cek header) | ✅ ⚠️ path BFF diperbaiki² |
| 15 | PUT `budget/{id}` | PUT `/api/finance/monitoring/authorization/save-and-submit/{id}` | `otorisasi.submission` · `branch_code` | ✅ ⚠️ BFF memakai `budget_id` sebagai `submission_id`³ |
| 16 | DELETE `budget/{id}` | DELETE `/api/finance/budget/{id}` | `transaction.budget` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 17 | PUT `budget/parameter/items/{id}` | PUT `/api/finance/budget/parameter/items/{id}` | `transaction.budgetitem` · `branchcode` | ✅ ⚠️ path BFF diperbaiki², item NULL = global⁶ |
| 18 | DELETE `budget/parameter/items/{id}` | DELETE `/api/finance/budget/parameter/items/{id}` | `transaction.budgetitem` · `branchcode` | ✅ ⚠️ path BFF diperbaiki², item NULL = global⁶ |
| 19 | GET `budget/periods/{owner_id}` | GET `/api/finance/budget/periods/{owner_id}` | `transaction.budget` · `branchcode` (sudah lewat `branch_code`) | ➖ ⚠️ path BFF diperbaiki² |
| 20 | GET `master/bank/accounts/{account_no}` | GET `/api/finance/master/bank/accounts/{no}` | `transaction.financialaccount` · `branchcode` (JOIN `cashaccount`) | ✅ ⚠️ path BFF diperbaiki² |
| 21 | GET `master/petty-cash/accounts/{account_no}` | GET `/api/finance/master/petty-cash/accounts/{no}` | `transaction.financialaccount` · `branchcode` | ✅ ⚠️ path BFF diperbaiki² |
| 22 | PUT `master/petty-cash/accounts/{account_no}` | PUT idem | idem (cek detail terfilter sebelum UPDATE) | ✅ ⚠️ path BFF diperbaiki² |
| 23 | DELETE `master/petty-cash/accounts/{account_no}` | DELETE idem | idem (cek detail terfilter sebelum DELETE) | ✅ ⚠️ path BFF diperbaiki² |
| 24 | GET `master/parameter/budget-owner/{owner_id}` | GET `/api/finance/master/parameter/budget-owner/{id}` | `transaction.budgetowner` — **tanpa kolom branch** (master global) | ➖ ⚠️ path BFF diperbaiki² |
| 25 | GET `monitoring/authorization/submission/{id}` | GET `.../submission/{id}` | `otorisasi.submission` · `branch_code` | ✅ |
| 26 | PUT `monitoring/authorization/submission/{id}` | GET + PUT `.../submission/{id}` | idem | ✅ (fetch detail BFF juga di-scope) |
| 27 | DELETE `monitoring/authorization/submission/{id}` | GET + DELETE `.../submission/{id}` | idem | ✅ |
| 28 | POST `monitoring/authorization/submission/{id}/submit` | GET + POST `.../{id}/submit` | idem | ✅ |
| 29 | POST `monitoring/authorization/submission/{id}/approve` | POST `.../{id}/approve` | idem | ✅ |
| 30 | POST `monitoring/authorization/submission/{id}/reject` | POST `.../{id}/reject` | idem | ✅ |
| 31 | PUT `monitoring/authorization/save-and-submit/{id}` | GET + PUT `.../save-and-submit/{id}` | idem | ✅ |
| 32 | POST `monitoring/authorization/bulk/approve` (ids di body) | POST `.../bulk/approve` | idem — id di luar scope → item `error: Submission tidak ditemukan` | ✅ |
| 33 | POST `monitoring/authorization/bulk/reject` (ids di body) | POST `.../bulk/reject` | idem | ✅ |
| 34 | GET `upload/fund-collection/batches/{id}` | GET idem | `transaction.batchupload` · `branchcode` | ✅ |
| 35 | POST `upload/fund-collection/batches/{id}/approve` | POST idem | `transaction.batchupload` · `branchcode` (cek sebelum klaim `Q`) | ✅ |
| 36 | GET `upload/hc-zis/batches/{id}` | GET idem | `transaction.humancapitalbatch` · `branchcode` | ✅ ⚠️⁴ |
| 37 | PUT `upload/hc-zis/batches/{id}/date` | PUT idem (submit otorisasi) | idem | ✅ ⚠️⁴ |
| 38 | DELETE `upload/hc-zis/batches/{id}` | DELETE idem (submit otorisasi) | idem | ✅ ⚠️⁴ |
| 39 | GET `upload/zis-multi-bank/batches/{id}` | GET idem | `transaction.batchupload` · `branchcode` | ✅ |
| 40 | DELETE `upload/zis-multi-bank/batches/{id}` | DELETE idem (submit otorisasi) | idem | ✅ |

`dashboard.py`, `reports.py`: tidak ada route by-id (laporan memakai `_resolve_branch` per query).

## Catatan

1. Endpoint `/api/finance/transaction/fund-{collection,distribution}/{id}` di api-python
   (`transaction/fund_*/router.py`) memanggil `service.get_fund_*` yang **tidak ada** → selalu 500
   (tidak membocorkan data). BFF diarahkan ke detail yang berfungsi di router `upload/collection`.
   Endpoint rusak itu sebaiknya dihapus/diperbaiki (di luar perubahan minimal fase ini).
   **Selesai (`fix/finance-broken`)**: route mati `lookup/account`, `lookup/product`, list `''`,
   `/{id}` (+ `save-and-submit` fund-distribution yang memanggil service dengan argumen kurang)
   dihapus dari `transaction/fund_{collection,distribution}/router.py`. BFF lookup/list
   fund-collection & fund-distribution kini ke router `upload/collection`
   (`/api/finance/fund-{collection,distribution}/...`; lookup rekening `branch` dari session).
   BFF `POST transaction/fund-{collection,distribution}/` (create langsung, path tidak ada) dihapus:
   FE membuat lewat otorisasi `save-and-submit` (maker-checker).
2. Path BFF usang sisa refactor penamaan (mis. `/api/budget/...`, `/api/petty-cash/...`,
   `/api/transaction-history/...`, `/api/transaction/amil-income/...`) → 404 di api-python.
   Diperbaiki **hanya untuk route by-id**. Masih usang (route non-by-id, belum diubah):
   - `transaction.py` amil-income & amil-expense `_BASE='/api/transaction/amil-*'` (list, lookup,
     next-number, save-and-submit) — api-python: `/api/finance/transaction/amil-*`.
   - `transaction.py` cash-advance list/lookup/create `'/api/finance/transaction/cash-advance...'`
     — api-python: `/api/transaction/cash-advance...`.
   - `transaction.py` inter-account-transfer create `'/api/transaction/inter-account-transfer'`
     — api-python: `/api/finance/transaction/inter-account-transfer`.
   - `budget.py` POST `parameter/items` & `parameter/periods` (`/api/budget/parameter/...`).
   - `master.py` POST `petty-cash/accounts` (`/api/petty-cash/accounts`).

   **Selesai (`fix/finance-broken`)** — semua di atas diselaraskan, ditambah yang ditemukan
   test paritas: cash-advance-settlement list/lookup/create (`/api/transaction/...`), budget
   `POST revise` (`/api/finance/budget/revise` + `user_id`), master `GET coa/accounts.xlsx`
   (`/api/finance/master/coa/accounts.xlsx`). Bug runtime: `_BASE` amil-income tertimpa `_BASE`
   amil-expense di modul yang sama (amil-income memanggil path amil-expense) → konstanta unik.
   Create cash-advance/settlement/inter-account-transfer di api-python membaca
   `request.state.session` (tidak ada → 500) → kini query `user_id`/`branch_code` dari BFF
   (`require_actor`, kosong → 400). Test paritas:
   `apps_zakat/api-python/tests/test_bff_finance_path_parity.py` (AST BFF finance vs
   `app.openapi()`, method + path persis; jalankan dengan mount `apps_zakat` utuh).
   **Sisa (butuh keputusan)**: `budget.py` POST `import` mengirim multipart Excel ke
   `/api/authorization/save-and-submit/` (entity `budget_import` tidak terdaftar); api-python
   hanya punya `POST /api/finance/budget/import` (JSON baris) — parser Excel belum ada
   (`KNOWN_MISMATCH` di test paritas).
3. BFF `PUT /api/finance/budget/{budget_id}` meneruskan `budget_id` sebagai `submission_id` ke
   `save-and-submit/{id}`. Scope diterapkan pada submission (kolom `branch_code`). Kontrak ini perlu
   ditinjau terpisah.
4. `transaction.humancapitalbatch.branchcode` ada di migrasi `infra/db/migrations/transaction/012_*`
   dan sudah dipakai `list_batches`, tetapi **belum ada di DB dev `mziss_laz_dev`** (kolom tidak
   ditemukan via `information_schema`). Modul HC ZIS di dev sudah rusak karena ini, bukan karena
   perubahan fase 2.
5. Cash advance `PUT/DELETE /api/transaction/cash-advance/{id}` di api-python → 501 (belum
   diimplementasi), tidak dipanggil BFF → tidak di-scope.
6. **Keputusan**: seluruh `transaction.budgetitem` di DB dev ber-`branchcode` NULL. Item NULL/kosong
   diperlakukan master global (boleh diubah user single-branch, perilaku lama); hanya item yang
   eksplisit milik cabang lain → 404. Bila item seharusnya hanya boleh diubah pusat, batasi lewat menu.
7. Bug pre-existing (sama di kode lama, bukan regresi), ditemukan saat verifikasi DB dev:
   GET `/api/finance/budget/{id}` → 500 (`column "parentitemid" does not exist` di query item);
   GET `/api/finance/transaction/amil-expense/{id}` → 500 (`column ti.accountname does not exist`).
   **amil-expense selesai (`fix/finance-broken`)**: `COALESCE(ti.refaccountname, ti.glname, '')`
   (kolom yang ada di `transaction.transactionitem`, diisi saat insert). `budget/{id}` milik agent DB-TX.

8. Histori transaksi delete/repost (`fix/finance-broken`): dulu all-access mengirim
   `branch_code=''` → api-python selalu 403 untuk non-SPV. Kini BFF mengirim
   `resolve_branch(request, <branch transaksi>)`: single → `primary_branch`; all-access →
   branch transaksi (dibaca lewat detail ber-scope; detail 404 → 404 tanpa mutasi). Nilai
   `branch_code` dari client tetap diabaikan. api-python tetap menegakkan `scope_branch` dan aturan
   non-SPV (branch transaksi = `branch_code`) — efeknya all-access non-SPV boleh hapus/repost
   transaksi cabang mana pun (sesuai hak branch-nya).

## Verifikasi DB dev (api-python worktree, read-only)

Untuk ID cabang 001 di 14 endpoint baca: `scope_branch=001` → 200, `scope_branch=999` → 404,
tanpa scope → 200 (kecuali 2 endpoint di catatan 7 yang 500 di semua kasus).

## S16 — `'001'` hard-coded untuk all-access

Diganti `resolve_branch(request, <branch diminta>)` (single → `primary_branch`, branch lain 403;
all → branch diminta → `primary_branch` → `'001'` default helper):

| File | Route | Branch diminta |
|---|---|---|
| `transaction.py` | fund-collection & fund-distribution `lookup/product`, `lookup/fund-product-account`, cash-advance `lookup/cash-account` | query `branch_code` (opsional, baru) |
| `transaction.py` | POST fund-collection, fund-distribution, cash-advance, cash-advance-settlement, inter-account-transfer | `body.branch_code` (sudah di-resolve `session_json`) |
| `budget.py` | POST `/` (create budget) | `body.branch_code` |
| `monitoring.py` | POST `submission/`, POST `save-and-submit/` | `body.branch_code` atau `body.payload.branch_code` |
