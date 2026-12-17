==== SECURITY REVIEW ====

LINGKUP:  diff `98757145..dev` (merge P1–P5) — fitur `2026-12-09-001-tutup-buku-backdate`
PORTAL:   zakat (kode wakaf tidak terpengaruh; fitur tidak punya cermin wakaf)
TANGGAL:  2026-12-10
HASIL:    PASS — 0 HIGH, 0 MEDIUM (confidence ≥ 8)

Metode: baca jalur lengkap BFF → api-python → SQL, plus report-api, UI, seed, dan infra.
Tidak ada file selain laporan ini yang diubah; tidak ada test/service dijalankan; tidak ada query DB.

(Tidak ada temuan HIGH/MEDIUM yang lolos filter confidence ≥ 8.)

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────

1. Maker-checker (B6, B7, B9, B12, B13, B17)
   - Semua jalur tulis ke `accounting_close_day`/`accounting_backdate` ditutup di BFF
     (`bff-api/app/modules/finance/monitoring.py`):
     * `POST /submission/` dan `PUT /submission/{id}` → `_DIRECT_BLOCKED` (400) karena `_GLOBAL_ONLY_ENTITIES` ikut masuk.
     * `POST /save-and-submit/` dan `PUT /save-and-submit/{id}` → `_check_dynamic_menu` (sub-key `finance.closing.close_day|backdate`;
       `payload.action` tak dikenal → aksi `edit`, fail-closed) + `_enforce_global_only`.
     * `POST /submission/{id}/submit` → butuh aksi `tambah` (tidak diberikan ke SPVACC di seed) + `_enforce_global_only`.
       Jalur DRAFT sendiri tidak bisa dibuat, dan api-python tetap menjalankan guard pada submit.
     * `DELETE /submission/{id}` butuh `hapus` (tidak ada di seed).
   - api-python: entity ada di `_HOLD_GUARD_PROVIDERS` → `HOLD_GUARDED_ENTITIES` → tidak pernah bypass limit, tidak ada
     `ENTITY_TRANSACTION_CODE`; selalu PENDING (`_decide_and_finalize`). Guard memanggil `canonical_*_payload` yang
     `payload.clear()` lalu menstempel `run_token` (uuid4) + `summary` → klien tidak bisa menyuntik `run_token`/`summary`.
   - Approver: `_ENTITY_APPROVER_MENU` → `finance.approval.closing` (hanya ADM di seed). `_decision_scope` memasukkan entity ini ke
     `deny_entity_type` untuk SPVACC dan non-pemegang; ditegakkan di `start_approve`/`reject`/bulk di dalam transaksi
     `FOR UPDATE` (`_assert_may_decide`). `approver ≠ maker` ditegakkan `_norm_user(submitted_by)` sebelum transisi status.
     Transisi `PENDING→PROCESSING` atomik (`WHERE status=...`), `claim_dispatch` sekali-seumur → approve ganda hanya meloloskan satu.
   - Detail/daftar disembunyikan dari non-pemegang lewat `_hidden_entity_types`.
   - Hold bersama (`_hold_id` + `pg_advisory_xact_lock('acc_close:submit')`) tetap dipegang selama `yield`
     (insert submission berjalan di dalam konteks guard) → dua pengajuan bersamaan tidak lolos.
   - Peran ganda ADM+SPVACC (dev) dapat membuat dan menyetujui pengajuan *orang lain*; ini keputusan spesifikasi (U4), bukan celah.

2. Saklar `ACCOUNTING_CLOSE_ENABLED` (U2)
   - Dihormati di: guard close/backdate (`_require_enabled` sebelum kanonisasi), awal dispatcher, `_prepare_close_run`,
     tiap chunk (`_close_one_chunk`), dan transaksi BackDate. Dibaca saat dipanggil (`settings`), default `false`
     di `config.py` dan di `docker-compose.zakat.yml` (`${ACCOUNTING_CLOSE_ENABLED_ZAKAT:-false}`); tidak diturunkan dari `APP_ENV`.
   - Endpoint `status`/`precheck`/`pending` read-only dan tetap jalan (sesuai spesifikasi).

