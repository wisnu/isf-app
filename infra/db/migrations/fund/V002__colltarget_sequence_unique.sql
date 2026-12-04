-- Migration: fund.colltarget — sequence untuk targetid + UNIQUE (periodid, productid)
-- Grup FUND-009 (Target Penghimpunan via otorisasi), portal ZAKAT (mziss_laz / mziss_laz_dev).
-- JANGAN apply ke mziss_wakaf. Idempoten (aman dijalankan ulang).
--
-- Alasan: legacy memakai AutoPrimaryKey; di Postgres targetid TANPA default dan tanpa
-- unique(periodid, productid). Dispatcher collection_target meng-upsert per (periode, produk)
-- dan meng-INSERT baris baru dengan targetid dari sequence ini.

BEGIN;

-- 1) Guard: tolak migrasi bila ada duplikat (periodid, productid) — selesaikan manual dulu.
DO $$
DECLARE
  dup_count INTEGER;
BEGIN
  SELECT CAST(COUNT(*) AS INTEGER) INTO dup_count FROM (
    SELECT periodid, productid
    FROM fund.colltarget
    GROUP BY periodid, productid
    HAVING COUNT(*) > 1
  ) d;
  IF dup_count > 0 THEN
    RAISE EXCEPTION 'fund.colltarget punya % pasangan (periodid, productid) duplikat; bersihkan sebelum menerapkan UNIQUE', dup_count;
  END IF;
END
$$;

-- 2) Sequence + default untuk targetid (setval dari MAX; idempoten).
-- OWNED BY mensyaratkan owner sequence = owner tabel (di dev owner tabel = role `fund`,
-- bukan role yang menjalankan migrasi) → samakan owner secara dinamis dulu.
CREATE SEQUENCE IF NOT EXISTS fund.colltarget_targetid_seq AS INTEGER;
DO $$
DECLARE
  tbl_owner TEXT;
BEGIN
  SELECT tableowner INTO tbl_owner FROM pg_tables
  WHERE schemaname = 'fund' AND tablename = 'colltarget';
  EXECUTE format('ALTER SEQUENCE fund.colltarget_targetid_seq OWNER TO %I', tbl_owner);
END
$$;
ALTER SEQUENCE fund.colltarget_targetid_seq OWNED BY fund.colltarget.targetid;

SELECT setval(
  'fund.colltarget_targetid_seq',
  COALESCE((SELECT MAX(targetid) FROM fund.colltarget), 0) + 1,
  false
);

ALTER TABLE fund.colltarget
  ALTER COLUMN targetid SET DEFAULT nextval('fund.colltarget_targetid_seq');

-- 3) UNIQUE (periodid, productid) — dasar upsert dispatcher.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = CAST('fund.colltarget' AS regclass)
      AND conname = 'colltarget_periodid_productid_key'
  ) THEN
    ALTER TABLE fund.colltarget
      ADD CONSTRAINT colltarget_periodid_productid_key UNIQUE (periodid, productid);
  END IF;
END
$$;

COMMIT;

-- Verifikasi:
-- SELECT column_default FROM information_schema.columns
--  WHERE table_schema='fund' AND table_name='colltarget' AND column_name='targetid';
-- SELECT conname FROM pg_constraint WHERE conrelid = CAST('fund.colltarget' AS regclass);
