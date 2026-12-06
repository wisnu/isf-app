-- Seed: otorisasi.entity_config — Penggajian HR (`hr`, Grup 7: parameter gaji & slip gaji via save-and-submit)
-- Target DB: mziss_laz[_dev] (portal ZAKAT, business DB). JANGAN apply ke mziss_wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION]); kontrak: docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md §1, §5
--
-- URUTAN APPLY (Grup 7): personalia/006_hr_payroll_guards.sql (mziss_laz_dev) -> dwh/v_hr_payroll_recap.sql (mziss_laz_dev)
--   -> seed-menu-hr-payroll.sql (isf_auth_zakat_dev) -> FILE INI (mziss_laz_dev).
--   Jalankan SETELAH api-python versi baru berjalan (dispatcher/guard `hr_payroll_param` & `hr_salary_slip` terdaftar
--   di registry otorisasi). Contoh: psql "$DSN_BIZ_DEV" -v ON_ERROR_STOP=1 -f infra/db/migrations/seed/seed-entity-config-hr-payroll.sql
--   (DSN dibaca dari infra/.env saat runtime; jangan di-echo / ditulis ke file).
--
-- Tanpa ENTITY_TRANSACTION_CODE -> tidak ada limit bypass; selalu PENDING dan butuh approval SPVGA
-- (menu approver `hr.approval.payroll_param` / `hr.approval.salary_slip`). menu_key entity_config = halaman otorisasi
-- finance yang sama dengan entity HR lain (pola seed-entity-config-hr-employee.sql). Idempoten (ON CONFLICT DO NOTHING).
--   hr_payroll_param : payload { kind: group|item|scheme|variable, action: create|edit|delete|set_status, target_id, data }
--   hr_salary_slip   : payload { action: create, employee_id, salary_scheme_id, month_period, year_period, items[], totals }

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('hr_payroll_param', 'hr', 1, 'Parameter Penggajian', 'finance.monitoring.authorization'),
  ('hr_salary_slip',   'hr', 1, 'Slip Gaji',            'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;

-- Verifikasi (read-only):
-- SELECT entity_type, module, level_required, label, menu_key FROM otorisasi.entity_config WHERE entity_type LIKE 'hr_%' ORDER BY 1;
-- Harapan: hr_employee, hr_payroll_param, hr_salary_slip.