3. Double posting `dailybalance` (B8, B15)
   - Tiap chunk = satu transaksi: kunci exclusive `K` → `FOR UPDATE` hari aktif (harus = `c_start`) → guard
     `dailybalance.datevalue >= c_start` (S0c) → precheck penuh → S1–S6 → update progres `accounting_close_run`.
     Chunk yang gagal rollback sendiri; chunk lama tetap valid.
   - Race antar chunk/approve ganda: `claim_dispatch` + `run_token` UNIQUE + S0b/S0c. Run kedua yang menyusul gagal aman
     ("Hari aktif … tidak sesuai awal chunk"), tidak menulis ganda.
   - Retry setelah gagal sebagian: resume rule (`active == expected` atau `active == hari kerja setelah last_done_date`),
     `run_token` harus cocok dengan `action`/`process_date` run. Perubahan kalender di antara chunk → mismatch → gagal aman.
   - Posting jurnal vs chunk: semua 14 jalur `write_journal` + 5 jalur hapus/ubah jurnal (zis_multi_bank delete,
     hc_zis delete/update_date, receivable cancel, transaction_history delete/repost) memanggil `assert_posting_date_open`
     (kunci shared) di dalam `conn.transaction()` yang sama dengan penulisan (diverifikasi satu per satu; receivable lewat
     `service.py:553`). Tidak ada `INSERT/UPDATE/DELETE` jurnal di luar `journal_writer.py` dan jalur yang tercantum
     (grep seluruh `api-python/app`). `accounting_day_update` juga mengambil kunci shared.
   - Tanggal jurnal = tanggal yang diperiksa pada semua jalur (receivable: `batch_date` dicari `CAST(batchdate AS DATE)=actual_date`,
     jadi identik; zis_multi_bank: `periods[trx_date]`).
   - Tidak ada ruang deadlock: chunk meminta kunci `K` sebelum mengambil row lock apa pun.

4. Jalur posting P1 (`app/shared/accounting/*`) (B1, B2, B5, B14, B15)
   - Semua SQL berparameter (`$n`); f-string hanya untuk pesan error, nama tabel konstan (`RUN_TABLE`), konstanta `_JOURNAL_RANGE`/`cond`
     di precheck, dan `LIMIT {SAMPLE_LIMIT}` (konstanta).
   - Tanggal dari klien dinormalisasi `to_posting_date` (`fromisoformat(...[:10])`) → `date` murni; `assert_posting_date_open`
     menolak `datetime`/non-`date` (TypeError); journal_date diikat `posting_datetime` (00:00).
   - Cek periode: tanggal tidak ada di kalender, status ∉ {A,O}, atau `< hari aktif` ditolak. Posting hasil approve otorisasi,
     batch upload (`approve_batch_background` per item), dan dispatcher GA depresiasi semuanya melewati guard yang sama.
   - Hapus jurnal: tanggal jurnal yang akan dihapus dicek *sebelum* penghapusan.

5. report-api (A11, B1, F8)
   - Semua tanggal/cabang diikat sebagai `$n`; f-string hanya merakit nomor placeholder dan klausul konstan.
     `ai.branch_code = $n` dipertahankan di TB, Neraca, Arus Kas/Perubahan Dana (`_balancesum_balance`), dan `_gl_opening`.
   - Tidak ada kolom/endpoint/kebocoran lintas cabang baru; `_last_closed_date` hanya membaca kalender (global).

6. BFF (A1, A3, A5, A6, A10, F4)
   - Semua route `closing.py` memakai `require_menu`; POST juga `require_global_submit`. Body `extra="forbid"`, whitelist field,
     validasi ISO, panjang catatan/alasan. `user_id` dari `session_user_id`, `branch_code` dari `resolve_branch`
     (informasional). Tidak ada perubahan CSRF/CORS.
   - Audit hanya `menu_key`, `entity_type`, `submission_id`, `process_date` (tanpa `notes`/`reason`).

7. UI (D1, D2, D3, D9)
   - Tidak ada `v-html`/`innerHTML`/`console.*`/`localStorage` di `views/closing/*` maupun `ClosingPayload.vue`;
     payload dirender lewat `{{ }}` (auto-escape). Tanggal lewat `dmy()`.

