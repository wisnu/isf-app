-- [CASH-ADVANCE] Index mutasi per rekening pada transaction.accounttransactionitem.
-- Dasar (2026-12-23): tabel ±2,2 jt baris (zakat) / ±1,8 jt (wakaf) hanya punya PK, sehingga setiap
-- riwayat rekening (Inquiry Uang Muka, Piutang, saldo awal) melakukan seq scan seluruh tabel
-- (±1–2 detik per buka halaman). Dengan index ini lookup `WHERE accountno = $1` jadi index scan.
-- Portal-neutral (zakat + wakaf). Idempoten.
--
-- PRODUKSI: jalankan di luar transaksi (psql tanpa -1 / tanpa BEGIN) agar tabel tidak terkunci
-- untuk INSERT selama index dibangun. Bila CONCURRENTLY gagal di tengah, index tertinggal INVALID:
--   DROP INDEX CONCURRENTLY IF EXISTS transaction.idx_accounttransactionitem_accountno;  lalu ulangi.
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_accounttransactionitem_accountno
    ON transaction.accounttransactionitem (accountno);
