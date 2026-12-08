-- Seed for otorisasi.entity_config — Periode Akuntansi tahap 2
-- Portal: zakat. Target DB: mziss_laz_dev (business DB; JANGAN apply ke mziss_laz produksi tanpa instruksi eksplisit).
-- Entity: accounting_year_create (Buat Tahun), accounting_day_update (Ubah Hari Libur/Kerja).
-- Dispatcher (api-python, registry `_register_defaults`):
--   app.modules.finance.master.accounting_period.authorization:dispatch_year_create / dispatch_day_update
-- WAJIB di-apply SETELAH kode dispatcher/guard api-python baru berjalan (ADR-0002).
-- level_required=1; tidak ada ENTITY_TRANSACTION_CODE → tanpa limit nominal, selalu PENDING.
-- module='keuangan' — konsisten dengan entity keuangan lain di entity_config (penghimpunan, budget_owner, …).

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('accounting_year_create', 'keuangan', 1, 'Buat Tahun Akuntansi',                 'finance.monitoring.authorization'),
  ('accounting_day_update',  'keuangan', 1, 'Ubah Hari Akuntansi (Libur/Kerja)',    'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- VERIFIKASI:
--   SELECT current_database();   -- harus mziss_laz_dev
--   SELECT entity_type, module, level_required, label, menu_key
--   FROM otorisasi.entity_config
--   WHERE entity_type IN ('accounting_year_create', 'accounting_day_update');
