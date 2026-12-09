-- [TUTUP-BUKU] Index pendukung Tutup Buku / BackDate / precheck (OPSIONAL — dianjurkan; belum diapply).
-- Dasar (dev 2026-12-09): journal, journalitem, dailybalance, accountingday, accountinstance hanya punya PK.
-- Agregasi jurnal 1 bulan ≈ 150 ms tanpa index; index mempercepat precheck rentang panjang, guard
-- `dailybalance.datevalue >= hari aktif`, snapshot max(datevalue) per instance, dan fallback TB/Neraca.
-- Semua IF NOT EXISTS (idempoten). PRODUKSI: jalankan tiap statement sebagai
--   CREATE INDEX CONCURRENTLY IF NOT EXISTS ...   (di luar transaksi; pola 014_fund_reports_indexes.sql)
-- agar tidak mengunci tabel jurnal saat jam kerja.

-- Rentang tanggal jurnal (S2, precheck JOURNAL_*, TXN_WITHOUT_JOURNAL subquery)
CREATE INDEX IF NOT EXISTS idx_journal_journal_date
    ON transaction.journal (journal_date);

-- Snapshot accountinstance: max(datevalue) per instance (S5 / D3) + report-api
CREATE INDEX IF NOT EXISTS idx_dailybalance_instance_date
    ON transaction.dailybalance (accountinstance_id, datevalue);

-- Guard S0c / DAILYBALANCE_EXISTS / S3 / S4 / D5 (rentang datevalue)
CREATE INDEX IF NOT EXISTS idx_dailybalance_datevalue
    ON transaction.dailybalance (datevalue);

-- Lookup kalender per tanggal & hari aktif
CREATE INDEX IF NOT EXISTS idx_accountingday_datevalue
    ON transaction.accountingday (datevalue);
CREATE INDEX IF NOT EXISTS idx_accountingday_periode_status
    ON transaction.accountingday (periode_status);

-- Item per instance (precheck ITEM_*, TB/Neraca fallback jurnal)
CREATE INDEX IF NOT EXISTS idx_journalitem_accountinstance_id
    ON transaction.journalitem (accountinstance_id);

-- Transaksi per tanggal (TXN_WITHOUT_JOURNAL) — sudah ada di 014 / dev (idx_transaction_actualdate); diulang aman.
CREATE INDEX IF NOT EXISTS idx_transaction_actualdate
    ON transaction.transaction (actualdate);
