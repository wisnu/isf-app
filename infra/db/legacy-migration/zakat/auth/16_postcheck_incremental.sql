-- 16_postcheck_incremental.sql — memeriksa hasil 15 (portal ZAKAT). READ-ONLY.
-- Daftar menu = seluruh menu_key yang dipakai kode: MENU_KEYS (web-vue/src/shared/constants/menu-keys.ts)
-- dan meta.menu_key di routes. Menu baru di kode → tambahkan di sini + seed-nya di 15.
DO $$
DECLARE v text; n int;
  -- Diset 15b (upgrade ulang) dan mode sync-users: izin/status menu boleh sudah diubah admin → peringatan saja.
  lunak boolean := COALESCE(current_setting('isf.izin_lunak', true), '') = '1';
BEGIN
  IF to_regclass('isf_auth.menu_cache_version') IS NULL THEN
    RAISE EXCEPTION 'POSTCHECK(15): tabel isf_auth.menu_cache_version hilang';
  END IF;
  SELECT count(*) INTO n FROM isf_auth.menu_cache_version;
  IF n <> 1 THEN RAISE EXCEPTION 'POSTCHECK(15): menu_cache_version = % baris (expected 1)', n; END IF;

  -- Menu harus ada, aktif, dan minimal satu peran punya izin view (tanpa itu tidak seorang pun bisa membukanya)
  SELECT count(*), string_agg(x, ', ') INTO n, v FROM unnest(ARRAY[
      'appadmin.announcement', 'appadmin.branch.create', 'appadmin.branch.detail', 'appadmin.branch.edit', 'appadmin.branch.list',
      'appadmin.role_menu', 'appadmin.roles', 'appadmin.roles.create', 'appadmin.roles.edit', 'appadmin.users',
      'appadmin.users.create', 'appadmin.users.edit', 'dashboard.collection', 'dashboard.consolidated',
      'dashboard.distribution', 'dashboard.finance', 'dashboard.overview', 'distribution.monitoring.list',
      'distribution.mustahiq.corporate', 'distribution.mustahiq.personal', 'distribution.parameter.cost-item',
      'distribution.parameter.program', 'distribution.parameter.program-type', 'distribution.parameter.work-sector',
      'distribution.partner.list', 'distribution.program.memo-non-regular', 'distribution.program.memo-regular',
      'distribution.program.non-regular', 'distribution.program.regular', 'distribution.proposal.list',
      'distribution.realization-return.list', 'distribution.realization.non-regular.list',
      'distribution.realization.regular.list', 'distribution.report.mustahiq-list',
      'distribution.report.proposal-incoming', 'distribution.report.realization-by-mustahiq',
      'distribution.report.realization-non-regular', 'distribution.report.realization-receivable',
      'distribution.report.realization-regular', 'distribution.report.realization-return',
      'finance.approval.accounting_period', 'finance.approval.closing', 'finance.bank', 'finance.budget.import',
      'finance.budget.inquiry', 'finance.budget.revise', 'finance.cash', 'finance.closing',
      'finance.closing.backdate', 'finance.closing.close_day', 'finance.coa', 'finance.inquiry.cash_advance',
      'finance.inquiry.cash_advance_monitor', 'finance.inquiry.receivable', 'finance.monitoring.authorization',
      'finance.monitoring.history', 'finance.parameter.accounting_period',
      'finance.parameter.accounting_period.create_year', 'finance.parameter.accounting_period.edit_day',
      'finance.parameter.budget.item', 'finance.parameter.budget.owner', 'finance.parameter.budget.period',
      'finance.parameter.budget_owner', 'finance.parameter.budget_owner.create',
      'finance.parameter.budget_owner.delete', 'finance.parameter.budget_owner.edit', 'finance.petty_cash',
      'finance.receivable.external_debtors', 'finance.reports.activity_cash_advance', 'finance.reports.amil_expense',
      'finance.reports.amil_receipt', 'finance.reports.balance_sheet', 'finance.reports.cash_advance_list',
      'finance.reports.cash_flow', 'finance.reports.cash_summary', 'finance.reports.daily_cash',
      'finance.reports.daily_journal', 'finance.reports.employee_receivable', 'finance.reports.fund_changes',
      'finance.reports.fund_changes_detail', 'finance.reports.fund_collection', 'finance.reports.fund_distribution',
      'finance.reports.general_ledger', 'finance.reports.general_transaction', 'finance.reports.memo_realization',
      'finance.reports.monthly_balance', 'finance.reports.non_employee_receivable',
      'finance.reports.receivable_realization', 'finance.reports.trial_balance', 'finance.reports.upz',
      'finance.transactions.amil_expense', 'finance.transactions.amil_income', 'finance.transactions.cash_advance',
      'finance.transactions.cash_advance_lpj', 'finance.transactions.fund_collection',
      'finance.transactions.fund_distribution', 'finance.transactions.fund_transfer', 'finance.transactions.general',
      'finance.transactions.history', 'finance.transactions.receivable', 'finance.upload.collection',
      'finance.upload.collection.approve', 'finance.upload.zis_multi_bank', 'finance.upload.zis_multi_bank_list',
      'finance.upload.zis_non_routine', 'finance.upload.zis_non_routine_list', 'finance.upload.zis_routine',
      'finance.upload.zis_routine_list', 'fundraising.account-manager.external',
      'fundraising.account-manager.internal', 'fundraising.approval.master', 'fundraising.approval.target',
      'fundraising.donation.bsz', 'fundraising.donation.confirm', 'fundraising.donor.corporate',
      'fundraising.donor.history', 'fundraising.donor.inactivation', 'fundraising.donor.individual',
      'fundraising.email.sender-setting', 'fundraising.email.template-birthday',
      'fundraising.email.template-donation', 'fundraising.parameter.field-of-work', 'fundraising.parameter.work-area',
      'fundraising.report.collection-target', 'fundraising.report.donor-data', 'fundraising.report.donor-transaction',
      'fundraising.report.export-penghimpunan-website-hc-batch', 'fundraising.report.export-penghimpunan-website-new',
      'fundraising.report.hc-recap', 'fundraising.report.hc-upload', 'fundraising.report.marketer-data',
      'fundraising.report.marketer-target', 'fundraising.report.top-donor', 'fundraising.sms.log',
      'fundraising.sms.log-deleted', 'fundraising.sms.template-birthday', 'fundraising.sms.template-donation',
      'fundraising.target.collection', 'generalaffair.approval.asset', 'generalaffair.asset.depreciation',
      'generalaffair.asset.list', 'generalaffair.document.incoming', 'generalaffair.document.outgoing',
      'generalaffair.external-relations.islamic-org', 'generalaffair.external-relations.news-agency',
      'generalaffair.external-relations.region', 'generalaffair.parameter.asset-type',
      'generalaffair.parameter.document-type', 'generalaffair.parameter.stationery-item',
      'generalaffair.parameter.stationery-unit', 'generalaffair.report.asset-list',
      'generalaffair.report.incoming-document', 'generalaffair.report.outgoing-document',
      'generalaffair.report.stationery-disposal', 'generalaffair.report.stationery-recap',
      'generalaffair.report.stationery-receipt', 'generalaffair.report.stationery-return',
      'generalaffair.report.stationery-usage', 'generalaffair.stationery.disposal',
      'generalaffair.stationery.receipt', 'generalaffair.stationery.return', 'generalaffair.stationery.stock-opname',
      'generalaffair.stationery.usage', 'hr.achievements', 'hr.approval.employee', 'hr.approval.payroll_param',
      'hr.approval.salary_slip', 'hr.attendance.clock', 'hr.attendance.import', 'hr.attendance.list',
      'hr.attendance.manual', 'hr.development.plans', 'hr.employees', 'hr.leave.activation', 'hr.leave.history',
      'hr.leave.quota', 'hr.leave.request', 'hr.leave.review', 'hr.master.position', 'hr.master.work-unit',
      'hr.master.work-unit-position', 'hr.parameter.attendance-codes', 'hr.parameter.work-hours',
      'hr.payroll.parameter-groups', 'hr.payroll.parameters', 'hr.payroll.schemes', 'hr.payroll.slips',
      'hr.payroll.variables', 'hr.performance.appraisal-reviews', 'hr.performance.appraisals',
      'hr.performance.legal-files', 'hr.performance.parameters', 'hr.performance.targets',
      'hr.performance.unit-weights', 'hr.placements', 'hr.report.attendance-recap', 'hr.report.employee-list',
      'hr.report.payroll-recap', 'hr.trainings'
    ]) x WHERE NOT EXISTS (
      SELECT 1 FROM isf_auth.menu m JOIN isf_auth.role_menu_permission p ON p.menu_key = m.menu_key AND p.action = 'view'
       WHERE m.menu_key = x AND m.status = 'A')
     AND (NOT lunak OR NOT EXISTS (SELECT 1 FROM isf_auth.menu m WHERE m.menu_key = x));
  IF n > 0 THEN RAISE EXCEPTION 'POSTCHECK(15): % menu hilang / nonaktif / tanpa izin view: %', n, v; END IF;

  -- Izin tulis: setiap aksi (menu:aksi) yang dituntut require_menu di bff-api harus dimiliki minimal satu peran;
  -- tanpa itu semua pengguna mendapat 403 MENU_DENIED saat menyimpan.
  -- Pengecualian yang diketahui: finance.transactions.fund_transfer:tambah (belum ada peran yang memilikinya).
  SELECT count(*), string_agg(x, ', ') INTO n, v FROM unnest(ARRAY[
      'appadmin.announcement:edit', 'appadmin.announcement:hapus', 'appadmin.announcement:tambah',
      'appadmin.branch.create:tambah', 'appadmin.branch.edit:edit', 'appadmin.role_menu:edit',
      'appadmin.roles.create:tambah', 'appadmin.roles.edit:edit', 'appadmin.users.create:tambah',
      'appadmin.users.edit:edit', 'distribution.monitoring.list:edit', 'distribution.monitoring.list:hapus',
      'distribution.monitoring.list:tambah', 'distribution.mustahiq.corporate:edit',
      'distribution.mustahiq.corporate:hapus', 'distribution.mustahiq.corporate:tambah',
      'distribution.mustahiq.personal:edit', 'distribution.mustahiq.personal:hapus',
      'distribution.mustahiq.personal:tambah', 'distribution.parameter.cost-item:edit',
      'distribution.parameter.cost-item:hapus', 'distribution.parameter.cost-item:tambah',
      'distribution.parameter.program-type:edit', 'distribution.parameter.program-type:hapus',
      'distribution.parameter.program-type:tambah', 'distribution.parameter.program:edit',
      'distribution.parameter.program:hapus', 'distribution.parameter.program:tambah',
      'distribution.parameter.work-sector:edit', 'distribution.parameter.work-sector:hapus',
      'distribution.parameter.work-sector:tambah', 'distribution.partner.list:edit',
      'distribution.partner.list:hapus', 'distribution.partner.list:tambah', 'distribution.program.non-regular:edit',
      'distribution.program.non-regular:hapus', 'distribution.program.non-regular:tambah',
      'distribution.program.regular:edit', 'distribution.program.regular:hapus',
      'distribution.program.regular:tambah', 'distribution.proposal.list:edit', 'distribution.proposal.list:hapus',
      'distribution.proposal.list:tambah', 'distribution.realization-return.list:edit',
      'distribution.realization-return.list:hapus', 'distribution.realization-return.list:tambah',
      'finance.budget.import:tambah', 'finance.budget.revise:edit', 'finance.budget.revise:hapus',
      'finance.budget.revise:tambah', 'finance.closing.backdate:edit', 'finance.closing.close_day:edit',
      'finance.monitoring.authorization:edit', 'finance.parameter.accounting_period.create_year:tambah',
      'finance.parameter.accounting_period.edit_day:edit', 'finance.parameter.budget.item:edit',
      'finance.parameter.budget.item:hapus', 'finance.parameter.budget.item:tambah',
      'finance.parameter.budget.period:tambah', 'finance.transactions.amil_expense:tambah',
      'finance.transactions.amil_income:tambah', 'finance.transactions.cash_advance:tambah',
      'finance.transactions.cash_advance_lpj:tambah', 'finance.transactions.general:tambah',
      'finance.transactions.history:edit', 'finance.transactions.history:hapus',
      'finance.transactions.receivable:edit', 'finance.transactions.receivable:tambah',
      'finance.upload.collection.approve:edit', 'finance.upload.collection:tambah',
      'finance.upload.zis_multi_bank:tambah', 'finance.upload.zis_multi_bank_list:hapus',
      'finance.upload.zis_non_routine:tambah', 'finance.upload.zis_non_routine_list:detail',
      'finance.upload.zis_non_routine_list:hapus', 'finance.upload.zis_routine:tambah',
      'finance.upload.zis_routine_list:edit', 'finance.upload.zis_routine_list:hapus',
      'fundraising.donation.bsz:hapus', 'fundraising.donation.bsz:tambah', 'fundraising.donation.confirm:detail',
      'fundraising.donation.confirm:edit', 'fundraising.donation.confirm:hapus', 'fundraising.donor.corporate:edit',
      'fundraising.donor.corporate:tambah', 'fundraising.donor.inactivation:edit',
      'fundraising.donor.individual:edit', 'fundraising.donor.individual:tambah',
      'fundraising.target.collection:edit', 'generalaffair.asset.depreciation:tambah',
      'generalaffair.asset.list:edit', 'generalaffair.asset.list:tambah', 'generalaffair.document.incoming:edit',
      'generalaffair.document.incoming:tambah', 'generalaffair.document.outgoing:edit',
      'generalaffair.document.outgoing:tambah', 'generalaffair.external-relations.region:edit',
      'generalaffair.external-relations.region:hapus', 'generalaffair.external-relations.region:tambah',
      'generalaffair.parameter.asset-type:detail', 'generalaffair.parameter.asset-type:edit',
      'generalaffair.parameter.asset-type:tambah', 'generalaffair.parameter.document-type:edit',
      'generalaffair.parameter.document-type:hapus', 'generalaffair.parameter.document-type:tambah',
      'generalaffair.parameter.stationery-item:edit', 'generalaffair.parameter.stationery-item:tambah',
      'generalaffair.parameter.stationery-unit:edit', 'generalaffair.parameter.stationery-unit:tambah',
      'hr.achievements:edit', 'hr.achievements:hapus', 'hr.achievements:tambah', 'hr.attendance.clock:tambah',
      'hr.attendance.import:tambah', 'hr.attendance.list:detail', 'hr.attendance.manual:edit',
      'hr.attendance.manual:tambah', 'hr.development.plans:detail', 'hr.development.plans:edit', 'hr.employees:edit',
      'hr.employees:hapus', 'hr.employees:tambah', 'hr.leave.activation:edit', 'hr.leave.quota:edit',
      'hr.leave.quota:tambah', 'hr.leave.request:tambah', 'hr.leave.review:edit', 'hr.master.position:detail',
      'hr.master.position:edit', 'hr.master.position:tambah', 'hr.master.work-unit-position:detail',
      'hr.master.work-unit-position:edit', 'hr.master.work-unit-position:hapus',
      'hr.master.work-unit-position:tambah', 'hr.master.work-unit:detail', 'hr.master.work-unit:edit',
      'hr.master.work-unit:tambah', 'hr.parameter.attendance-codes:detail', 'hr.parameter.attendance-codes:edit',
      'hr.parameter.attendance-codes:hapus', 'hr.parameter.attendance-codes:tambah', 'hr.parameter.work-hours:edit',
      'hr.payroll.parameter-groups:edit', 'hr.payroll.parameter-groups:hapus', 'hr.payroll.parameter-groups:tambah',
      'hr.payroll.parameters:edit', 'hr.payroll.parameters:hapus', 'hr.payroll.parameters:tambah',
      'hr.payroll.schemes:detail', 'hr.payroll.schemes:edit', 'hr.payroll.schemes:hapus', 'hr.payroll.schemes:tambah',
      'hr.payroll.slips:detail', 'hr.payroll.slips:tambah', 'hr.payroll.variables:edit', 'hr.payroll.variables:hapus',
      'hr.payroll.variables:tambah', 'hr.performance.appraisal-reviews:edit', 'hr.performance.appraisals:tambah',
      'hr.performance.legal-files:edit', 'hr.performance.parameters:detail', 'hr.performance.parameters:edit',
      'hr.performance.parameters:hapus', 'hr.performance.parameters:tambah', 'hr.performance.targets:detail',
      'hr.performance.targets:edit', 'hr.performance.unit-weights:edit', 'hr.performance.unit-weights:hapus',
      'hr.performance.unit-weights:tambah', 'hr.placements:edit', 'hr.placements:hapus', 'hr.placements:tambah',
      'hr.trainings:edit', 'hr.trainings:hapus', 'hr.trainings:tambah'
    ]) x WHERE NOT EXISTS (
      SELECT 1 FROM isf_auth.role_menu_permission p
       WHERE p.menu_key = split_part(x, ':', 1) AND p.action = split_part(x, ':', 2));
  IF n > 0 AND lunak THEN RAISE WARNING 'POSTCHECK(15): % izin tulis tidak dimiliki peran mana pun (dicabut admin?): %', n, v;
  ELSIF n > 0 THEN RAISE EXCEPTION 'POSTCHECK(15): % izin tulis tidak dimiliki peran mana pun: %', n, v; END IF;

  RAISE NOTICE 'POSTCHECK(15) OK';
END $$;
