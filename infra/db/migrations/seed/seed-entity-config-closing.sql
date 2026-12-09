-- Seed for otorisasi.entity_config — Tutup Buku & BackDate
-- Portal: zakat. Target DB: mziss_laz_dev (business DB; JANGAN apply ke mziss_laz produksi tanpa instruksi eksplisit).
-- Entity: accounting_close_day (Tutup Buku), accounting_backdate (BackDate / buka ulang buku).
-- Dispatcher (api-python P2, registry `_register_defaults`):
--   app.modules.finance.closing.authorization:dispatch_close_day / dispatch_backdate
-- WAJIB di-apply SETELAH kode P2 (guard + dispatcher api-python) berjalan (ADR-0002).
-- level_required=1; tidak ada ENTITY_TRANSACTION_CODE → tanpa limit nominal, selalu PENDING.
-- module='keuangan' — konsisten dengan entity keuangan lain di entity_config.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('accounting_close_day', 'keuangan', 1, 'Tutup Buku',                  'finance.monitoring.authorization'),
  ('accounting_backdate',  'keuangan', 1, 'BackDate (Buka Ulang Buku)',  'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- VERIFIKASI:
--   SELECT current_database();   -- harus mziss_laz_dev
--   SELECT entity_type, module, level_required, label, menu_key
--   FROM otorisasi.entity_config
--   WHERE entity_type IN ('accounting_close_day', 'accounting_backdate');
