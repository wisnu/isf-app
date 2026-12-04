-- Update: route_path menu berbahasa Indonesia → English kebab-case
-- Portal: Zakat (isf_auth_zakat)
-- Tanggal: 2026-12-04
--
-- Frontend (apps_zakat/web-vue) mengganti path route Indonesia ke English (aturan CLAUDE.md #11).
-- Path lama tetap di-redirect di router (bookmark aman), tetapi isf_auth.menu.route_path
-- dipakai sidebar/pencarian menu sehingga harus menunjuk path baru.
--
-- Idempoten: hanya baris yang masih memakai path lama yang diubah; aman dijalankan berulang.
-- menu_key TIDAK diubah (dipakai role_menu + require_menu di BFF).
--
-- Jalankan (zakat saja; modul generalaffair/fundraising ini belum ada di wakaf):
--   psql "$ISF_AUTH_DATABASE_URL_ZAKAT" -v ON_ERROR_STOP=1 -f infra/db/migrations/seed/update-menu-route-path-english.sql

BEGIN;

UPDATE isf_auth.menu AS m
SET route_path = v.new_path
FROM (VALUES
  -- Administrasi & Umum — Manajemen Dokumen
  ('/generalaffair/parameter/jenis-dokumen',  '/generalaffair/parameter/document-type'),
  ('/generalaffair/dokumen-masuk',            '/generalaffair/document/incoming'),
  ('/generalaffair/dokumen-masuk/baru',       '/generalaffair/document/incoming/new'),
  ('/generalaffair/dokumen-keluar',           '/generalaffair/document/outgoing'),
  ('/generalaffair/dokumen-keluar/baru',      '/generalaffair/document/outgoing/new'),
  ('/generalaffair/laporan/dokumen-masuk',    '/generalaffair/report/incoming-document'),
  ('/generalaffair/laporan/dokumen-keluar',   '/generalaffair/report/outgoing-document'),
  -- Penghimpunan — Export Website
  ('/fundraising/report/export-penghimpunan-website-hc-batch', '/fundraising/report/export-collection-website-hc-batch'),
  ('/fundraising/report/export-penghimpunan-website-new',      '/fundraising/report/export-collection-website-new')
) AS v(old_path, new_path)
WHERE m.route_path = v.old_path;

-- Verifikasi: harus 0 baris
SELECT menu_key, route_path
FROM isf_auth.menu
WHERE route_path ~ '^/generalaffair/(parameter/jenis-dokumen|dokumen-|laporan/)'
   OR route_path LIKE '/fundraising/report/export-penghimpunan-website-%';

COMMIT;
