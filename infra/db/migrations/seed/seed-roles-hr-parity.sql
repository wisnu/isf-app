-- Seed: role parity legacy personalia (Grup 9, O6=A) — portal ZAKAT (mziss_laz[_dev])
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- APPLY TO: mziss_laz_dev lalu mziss_laz (Business DB Zakat).
-- JANGAN apply ke mziss_wakaf.
--
-- Menambahkan 4 role legacy personalia.mnu yang belum ada di enterprise.peran:
--   MGR, GM, DIR, STAFF (status_peran = 'A').
-- ADM tetap role bisnis utama di enterprise.peran; ADMIN tetap super-admin di isf_auth.
-- Idempoten (ON CONFLICT DO NOTHING). Batas kolom: nama_peran 30, deskripsi 50, terminal_input 15.

BEGIN;

INSERT INTO enterprise.peran (
  id_peran,
  nama_peran,
  deskripsi,
  status_peran,
  user_input,
  tanggal_input,
  terminal_input
)
VALUES
  ('MGR',   'MANAGER',          'Manager: review karyawan, kinerja, absensi, cuti', 'A', 'SYSTEM', NOW(), 'seed-hr-parity'),
  ('GM',    'GENERAL MANAGER',  'General Manager: review karyawan, kinerja, cuti',  'A', 'SYSTEM', NOW(), 'seed-hr-parity'),
  ('DIR',   'DIREKTUR',         'Direktur: review karyawan, kinerja, cuti',         'A', 'SYSTEM', NOW(), 'seed-hr-parity'),
  ('STAFF', 'STAFF / KARYAWAN', 'Staff: self-service profil, kinerja, cuti', 'A', 'SYSTEM', NOW(), 'seed-hr-parity')
ON CONFLICT (id_peran) DO NOTHING;

COMMIT;

-- Verifikasi (read-only):
-- SELECT id_peran, nama_peran, status_peran
-- FROM enterprise.peran
-- WHERE id_peran IN ('MGR', 'GM', 'DIR', 'STAFF')
-- ORDER BY id_peran;
