-- Seed: Fund Collection Reports (grup 009 — FUND-MIGRATION)
-- Portal: Zakat (isf_auth_zakat)  — JANGAN diterapkan ke isf_auth_wakaf.
-- Fitur: 8 laporan penghimpunan (data donatur, top donatur, transaksi per donatur, target penghimpunan,
--        upload HC, rekap HC, data ZIS Account Manager, target ZIS Account Manager).
-- Role (K1/Q6): ADM, PHP, SPVPHP (warisan parent "Laporan"), aksi 'view' saja.
-- Terapkan: psql -U transaction -d isf_auth_zakat -f seed-menu-fundraising-reports.sql
-- Efektif setelah user logout + login (menus[] snapshot saat login).
-- Catatan: laporan marketer-data / marketer-target bergantung pada grup 008 (data backend).

-- 3-Way Consistency Check:
--   menu-keys.ts: fundraising.report.{donor-data,top-donor,donor-transaction,collection-target,hc-upload,hc-recap,marketer-data,marketer-target} → ADDED
--   routes.ts:    /fundraising/report/<key> (8) → ADDED (meta.menu_key)
--   menu.ts:      grup 'laporan' (8 item) → ADDED
--   seed SQL:     [x] FILE INI

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.report.donor-data', 'Laporan Data Donatur', 'Penghimpunan / Laporan', '/fundraising/report/donor-data', 442, 'A'),
  ('fundraising.report.top-donor', 'Laporan Top Donatur', 'Penghimpunan / Laporan', '/fundraising/report/top-donor', 443, 'A'),
  ('fundraising.report.donor-transaction', 'Laporan Transaksi Per Donatur', 'Penghimpunan / Laporan', '/fundraising/report/donor-transaction', 444, 'A'),
  ('fundraising.report.collection-target', 'Laporan Target Penghimpunan', 'Penghimpunan / Laporan', '/fundraising/report/collection-target', 445, 'A'),
  ('fundraising.report.hc-upload', 'Laporan Upload Data Human Capital', 'Penghimpunan / Laporan', '/fundraising/report/hc-upload', 446, 'A'),
  ('fundraising.report.hc-recap', 'Laporan Rekap Data Human Capital', 'Penghimpunan / Laporan', '/fundraising/report/hc-recap', 447, 'A'),
  ('fundraising.report.marketer-data', 'Laporan Data ZIS Account Manager', 'Penghimpunan / Laporan', '/fundraising/report/marketer-data', 448, 'A'),
  ('fundraising.report.marketer-target', 'Laporan Target ZIS Account Manager', 'Penghimpunan / Laporan', '/fundraising/report/marketer-target', 449, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM', 'fundraising.report.donor-data', 'view'),
  ('PHP', 'fundraising.report.donor-data', 'view'),
  ('SPVPHP', 'fundraising.report.donor-data', 'view'),
  ('ADM', 'fundraising.report.top-donor', 'view'),
  ('PHP', 'fundraising.report.top-donor', 'view'),
  ('SPVPHP', 'fundraising.report.top-donor', 'view'),
  ('ADM', 'fundraising.report.donor-transaction', 'view'),
  ('PHP', 'fundraising.report.donor-transaction', 'view'),
  ('SPVPHP', 'fundraising.report.donor-transaction', 'view'),
  ('ADM', 'fundraising.report.collection-target', 'view'),
  ('PHP', 'fundraising.report.collection-target', 'view'),
  ('SPVPHP', 'fundraising.report.collection-target', 'view'),
  ('ADM', 'fundraising.report.hc-upload', 'view'),
  ('PHP', 'fundraising.report.hc-upload', 'view'),
  ('SPVPHP', 'fundraising.report.hc-upload', 'view'),
  ('ADM', 'fundraising.report.hc-recap', 'view'),
  ('PHP', 'fundraising.report.hc-recap', 'view'),
  ('SPVPHP', 'fundraising.report.hc-recap', 'view'),
  ('ADM', 'fundraising.report.marketer-data', 'view'),
  ('PHP', 'fundraising.report.marketer-data', 'view'),
  ('SPVPHP', 'fundraising.report.marketer-data', 'view'),
  ('ADM', 'fundraising.report.marketer-target', 'view'),
  ('PHP', 'fundraising.report.marketer-target', 'view'),
  ('SPVPHP', 'fundraising.report.marketer-target', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
