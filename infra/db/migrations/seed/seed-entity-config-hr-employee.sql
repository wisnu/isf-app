-- Seed: otorisasi.entity_config — Data Karyawan HR (`hr`, D1: save-and-submit create|edit)
-- Target DB: mziss_laz[_dev] (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf.
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru berjalan (dispatcher/validator/guard `hr_employee`
-- terdaftar). Tanpa ENTITY_TRANSACTION_CODE → tanpa limit bypass; selalu butuh approval SPVGA
-- (menu approver `hr.approval.employee`). payload.action = create | edit.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('hr_employee', 'hr', 1, 'Data Karyawan', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
