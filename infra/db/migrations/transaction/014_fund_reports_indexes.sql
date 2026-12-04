-- [FUND-REPORT] Index pendukung 8 laporan penghimpunan (OPSIONAL — belum diapply; user menerapkan setelah review).
-- Dasar: EXPLAIN pada mziss_laz_dev — B3 (1 bulan) ~2,6 dtk dgn Seq Scan transaction & transactionitem; tabel
-- transaction.transaction / transactionitem tidak punya index selain (transactionitem) pkey.
-- Gunakan CONCURRENTLY di produksi (tidak boleh di dalam transaksi). Semua IF NOT EXISTS (idempoten).

-- Filter rentang tanggal laporan (B2, B3, B4, B8): actualdate
CREATE INDEX IF NOT EXISTS idx_transaction_actualdate
    ON transaction.transaction (actualdate);

-- Join transaksi → item
CREATE INDEX IF NOT EXISTS idx_transactionitem_transactionid
    ON transaction.transactionitem (transactionid);

-- Penghimpunan per donor (accounttitype 'D'); partial agar kecil
CREATE INDEX IF NOT EXISTS idx_accounttransactionitem_donorid_d
    ON transaction.accounttransactionitem (donorid)
 WHERE accounttitype = 'D';

-- Komitmen donor (pivot v_hc_passed_report)
CREATE INDEX IF NOT EXISTS idx_donorcommitment_donorid_accountno
    ON fund.donorcommitment (donorid, accountno);

-- HC: humancapitalbatchitem(batchid) & humancapitalbatch(transactiondate) SUDAH ada di dev
-- (idx_humancapitalbatchitem_batchid, idx_humancapitalbatch_transactiondate).
