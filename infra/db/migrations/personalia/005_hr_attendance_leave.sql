-- Migration: Kehadiran & Cuti Kerja (`hr`, Grup 6) — guard, kolom penolakan, staging import, idempotensi rollover
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
-- Idempoten (IF NOT EXISTS / guard DO block / setval GREATEST). BELUM di-apply oleh agen builder.
--
-- Verifikasi read-only mziss_laz_dev (2026-12-06) sebelum file ini dibuat:
--   - personalia.attendance: 0 duplikat (employeeid, CAST(attendancedate AS DATE)); 0 baris employeeid/attendancedate NULL.
--   - personalia.offworkplafond: 0 baris currentyearplafond < 0 (30 baris total).
--   - seq_attendance last_value = 7338 = MAX(attendanceid); seq_offwork last_value = 55 = MAX(offworkid).
--   - personalia.attendance & personalia.offwork: belum ada kolom rejection_reason / updated_at.
--
-- Catatan ON CONFLICT: unique index memakai ekspresi, inference wajib
--   ON CONFLICT (employeeid, (CAST(attendancedate AS DATE))) DO NOTHING

-- 1) Satu baris absensi per karyawan per hari (guard duplikat: lewati + NOTICE, tidak gagal keras)
DO $$
DECLARE
  v_dup_count INTEGER;
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname = 'personalia' AND indexname = 'uq_attendance_employee_date'
  ) THEN
    RAISE NOTICE 'uq_attendance_employee_date sudah ada, dilewati.';
    RETURN;
  END IF;

  SELECT COUNT(*) INTO v_dup_count
  FROM (
    SELECT employeeid, CAST(attendancedate AS DATE) AS att_date
    FROM personalia.attendance
    WHERE employeeid IS NOT NULL AND attendancedate IS NOT NULL
    GROUP BY employeeid, CAST(attendancedate AS DATE)
    HAVING COUNT(*) > 1
  ) d;

  IF v_dup_count > 0 THEN
    RAISE NOTICE 'uq_attendance_employee_date DILEWATI: % kombinasi (employeeid, tanggal) duplikat. Bersihkan data lalu jalankan ulang file ini.', v_dup_count;
  ELSE
    CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_employee_date
      ON personalia.attendance (employeeid, CAST(attendancedate AS DATE));
  END IF;
END
$$;

-- 2) Kolom penolakan & audit pada pengajuan cuti (O4: tolak = status 'T' + alasan, tanpa hard-delete)
ALTER TABLE personalia.offwork
  ADD COLUMN IF NOT EXISTS rejection_reason VARCHAR(300);

ALTER TABLE personalia.offwork
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

-- 3) Tanggal tunjangan cuti di level transaksi reguler (opsional, dipakai saat aktivasi)
ALTER TABLE personalia.offworkregular
  ADD COLUMN IF NOT EXISTS allowance_taken_date DATE;

-- 4) Index untuk antrian tinjauan/aktivasi dan riwayat per karyawan
CREATE INDEX IF NOT EXISTS idx_offwork_employee
  ON personalia.offwork (employeeid);

CREATE INDEX IF NOT EXISTS idx_offwork_status_pair
  ON personalia.offwork (applicationstatus, offworkstatus);

