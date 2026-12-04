-- Seed: Notifikasi (SMS & Email) — Opsi A (K4): pengaturan template + SMS Log read-only
-- Portal: Zakat (isf_auth_zakat)   — JANGAN diterapkan ke wakaf
-- Domain: Fundraising / Penghimpunan / Kegiatan > Notifikasi
-- Legacy: Penghimpunan.mnu > Kegiatan > SMS Gateway / Email Gateway (AllowedGroups ADM;PHP;SPVPHP)
-- Tanggal: 2026-12-04
--
-- 3-Way Consistency Check:
-- menu-keys.ts: 7 key fundraising.sms.* / fundraising.email.* → ADDED (blok "FUND-GATEWAY")
-- routes.ts:    /fundraising/notification/* → ADDED (meta.menu_key)
-- seed SQL:     [x] FILE INI
--
-- Aksi (role_menu_permission.action):
--   view → lihat halaman/log/template/alamat pengirim (ADM, PHP, SPVPHP)
--   edit → ubah template (hanya ADM, SPVPHP; PHP read-only)
-- Keputusan K1: kode role legacy ADM/PHP/SPVPHP. Pengaturan Pengirim Email & log: read-only (tanpa edit).
-- Idempoten (ON CONFLICT). Setelah apply: user harus logout + login agar menus[] session terbarui.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.sms.template-donation',   'Pesan SMS Notifikasi',          'Penghimpunan / Notifikasi', '/fundraising/notification/sms/template-donation',   410, 'A'),
  ('fundraising.sms.template-birthday',   'Pesan SMS Ulang Tahun',         'Penghimpunan / Notifikasi', '/fundraising/notification/sms/template-birthday',   411, 'A'),
  ('fundraising.email.template-donation', 'Pesan Email Notifikasi',        'Penghimpunan / Notifikasi', '/fundraising/notification/email/template-donation', 412, 'A'),
  ('fundraising.email.template-birthday', 'Pesan Email Ulang Tahun',       'Penghimpunan / Notifikasi', '/fundraising/notification/email/template-birthday', 413, 'A'),
  ('fundraising.email.sender-setting',    'Pengaturan Pengirim Email',     'Penghimpunan / Notifikasi', '/fundraising/notification/email/sender',            414, 'A'),
  ('fundraising.sms.log',                 'SMS Log',                       'Penghimpunan / Notifikasi', '/fundraising/notification/sms/log',                 415, 'A'),
  ('fundraising.sms.log-deleted',         'SMS Log Dihapus',               'Penghimpunan / Notifikasi', '/fundraising/notification/sms/log-deleted',         416, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- view: ADM, PHP, SPVPHP untuk semua 7 menu
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
SELECT r.role_id, m.menu_key, 'view'
FROM (VALUES ('ADM'), ('PHP'), ('SPVPHP')) AS r(role_id)
CROSS JOIN (VALUES
  ('fundraising.sms.template-donation'),
  ('fundraising.sms.template-birthday'),
  ('fundraising.email.template-donation'),
  ('fundraising.email.template-birthday'),
  ('fundraising.email.sender-setting'),
  ('fundraising.sms.log'),
  ('fundraising.sms.log-deleted')
) AS m(menu_key)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- edit: ubah template saja, ADM + SPVPHP
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
SELECT r.role_id, m.menu_key, 'edit'
FROM (VALUES ('ADM'), ('SPVPHP')) AS r(role_id)
CROSS JOIN (VALUES
  ('fundraising.sms.template-donation'),
  ('fundraising.sms.template-birthday'),
  ('fundraising.email.template-donation'),
  ('fundraising.email.template-birthday')
) AS m(menu_key)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
