# Security Review — Upload ZIS Non Rutin

```
==== SECURITY REVIEW ====

LINGKUP:  diff f2912d4e...HEAD -- apps_zakat infra (fitur upload-zis-non-routine)
PORTAL:   zakat (wakaf tidak berubah)
TANGGAL:  2026-12-18
HASIL:    PASS (0 HIGH, 0 MEDIUM, confidence ≥ 8)
```

Tidak ada kerentanan yang terbukti dapat dieksploitasi pada lingkup ini. Seluruh jalur
BFF → api-python → SQL dibaca penuh (router, service, repository, commit/dispatcher, parse,
extractor limit, precheck Tutup Buku, renderer Vue, seed).

## Risiko yang sudah diketahui — penilaian

1. **Revisi REJECTED via `update_and_submit` generik melewati scope cabang rekening — TIDAK dapat dieksploitasi saat ini.**
   `PUT /api/finance/monitoring/authorization/save-and-submit/{id}` (BFF `monitoring.py:697`) memanggil
   `_check_dynamic_menu(entity_type, 'edit')`, yang menolak (403 `MENU_DENIED`) `entity_type` yang tidak ada di
   `_ENTITY_MENU`. `zis_non_routine_upload` / `_delete` sengaja tidak didaftarkan di sana (sama dengan
   `zis_multi_bank_*`), begitu pula `POST save-and-submit/` dan `save_draft`. Jadi payload submission hanya bisa dibuat
   server (`service.submit_upload` / `submit_delete`) dengan scope cabang. Dampak sampingan (bukan keamanan):
   submission REJECTED tidak bisa direvisi lewat UI.
   *Syarat agar tetap aman:* bila kelak entity ini ditambahkan ke `_ENTITY_MENU`, dispatcher `create_from_payload`
   memanggil `repo.get_bank_account(account_no, None)` (tanpa scope) dan `delete_from_payload` hanya mempercayai
   `batch_id` — saat itu revisi payload akan menjadi lintas-cabang. Tambahkan guard submit/`update_and_submit` yang
   memanggil ulang validasi scope (`_bank_or_404` / `get_batch_by_id` dengan `scope_branch`) sebelum mendaftarkan.
2. **`authorizeduser` = maker (`commit.py` INSERT `batchupload`) — bukan temuan keamanan.**
   Sama dengan `zis_multi_bank/commit.py:217-219` (parity legacy). Larangan maker = checker ditegakkan di
   `start_approve` (`submitted_by == authorizer_id` → 403, dalam transaksi `FOR UPDATE`); approver sebenarnya tercatat
   di approval log. Hanya atribusi kolom yang kurang presisi.

## Diperiksa, tidak ada temuan

- **A1/A2/A6** — semua 7 route BFF punya `require_menu` dengan action sesuai efek (`view` untuk parse = preview tanpa
  simpan; `tambah` submit; `hapus` DELETE; `detail` by-id).
- **A3/A11** — `branch_code` posting = `primary_branch` session (403 bila kosong, tanpa fallback `'001'`); list/banks/defaults/
  detail/delete semua meneruskan `branch_scope(request)`; rekening divalidasi milik cabang user di `_bank_or_404`
  (`add_branch_filter` pada `fa.branchcode`); dropdown bank ikut di-scope.
- **A4/B3 (IDOR)** — detail & delete by-id: `get_batch_by_id(..., scope_branch)` (`b.branchcode`, `batchuploadtype='B'`);
  batch cabang lain / tipe 'M' → 404.
- **A5** — `user_id`/`branch_code`/`scope_branch` dari session; body client distrip (`_STRIP_BODY_KEYS`); `parse` hanya
  meneruskan `account_no` sebagai form field, cabang/scope lewat query bentukan BFF (form `branch_code`/`scope_branch`
  di api-python hanya terjangkau dari BFF internal, `X-Internal-Token`).
- **A7/A9/A12** — URL internal tetap; `account_no` di-`quote(safe="")`, `batch_id` bertipe int.
- **A8** — `read_upload(allowed_ext)` + api-python: batas 10 MB streaming, magic bytes xls/xlsx, `validate_office_content`
  (zip-bomb/macro/entries), batas baris mentah 20.000 & data 5.000, xlrd/openpyxl read-only `data_only`, `keep_links=False`;
  CSV: tolak NUL, decode utf-8-sig/cp1252/latin-1; nama file di-basename + batas 400.
- **B1/B2** — seluruh nilai user lewat `$n`; f-string hanya memuat konstanta (`ENTITY_DELETE`, indeks `$n`);
  tidak ada ORDER BY dinamis; `search` di-bind (`ILIKE $n`, panjang ≤ 100).
- **B6/B9/B12** — posting hanya via `otorisasi.save_and_submit`; limit memakai `_sum_zis_non_routine_amount`
  (Σ `rows[*].amount`, fail-closed untuk ≤0/NaN/inf/bool/non-numerik); `total_amount`/`is_valid`/donor client diabaikan
  dan dihitung ulang dari DB; delete tidak punya kode limit → selalu PENDING.
- **B7/B8/B13** — approve atomik `FOR UPDATE` + transisi `WHERE status='PENDING'`; maker≠checker; dispatcher lewat
  `claim_dispatch`/`dispatch_started_at`; sweeper PROCESSING tidak diubah.
- **Double posting** — dispatcher upload: `pg_advisory_xact_lock` per rekening + re-cek duplikat (`get_existing_keys`
  termasuk batch 'M') + re-cek periode semua tanggal, semua dalam satu transaksi; dua submission identik → approve kedua
  gagal "sudah pernah di upload" → PENDING + `dispatch_error` (aman). Pengajuan hapus ganda: cek pending di service +
  `FOR UPDATE NOWAIT` + cek batch masih ada.
- **B14/B15** — rollback: filter `batchuploadtype='B'` + `transactioncode='SDULBA'`, wajib `authstatus='A'`, periode semua
  tanggal (jurnal/actualdate/item) dicek di service dan ulang di dispatcher, satu `conn.transaction()`, `NOWAIT` pada donor
  total & financialaccount. Hapus keras jurnal mengikuti pola persetujuan `zis_multi_bank_delete`/`hc_zis_delete`
  (parity legacy, lewat maker-checker + guard periode) — bukan perubahan baru.
- **Precheck Tutup Buku** — `zis_non_routine_upload/delete` terdaftar di `POSTING_ENTITY_DATE`.
- **B4/B5/F7** — error ke client lewat `safe_error`; `require_actor` (tanpa fallback `SYSTEM`); `dispatch_error` pakai `safe_error`.
- **B10/B16** — tidak ada subprocess/eval/pickle; fitur tidak mengekspor xlsx (CSV/formula injection tidak ada permukaan serangan).
- **D1/D2/D4** — renderer `ZisNonRoutinePayload.vue` dan view upload memakai `{{ }}` saja; tanpa `v-html`/`innerHTML`; semua
  HTTP via `shared/api/client.ts` ke BFF.
- **E1/E2** — seed SQL tanpa secret; target dev tertulis eksplisit; 3-way konsistensi menu key (seed ↔ menu-keys.ts ↔ routes).
- **F1–F5, F9** — tidak ada `logger.*`/`print`/`console.*` baru pada modul; payload submission hanya baris transaksi
  (tanpa NIK/no. HP); `dispatch_error` tidak memuat isi baris.
- **F6** — response list/detail hanya field batch/item yang dibutuhkan UI (tanpa `SELECT *`).

==== END SECURITY REVIEW ====
