# Inventaris scoping branch route by-id — distribution, fundraising, generalaffair (S1)

**Dibuat**: 2026-12-04 · branch `fix/fase2-other` · portal zakat
**Pola**: BFF meneruskan `branch_scope(request)` (`scope_branch=<primary_branch>` untuk user single-branch,
kosong untuk all-access). api-python memeriksa kepemilikan lewat
`app/modules/distribution/scope_guard.py::in_scope()` sebelum memanggil service. Data cabang lain → **404 `NOT_FOUND`**
(tidak membocorkan keberadaan).

- BFF GET → `get_api_python(path, params=branch_scope(request))`
- BFF tulis → `post_api_python(scoped_path(request, path), ...)` (`app/modules/distribution/scope.py`;
  `post_api_python` belum menerima `params=`)
- Kolom branch dicek di DB dev (`information_schema`, read-only).

## Route yang di-scope (57 route BFF / 50 endpoint api-python)

| Route BFF (`/api/...`) | Method | Endpoint api-python | Tabel → kolom branch | Status |
|---|---|---|---|---|
| `distribution/mustahiq/corporate/{id}` | GET PUT DELETE | sama | `program.mustahiq` → JOIN `program.customer.branchcode` | ✅ |
| `distribution/mustahiq/corporate/{id}/status` | PUT | sama | idem | ✅ |
| `distribution/mustahiq/personal/{id}` | GET PUT DELETE | sama | idem | ✅ |
| `distribution/mustahiq/personal/{id}/status` | PUT | sama | idem | ✅ |
| `distribution/monitoring-visits/{id}` | GET PUT DELETE | sama | `program.visit` → `COALESCE(mustahiqproduct.branchcode, customer.branchcode)` | ✅ |
| `distribution/regular-program/{id}` | GET PUT DELETE | sama | `program.mustahiqproduct.branchcode` | ✅ |
| `distribution/non-regular-program/{id}` | GET PUT DELETE | sama | `program.mustahiqproduct.branchcode` | ✅ |
| `distribution/partner/{id}` | GET PUT DELETE | sama | `program.partner.branchcode` | ✅ |
| `distribution/proposal/{id}` | GET PUT DELETE | sama | `program.proposal.branchcode` | ✅ |
| `distribution/realization/{regular,non-regular}/{id}` | GET PUT DELETE | sama | `program.realization.branchcode` | ✅ |
| `distribution/realization/{regular,non-regular}/lookup/memo-detail/{memo_id}` | GET | sama | `program.realizationmemo.branchcode` | ✅ |
| `distribution/realization-memo/{regular,non-regular}/{id}` | GET PUT DELETE | sama | `program.realizationmemo.branchcode` | ✅ |
| `distribution/realization-return/{id}` | GET PUT DELETE | sama | `program.realizationreturn.branchcode` | ✅ |
| `distribution/realization-return/realization/{id}/details` | GET | sama | `program.realization.branchcode` | ✅ |
| `fundraising/donors/corporate/{id}` | GET PUT | sama | `fund.donor.branchcode` | ✅ |
| `fundraising/donors/corporate/{id}/status` | PATCH | sama | idem | ✅ |
| `fundraising/donors/individual/{id}` | GET PUT | sama | idem | ✅ |
| `fundraising/donors/individual/{id}/status` | PATCH | sama | idem | ✅ |
| `fundraising/bsz/{id}` | GET DELETE | sama | `fund.bsz` → JOIN `fund.donor.branchcode` | ✅ |
| `fundraising/donation-confirm/{transaction_id}` | DELETE | sama | `transaction.transaction.branchcode` | ✅ (sebelumnya 403, kini 404 untuk single-branch) |
| `fundraising/donation-confirm/{transaction_id}/post-journal` | POST | sama | idem | ✅ (endpoint masih placeholder 501) |
| `fundraising/donation-confirm/{transaction_id}/receipt` | GET | sama | idem | ✅ (placeholder 501) |
| `fundraising/donation-confirm/{transaction_item_id}/donor` | PUT | sama | `transaction.transactionitem` → JOIN `transaction.transaction.branchcode` | ✅ |
| `generalaffair/document/incoming/{id}` | GET PUT | sama | `personalia.dokumen.branchcode` | ✅ |
| `generalaffair/document/outgoing/{id}` | GET PUT | sama | `personalia.dokumen.branchcode` | ✅ |

