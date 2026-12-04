-- Seed: Fund Donor Extras (grup 010 — FUND-MIGRATION)
-- Portal: Zakat (isf_auth_zakat)  — JANGAN diterapkan ke isf_auth_wakaf.
-- Fitur: Histori Transaksi Donatur, Non Aktivasi Donatur.
--   (Generate NPWZ memakai key donor yang ada: fundraising.donor.individual/corporate, action 'edit';
--    Konfirmasi Donasi — detail/kwitansi/ganti donatur — memakai fundraising.donation.confirm, tanpa key baru.)
-- Legacy: fDonaturTransHistory (tersembunyi) · Penghimpunan.mnu > Kegiatan > fDonorInactivated
-- AllowedGroups legacy: ADM;PHP;SPVPHP — keputusan K1: kode role legacy ADM/PHP/SPVPHP/SPVADM.
-- Terapkan: psql -U transaction -d isf_auth_zakat -f seed-menu-fundraising-donor-extras.sql
-- Efektif setelah user logout + login (menus[] snapshot saat login).

-- 3-Way Consistency Check:
--   menu-keys.ts: fundraising.donor.history, fundraising.donor.inactivation → ADDED
--   routes.ts:    /fundraising/donors/history, /fundraising/donors/inactivation → ADDED (meta.menu_key)
--   seed SQL:     [x] FILE INI

-- Actions:
--   history      view   → akses halaman, cari donatur, tampilkan & ekspor histori
--   inactivation view   → preview kandidat + ekspor
--                edit   → "Proses Nonaktifasi" massal (BFF juga mewajibkan role SPVPHP/ADM)

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.donor.history',      'Histori Transaksi Donatur',         'Penghimpunan / Kegiatan', '/fundraising/donors/history',      420, 'A'),
  ('fundraising.donor.inactivation', 'Non Aktivasi Donatur (Autodebet)',  'Penghimpunan / Kegiatan', '/fundraising/donors/inactivation', 421, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- Histori Transaksi Donatur (baca saja)
  ('ADM',    'fundraising.donor.history', 'view'),
  ('PHP',    'fundraising.donor.history', 'view'),
  ('SPVPHP', 'fundraising.donor.history', 'view'),
  ('SPVADM', 'fundraising.donor.history', 'view'),

  -- Konfirmasi Donasi (menu sudah ada): lengkapi aksi utk ADM & SPVADM (K1). ADM sebelumnya hanya 'view'.
  ('ADM',    'fundraising.donation.confirm', 'view'),
  ('ADM',    'fundraising.donation.confirm', 'detail'),
  ('ADM',    'fundraising.donation.confirm', 'edit'),
  ('ADM',    'fundraising.donation.confirm', 'hapus'),
  ('SPVADM', 'fundraising.donation.confirm', 'view'),
  ('SPVADM', 'fundraising.donation.confirm', 'detail'),
  ('SPVADM', 'fundraising.donation.confirm', 'edit'),
  ('SPVADM', 'fundraising.donation.confirm', 'hapus'),

  -- Non Aktivasi Donatur: operasi massal → ADM + SPVPHP (D4). PHP tidak diberi akses.
  ('ADM',    'fundraising.donor.inactivation', 'view'),
  ('ADM',    'fundraising.donor.inactivation', 'edit'),
  ('SPVPHP', 'fundraising.donor.inactivation', 'view'),
  ('SPVPHP', 'fundraising.donor.inactivation', 'edit')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
