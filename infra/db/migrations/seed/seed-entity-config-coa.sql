-- Seed for otorisasi.entity_config — Master COA (entity `coa`, create/edit/delete via save-and-submit)
-- Portal: zakat. Target DB: mziss_laz_dev (business DB; JANGAN apply ke mziss_laz produksi tanpa instruksi eksplisit).
-- Dispatcher (api-python, `_register_defaults`): app.modules.finance.master.coa.authorization:create_from_payload
-- Hold guard (`_HOLD_GUARD_PROVIDERS`): app.modules.finance.master.coa.authorization:submit_guard
-- WAJIB di-apply SETELAH kode dispatcher/guard api-python baru berjalan (ADR-0002).
-- level_required=1; tidak ada ENTITY_TRANSACTION_CODE → tanpa limit nominal, selalu PENDING.
-- Baris `coa` sudah ada dari seed-otorisasi-entity-config.sql (menu_key legacy `keuangan.monitoring.otorisasi`);
-- upsert menormalkan label & menu_key (menu_key tidak dipakai untuk gating — lihat authorization.md §12 T6).

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('coa', 'keuangan', 1, 'Master COA', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO UPDATE
  SET module = EXCLUDED.module,
      level_required = EXCLUDED.level_required,
      label = EXCLUDED.label,
      menu_key = EXCLUDED.menu_key;

-- VERIFIKASI:
--   SELECT current_database();   -- harus mziss_laz_dev
--   SELECT entity_type, module, level_required, label, menu_key
--   FROM otorisasi.entity_config WHERE entity_type = 'coa';