## Route by-id yang sengaja TIDAK di-scope (14 route)

| Route BFF | Tabel | Alasan |
|---|---|---|
| `distribution/parameter/program-type/{id}` GET PUT DELETE | `program.productgroup` | Master nasional, tidak ada kolom branch |
| `distribution/parameter/program/{id}` GET PUT DELETE | `program.product` | idem |
| `distribution/parameter/work-sector/{id}` GET PUT DELETE | `program.worksector` | idem |
| `distribution/parameter/cost-item/{id}` GET PUT DELETE | `program.costitem` | idem |
| `generalaffair/document-types/{id}` PUT DELETE | `personalia.jenisdokumen` | idem |

Akses tulis ke master ini dibatasi lewat `require_menu(...)` (aksi edit/hapus), bukan branch.

## Keputusan master mustahiq / donatur / mitra

`program.customer` (mustahiq, mitra), `program.partner` dan `fund.donor` **punya** kolom `branchcode`
(DB dev: semua baris legacy terisi `001`), jadi diperlakukan sebagai data milik cabang dan di-scope by-id.
Keputusan (2026-12-04): **list & lookup ikut difilter** untuk user single-branch (data donatur = PII).
Lihat bagian "List & lookup" di bawah (branch `fix/list-scope`).

## Perbaikan terkait

- Create mustahiq (corporate/personal) & mitra kini menyimpan `branchcode` (BFF `session_json(force_branch=True)`
  → `program.customer.branchcode`, `program.partner.branchcode`). Sebelumnya NULL sehingga data baru tidak bisa
  di-scope. DB dev: 7 baris `program.partner` dengan `branchcode` NULL → 404 untuk user single-branch
  (perlu backfill bila dibutuhkan).
- Path downstream tanpa `/api`: `distribution/mustahiq.py` update/delete/status (6 call) dan seluruh
  `generalaffair/document.py` (13 call) — api-python memasang router di `/api`, jadi call lama 404.

## List & lookup (branch `fix/list-scope`)

Pola sama dengan by-id: BFF meneruskan `branch_scope(request)` di params GET; api-python menerima
`scope_branch: ScopeBranch = None` dan menambah `AND <kolom> = $n` di **SELECT dan COUNT** (pagination
`total` ikut terfilter). Baris dengan `branchcode` NULL **tidak terlihat** oleh user single-branch
(`NULL = $n` tidak pernah benar); user all-access tanpa filter.

| Route BFF (`/api/...`) | Kolom branch | Keterangan |
|---|---|---|
| `distribution/mustahiq/corporate` GET (list) | `program.customer.branchcode` | SELECT + COUNT |
| `distribution/mustahiq/personal` GET (list) | idem | SELECT + COUNT |
| `distribution/partner` GET (list) | `program.partner.branchcode` | SELECT + COUNT |
| `distribution/monitoring-visits` GET (list) | `COALESCE(mustahiqproduct.branchcode, customer.branchcode)` (= guard `VISIT`) | COUNT kini JOIN mustahiq/customer seperti SELECT |
| `distribution/monitoring-visits/lookup/mustahiq` | `program.customer.branchcode` | form kunjungan |
| `distribution/monitoring-visits/lookup/programs` | `program.mustahiqproduct.branchcode` | form kunjungan |
| `distribution/proposal/lookup/mustahiq` | `program.customer.branchcode` | form proposal |
| `distribution/regular-program/lookup/mustahiq` | idem | form program rutin |
| `distribution/non-regular-program/lookup/mustahiq` | idem | form program non-rutin |
| `fundraising/donors/corporate` GET (list) | `fund.donor.branchcode` | SELECT + COUNT |
| `fundraising/donors/individual` GET (list) | idem | SELECT + COUNT |
| `fundraising/bsz/lookup/donor` | `fund.donor.branchcode` | form BSZ |

