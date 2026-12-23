-- 99_rollback.sql — Membatalkan migrasi legacy → isf-app (portal WAKAF)
-- ⚠️ Menghapus schema dwh BESERTA ISINYA. Hanya untuk membatalkan migrasi sebelum
--    go-live / setelah uji coba. Backup dulu.
-- Kolom audit budgetowner TIDAK di-drop secara default (aditif, tidak mengganggu legacy).

BEGIN;

DROP SCHEMA IF EXISTS dwh CASCADE;

-- OPSIONAL — kembalikan tabel legacy ke struktur asli:
-- ALTER TABLE transaction.budgetowner DROP COLUMN IF EXISTS tglubah,
--                                     DROP COLUMN IF EXISTS userpengubah,
--                                     DROP COLUMN IF EXISTS terminalubah;

DROP INDEX IF EXISTS transaction.idx_accounttransactionitem_accountno;  -- index tambahan (murah, aman di-drop)

COMMIT;
