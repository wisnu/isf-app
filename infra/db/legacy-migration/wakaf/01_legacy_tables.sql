-- 01_legacy_tables.sql — Perubahan aditif pada tabel legacy yang dibutuhkan isf-app (portal WAKAF)
-- Hasil diff katalog mziss_wakaf_origin (legacy) vs mziss_wakaf (isf-app), 2026-11-18.
-- Jauh lebih kecil dari zakat: portal wakaf belum memakai otorisasi, upload penghimpunan,
-- maupun kolom donorgroup/jenis_limit/namafile. Aditif, idempotent, PostgreSQL 12+.

-- ── transaction.budgetowner ── (asal: transaction/011_budgetowner_audit_cols.sql)
-- Dipakai modul finance/master/parameter (Pemilik Anggaran): SELECT + INSERT/UPDATE kolom audit.
ALTER TABLE transaction.budgetowner
  ADD COLUMN IF NOT EXISTS tglubah      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  ADD COLUMN IF NOT EXISTS userpengubah VARCHAR(30),
  ADD COLUMN IF NOT EXISTS terminalubah VARCHAR(30);

-- ── transaction.accounttransactionitem ── (asal: transaction/019_accounttransactionitem_accountno_index.sql)
-- Legacy hanya punya PK; isf-app membaca mutasi per rekening (Inquiry Uang Muka/Piutang, saldo awal).
-- Tanpa CONCURRENTLY karena runner menjalankan 00–05 dalam satu transaksi (saat cut-over, ±beberapa detik).
CREATE INDEX IF NOT EXISTS idx_accounttransactionitem_accountno
    ON transaction.accounttransactionitem (accountno);
