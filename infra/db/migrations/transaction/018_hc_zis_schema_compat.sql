-- Migration: 018_hc_zis_schema_compat.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev). JANGAN apply ke wakaf.
-- Issue #1: skema legacy transaction.humancapitalbatch/-item tidak cocok dengan
--   apps_zakat/api-python/.../upload/hc_zis/commit.py (012 = CREATE TABLE IF NOT EXISTS -> no-op
--   karena tabel legacy sudah ada).
--
-- Isi (idempoten, aditif, TIDAK mengubah tipe/menghapus kolom/mengubah data):
--   humancapitalbatch     : + branchcode, grandtotal, totalrecord ; DEFAULT nextval utk batchid
--   humancapitalbatchitem : + datano, totalamount, isprocessed, organizationalunit ;
--                           DEFAULT nextval utk batchitemid
--   (humancapitalpassedreport: kode hanya DELETE ... WHERE batchid -> tidak perlu perubahan;
--    DWH v_hc_passed_report tidak diubah.)
-- Sequence legacy `transaction.seq_humancapitalbatch` & `seq_humancapitalbatchitem` sudah ada
-- (dev: sinkron dengan MAX). Dipakai ulang agar legacy (yang memanggil nextval eksplisit) dan
-- kode baru berbagi satu sumber ID -> tidak bentrok. Bila belum ada, dibuat; lalu di-setval ke MAX.
-- Catatan: legacy menyimpan kolom `organizationunit`; kode baru memakai `organizationalunit`
--   -> kolom baru ditambahkan, kolom lama dibiarkan.
--
-- APPLY (manual, setelah user setuju; di-backup dulu di prod):
--   psql "$DATABASE_URL_ZAKAT_DEV" -v ON_ERROR_STOP=1 -1 -f infra/db/migrations/transaction/018_hc_zis_schema_compat.sql
--   (dev = mziss_laz_dev dulu; prod mziss_laz hanya setelah uji upload HC di dev lolos)
--
-- ROLLBACK (aman selama belum ada data baru di kolom tsb; kolom baru hanya diisi kode baru):
--   ALTER TABLE transaction.humancapitalbatch     ALTER COLUMN batchid     DROP DEFAULT;
--   ALTER TABLE transaction.humancapitalbatchitem ALTER COLUMN batchitemid DROP DEFAULT;
--   ALTER TABLE transaction.humancapitalbatch
--     DROP COLUMN IF EXISTS branchcode, DROP COLUMN IF EXISTS grandtotal, DROP COLUMN IF EXISTS totalrecord;
--   ALTER TABLE transaction.humancapitalbatchitem
--     DROP COLUMN IF EXISTS datano, DROP COLUMN IF EXISTS totalamount,
--     DROP COLUMN IF EXISTS isprocessed, DROP COLUMN IF EXISTS organizationalunit;
--   (sequence legacy jangan di-DROP)
--
-- VERIFIKASI sesudah apply: lihat daftar di AGENT-REPORT.md / query di bagian akhir file ini.

-- 1) Kolom header batch -------------------------------------------------------
ALTER TABLE transaction.humancapitalbatch
  ADD COLUMN IF NOT EXISTS branchcode  VARCHAR(20),
  ADD COLUMN IF NOT EXISTS grandtotal  NUMERIC(20, 4) DEFAULT 0,
  ADD COLUMN IF NOT EXISTS totalrecord INTEGER        DEFAULT 0;

-- 2) Kolom item batch ----------------------------------------------------------
ALTER TABLE transaction.humancapitalbatchitem
  ADD COLUMN IF NOT EXISTS datano             INTEGER,
  ADD COLUMN IF NOT EXISTS totalamount        NUMERIC(20, 4) DEFAULT 0,
  ADD COLUMN IF NOT EXISTS isprocessed        VARCHAR(1)     DEFAULT 'N',
  ADD COLUMN IF NOT EXISTS organizationalunit VARCHAR(200);

-- 3) Sequence + DEFAULT utk PK (batchid, batchitemid) -------------------------
CREATE SEQUENCE IF NOT EXISTS transaction.seq_humancapitalbatch;
CREATE SEQUENCE IF NOT EXISTS transaction.seq_humancapitalbatchitem;

DO $$
DECLARE
  mx BIGINT;
  cur BIGINT;
  called BOOLEAN;
BEGIN
  -- header: setval minimal ke MAX(batchid) (tidak pernah memundurkan sequence)
  SELECT COALESCE(MAX(batchid), 0) INTO mx FROM transaction.humancapitalbatch;
  SELECT last_value, is_called INTO cur, called FROM transaction.seq_humancapitalbatch;
  IF mx > 0 AND (NOT called OR mx > cur) THEN
    PERFORM setval('transaction.seq_humancapitalbatch', mx, TRUE);
  END IF;

  -- item
  SELECT COALESCE(MAX(batchitemid), 0) INTO mx FROM transaction.humancapitalbatchitem;
  SELECT last_value, is_called INTO cur, called FROM transaction.seq_humancapitalbatchitem;
  IF mx > 0 AND (NOT called OR mx > cur) THEN
    PERFORM setval('transaction.seq_humancapitalbatchitem', mx, TRUE);
  END IF;
END
$$;

ALTER TABLE transaction.humancapitalbatch
  ALTER COLUMN batchid SET DEFAULT nextval('transaction.seq_humancapitalbatch');
ALTER TABLE transaction.humancapitalbatchitem
  ALTER COLUMN batchitemid SET DEFAULT nextval('transaction.seq_humancapitalbatchitem');

ALTER SEQUENCE transaction.seq_humancapitalbatch     OWNED BY transaction.humancapitalbatch.batchid;
ALTER SEQUENCE transaction.seq_humancapitalbatchitem OWNED BY transaction.humancapitalbatchitem.batchitemid;

-- VERIFIKASI (read-only):
--   SELECT table_name, column_name, column_default FROM information_schema.columns
--    WHERE table_schema='transaction' AND table_name IN ('humancapitalbatch','humancapitalbatchitem')
--      AND column_name IN ('batchid','batchitemid','branchcode','grandtotal','totalrecord',
--                          'datano','totalamount','isprocessed','organizationalunit');
--   SELECT last_value, is_called FROM transaction.seq_humancapitalbatch;     -- >= MAX(batchid)
--   SELECT last_value, is_called FROM transaction.seq_humancapitalbatchitem; -- >= MAX(batchitemid)
