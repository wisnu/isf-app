# Plan: LPJ / Pengembalian Uang Muka — Parity Legacy
**Dibuat**: 2026-12-24
**Target Portal**: zakat
**Specs**: `specs.md` (folder ini) · **Analisis**: `MIGRATION_ANALYSIS.md`

## Urutan Eksekusi

Layer 1 (DB) **tidak ada pekerjaan**. Layer 2 → 3 berurutan (BFF butuh kontrak api-python); Layer 5 bisa mulai paralel dengan Layer 3 bila kontrak `specs.md` dipegang. Layer 4 (seed) tidak ada.
Fase A = posting parity (Layer 2–3, 5a, 6). **Fase B = kwitansi** (Layer 2b, 3b, 5b) — dapat dikerjakan belakangan, tidak memblok Fase A.

Aturan lintas-layer: nama public **English** (CLAUDE.md §11); SQL `CAST()` bukan `::`; semua SQL parameterized; kode di worktree ini saja; jangan sentuh `infra/.env`; jangan menulis ke `isf_auth_zakat` (prod).

---

## Layer 1 — DB/DWH (nuwis-db-migrator)

- [x] **Tidak ada** migrasi / DWH view (semua tabel & kolom sudah ada — terverifikasi di `mziss_laz_dev`: `transaction.paidto`, `receivedfrom`, `budgettransaction`, `budget.realization`, `cashaccount.isamilaccount/productid`, `product.producttype`).
- [ ] (Cek saja) baris `otorisasi.entity_config` `uang_muka_pengembalian` ada di dev (`infra/db/migrations/seed/seed-entity-config-uang-muka-pengembalian.sql`) — tidak diubah.

---

## Layer 2 — Python API (nuwis-python-builder, escalate ke sonnet: jurnal multi-item)

Modul: `apps_zakat/api-python/app/modules/finance/transaction/cash_advance_settlement/`

### 2.1 `schema.py`
- [ ] `SettlementItem` (Pydantic): `item_type: Literal['D','G']`, `amount: Decimal gt=0`, `description: str = ''` (≤200), `product_account_no: str|None`, `ashnaf: str|None`, `fund_entity: int|None (1..5)`, `gl_code: str|None`; `model_validator`: D ⇒ `product_account_no` & `fund_entity` wajib; `fund_entity==1` ⇒ `ashnaf ∈ {F,M,G,H,I,U,S}`; G ⇒ `gl_code` wajib.
- [ ] `CashAdvanceSettlementCreate`: tambah `fund_account_no: str|None`, `items: list[SettlementItem] = []` (max 100), `paid_to` (≤100). **Hapus** `amount`/`ref_amount`/`fund_entity` dari model wajib → jadikan `Optional` dan *ignored* (`model_config = ConfigDict(extra='ignore')`) agar klien lama tidak 422.
- [ ] Konstanta `SETTLEMENT_ASHNAF = ('F','M','G','H','I','U','S','L')` (jangan import `ASHNAF_LIST` fund_distribution).

