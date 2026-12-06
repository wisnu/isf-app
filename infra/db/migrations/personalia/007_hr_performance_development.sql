-- Migration: Penilaian Kinerja (PA), Sasaran Kerja (Target/Pencapaian) & PPK/EDP (Grup 8) — sequence, cleanup orphan dev, unique/index, kolom audit
-- Portal: zakat (mziss_laz_dev dulu, lalu mziss_laz) — JANGAN apply ke mziss_wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
-- Idempoten (IF NOT EXISTS / DO block). BELUM di-apply oleh agen builder.
--
-- Isi:
--   (a) sequence personalia.seq_performanceappraisal / seq_performanceitem / seq_targetachievement /
--       seq_employeedevelopmentprogram (di dev sudah ada; setval tidak pernah menurunkan nilai)
--   (b) cleanup orphan (K9/O5) dengan backup ke personalia.zz_bak_20261206_<nama>:
--       performanceitem orphan, performanceworkunitparameter orphan, duplikat targetachievement (employeeid, periodyear)
--   (c) UNIQUE (employeeid, periodyear) targetachievement & employeedevelopmentprogram, UNIQUE (employeeid, yearperiod)
--       performanceappraisal + index pendukung
--   (d) kolom audit tambahan non-destruktif
--
-- Kondisi tak terduga (duplikat edp / performanceappraisal yang tidak boleh dihapus otomatis) => RAISE EXCEPTION.
-- Data dev saat inspeksi: 238 performanceitem orphan, 384 performanceworkunitparameter orphan,
--   3 pasangan duplikat targetachievement (3 baris akan dihapus), 0 duplikat edp, 0 duplikat PA.

BEGIN;

-- ---------------------------------------------------------------------------
-- (a) Sequence ID (K9) — pengganti personalia.id_gen
-- ---------------------------------------------------------------------------
CREATE SEQUENCE IF NOT EXISTS personalia.seq_performanceappraisal;
CREATE SEQUENCE IF NOT EXISTS personalia.seq_performanceitem;
CREATE SEQUENCE IF NOT EXISTS personalia.seq_targetachievement;
CREATE SEQUENCE IF NOT EXISTS personalia.seq_employeedevelopmentprogram;

DO $$
DECLARE
  r RECORD;
  v_max BIGINT;
  v_cur BIGINT;
BEGIN
  FOR r IN
    SELECT * FROM (VALUES
      ('seq_performanceappraisal',        'performanceappraisal',        'performanceappraisalid'),
      ('seq_performanceitem',             'performanceitem',             'performanceitemid'),
      ('seq_targetachievement',           'targetachievement',           'targetachievementid'),
      ('seq_employeedevelopmentprogram',  'employeedevelopmentprogram',  'edpid')
    ) AS t(seq_name, tbl, pk)
  LOOP
    EXECUTE format('SELECT COALESCE(MAX(%I), 0) FROM personalia.%I', r.pk, r.tbl) INTO v_max;
    SELECT COALESCE(last_value, 0) INTO v_cur
      FROM pg_sequences WHERE schemaname = 'personalia' AND sequencename = r.seq_name;
    IF v_max > COALESCE(v_cur, 0) THEN
      PERFORM setval(format('personalia.%I', r.seq_name), v_max, true);
    END IF;
  END LOOP;
END $$;

-- ---------------------------------------------------------------------------
-- (b) Cleanup orphan — backup dulu (hanya dibuat bila belum ada), lalu delete idempoten
-- ---------------------------------------------------------------------------

-- b1) performanceitem yang performanceappraisalid-nya tidak ada di performanceappraisal
CREATE TABLE IF NOT EXISTS personalia.zz_bak_20261206_performanceitem AS
  SELECT pi.* FROM personalia.performanceitem pi
  WHERE NOT EXISTS (
    SELECT 1 FROM personalia.performanceappraisal pa
    WHERE pa.performanceappraisalid = pi.performanceappraisalid
  );

DELETE FROM personalia.performanceitem pi
WHERE NOT EXISTS (
  SELECT 1 FROM personalia.performanceappraisal pa
  WHERE pa.performanceappraisalid = pi.performanceappraisalid
);

-- b2) performanceworkunitparameter yang workunitid-nya tidak ada di personalia.workunit
CREATE TABLE IF NOT EXISTS personalia.zz_bak_20261206_performanceworkunitparameter AS
  SELECT w.* FROM personalia.performanceworkunitparameter w
  WHERE NOT EXISTS (SELECT 1 FROM personalia.workunit u WHERE u.workunitid = w.workunitid);

DELETE FROM personalia.performanceworkunitparameter w
WHERE NOT EXISTS (SELECT 1 FROM personalia.workunit u WHERE u.workunitid = w.workunitid);

-- b3) duplikat targetachievement (employeeid, periodyear): pertahankan targetachievementid terbesar
CREATE TABLE IF NOT EXISTS personalia.zz_bak_20261206_targetachievement AS
  SELECT t.* FROM personalia.targetachievement t
  WHERE t.employeeid IS NOT NULL AND t.periodyear IS NOT NULL
    AND EXISTS (
      SELECT 1 FROM personalia.targetachievement k
      WHERE k.employeeid = t.employeeid AND k.periodyear = t.periodyear
        AND k.targetachievementid > t.targetachievementid
    );

