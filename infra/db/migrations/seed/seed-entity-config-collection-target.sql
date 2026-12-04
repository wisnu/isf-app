-- Seed: otorisasi.entity_config — Target Penghimpunan (grup FUND-009)
-- Target: mziss_laz / mziss_laz_dev (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf.
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru jalan (dispatcher terdaftar) dan setelah
--   fund/V002__colltarget_sequence_unique.sql. Seed duluan + kode lama → approve langsung
--   AUTHORIZED TANPA menulis fund.colltarget (entity tanpa dispatcher).
--
-- Entity (entity_type FROZEN setelah rilis):
--   collection_target → fundraising/collection_target/authorization.py::create_collection_target_from_payload
--   payload.action = 'edit'. Didaftarkan di finance/monitoring/authorization/service.py::_register_defaults.
-- Tanpa ENTITY_TRANSACTION_CODE → limit 0 → selalu PENDING. Approver: pemegang menu
--   fundraising.approval.target aksi edit (SPVADM) — lihat seed-menu-fundraising-target.sql.
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('collection_target', 'penghimpunan', 1, 'Target Penghimpunan', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- Verifikasi:
-- SELECT entity_type, module, level_required, label FROM otorisasi.entity_config
--  WHERE entity_type = 'collection_target';
