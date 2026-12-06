-- Seed: otorisasi.entity_config — Aset Tetap & Depresiasi (`generalaffair`)
-- Target DB: mziss_laz[_dev] (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf.
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru berjalan (dispatcher terdaftar).
-- Kedua entity terdaftar di _HOLD_GUARD_PROVIDERS dan TIDAK ada di ENTITY_TRANSACTION_CODE
-- → tanpa limit bypass; selalu membutuhkan approval SPVGA/SPVADM.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('ga_asset_depreciation', 'generalaffair', 1, 'Depresiasi Aset Tetap', 'finance.monitoring.authorization'),
  ('ga_asset_mutation',     'generalaffair', 1, 'Mutasi / Penghapusan Aset Tetap', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
