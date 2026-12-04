-- Seed: otorisasi.entity_config — Import Anggaran dari Excel (TRANS036)
-- Target: mziss_laz / mziss_laz_dev (portal zakat, business DB)
-- Entity 'budget_import' → dispatcher api-python
--   app.modules.finance.budget.service.import_from_payload (register di
--   monitoring/authorization/service.py::_register_defaults) → import_budgets (all-or-nothing).
-- Nominal = Σ rows[*].amount (ENTITY_AMOUNT_EXTRACTOR). Tanpa ENTITY_TRANSACTION_CODE → limit 0
-- → selalu PENDING (tidak pernah auto-AUTHORIZED; maker ≠ checker).
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('budget_import', 'keuangan', 1, 'Import Anggaran', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