-- 5) Staging preview import Excel (commit hanya memakai preview_token server-side, TTL + sekali pakai)
CREATE TABLE IF NOT EXISTS personalia.attendance_import_preview (
  preview_token  UUID PRIMARY KEY,
  user_id        VARCHAR(50) NOT NULL,
  branch_scope   VARCHAR(20) NOT NULL,
  employee_id    VARCHAR(20) NOT NULL,
  payload        JSONB NOT NULL,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at     TIMESTAMPTZ NOT NULL,
  consumed_at    TIMESTAMPTZ,
  CONSTRAINT chk_attendance_import_preview_expiry CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS idx_attendance_import_preview_expires
  ON personalia.attendance_import_preview (expires_at);

COMMENT ON TABLE personalia.attendance_import_preview IS
  'Staging preview import absensi Excel (hr, zakat). Payload tervalidasi server; token sekali pakai & kedaluwarsa.';

-- 6) Log idempotensi year-rollover cuti (O8: sekali per tahun per cakupan cabang)
CREATE TABLE IF NOT EXISTS personalia.offwork_rollover_log (
  id             SERIAL PRIMARY KEY,
  rollover_year  INTEGER NOT NULL,
  scope_branch   VARCHAR(20) NOT NULL,
  executed_by    VARCHAR(50) NOT NULL,
  executed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_offwork_rollover_year_scope UNIQUE (rollover_year, scope_branch)
);

COMMENT ON TABLE personalia.offwork_rollover_log IS
  'Log eksekusi ganti tahun cuti (hr, zakat). UNIQUE(rollover_year, scope_branch) mencegah rollover ganda.';

-- 7) Plafond cuti tahun berjalan tidak boleh negatif.
--    Dev terverifikasi 0 baris negatif, tetapi produksi belum dicek: NOT VALID dulu (langsung menjaga
--    INSERT/UPDATE baru tanpa memindai data lama), lalu VALIDATE dalam blok yang tidak gagal keras.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'chk_offworkplafond_current_nonneg'
  ) THEN
    ALTER TABLE personalia.offworkplafond
      ADD CONSTRAINT chk_offworkplafond_current_nonneg
      CHECK (currentyearplafond >= 0) NOT VALID;
  END IF;
END
$$;

DO $$
BEGIN
  BEGIN
    ALTER TABLE personalia.offworkplafond
      VALIDATE CONSTRAINT chk_offworkplafond_current_nonneg;
  EXCEPTION
    WHEN check_violation THEN
      RAISE NOTICE 'chk_offworkplafond_current_nonneg belum tervalidasi: ada currentyearplafond negatif. Perbaiki data lalu jalankan VALIDATE CONSTRAINT.';
  END;
END
$$;

-- 8) Sinkronkan sequence dengan data yang ada (tidak pernah mundur: GREATEST)
SELECT setval(
  'personalia.seq_attendance',
  GREATEST(
    (SELECT COALESCE(MAX(attendanceid), 0) FROM personalia.attendance),
    (SELECT last_value FROM personalia.seq_attendance)
  )
);

SELECT setval(
  'personalia.seq_offwork',
  GREATEST(
    (SELECT COALESCE(MAX(offworkid), 0) FROM personalia.offwork),
    (SELECT last_value FROM personalia.seq_offwork)
  )
);

-- Verifikasi (read-only):
-- SELECT indexname FROM pg_indexes WHERE schemaname='personalia' AND indexname='uq_attendance_employee_date';
-- SELECT conname, convalidated FROM pg_constraint WHERE conname='chk_offworkplafond_current_nonneg';
-- SELECT column_name FROM information_schema.columns WHERE table_schema='personalia' AND table_name='offwork' AND column_name IN ('rejection_reason','updated_at');

-- Rollback (opsional, manual; JANGAN dijalankan otomatis):
-- DROP TABLE IF EXISTS personalia.offwork_rollover_log;
-- DROP TABLE IF EXISTS personalia.attendance_import_preview;
-- ALTER TABLE personalia.offworkplafond DROP CONSTRAINT IF EXISTS chk_offworkplafond_current_nonneg;
-- DROP INDEX IF EXISTS personalia.uq_attendance_employee_date;
-- DROP INDEX IF EXISTS personalia.idx_offwork_employee;
-- DROP INDEX IF EXISTS personalia.idx_offwork_status_pair;
-- ALTER TABLE personalia.offwork DROP COLUMN IF EXISTS rejection_reason, DROP COLUMN IF EXISTS updated_at;
-- ALTER TABLE personalia.offworkregular DROP COLUMN IF EXISTS allowance_taken_date;
