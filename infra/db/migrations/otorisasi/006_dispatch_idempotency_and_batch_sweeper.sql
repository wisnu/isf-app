-- APPLY TO: mziss_laz, mziss_wakaf (idempoten — aman dijalankan ulang)
-- MIGRATION: Idempotency dispatcher otorisasi (S14) + pelacakan batch upload 'Q' (S15)
--
-- S14 — otorisasi.submission
--   dispatch_started_at : diisi secara atomik (UPDATE bersyarat) TEPAT sebelum dispatcher
--                         dipanggil. Bila terisi tetapi dispatched_at kosong, hasil posting
--                         TIDAK DIKETAHUI (proses mati / DB putus setelah dispatcher mulai):
--                         sweeper tidak pernah me-reset ke PENDING dan execute_dispatch tidak
--                         pernah menjalankan ulang → perlu pemeriksaan manual.
--   dispatched_at       : diisi segera setelah dispatcher sukses (bersama finalisasi
--                         AUTHORIZED, atau penanda DISPATCHED_OK bila finalisasi gagal).
--                         Terisi → submission tidak akan pernah didispatch ulang.
--   Dispatcher memakai pool/transaksinya sendiri (14 modul di luar otorisasi), sehingga
--   penanda tidak bisa ditulis dalam transaksi posting yang sama; desain "klaim sebelum
--   dispatch" di atas adalah fail-closed: kegagalan apa pun berakhir di cek manual,
--   bukan posting ganda.
--
--   Recovery manual (submission PROCESSING dengan dispatch_error 'PERLU_CEK_MANUAL...'):
--     * transaksi SUDAH tercatat → UPDATE otorisasi.submission
--                                   SET dispatched_at = NOW(), result_entity_id = <id>
--                                   WHERE id = <id>;          -- sweeper → AUTHORIZED
--     * transaksi BELUM tercatat → UPDATE otorisasi.submission
--                                   SET dispatch_started_at = NULL
--                                   WHERE id = <id>;          -- sweeper → PENDING
--
-- S15 — otorisasi.batch_processing (pelacak transaction.batchupload yang sedang 'Q')
--   Tabel legacy transaction.batchupload tidak punya timestamp klaim dan tidak diubah.
--   started_at   : saat batch diklaim P/F → Q.
--   heartbeat_at : diperbarui setiap item batch selesai di-commit. Sweeper hanya
--                  menandai 'F' bila heartbeat lebih tua dari N menit (batch yang masih
--                  berjalan terus memperbarui heartbeat sehingga tidak terganggu).
--   error        : pesan kegagalan terakhir (sweeper / background task).
--
-- ROLLBACK:
-- DROP TABLE IF EXISTS otorisasi.batch_processing;
-- ALTER TABLE otorisasi.submission DROP COLUMN IF EXISTS dispatched_at;
-- ALTER TABLE otorisasi.submission DROP COLUMN IF EXISTS dispatch_started_at;

ALTER TABLE otorisasi.submission
    ADD COLUMN IF NOT EXISTS dispatch_started_at TIMESTAMPTZ;

ALTER TABLE otorisasi.submission
    ADD COLUMN IF NOT EXISTS dispatched_at TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS otorisasi.batch_processing (
    batchid      INTEGER      PRIMARY KEY,
    started_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    heartbeat_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    error        VARCHAR(500)
);
