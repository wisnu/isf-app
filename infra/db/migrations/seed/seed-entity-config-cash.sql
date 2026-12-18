-- Seed for otorisasi.entity_config — Master Kas (dispatcher otorisasi)
-- Portal: zakat. Target DB: mziss_laz_dev (business DB; JANGAN apply ke mziss_laz produksi tanpa instruksi eksplisit).
-- Entity:
--   cash_branch : Kas Besar / Kas Cabang (cashaccounttype 'R', 1 per cabang x valuta)
--   petty_cash  : Kas Kecil (cashaccounttype 'P', pemegang + jenis dana default)
-- Dispatcher (api-python, `_register_defaults`):
--   app.modules.finance.master.cash_branch.service:create_from_payload
--   app.modules.finance.master.petty_cash.service:create_from_payload
-- Hold guard (`_HOLD_GUARD_PROVIDERS`): ...cash_branch.service:submit_guard / ...petty_cash.service:submit_guard
-- WAJIB di-apply SETELAH kode dispatcher/guard api-python baru berjalan (ADR-0002); tanpanya
-- save-and-submit -> 400 "entity_type tidak dikenal".
-- level_required=1; tidak ada ENTITY_TRANSACTION_CODE -> tanpa limit nominal, selalu PENDING.
-- Approver = pemegang finance.monitoring.authorization aksi edit (tanpa menu approver baru).
-- module='keuangan' — konsisten dengan entity keuangan lain di entity_config.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
  ('cash_branch', 'keuangan', 1, 'Master Kas Besar (Cabang)', 'finance.monitoring.authorization'),
  ('petty_cash',  'keuangan', 1, 'Master Kas Kecil',          'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- Entity 'kas' generik dipecah menjadi dua entity di atas -> hapus barisnya, tetapi hanya bila
-- belum pernah ada submission 'kas' (jangan memutus riwayat).
DELETE FROM otorisasi.entity_config c
WHERE c.entity_type = 'kas'
  AND NOT EXISTS (SELECT 1 FROM otorisasi.submission s WHERE s.entity_type = 'kas');

-- VERIFIKASI:
--   SELECT current_database();   -- harus mziss_laz_dev
--   SELECT entity_type, module, level_required, label, menu_key
--   FROM otorisasi.entity_config
--   WHERE entity_type IN ('cash_branch', 'petty_cash', 'kas');   -- 'kas' tidak boleh muncul
