-- Migration: personalia/002_inventorystock_integrity.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dibuat: 2026-12-06 — Grup 3 Inventaris ATK (generalaffair)
--
-- Urutan apply:
--   1. (opsional) cek pra-syarat, lihat query di bawah.
--   2. psql -U transaction -d mziss_laz_dev -f 002_inventorystock_integrity.sql
--   3. Setelah lolos di dev, ulangi untuk mziss_laz (produksi) — hanya atas persetujuan.
--   Dwh view (dwh/v_ga_atk_*.sql) tidak bergantung pada migration ini; boleh diapply kapan saja.
--
-- Pra-syarat (harus 0 baris, jika tidak migration ABORT dengan RAISE):
--   SELECT invid, branchcode, COUNT(*) FROM personalia.inventorystock
--    WHERE branchcode IS NOT NULL GROUP BY 1,2 HAVING COUNT(*) > 1;
--
-- Idempoten: aman dijalankan ulang (DO $$ ... IF NOT EXISTS).
--
-- Rollback (manual):
--   DROP INDEX IF EXISTS personalia.idx_transactionitem_transactionid;
--   DROP INDEX IF EXISTS personalia.idx_transaction_type_branch_date;
--   ALTER TABLE personalia.inventorystock DROP CONSTRAINT IF EXISTS uq_inventorystock_invid_branchcode;
--   ALTER TABLE personalia.inventorystock ALTER COLUMN branchcode DROP NOT NULL;
--   (baris stok yatim yang sudah dihapus tidak dapat dipulihkan — qty=0, tanpa referensi.)

DO $$
BEGIN
  -- 1. Hapus stok yatim (bug legacy Branch_Code): branchcode NULL, qty 0, tak direferensikan.
  DELETE FROM personalia.inventorystock s
   WHERE s.branchcode IS NULL
     AND COALESCE(s.qty, 0) = 0
     AND NOT EXISTS (
       SELECT 1 FROM personalia.inventorytransactionitem iti
        WHERE iti.invstockid = s.invstockid
     );

  -- 2. Guard: tidak boleh ada NULL branchcode tersisa.
  IF EXISTS (SELECT 1 FROM personalia.inventorystock WHERE branchcode IS NULL) THEN
    RAISE EXCEPTION 'inventorystock masih memiliki branchcode NULL (qty<>0 atau direferensikan); bersihkan manual dulu';
  END IF;

  -- 3. Guard: tidak boleh ada duplikat (invid, branchcode).
  IF EXISTS (
    SELECT 1 FROM personalia.inventorystock
     GROUP BY invid, branchcode HAVING COUNT(*) > 1
  ) THEN
    RAISE EXCEPTION 'inventorystock memiliki duplikat (invid, branchcode); gabungkan manual dulu';
  END IF;

  -- 4. NOT NULL branchcode (ALTER ... SET NOT NULL idempoten).
  ALTER TABLE personalia.inventorystock ALTER COLUMN branchcode SET NOT NULL;

  -- 5. UNIQUE (invid, branchcode).
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
     WHERE conname = 'uq_inventorystock_invid_branchcode'
       AND conrelid = 'personalia.inventorystock'::regclass
  ) THEN
    ALTER TABLE personalia.inventorystock
      ADD CONSTRAINT uq_inventorystock_invid_branchcode UNIQUE (invid, branchcode);
  END IF;
END
$$;

-- Index laporan
CREATE INDEX IF NOT EXISTS idx_transaction_type_branch_date
  ON personalia.transaction (transactiontype, branchcode, transactiondate);

CREATE INDEX IF NOT EXISTS idx_transactionitem_transactionid
  ON personalia.transactionitem (transactionid);
