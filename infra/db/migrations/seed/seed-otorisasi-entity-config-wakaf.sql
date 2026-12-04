-- Seed: otorisasi.entity_config budget_owner — portal WAKAF
-- APPLY TO: mziss_wakaf SAJA. JANGAN apply ke mziss_laz
-- (zakat memakai seed-pemilik-anggaran.sql / seed-otorisasi-entity-config.sql).
--
-- entity_type 'budget_owner' dan module 'keuangan' FROZEN (jangan diterjemahkan).
-- menu_key = menu otorisasi yang berlaku (finance.monitoring.authorization).
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES ('budget_owner', 'keuangan', 1, 'Pemilik Anggaran', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
