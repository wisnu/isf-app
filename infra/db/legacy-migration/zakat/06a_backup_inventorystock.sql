-- 06a_backup_inventorystock.sql — sebelum personalia/002, yang MENGHAPUS stok ATK yatim tanpa cadangan.
-- Predikat harus sama dengan DELETE di personalia/002_inventorystock_integrity.sql. Aman diulang.
CREATE TABLE IF NOT EXISTS personalia.zz_bak_legacymig_inventorystock AS
  SELECT * FROM personalia.inventorystock WITH NO DATA;

DO $$
DECLARE v_total int; v_del int; v_bak int;
BEGIN
  SELECT count(*) INTO v_total FROM personalia.inventorystock;
  SELECT count(*) INTO v_del FROM personalia.inventorystock s
   WHERE s.branchcode IS NULL AND COALESCE(s.qty, 0) = 0
     AND NOT EXISTS (SELECT 1 FROM personalia.inventorytransactionitem i WHERE i.invstockid = s.invstockid);
  INSERT INTO personalia.zz_bak_legacymig_inventorystock
  SELECT s.* FROM personalia.inventorystock s
   WHERE s.branchcode IS NULL AND COALESCE(s.qty, 0) = 0
     AND NOT EXISTS (SELECT 1 FROM personalia.inventorytransactionitem i WHERE i.invstockid = s.invstockid)
     AND NOT EXISTS (SELECT 1 FROM personalia.zz_bak_legacymig_inventorystock b WHERE b.invstockid = s.invstockid);
  GET DIAGNOSTICS v_bak = ROW_COUNT;
  RAISE NOTICE 'HAPUS personalia/002: inventorystock % dari % baris (cabang NULL, qty 0, tidak dirujuk); dicadangkan baru % → personalia.zz_bak_legacymig_inventorystock',
    v_del, v_total, v_bak;
END $$;
