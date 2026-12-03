-- Seed for otorisasi.entity_config — Upload ZIS Multi Bank
-- Portal: zakat (mziss_laz)
-- Dibuat: 2026-12-03

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('zis_multi_bank_upload', 'keuangan', 1, 'Upload ZIS Multi Bank',       'keuangan.monitoring.otorisasi'),
  ('zis_multi_bank_delete', 'keuangan', 1, 'Hapus Upload ZIS Multi Bank', 'keuangan.monitoring.otorisasi')
ON CONFLICT (entity_type) DO UPDATE SET
  module         = EXCLUDED.module,
  level_required = EXCLUDED.level_required,
  label          = EXCLUDED.label,
  menu_key       = EXCLUDED.menu_key;
