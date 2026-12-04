-- Seed: otorisasi.entity_config — Donatur Individu & Donatur Korporat (grup FUND-011, K2 hybrid)
-- Target: mziss_laz / mziss_laz_dev (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf
--         (fund donor hanya zakat).
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru jalan (branch feat/fund-otorisasi).
--   Seed duluan + kode lama → submission donor yang di-approve langsung AUTHORIZED TANPA
--   menulis fund.donor (start_approve: entity tanpa dispatcher langsung AUTHORIZED).
--
-- Entity (entity_type FROZEN — key entity_config, registry dispatcher, literal FE):
--   donor_individual → fundraising/donors/authorization.py::create_individual_from_payload
--   donor_corporate  → fundraising/donors/authorization.py::create_corporate_from_payload
--   payload.action = 'create' | 'update'. Didaftarkan di
--   finance/monitoring/authorization/service.py::_register_defaults.
-- Tanpa ENTITY_TRANSACTION_CODE → limit 0 → selalu PENDING (tidak pernah auto-AUTHORIZED).
-- Approver: pemegang menu fundraising.approval.master aksi edit (SPVPHP) — lihat
--   seed-menu-fund-otorisasi.sql. menu_key di bawah mengikuti seed existing (informatif;
--   RBAC submit memakai _ENTITY_MENU di BFF monitoring.py).
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('donor_individual', 'penghimpunan', 1, 'Donatur Individu', 'finance.monitoring.authorization'),
  ('donor_corporate',  'penghimpunan', 1, 'Donatur Korporat', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- Verifikasi:
-- SELECT entity_type, module, level_required, label FROM otorisasi.entity_config
--  WHERE entity_type LIKE 'donor_%' ORDER BY 1;