-- re-point employee.targetachievementid yang menunjuk baris yang akan dihapus
UPDATE personalia.employee e
SET targetachievementid = (
  SELECT MAX(k.targetachievementid)
  FROM personalia.targetachievement d
  JOIN personalia.targetachievement k
    ON k.employeeid = d.employeeid AND k.periodyear = d.periodyear
  WHERE d.targetachievementid = e.targetachievementid
)
WHERE e.targetachievementid IN (
  SELECT t.targetachievementid FROM personalia.targetachievement t
  WHERE t.employeeid IS NOT NULL AND t.periodyear IS NOT NULL
    AND EXISTS (
      SELECT 1 FROM personalia.targetachievement k
      WHERE k.employeeid = t.employeeid AND k.periodyear = t.periodyear
        AND k.targetachievementid > t.targetachievementid
    )
);

DELETE FROM personalia.targetachievement t
WHERE t.employeeid IS NOT NULL AND t.periodyear IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM personalia.targetachievement k
    WHERE k.employeeid = t.employeeid AND k.periodyear = t.periodyear
      AND k.targetachievementid > t.targetachievementid
  );

-- b4) guard: duplikat edp / PA tidak dibersihkan otomatis — hentikan dengan pesan jelas
DO $$
DECLARE
  v_edp INTEGER;
  v_pa  INTEGER;
BEGIN
  SELECT COUNT(*) INTO v_edp FROM (
    SELECT employeeid, periodyear FROM personalia.employeedevelopmentprogram
    WHERE employeeid IS NOT NULL AND periodyear IS NOT NULL
    GROUP BY employeeid, periodyear HAVING COUNT(*) > 1
  ) d;
  IF v_edp > 0 THEN
    RAISE EXCEPTION 'personalia.employeedevelopmentprogram punya % pasangan duplikat (employeeid, periodyear); rapikan manual (backup dulu) sebelum migrasi 007', v_edp;
  END IF;

  SELECT COUNT(*) INTO v_pa FROM (
    SELECT employeeid, yearperiod FROM personalia.performanceappraisal
    WHERE employeeid IS NOT NULL AND yearperiod IS NOT NULL
    GROUP BY employeeid, yearperiod HAVING COUNT(*) > 1
  ) d;
  IF v_pa > 0 THEN
    RAISE EXCEPTION 'personalia.performanceappraisal punya % pasangan duplikat (employeeid, yearperiod); rapikan manual (backup dulu) sebelum migrasi 007', v_pa;
  END IF;
END $$;

-- ---------------------------------------------------------------------------
-- (c) Unique constraint & index
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_targetachievement_employee_period'
                 AND conrelid = CAST('personalia.targetachievement' AS regclass)) THEN
    ALTER TABLE personalia.targetachievement
      ADD CONSTRAINT uq_targetachievement_employee_period UNIQUE (employeeid, periodyear);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_edp_employee_period'
                 AND conrelid = CAST('personalia.employeedevelopmentprogram' AS regclass)) THEN
    ALTER TABLE personalia.employeedevelopmentprogram
      ADD CONSTRAINT uq_edp_employee_period UNIQUE (employeeid, periodyear);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_performanceappraisal_employee_year'
                 AND conrelid = CAST('personalia.performanceappraisal' AS regclass)) THEN
    ALTER TABLE personalia.performanceappraisal
      ADD CONSTRAINT uq_performanceappraisal_employee_year UNIQUE (employeeid, yearperiod);
  END IF;
END $$;

-- Pohon parameter (parent -> child)
CREATE INDEX IF NOT EXISTS idx_perf_param_parent
  ON personalia.performanceparameter (parentid);

-- Bobot per bidang kerja: PK (workunitid, parameterid) sudah melayani lookup per workunit;
-- index ini untuk lookup balik per parameter (guard hapus parameter).
CREATE INDEX IF NOT EXISTS idx_perf_wup_wu
  ON personalia.performanceworkunitparameter (parameterid, workunitid);

-- Item PA per penilaian
CREATE INDEX IF NOT EXISTS idx_pi_pa_id
  ON personalia.performanceitem (performanceappraisalid);

-- Filter per periode pada daftar PA
CREATE INDEX IF NOT EXISTS idx_pa_yearperiod
  ON personalia.performanceappraisal (yearperiod);

-- ---------------------------------------------------------------------------
-- (d) Kolom audit tambahan (non-destruktif)
-- ---------------------------------------------------------------------------
ALTER TABLE personalia.performanceappraisal
  ADD COLUMN IF NOT EXISTS opinion_at         TIMESTAMP,
  ADD COLUMN IF NOT EXISTS opinion_by         VARCHAR(50),
  ADD COLUMN IF NOT EXISTS legal_uploaded_at  TIMESTAMP,
  ADD COLUMN IF NOT EXISTS legal_uploaded_by  VARCHAR(50);

ALTER TABLE personalia.targetachievement
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP,
  ADD COLUMN IF NOT EXISTS updated_by VARCHAR(50);

ALTER TABLE personalia.employeedevelopmentprogram
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP,
  ADD COLUMN IF NOT EXISTS updated_by VARCHAR(50);

COMMIT;

-- Verifikasi (read-only):
-- SELECT COUNT(*) FROM personalia.performanceitem pi WHERE NOT EXISTS (SELECT 1 FROM personalia.performanceappraisal pa WHERE pa.performanceappraisalid = pi.performanceappraisalid);  -- 0
-- SELECT conname FROM pg_constraint WHERE conname LIKE 'uq_%' AND connamespace = CAST('personalia' AS regnamespace);
-- Rollback manual (jangan jalankan otomatis; backup zz_bak_20261206_* menyimpan baris yang dihapus):
-- ALTER TABLE personalia.targetachievement DROP CONSTRAINT IF EXISTS uq_targetachievement_employee_period;
-- ALTER TABLE personalia.employeedevelopmentprogram DROP CONSTRAINT IF EXISTS uq_edp_employee_period;
-- ALTER TABLE personalia.performanceappraisal DROP CONSTRAINT IF EXISTS uq_performanceappraisal_employee_year;
