-- Migration: Parameter Organisasi & Master HR (Grup 4) — index non-destruktif, seed jam kerja, unik 1:1 login↔karyawan
-- Portal: zakat (mziss_laz_dev dulu, lalu mziss_laz) — JANGAN apply ke mziss_wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
-- Idempoten (IF NOT EXISTS / ON CONFLICT DO NOTHING). BELUM di-apply oleh agen builder.
--
-- Prasyarat sebelum baris (4) — pastikan 0 baris:
--   SELECT employeeid, COUNT(*) FROM personalia.logincorporate
--   WHERE employeeid IS NOT NULL GROUP BY employeeid HAVING COUNT(*) > 1;
-- (Dev: 2 baris yatim ROBI/YASIN dengan employeeid berbeda → aman; unik tidak memutus data.)

-- 1) Pencarian anak bidang kerja & guard nonaktif (O4)
CREATE INDEX IF NOT EXISTS idx_workunit_parent_status
  ON personalia.workunit (parentid, status);

-- 2) Lookup jabatan → bidang kerja & guard hapus pasangan
CREATE INDEX IF NOT EXISTS idx_wup_position
  ON personalia.workunitposition (positionid);

-- 3) Guard hapus kode absensi (EXISTS pada personalia.attendance)
CREATE INDEX IF NOT EXISTS idx_attendance_symbol
  ON personalia.attendance (attendancesymbol);

-- 4) Pemetaan login↔karyawan 1:1 (K7) — pelindung terakhir di level DB (aplikasi juga memakai advisory lock)
CREATE UNIQUE INDEX IF NOT EXISTS uq_logincorporate_employeeid
  ON personalia.logincorporate (employeeid)
  WHERE employeeid IS NOT NULL;

-- 5) Baris jam kerja (O6: nilai disimpan format legacy HH.MM)
INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, deskripsi, nilai_parameter_string)
VALUES
  ('BEGINTIME', 'H', 'Jam mulai kerja',  '08.00'),
  ('ENDTIME',   'H', 'Jam pulang kerja', '17.00')
ON CONFLICT (kode_parameter) DO NOTHING;