8. Infra/DB/Log (E1, E3, F1–F5)
   - Tidak ada secret baru. `015` (CREATE IF NOT EXISTS), `016` (index), `017` (backfill manual, idempoten, ber-dry-run) aman.
     Seed menu hanya ke `isf_auth_zakat_dev`. Log hanya `run.id`, rentang, jumlah baris; `dispatch_error`/`error` lewat `safe_error`.
     `testing/api-e2e/e2e-closing.sh` memberikan password lewat env (tidak di argv/echo).

── CATATAN NON-SECURITY / HARDENING (confidence < 8 atau di luar kriteria) ──

N1. Resume setelah gagal sebagian butuh approver *berbeda*. Setelah dispatcher gagal, submission kembali `PENDING`, tetapi
    `has_approved_in_current_round_tx` memblokir ADM yang sama (403 "sudah menyetujui level sebelumnya"). Bila hanya ada satu ADM,
    satu-satunya jalan: tolak → maker ajukan ulang (run_token baru; berjalan benar karena resume memakai hari aktif kini).
    Aman, tetapi bertentangan dengan teks spesifikasi "approve ulang = lanjut"; dokumentasikan di runbook.

N2. `status`/`precheck` bersifat global (sesuai keputusan spesifikasi). Sampel precheck memuat `transaction_id`, `transaction_no`,
    `journal_no`, `branch_code`, tanggal untuk *semua* cabang. SPVACC cabang tunggal (mis. QUDRAT cabang 002, yang boleh *melihat*
    halaman walau tidak boleh mengajukan) dapat melihat metadata tersebut (tanpa nama/nominal). Dampak rendah; bila ingin ketat,
    batasi GET `/status|/precheck|/pending` dengan `_can_submit_global` (atau saring `samples` dengan `branch_scope`).

N3. BackDate tidak punya batas bawah (`Back Date Limit=365` sengaja tidak diterapkan; keputusan spesifikasi). Pengguna dapat
    mengajukan BackDate ke tahun-tahun lama dan menghapus puluhan ribu baris `dailybalance`. Dikendalikan oleh approver
    (ringkasan `dailybalance_rows_deleted` + alasan wajib) dan dapat dibangun ulang dari jurnal lewat Tutup Buku; pertimbangkan
    peringatan/ambang di UI approver.

N4. Saklar darurat `ACCOUNTING_PERIOD_CHECK_ENABLED=false` mematikan seluruh perlindungan periode (hanya kunci `K` yang tersisa)
    dan membuat kolom periode jurnal NULL. Bila dikombinasikan dengan `ACCOUNTING_CLOSE_ENABLED=true`, jurnal bisa masuk ke
    hari tertutup dan `dailybalance` basi diam-diam. Env = trusted, jadi bukan temuan; sarankan guard/dispatcher Tutup Buku
    menolak jalan bila `accounting_period_check_enabled` = false.

N5. `_prepare_close_run` berada di luar `try` yang memanggil `_mark_run_failed`; kegagalan di tahap persiapan (mis.
    `ActiveDateChangedError` saat resume) membiarkan baris run berstatus `RUNNING` (kosmetik di tabel Riwayat).

N6. Heartbeat submission hanya per chunk. Satu chunk > 15 menit membuat sweeper menandai `PERLU_CEK_MANUAL` padahal masih jalan;
    runbook (b) (`dispatch_started_at=NULL`) pada kondisi itu aman karena S0b/S0c + kunci `K`, tetapi sebaiknya runbook menyebut
    "pastikan tidak ada proses api-python yang masih menjalankan chunk" sebelum membuka klaim.

N7. Registry `POSTING_ENTITY_DATE` (precheck `PENDING_POSTING_SUBMISSION`) hanya mengenali entity yang terdaftar; entity posting baru
    yang lupa didaftarkan tidak akan memblokir Tutup Buku. Integritas tetap dijaga cek periode + kunci `K` (dispatcher akan ditolak),
    jadi hanya masalah alur kerja. Tambahkan catatan di panduan "menambah entity posting".

N8. Pra-ada (bukan dari diff ini): `hc_zis.create_from_payload` memproses item per transaksi (sebagian item bisa tercommit bila item
    lain gagal periode), dan `delete_from_payload` membaca `trx_ids` di luar transaksi sebelum cek periode.

N9. Catatan wakaf: tidak ada cermin; `ACCOUNTING_CLOSE_ENABLED` dan modul closing hanya ada di zakat — sesuai lingkup.

==== END SECURITY REVIEW ====
