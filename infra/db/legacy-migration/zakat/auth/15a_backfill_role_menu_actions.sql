-- 15a_backfill_role_menu_actions.sql — izin tambah/edit/hapus/detail untuk peran yang punya view.
-- BFF require_menu memeriksa aksi menurut method (POST→tambah, PUT/PATCH→edit, DELETE→hapus); snapshot 12 hampir
-- seluruhnya hanya 'view', jadi tanpa ini peran yang boleh membuka halaman mendapat 403 saat menyimpan.
-- Isi = migrations/seed/backfill-role-menu-actions.sql, DIBATASI ke menu yang ada saat seed itu dijalankan di DB dev
-- (2026-12-03). Seed aslinya memberi izin tulis ke SEMUA menu, termasuk menu baru yang izinnya sengaja lebih sempit.
-- Letaknya di 15 penting: setelah seed zis-multi-bank, sebelum seed yang mencabut hak SPVPHP/SPVGA di otorisasi.
-- finance.transactions.fund_transfer sengaja tidak ada: di DB dev acuan pun tidak di-backfill (lihat README).
-- Sekali saja per DB: dilewati bila sudah pernah dijalankan, supaya izin yang dicabut admin tidak muncul lagi.
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by, updated_at)
SELECT v.role_id, v.menu_key, a.action, 'BACKFILL-ACTIONS', NOW()
  FROM isf_auth.role_menu_permission v
 CROSS JOIN (VALUES ('tambah'), ('edit'), ('hapus'), ('detail')) AS a(action)
 WHERE v.action = 'view'
   AND NOT EXISTS (SELECT 1 FROM legacymig_perm_before WHERE updated_by = 'BACKFILL-ACTIONS')
   -- view ini baru diberikan seed SETELAH titik ini (fund-otorisasi, hr-otorisasi, donor-extras) dengan aksi terbatas;
   -- di jalur upgrade barisnya sudah ada, jadi harus dikecualikan agar hasilnya sama dengan migrasi penuh.
   AND (v.role_id, v.menu_key) NOT IN (('SPVPHP', 'finance.monitoring.history'), ('SPVGA', 'finance.monitoring.history'),
                                       ('SPVADM', 'fundraising.donation.confirm'))
   AND v.menu_key = ANY (ARRAY[
     'appadmin.branch.create', 'appadmin.branch.detail', 'appadmin.branch.edit', 'appadmin.branch.list',
     'appadmin.role_menu', 'appadmin.roles', 'appadmin.roles.create', 'appadmin.roles.edit', 'appadmin.users',
     'appadmin.users.create', 'appadmin.users.edit', 'dashboard.collection', 'dashboard.distribution',
     'dashboard.finance', 'dashboard.overview', 'distribution.monitoring.list', 'distribution.mustahiq.corporate',
     'distribution.mustahiq.personal', 'distribution.parameter.cost-item', 'distribution.parameter.program',
     'distribution.parameter.program-type', 'distribution.parameter.work-sector', 'distribution.partner.list',
     'distribution.program.memo-non-regular', 'distribution.program.memo-regular', 'distribution.program.non-regular',
     'distribution.program.regular', 'distribution.proposal.list', 'distribution.realization-return.list',
     'distribution.realization.non-regular.list', 'distribution.realization.regular.list',
     'distribution.report.mustahiq-list', 'distribution.report.proposal-incoming',
     'distribution.report.realization-by-mustahiq', 'distribution.report.realization-non-regular',
     'distribution.report.realization-receivable', 'distribution.report.realization-regular',
     'distribution.report.realization-return', 'finance.bank', 'finance.budget.import', 'finance.budget.inquiry',
     'finance.budget.revise', 'finance.cash', 'finance.coa', 'finance.inquiry.cash_advance',
     'finance.inquiry.receivable', 'finance.monitoring.authorization', 'finance.monitoring.history',
     'finance.parameter.budget.item', 'finance.parameter.budget.owner', 'finance.parameter.budget.period',
     'finance.parameter.budget_owner', 'finance.parameter.budget_owner.create',
     'finance.parameter.budget_owner.delete', 'finance.parameter.budget_owner.edit', 'finance.petty_cash',
     'finance.reports.activity_cash_advance', 'finance.reports.amil_expense', 'finance.reports.amil_receipt',
     'finance.reports.balance_sheet', 'finance.reports.cash_advance_list', 'finance.reports.cash_flow',
     'finance.reports.cash_summary', 'finance.reports.daily_cash', 'finance.reports.daily_journal',
     'finance.reports.employee_receivable', 'finance.reports.fund_changes', 'finance.reports.fund_changes_detail',
     'finance.reports.fund_collection', 'finance.reports.fund_distribution', 'finance.reports.general_ledger',
     'finance.reports.general_transaction', 'finance.reports.memo_realization', 'finance.reports.monthly_balance',
     'finance.reports.non_employee_receivable', 'finance.reports.receivable_realization',
     'finance.reports.trial_balance', 'finance.reports.upz', 'finance.transactions.amil_expense',
     'finance.transactions.amil_income', 'finance.transactions.cash_advance', 'finance.transactions.cash_advance_lpj',
     'finance.transactions.fund_collection', 'finance.transactions.fund_distribution', 'finance.transactions.general',
     'finance.transactions.history', 'finance.transactions.receivable', 'finance.upload.collection',
     'finance.upload.collection.approve', 'finance.upload.zis_multi_bank', 'finance.upload.zis_multi_bank_list',
     'finance.upload.zis_routine', 'finance.upload.zis_routine_list', 'fundraising.donation.bsz',
     'fundraising.donation.confirm', 'fundraising.donor.corporate', 'fundraising.donor.individual',
     'fundraising.report.export-penghimpunan-website-hc-batch', 'fundraising.report.export-penghimpunan-website-new',
     'generalaffair.document.incoming', 'generalaffair.document.outgoing', 'generalaffair.parameter.document-type',
     'generalaffair.report.incoming-document', 'generalaffair.report.outgoing-document'
     ])
ON CONFLICT (role_id, menu_key, action) DO NOTHING;
