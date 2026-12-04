-- Seed: hak approver otorisasi FUND (grup FUND-011, K1/K2) — portal ZAKAT (isf_auth_zakat)
-- Date: 2026-12-04  (tag [FUND-MIGRATION])
--
-- APPLY TO: isf_auth_zakat (dev lalu prod), lalu user logout + login (menus[] snapshot sesi).
-- JANGAN apply ke isf_auth_wakaf.
--
-- 3-Way Consistency:
--   menu-keys.ts : fundraising.approval.master → ADDED (blok FUND-011)
--   route        : tidak ada (menu izin saja, tanpa halaman) — daftar/aksi otorisasi memakai
--                  halaman finance.monitoring.authorization yang sudah ada
--   seed SQL     : [x] FILE INI
--
-- Menu izin `fundraising.approval.master` (gate approver per-entity, BFF _ENTITY_APPROVER_MENU):
--   view  → melihat submission donor di daftar/detail otorisasi (payload memuat PII)
--   edit  → approve / tolak submission entity master fund (donor_individual, donor_corporate;
--           kelak marketer zisam_*)
--   Role legacy (K1): SPVPHP saja yang memutuskan (id_peran target FUND005-008 = SPVPHP).
--   ADM/PHP/DIST tidak butuh baris di sini: melihat entity donor lewat menu donor-nya sendiri
--   (fundraising.donor.* view). SPVACC/SPVKEU/SPVGA TIDAK diberi → tidak bisa menyetujui donor.
--   Approver target penghimpunan (FUND011) = SPVADM → menu terpisah
--   `fundraising.approval.target` saat grup 009 dibangun (pola: README grup 011).
--
-- Kebutuhan SPVPHP lain (idempoten):
--   finance.monitoring.authorization : HANYA view (buka halaman Otorisasi). JANGAN edit/detail:
--     `edit` pada menu ini = approver SEMUA entity finance (privilege escalation). SPVPHP memutuskan
--     entity fund lewat `fundraising.approval.master:edit`; BFF mengirim allow-list entity ke api-python.
--   finance.monitoring.history       : view, detail        (Histori Otorisasi — legacy ADM;SPVPHP;SPVADM)
--
-- Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'fundraising.approval.master',
  'Otorisasi Data Master Penghimpunan',
  'Penghimpunan / Otorisasi',
  NULL,
  410,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('SPVPHP', 'fundraising.approval.master', 'view'),
  ('SPVPHP', 'fundraising.approval.master', 'edit'),
  ('SPVPHP', 'fundraising.approval.master', 'detail'),

  ('SPVPHP', 'finance.monitoring.authorization', 'view'),

  ('SPVPHP', 'finance.monitoring.history', 'view'),
  ('SPVPHP', 'finance.monitoring.history', 'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- !! PERUBAHAN PERMISSION YANG ADA: cabut hak approver finance dari SPVPHP (kemungkinan ada di dev).
-- Hanya SPVPHP, hanya menu otorisasi; `view` dipertahankan.
DELETE FROM isf_auth.role_menu_permission
WHERE role_id = 'SPVPHP'
  AND menu_key = 'finance.monitoring.authorization'
  AND action IN ('edit', 'hapus', 'tambah', 'detail');

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi:
-- SELECT menu_key, label, route_path FROM isf_auth.menu WHERE menu_key = 'fundraising.approval.master';
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
--  WHERE menu_key = 'fundraising.approval.master' GROUP BY 1, 2;
-- SPVACC/SPVKEU tidak boleh muncul di query atas.