### 2.2 `service.py` — fungsi baru/ubah
- [ ] `_load_ca_item(conn, ref_item_id, *, for_update)` → ambil **`ti.amount`, `ati.fundentity`, `t.branchcode`, `ar.employeeid`, `ati.returntransactionitemid`, `t.authstatus`, `t.transactioncode`, `ar.accountno`** (join `accountreceivable` type 'C'). `FOR UPDATE OF ati`.
- [ ] `normalize_payload(conn, payload, branch_code) -> dict` (dipakai router **dan** hold guard **dan** dispatcher): V3–V16 dari specs; return `{**payload, ref_amount, total_amount, amount (kas), fund_entity_um, employee_name_db, items(normalized: ashnaf 'L' bila fund_entity!=1)}`. Decimal 2 desimal. Tidak percaya nilai klien.
- [ ] `hold_guard(payload, branch_code, exclude_submission_id)` — `@asynccontextmanager`; pola `budget/service.py::hold_guard`: lock item CA `FOR UPDATE`, panggil `normalize_payload` (422 bila invalid), cek submission PENDING/PROCESSING lain (`entity_type='uang_muka_pengembalian'`, `payload->>'ref_transaction_item_id'`, `CAST` ke text) → 409.
- [ ] Rewrite `create_from_payload` (urutan di specs §Jurnal per kasus):
  1. `assert_posting_date_open` · `_load_ca_item(for_update=True)` · `normalize_payload` (re-validasi dalam transaksi) · **hapus** guard `ref!=amount` (L164–168) dan default `fund_entity=4`.
  2. Kredit UM `ref_amount` DB, `fundentity` = CA asal (reuse step 7 existing).
  3. Debit kas **hanya bila `cash_amount>0`** (reuse step 8) + `cashadvancereturninfo.returnamount = cash_amount`.
  4. Loop item D: `gl_for_distribution(conn, fund_account_no, product_account_no, ashnaf_effective)`; INSERT `transactionitem` type 'A' + `accounttransactionitem` (`accounttitype='Z'`, `ashnaf`, `fundentity`, `fundaccountno`, `distributionitemaccount`, `isupdatebalance='T'`); `UPDATE financialaccount SET balance = balance − amount` produk; `source_class_id='ZakahDistTransactItem'` — salin pola `fund_distribution/service.py` (~L150–200).
  5. Loop item G: pola `general/service.py:199–226` (type 'G', `glnumber=accountcode=refaccountno`, `refaccountname`, tanpa ati/balance); `source_class_id='GLTransactionItem'`.
  6. Budget return (spec §Budget return): `SELECT budgetid FROM transaction.budgettransaction WHERE transactionitemid=$ref_item` → bila `budgetid>0 AND cash_amount>0` → INSERT `budgettransaction(transactionitemid=cash_item_id, budgetid, budgettranstype='R')` + `UPDATE transaction.budget SET realization = COALESCE(realization,0) − cash_amount WHERE budgetid=$1`.
  7. INSERT `transaction`: tambah `paidto` (`paid_to or user_id.upper()`), `receivedfrom` (nama karyawan DB), `amount=ref_amount`; (opsional gap #17) `batchid` via helper batch — lihat Keputusan D6.
  8. `build_lines` + `write_journal` (Σ Dr = Cr UM) · set `returntransactionitemid` · `cashadvancereturninfo` · history (existing).
  Semua tetap di satu `conn.transaction()`.
- [ ] `lookup_open_cash_advance(employee_id, branch_code)` — `branch_code` **wajib** (ValueError/422 bila kosong); tambah `NOT EXISTS` submission PENDING/PROCESSING untuk item.
- [ ] `lookup_cash_account(branch_code, search)` — query baru (specs §lookup/cash-account); `lookup_fund_product_account(branch_code, cash_account_no)`; `lookup_dist_product(branch_code, search)`; `lookup_gl_account(search)` (`is_detail='T' AND account_code NOT LIKE '6%'`).
- [ ] Reuse `FUND_ENTITY_MAP` dari `fund_distribution/schema.py` untuk `suggested_fund_entity` (import konstanta saja).

### 2.3 `router.py`
- [ ] POST: `branch_code`/`user_id` via `require_actor`; panggil `normalize_payload` (acquire koneksi) **sebelum** `otorisasi_svc.save_and_submit`; kirim payload ternormalisasi; response + `preview`.
- [ ] GET `/lookup/open-cash-advance` (branch wajib), `/lookup/cash-account`, `/lookup/fund-product-account`, `/lookup/dist-product`, `/lookup/gl-account`.
- [ ] Route statis (`/lookup/*`) **didaftarkan sebelum** `/{transaction_id}` (Fase B) agar tak tertangkap path param.

### 2.4 Otorisasi wiring
- [ ] `monitoring/authorization/service.py` `_HOLD_GUARD_PROVIDERS`: `'uang_muka_pengembalian': 'app.modules.finance.transaction.cash_advance_settlement.service:hold_guard'`. Efek samping: entity ber-hold tak pernah bypass-limit — tak berubah (entity ini memang tak punya extractor).
- [ ] `monitoring/authorization/display.py::_w_uang_muka_pengembalian`: tambah `w.add('account', it.get('gl_code'))`, `w.add('account', it.get('product_account_no'))`, `w.add('account', p.get('fund_account_no'))` per item (label di drawer).
- [ ] `closing/precheck.py:117` (`'uang_muka_pengembalian': _actual_date`) — tidak berubah; verifikasi tetap valid.

### 2.5 Fase B — kwitansi (api-python)
- [ ] `service.get_detail(transaction_id, scope_branch)` + `get_receipt(transaction_id, scope_branch, printed_by)` — pola `donation_confirm_service.get_receipt`; hanya `transactioncode='CAR' AND authstatus='T'`; `terbilang` dari `app/shared/terbilang.py`; `COMPNAME` dari `transaction.parameterglobal`; baris = item D/G (+ kas).
- [ ] `router.py`: `GET /{transaction_id}` & `GET /{transaction_id}/receipt` (query `scope_branch`, `printed_by`).

---

## Layer 3 — BFF (nuwis-bff-builder)

File: `apps_zakat/bff-api/app/modules/finance/transaction.py` (`cash_advance_settlement_router`, L642–~705). Daftar router sudah ada di `app/main.py:275`.

- [ ] Ganti pemakaian `_session()` (branch `''` untuk all-access) di router ini dengan `resolve_branch(request, request.query_params.get('branch_code'))` untuk **semua** GET lookup; `branch_code` selalu diteruskan ke api-python.
- [ ] Proxy baru: `GET /lookup/cash-account`, `/lookup/fund-product-account`, `/lookup/dist-product`, `/lookup/gl-account` (`require_menu(_MENU)`, param `search`/`cash_account_no`; Query validasi panjang).
- [ ] `POST`: tetap `resolve_branch(request, body.get('branch_code'))` + `user_id` sesi; **strip** `branch_code`, `user_id`, `inputer` dari `items[]`; teruskan body apa adanya (server api-python menormalkan).
- [ ] **Perhatian `_MENU` ganda**: file mendefinisikan `_MENU` berulang per router (L~644, ~710…) — konstanta di-*timpa* di level modul sehingga `require_menu(_MENU)` yang dievaluasi saat decorator berjalan memakai nilai saat itu (aman), tetapi jangan referensi `_MENU` di dalam body fungsi. Verifikasi: `grep -n "_MENU =" transaction.py` + uji RBAC (user tanpa menu → 403 `MENU_DENIED`).
- [ ] Fase B: `GET /{transaction_id}` & `GET /{transaction_id}/receipt` → `params={**branch_scope(request), 'printed_by': user_id}`; daftarkan **setelah** route `/lookup/*`.
- [ ] Jangan log body (PII nama karyawan) — pakai logging existing.

---

## Layer 4 — Seed (nuwis-seed-gen)

- [x] **Tidak ada**. Menu key `finance.transactions.cash_advance_lpj` & `entity_config uang_muka_pengembalian` sudah ada. 3-way consistency (menu-keys.ts / route meta / seed) tidak berubah; route kwitansi Fase B memakai key existing.

---

## Layer 5 — UI (nuwis-ui-builder). Skill: `vue-primevue-zakat-ui` (primary) + `vue-best-practices`

### 5a. Form LPJ (Fase A)
- [ ] `apps_zakat/web-vue/src/modules/finance/views/transaction/cash-advance-lpj/CashAdvanceLPJCreateView.vue` — rombak:
  - Header: `DateField` (actual_date, default `todayIso()`), karyawan (`SearchSelect`), UM open (`ref_*` read-only: tgl, nilai, ket), Kas/Bank (`SearchSelect` ← `lookup/cash-account`, tampil `fund_category`), **Sumber Dana** (`SearchSelect` ← `lookup/fund-product-account`; auto-isi dari kas; wajib bila ada item D), `reference_no`, `description`, **`paid_to`** (default `auth.user` login; ≤100).
  - Read-only: "Nilai dikembalikan" = `ref − Σ items` (computed, tidak pernah dikirim), "Nilai penyaluran" = `Σ items`.
  - Grid detail (tabel biasa/DataTable lazy tanpa paginator; ≤100 baris): kolom Tipe, Produk/Kode GL, Ashnaf, Jenis Dana, Nilai, Keterangan, aksi Koreksi/Hapus. Tombol **"Tambah Penyaluran"** (D) & **"Tambah Amil"** (G) — disabled sampai UM dipilih (V11); **"Tambah Penyaluran" disabled + tooltip bila kas `is_amil_account`** (V15).
  - Modal item D (`Modal.vue`): Produk (`SearchSelect` ← `lookup/dist-product`; isi `description` default = nama produk & `fund_entity` ← `suggested_fund_entity`), Ashnaf (enum legacy; disabled & = 'L' bila fund_entity≠1), Jenis Dana (1 Zakat, 2 Infaq, 3 Wakaf, 4 Amil, 5 Non Halal), Nilai (`AmountInput`, >0), Keterangan. **Tanpa Kode Budget.**
  - Modal item G: Kode GL (`SearchSelect` ← `lookup/gl-account`, debounce, min 2 char), Nilai, Keterangan (default nama akun). Tanpa Kode Budget.
  - Validasi client V1,V2,V8,V9 ("Nilai transaksi melebihi outstanding pemberian"),V11,V14,V15; `loading` + toast sukses/gagal + `finally`. Toast sukses: "Pengajuan LPJ berhasil dikirim, menunggu otorisasi".
  - POST body sesuai specs; **jangan kirim** `amount`/`ref_amount`/`fund_entity`.
  - Pertahankan deep-link query `employee_id/employee_name/transaction_no` (dari Monitoring UM).
  - Hapus stub sementara commit `50641ffb` (amount read-only = ref) dan `watch(selectedOpenCA)` yang mengisi `amount`.
- [ ] Tipe TS di file sama / `types/` modul finance (tanpa `any`); tanggal tampil via `dmy()`.
- [ ] **Hapus kode mati** `apps_zakat/web-vue/src/modules/finance/components/modals/CashAdvanceLPJFormModal.vue` (277 baris, 0 import — `grep -rn CashAdvanceLPJFormModal apps_zakat/web-vue/src` harus kosong setelahnya). Bila `components/modals/` jadi kosong, biarkan folder (tracked file lain) — cek `git status`.
- [ ] `components/authorization/payload/CashAdvancePayload.vue`: untuk `isReturn` tampilkan `fund_account_no`, tabel `items` (tipe, produk/GL, ashnaf, jenis dana, nilai), `total_amount`, `cash_amount`; hapus warning `amountDiffers`; `paid_to` label "Diterima oleh".
- [ ] `CashAdvanceLPJListView.vue`: kolom "Nilai" tetap `amount`; (opsional) tampil `returnamount`.

### 5b. Kwitansi (Fase B)
- [ ] `views/transaction/cash-advance-lpj/CashAdvanceLPJReceiptView.vue` — pola `fundraising/views/DonationReceiptPage.vue` (Lucide `Printer`, `window.print()`, `@media print`, tanpa `alert`).
- [ ] `modules/finance/routes.ts`: route `finance-transactions-cash-advance-lpj-receipt` path `/finance/transactions/cash-advance-lpj/:id/receipt`, `meta: { title: 'Kwitansi LPJ Uang Muka', menu_key: 'finance.transactions.cash_advance_lpj', domain: 'finance' }` (key existing; **tidak** ubah `menu-keys.ts`/`menu.ts`).
- [ ] `CashAdvanceLPJListView.vue`: tombol "Cetak Kwitansi" hanya bila `auth_status==='T'`.
- [ ] Keterangan UI: nomor transaksi baru ada setelah otorisasi — empty-state pesan di list untuk baris belum authorized.

---

## Layer 6 — Test & Security (nuwis-test-gen)

- [ ] `testing/api-e2e/e2e-cash-advance-lpj-parity.sh` — template sudah dibuat (folder ini → `testing/api-e2e/`); `nuwis-test-gen` mengisi kasus data-mutasi (dev only, `E2E_SEED_LPJ=1`): A penuh, B sebagian+G, C Σ=ref, D produk, D+kas amil ditolak, Σ>ref, ref_amount dimanipulasi diabaikan, CA karyawan lain, CA sudah LPJ, CA cabang lain (single-branch & all-branch), budget return.
- [ ] `apps_zakat/api-python/tests/test_cash_advance_settlement_posting.py` — unit/integrasi service (pola `test_cash_advance_dispatcher.py`): Decimal rounding, Σ>ref, Kasus A/B/C/D, `cash_amount=0` tanpa item kas, budget return (+skip untuk item D/G), balance jurnal, `returnamount`.
- [ ] `apps_zakat/api-python/tests/test_cash_advance_settlement_validation.py` — V3–V16 (milik karyawan lain, cabang lain, kas amil+D, ashnaf 'L' otomatis, GL '6xxx' ditolak).
- [ ] `apps_zakat/api-python/tests/test_cash_advance_settlement_lookup_sql.py` — pola `test_cash_advance_settlement_list_sql.py` (SQL filter cabang & `NOT LIKE '6%'`).
- [ ] `apps_zakat/api-python/tests/test_cash_advance_settlement_hold_guard.py` — 409 pengajuan ganda + approve paralel tak double-post.
- [ ] Update `tests/test_cash_advance_dispatcher.py` bila terpengaruh perubahan signature.
- [ ] Vitest (opsional): komputasi `cash_amount`/`Σ items`/gating tombol (composable `useSettlementItems`, bila diekstrak).
- [ ] Security review (`/nuwis-security cash-advance-lpj-parity`) lulus tanpa HIGH — fokus: A3 branch (all-access tidak lintas cabang), A11/B12 tak percaya nilai klien, double-post/maker-checker, IDOR `/{id}` & `/receipt`, SQL param, log PII.
- [ ] Parity check `nuwis-validator`: bandingkan jurnal baru vs pola dev (`KK-2026-001-LAZ-0001888/1889`, `KK-2024-001-BPZIS-0003191`) per `MIGRATION_ANALYSIS.md` §Test.

---

## Keputusan Desain (diambil doc-gen; konfirmasi orkestrator)

| ID | Keputusan | Alasan |
|---|---|---|
| D1 | Payload klien `ref_amount`/`amount`/`fund_entity` **diabaikan** (tidak 422) dan ditimpa nilai server saat submit | kompatibel klien lama; supervisor melihat angka sebenarnya |
| D2 | `normalize_payload` dijalankan di router **dan** hold guard **dan** dispatcher (3×, sumber tunggal) | fail-fast + anti-race + anti-manipulasi |
| D3 | Tambah **hold guard** per item CA (409 pengajuan ganda) | `lookup/open-cash-advance` hanya cek `returntransactionitemid`; tanpa guard 2 submission bisa PENDING untuk UM yang sama |
| D4 | `fund_entity` item D dipilih user (default dari produk) + divalidasi 1–5; `ashnaf='L'` dipaksa server bila ≠1 | parity legacy (field editable); aman |
| D5 | Kas tetap **wajib** walau `cash_amount=0` | legacy mewajibkan; `cashcode` dipakai nomor transaksi |
| D6 | `transaction.batchid` (gap #17): **tidak diwajibkan**; reuse `_get_or_create_batch` hanya bila ekstraksi ke shared murah, jika tidak dibiarkan NULL seperti implementasi sekarang | di luar scope user; tidak ada keputusan; hindari regresi |
| D7 | Lookup kas **baru** di modul ini (bukan mengubah `cash_advance/lookup/cash-account` yang dipakai form CA) | hindari regresi fitur CA |
| D8 | `ashnaf` `A` (ada di `glinterfaceidentifier`) **tidak** ditawarkan (enum legacy tidak memuatnya) | keputusan user #1 |
| D9 | Route kwitansi memakai menu key existing (tanpa sub-key `.cetak`) | konsisten dgn satu-key modul; hindari seed baru |
| D10 | Kwitansi = print view HTML (JSON + `window.print`), bukan Word/PDF | pola `DonationReceiptPage`; Fase B terpisah |
| D11 | List `GET /` all-access tidak diubah | di luar keputusan #5 (yang menyangkut item CA & kas) |

---

## Verifikasi

```bash
# Test per service (wrapper repo; worktree: lihat memory "worktree test commands" — jangan docker exec ke container utama)
bash apps_zakat/api-python/test.sh tests/test_cash_advance_settlement_posting.py tests/test_cash_advance_settlement_validation.py \
  tests/test_cash_advance_settlement_lookup_sql.py tests/test_cash_advance_settlement_hold_guard.py tests/test_cash_advance_dispatcher.py
bash apps_zakat/bff-api/test.sh
(cd apps_zakat/web-vue && npx vue-tsc --noEmit)

# Restart container dev setelah semua layer selesai (dev only)
cd infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml restart api-python bff-api web-vue

# E2E read-only (kontrak + RBAC + scope cabang)
BFF_URL=http://localhost:7000 E2E_USER=<user> E2E_PASSWORD=<env> bash testing/api-e2e/e2e-cash-advance-lpj-parity.sh
# E2E mutasi (dev only, membuat transaksi nyata)
E2E_SEED_LPJ=1 E2E_CHECKER_USER=<supervisor> E2E_CHECKER_PASSWORD=<env> BFF_URL=http://localhost:7000 \
  bash testing/api-e2e/e2e-cash-advance-lpj-parity.sh
```

- [ ] pytest hijau (service, validasi, lookup SQL, hold guard)
- [ ] `vue-tsc` bersih; `grep -rn CashAdvanceLPJFormModal apps_zakat/web-vue/src` kosong
- [ ] E2E read-only & E2E mutasi lulus
- [ ] Browser QA (login via URL https dev — memory "browser QA login needs https"): buat LPJ sebagian + G, + D, kas 0; approve; cek jurnal & saldo; cetak kwitansi (Fase B)
- [ ] Logout + login ulang tidak diperlukan (tanpa menu baru)
- [ ] `/nuwis-security cash-advance-lpj-parity` tanpa HIGH
- [ ] Commit per layer dengan tag `[CASH-ADVANCE-LPJ]`
