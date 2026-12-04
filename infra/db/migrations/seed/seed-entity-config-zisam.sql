-- Seed: otorisasi.entity_config — ZIS Account Manager Internal & Independen (grup 008, FUND-MIGRATION)
-- Target: mziss_laz / mziss_laz_dev (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf.
-- Date: 2026-12-04
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru jalan (dispatcher zisam_* terdaftar di
--   finance/monitoring/authorization/service.py::_register_defaults).
--   Seed duluan + kode lama → submission yang di-approve langsung AUTHORIZED TANPA menulis
--   data marketer (start_approve: entity tanpa dispatcher langsung AUTHORIZED).
--
-- Entity (entity_type FROZEN — key entity_config, registry dispatcher, literal FE):
--   zisam_internal → ZIS Account Manager Internal (karyawan)
--   zisam_external → ZIS Account Manager Independen (korporat/personal)
-- Tanpa ENTITY_TRANSACTION_CODE → limit 0 → selalu PENDING (tidak pernah auto-AUTHORIZED).
-- Approver: SPVPHP via fundraising.approval.master aksi edit (lihat seed-menu-fund-otorisasi.sql).
--   menu_key di bawah mengikuti seed donor (informatif; RBAC submit memakai _ENTITY_MENU di BFF:
--   zisam_internal → fundraising.account-manager.internal, zisam_external → ...external).
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('zisam_internal', 'penghimpunan', 1, 'ZIS Account Manager Internal',  'finance.monitoring.authorization'),
  ('zisam_external', 'penghimpunan', 1, 'ZIS Account Manager Independen', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- Verifikasi (SELECT saja):
-- SELECT entity_type, module, level_required, label, menu_key FROM otorisasi.entity_config
--  WHERE entity_type LIKE 'zisam_%' ORDER BY 1;
