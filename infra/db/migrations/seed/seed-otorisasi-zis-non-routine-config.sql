-- Seed for otorisasi.entity_config — Upload ZIS Non Rutin
-- Target DB: mziss_laz_dev (dev). JANGAN apply ke mziss_laz (produksi) tanpa instruksi eksplisit.
-- Portal: zakat
-- Dibuat: 2026-12-18
-- URUTAN APPLY: setelah kode api-python (dispatcher zis_non_routine_upload/delete) ter-deploy.
-- menu_key = key English kanonik (sama dengan legacy-migration/zakat/04_reference_data.sql).

BEGIN;

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('zis_non_routine_upload', 'keuangan', 1, 'Upload ZIS Non Rutin',       'finance.monitoring.authorization'),
  ('zis_non_routine_delete', 'keuangan', 1, 'Hapus Upload ZIS Non Rutin', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO UPDATE SET
  module         = EXCLUDED.module,
  level_required = EXCLUDED.level_required,
  label          = EXCLUDED.label,
  menu_key       = EXCLUDED.menu_key;

COMMIT;
