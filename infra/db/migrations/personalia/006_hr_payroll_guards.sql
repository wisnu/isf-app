-- Migration: personalia/006_hr_payroll_guards.sql — Penggajian HR (Grup 7): guard integritas slip & parameter gaji
-- Portal: zakat (mziss_laz_dev dulu, lalu mziss_laz) — JANGAN apply ke mziss_wakaf.
-- Dibuat: 2026-12-06  (tag [PERSONALIA-MIGRATION])
-- Kontrak: docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md §4
-- Idempoten. BELUM di-apply oleh agen builder.
--
-- URUTAN APPLY (Grup 7):
--   1. infra/db/migrations/personalia/006_hr_payroll_guards.sql          -> mziss_laz_dev  (file ini)
--   2. infra/db/migrations/dwh/v_hr_payroll_recap.sql                    -> mziss_laz_dev
--   3. infra/db/migrations/seed/seed-menu-hr-payroll.sql                 -> isf_auth_zakat_dev  (lalu logout+login)
--   4. infra/db/migrations/seed/seed-entity-config-hr-payroll.sql        -> mziss_laz_dev
--      (jalankan SETELAH api-python versi baru berjalan: dispatcher/guard hr_payroll_param & hr_salary_slip terdaftar)
--   Setelah dev lulus E2E: ulangi 1-4 ke mziss_laz + isf_auth_zakat (produksi).
--   Contoh apply (DSN dibaca dari infra/.env saat runtime, jangan di-echo):
--     psql "$DSN_BIZ_DEV" -v ON_ERROR_STOP=1 -f infra/db/migrations/personalia/006_hr_payroll_guards.sql
--
-- Hasil verifikasi dev (read-only, 2026-12-06): duplikat (employeeid, monthperiod, yearperiod) = 0;
--   nilai negatif/NaN pada salaryitemhistory & salaryitemscheme = 0; sequence seq_salary* sudah >= max(pk);
--   max panjang formula legacy = 38 karakter; tidak ada view yang bergantung pada kolom formula.
--
-- Catatan:
--   * Tidak ada kolom auth_status: otorisasi lewat otorisasi.submission (maker-checker). Data historis -> NULL.
--   * submission_id sengaja tanpa FK lintas-skema (dispatcher menulisnya dalam transaksi yang sama);
--     unique parsial menjadi pelindung posting ganda (satu submission -> paling banyak satu slip).
--   * Tanpa DROP/DELETE; semua perubahan aditif atau pelebaran tipe.

BEGIN;

-- 1) Pre-check duplikat sebelum unique index periode (gagal dengan pesan jelas bila ada duplikat).
DO $$
DECLARE
  v_dup INTEGER;
BEGIN
  IF to_regclass('personalia.uq_personalia_salaryhistory_emp_period') IS NULL THEN
    SELECT COUNT(*) INTO v_dup
    FROM (
      SELECT employeeid, monthperiod, yearperiod
      FROM personalia.salaryhistory
      WHERE employeeid IS NOT NULL AND monthperiod IS NOT NULL AND yearperiod IS NOT NULL
      GROUP BY employeeid, monthperiod, yearperiod
      HAVING COUNT(*) > 1
    ) d;
    IF v_dup > 0 THEN
      RAISE EXCEPTION
        '006_hr_payroll_guards: % kombinasi (employeeid, monthperiod, yearperiod) duplikat di personalia.salaryhistory; bersihkan dulu, lalu ulangi',
        v_dup;
    END IF;
  END IF;
END
$$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_personalia_salaryhistory_emp_period
  ON personalia.salaryhistory (employeeid, monthperiod, yearperiod);

-- 2) Index pendukung join/lookup/laporan
CREATE INDEX IF NOT EXISTS idx_salaryitemhistory_salaryhistoryid
  ON personalia.salaryitemhistory (salaryhistoryid);

CREATE INDEX IF NOT EXISTS idx_salaryitemscheme_salaryschemeid
  ON personalia.salaryitemscheme (salaryschemeid);

CREATE INDEX IF NOT EXISTS idx_salaryhistory_employeeid
  ON personalia.salaryhistory (employeeid);

CREATE INDEX IF NOT EXISTS idx_salaryhistory_period
  ON personalia.salaryhistory (yearperiod, monthperiod);

-- 3) Kolom jejak otorisasi pada salaryhistory (nullable; baris historis tetap NULL)
ALTER TABLE personalia.salaryhistory
  ADD COLUMN IF NOT EXISTS created_by    VARCHAR(50),
  ADD COLUMN IF NOT EXISTS approved_by   VARCHAR(50),
  ADD COLUMN IF NOT EXISTS submission_id BIGINT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_salaryhistory_submission_id
  ON personalia.salaryhistory (submission_id)
  WHERE submission_id IS NOT NULL;

-- 4) Lebarkan kolom formula 100 -> 200 (kontrak: formula <= 200 karakter, divalidasi AST di server).
--    Pelebaran varchar = perubahan metadata saja (tanpa rewrite); dilewati bila sudah >= 200.
DO $$
BEGIN
  IF (SELECT character_maximum_length FROM information_schema.columns
      WHERE table_schema = 'personalia' AND table_name = 'salaryitemscheme' AND column_name = 'formula') < 200 THEN
    ALTER TABLE personalia.salaryitemscheme ALTER COLUMN formula TYPE VARCHAR(200);
  END IF;
  IF (SELECT character_maximum_length FROM information_schema.columns
      WHERE table_schema = 'personalia' AND table_name = 'salaryitemparameter' AND column_name = 'formuladefault') < 200 THEN
    ALTER TABLE personalia.salaryitemparameter ALTER COLUMN formuladefault TYPE VARCHAR(200);
  END IF;
