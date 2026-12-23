-- [CASH-ADVANCE] UNIQUE index transaction.transaction (transactionid) — portal ZAKAT.
-- Dasar (2026-12-23): di mziss_laz / mziss_laz_dev tabel transaction (±275 rb baris) TIDAK punya PK
-- maupun index pada transactionid (hanya idx_transaction_actualdate), sehingga setiap join
-- `t.transactionid = ti.transactionid` jadi seq scan seluruh tabel. Wakaf sudah punya transaction_pkey.
-- Dicek sebelum dibuat: 0 transactionid ganda, 0 NULL. UNIQUE sekaligus menjaga integritas
-- (INSERT dengan transactionid ganda — termasuk dari aplikasi legacy — akan ditolak).
--
-- PRODUKSI: di luar transaksi (CONCURRENTLY). Bila gagal (mis. ada duplikat baru), index tertinggal
-- INVALID: DROP INDEX CONCURRENTLY IF EXISTS transaction.uq_transaction_transactionid; perbaiki, ulangi.
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_transaction_transactionid
    ON transaction.transaction (transactionid);