Lookup master nasional (tanpa kolom branch) sengaja **tidak** di-scope: `distribution/mustahiq/lookup/{provinces,banks}`,
`fundraising/donors/lookup/{provinces,countries,marketers,field-of-work,work-areas}`, `distribution/proposal/lookup/product-groups`,
`distribution/{regular,non-regular}-program/lookup/products`.

Test: `apps_zakat/api-python/tests/test_list_scoping_distribution.py` (filter di SELECT + COUNT, `$n` menunjuk ke nilai
branch, all-access tanpa filter, router meneruskan `scope_branch`), `apps_zakat/bff-api/tests/test_list_scoping_distribution.py`.

### Baris `branchcode` NULL di DB dev (`mziss_laz_dev`, 2026-12-04, read-only — tidak diubah)

| Tabel | NULL/kosong | Total | Dampak |
|---|---|---|---|
| `program.partner` | **7** | 20 | tidak tampil di list mitra user single-branch → perlu backfill |
| `program.customer` (mustahiq) | 0 | 9 549 | — |
| `fund.donor` | 0 | 73 246 | — |
| `program.visit` (via COALESCE) | 0 | 1 | — |
| `program.mustahiqproduct` | 0 | 16 754 | — |

### Masih terbuka (di luar scope branch ini) — ditutup di `fix/scope-gaps`, lihat bagian berikut

- Lookup donatur di form transaksi finance (`finance/transaction/general/service.py`, `FROM fund.donor`) belum difilter.
- List BSZ (`fundraising/bsz` GET) menampilkan nama donatur, belum difilter branch.
- `distribution/proposal/total-by-mustahiq?mustahiq_id=` dan `fundraising/bsz/available-transactions?donor_id=`
  menerima ID tanpa cek scope (by-id lewat query param).
- **`donation-confirm` list tidak terfilter branch sama sekali**: BFF mengirim `branch_code=primary_branch`, tetapi
  api-python `donation_confirm_service.list_transactions` hanya memfilter lewat `user_branch_code` (tidak pernah diisi
  router) dan `branch_code` diabaikan; `is_all_branch` dari client juga diteruskan. Perlu perbaikan terpisah
  (pola `scope_branch` + abaikan `is_all_branch` untuk single-branch).

## Celah sisa (branch `fix/scope-gaps`)

| Route BFF (`/api/...`) | Perbaikan | Kolom / guard |
|---|---|---|
| `fundraising/donation-confirm` GET (list) | BFF kirim `branch_scope(request)`; `is_all_branch` client **tidak** diteruskan. Single-branch: `branch_code` client dibuang. All-access: `branch_code` client diteruskan kecuali `is_all_branch`. api-python: `scope_branch` mengalahkan `branch_code`/`is_all_branch` (SELECT + COUNT). Param mati `user_branch_code`/`user_branch_access` dihapus dari `list_transactions`. | `transaction.transaction.branchcode` |
| `fundraising/bsz` GET (list) | `scope_branch` → SELECT + COUNT | `fund.donor.branchcode` (BSZ tanpa kolom branch, = guard `BSZ`) |
| `fundraising/bsz/available-transactions?donor_id=` | `in_scope(DONOR, donor_id)` → 404 `NOT_FOUND` | guard `DONOR` |
| `distribution/proposal/total-by-mustahiq?mustahiq_id=` | `in_scope(MUSTAHIQ, mustahiq_id)` → 404 `NOT_FOUND` | guard `MUSTAHIQ` |
| `finance/transaction/general/lookup/donor` | `scope_branch` → `branchcode = $n` | `fund.donor.branchcode` |

Test: `apps_zakat/api-python/tests/test_scope_gaps.py`, `apps_zakat/bff-api/tests/test_scope_gaps.py`.

Masih terbuka:

- `finance/transaction/fund-collection/lookup/donor`: api-python memanggil `service.lookup_donor` yang **tidak
  ada** (route selalu 500, tidak membocorkan data) dan BFF mengirim `q`/`branch` sedangkan api-python
  mengharap `search`/`branch_code`. Bila diimplementasi, wajib pakai `scope_branch` + `fund.donor.branchcode`.
- `fundraising/bsz` POST (create): `donor_id` di body belum dicek scope (user single-branch bisa membuat BSZ
  untuk donatur cabang lain bila tahu ID-nya).