END
$$;

-- 5) Sinkronisasi sequence (aman: tidak pernah mundur; setval ke GREATEST(max(pk), last_value))
SELECT setval('personalia.seq_salaryhistory',
  GREATEST(COALESCE((SELECT MAX(salaryhistoryid) FROM personalia.salaryhistory), 0),
           (SELECT last_value FROM personalia.seq_salaryhistory), 1));
SELECT setval('personalia.seq_salaryitemhistory',
  GREATEST(COALESCE((SELECT MAX(salaryitemid) FROM personalia.salaryitemhistory), 0),
           (SELECT last_value FROM personalia.seq_salaryitemhistory), 1));
SELECT setval('personalia.seq_salaryitemparameter',
  GREATEST(COALESCE((SELECT MAX(salaryitemparameterid) FROM personalia.salaryitemparameter), 0),
           (SELECT last_value FROM personalia.seq_salaryitemparameter), 1));
SELECT setval('personalia.seq_salaryscheme',
  GREATEST(COALESCE((SELECT MAX(salaryschemeid) FROM personalia.salaryscheme), 0),
           (SELECT last_value FROM personalia.seq_salaryscheme), 1));
SELECT setval('personalia.seq_salaryitemscheme',
  GREATEST(COALESCE((SELECT MAX(salaryitemschemeid) FROM personalia.salaryitemscheme), 0),
           (SELECT last_value FROM personalia.seq_salaryitemscheme), 1));

-- 6) CHECK nominal non-negatif & finite — hanya dipasang bila 0 baris melanggar (jika ada, dilewati + NOTICE).
--    NaN dianggap > Infinity di PostgreSQL, sehingga `< Infinity` juga menolak NaN.
DO $$
DECLARE
  v_bad INTEGER;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_salaryitemhistory_value_nonneg'
                   AND conrelid = CAST('personalia.salaryitemhistory' AS regclass)) THEN
    SELECT COUNT(*) INTO v_bad FROM personalia.salaryitemhistory
    WHERE salaryitemvalue IS NOT NULL
      AND NOT (salaryitemvalue >= 0 AND salaryitemvalue < CAST('Infinity' AS DOUBLE PRECISION));
    IF v_bad = 0 THEN
      ALTER TABLE personalia.salaryitemhistory
        ADD CONSTRAINT ck_salaryitemhistory_value_nonneg
        CHECK (salaryitemvalue IS NULL
               OR (salaryitemvalue >= 0 AND salaryitemvalue < CAST('Infinity' AS DOUBLE PRECISION)));
    ELSE
      RAISE NOTICE 'ck_salaryitemhistory_value_nonneg DILEWATI: % baris melanggar', v_bad;
    END IF;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_salaryitemscheme_value_nonneg'
                   AND conrelid = CAST('personalia.salaryitemscheme' AS regclass)) THEN
    SELECT COUNT(*) INTO v_bad FROM personalia.salaryitemscheme
    WHERE itemvalue IS NOT NULL
      AND NOT (itemvalue >= 0 AND itemvalue < CAST('Infinity' AS DOUBLE PRECISION));
    IF v_bad = 0 THEN
      ALTER TABLE personalia.salaryitemscheme
        ADD CONSTRAINT ck_salaryitemscheme_value_nonneg
        CHECK (itemvalue IS NULL
               OR (itemvalue >= 0 AND itemvalue < CAST('Infinity' AS DOUBLE PRECISION)));
    ELSE
      RAISE NOTICE 'ck_salaryitemscheme_value_nonneg DILEWATI: % baris melanggar', v_bad;
    END IF;
  END IF;
END
$$;

COMMIT;

-- Verifikasi (read-only):
-- SELECT indexname FROM pg_indexes WHERE schemaname='personalia' AND tablename LIKE 'salary%' ORDER BY 1;
-- SELECT column_name, data_type FROM information_schema.columns WHERE table_schema='personalia'
--   AND table_name='salaryhistory' AND column_name IN ('created_by','approved_by','submission_id');
-- SELECT conname FROM pg_constraint WHERE conname LIKE 'ck_salaryitem%_value_nonneg';
--
-- Rollback (manual, hanya bila perlu; tidak ada data baru yang hilang selain kolom jejak):
-- ALTER TABLE personalia.salaryitemhistory DROP CONSTRAINT IF EXISTS ck_salaryitemhistory_value_nonneg;
-- ALTER TABLE personalia.salaryitemscheme  DROP CONSTRAINT IF EXISTS ck_salaryitemscheme_value_nonneg;
-- DROP INDEX IF EXISTS personalia.uq_salaryhistory_submission_id, personalia.idx_salaryhistory_period,
--   personalia.idx_salaryhistory_employeeid, personalia.idx_salaryitemscheme_salaryschemeid,
--   personalia.idx_salaryitemhistory_salaryhistoryid, personalia.uq_personalia_salaryhistory_emp_period;
-- ALTER TABLE personalia.salaryhistory DROP COLUMN IF EXISTS submission_id, DROP COLUMN IF EXISTS approved_by, DROP COLUMN IF EXISTS created_by;
-- (pelebaran formula VARCHAR(200) dan sinkronisasi sequence tidak perlu di-rollback)
