import { menuScenarios } from '../lib/page-checks.mjs'

export const menus = [
  { group: 'Dashboard', menu: 'Overview', path: '/', key: 'dashboard.overview', type: 'dashboard', heading: /Dashboard/i },
  { group: 'Dashboard', menu: 'Konsolidasi', path: '/dashboard/consolidated', key: 'dashboard.consolidated', type: 'dashboard', heading: /Dashboard Konsolidasi/i, user: 'admall' }, // butuh dashboard.consolidated + branch_access=all (ADM cabang tunggal)
  { group: 'Dashboard', menu: 'Keuangan', path: '/dashboard/finance', key: 'dashboard.finance', type: 'dashboard', heading: /Dashboard Keuangan/i },
  { group: 'Dashboard', menu: 'Penyaluran', path: '/dashboard/distribution', key: 'dashboard.distribution', type: 'dashboard', heading: /Dashboard Penyaluran/i },
  { group: 'Dashboard', menu: 'Penghimpunan', path: '/dashboard/collection', key: 'dashboard.collection', type: 'dashboard', heading: /Dashboard Penghimpunan/i },
  { group: 'Master Data', menu: 'Chart of Accounts', path: '/finance/coa', key: 'finance.coa', type: 'list' },
  { group: 'Master Data', menu: 'Tambah Akun COA', path: '/finance/coa/create', key: 'finance.coa', type: 'form', heading: /Tambah Rekening COA/i },
  { group: 'Master Data', menu: 'Kas', path: '/finance/cash', key: 'finance.cash', type: 'list', heading: /Rekening Kas Besar/i },
  { group: 'Master Data', menu: 'Tambah Kas', path: '/finance/cash/create', key: 'finance.cash', type: 'form', heading: /Tambah Rekening Kas Besar/i },
  { group: 'Master Data', menu: 'Bank', path: '/finance/bank', key: 'finance.bank', type: 'list', heading: /Rekening Bank/i },
  { group: 'Master Data', menu: 'Tambah Rekening Bank', path: '/finance/bank/create', key: 'finance.bank', type: 'form' },
  { group: 'Master Data', menu: 'Kas Kecil', path: '/finance/petty-cash', key: 'finance.petty_cash', type: 'list', heading: /Rekening Kas Kecil/i },
  { group: 'Master Data', menu: 'Tambah Rekening Kas Kecil', path: '/finance/petty-cash/create', key: 'finance.petty_cash', type: 'form' },
  { group: 'Master Data', menu: 'Pemilik Anggaran', path: '/finance/master/budget-owner', key: 'finance.parameter.budget_owner', type: 'list' },
  // Ringkasan periode aktif dan kalender tahun/bulan/hari.
  { group: 'Master Data', menu: 'Periode Akuntansi', path: '/finance/master/accounting-period', key: 'finance.parameter.accounting_period', type: 'dashboard' },
  { group: 'Anggaran', menu: 'Buat Anggaran Baru', path: '/finance/budget/import', key: 'finance.budget.import', type: 'upload', heading: /Impor Anggaran/i },
  { group: 'Anggaran', menu: 'Revisi Anggaran', path: '/finance/budget/revise', key: 'finance.budget.revise', type: 'list' },
  { group: 'Anggaran', menu: 'Tambah Anggaran', path: '/finance/budget/revise/create', key: 'finance.budget.revise', type: 'form' },
  { group: 'Anggaran', menu: 'Item Anggaran', path: '/finance/budget/item', key: 'finance.parameter.budget.item', type: 'list' },
  { group: 'Anggaran', menu: 'Periode Anggaran', path: '/finance/budget/period', key: 'finance.parameter.budget.period', type: 'list', pagination: false }, // daftar periode pendek tanpa paginator
  { group: 'Transaksi', menu: 'Input Penghimpunan', path: '/finance/transactions/fund-collection', key: 'finance.transactions.fund_collection', type: 'list', heading: /Penghimpunan Dana/i },
  { group: 'Transaksi', menu: 'Input Penghimpunan Dana', path: '/finance/transactions/fund-collection/create', key: 'finance.transactions.fund_collection', type: 'form', heading: /Informasi Transaksi/i },
  { group: 'Transaksi', menu: 'Input Penyaluran', path: '/finance/transactions/fund-distribution', key: 'finance.transactions.fund_distribution', type: 'list', heading: /Penyaluran Dana/i },
  { group: 'Transaksi', menu: 'Input Penyaluran Dana', path: '/finance/transactions/fund-distribution/create', key: 'finance.transactions.fund_distribution', type: 'form', heading: /Informasi Transaksi/i },
  { group: 'Transaksi', menu: 'Uang Muka', path: '/finance/transactions/cash-advance', key: 'finance.transactions.cash_advance', type: 'list', heading: /Penyerahan Uang Muka/i },
  { group: 'Transaksi', menu: 'Input Penyerahan Uang Muka', path: '/finance/transactions/cash-advance/create', key: 'finance.transactions.cash_advance', type: 'form', heading: /Penyerahan Uang Muka/i },
  { group: 'Transaksi', menu: 'LPJ Uang Muka', path: '/finance/transactions/cash-advance-lpj', key: 'finance.transactions.cash_advance_lpj', type: 'list', heading: /Pengembalian Uang Muka/i },
  { group: 'Transaksi', menu: 'Input LPJ Uang Muka', path: '/finance/transactions/cash-advance-lpj/create', key: 'finance.transactions.cash_advance_lpj', type: 'form', heading: /Pengembalian \/ LPJ Uang Muka/i },
  { group: 'Transaksi', menu: 'Transfer Antar Rekening', path: '/finance/transactions/fund-transfer', key: 'finance.transactions.fund_transfer', type: 'list' },
  { group: 'Transaksi', menu: 'Input Transfer Antar Rekening', path: '/finance/transactions/fund-transfer/create', key: 'finance.transactions.fund_transfer', type: 'form' },
  { group: 'Transaksi', menu: 'Transaksi Umum', path: '/finance/transactions/general', key: 'finance.transactions.general', type: 'list' },
  { group: 'Transaksi', menu: 'Input Transaksi Umum', path: '/finance/transactions/general/create', key: 'finance.transactions.general', type: 'form', heading: /Header Transaksi/i },
  { group: 'Transaksi', menu: 'Penerimaan Amil', path: '/finance/transactions/amil-income', key: 'finance.transactions.amil_income', type: 'list' },
  { group: 'Transaksi', menu: 'Input Penerimaan Amil', path: '/finance/transactions/amil-income/create', key: 'finance.transactions.amil_income', type: 'form', heading: /Header Penerimaan Amil/i },
  { group: 'Transaksi', menu: 'Pengeluaran Amil', path: '/finance/transactions/amil-expense', key: 'finance.transactions.amil_expense', type: 'list' },
  { group: 'Transaksi', menu: 'Input Pengeluaran Amil', path: '/finance/transactions/amil-expense/create', key: 'finance.transactions.amil_expense', type: 'form', heading: /Header Pengeluaran Amil/i },
  { group: 'Transaksi', menu: 'Piutang', path: '/finance/transactions/receivable', key: 'finance.transactions.receivable', type: 'list', heading: /Piutang \(Pinjam\/Bayar\)/i },
  { group: 'Transaksi', menu: 'Input Piutang', path: '/finance/transactions/receivable/create', key: 'finance.transactions.receivable', type: 'form' },
  // Kartu status tutup buku tanpa aksi penutupan.
  { group: 'Transaksi', menu: 'Tutup Buku', path: '/finance/closing', key: 'finance.closing', type: 'dashboard' },
  { group: 'Inquiry', menu: 'Histori Transaksi', path: '/finance/transactions/history', key: 'finance.transactions.history', type: 'list' },
  { group: 'Inquiry', menu: 'Inquiry Anggaran', path: '/finance/budget/inquiry', key: 'finance.budget.inquiry', type: 'list' },
  { group: 'Inquiry', menu: 'Uang Muka Kegiatan', path: '/finance/inquiry/cash-advance', key: 'finance.inquiry.cash_advance', type: 'list' },
  { group: 'Inquiry', menu: 'Monitoring Uang Muka', path: '/finance/inquiry/cash-advance-monitor', key: 'finance.inquiry.cash_advance_monitor', type: 'dashboard', heading: /Monitoring Uang Muka/i },
  { group: 'Inquiry', menu: 'Piutang Karyawan/Non Karyawan', path: '/finance/inquiry/receivable', key: 'finance.inquiry.receivable', type: 'list', heading: /Piutang Karyawan \/ Non Karyawan/i },
  { group: 'Inquiry', menu: 'Daftar Debitur Non Karyawan', path: '/finance/receivable/external-debtors', key: 'finance.receivable.external_debtors', type: 'list' },
  { group: 'Upload', menu: 'Upload Penghimpunan', path: '/finance/upload/collection', key: 'finance.upload.collection', type: 'upload' },
  // Daftar batch ini baru memuat data setelah Tampilkan. Klik hanya memanggil GET.
  { group: 'Upload', menu: 'Otorisasi Upload', path: '/finance/upload/collection/list', key: 'finance.upload.collection.approve', type: 'list', extra: async (page, { expect }) => {
    const show = page.getByRole('button', { name: 'Tampilkan', exact: true })
    await show.click()
    await expect(show).toBeEnabled()
    await expect(page.getByText('Klik "Tampilkan" untuk memuat data.')).toBeHidden()
  } },
  { group: 'Upload', menu: 'Upload ZIS Rutin', path: '/finance/upload/zis-routine', key: 'finance.upload.zis_routine', type: 'upload' },
  { group: 'Upload', menu: 'Daftar Upload ZIS', path: '/finance/upload/zis-routine/list', key: 'finance.upload.zis_routine_list', type: 'list', heading: /Daftar Upload ZIS Rutin/i },
  { group: 'Upload', menu: 'Upload ZIS Multi Bank', path: '/finance/upload/zis-multi-bank', key: 'finance.upload.zis_multi_bank', type: 'upload' },
  { group: 'Upload', menu: 'Daftar Upload ZIS Multi Bank', path: '/finance/upload/zis-multi-bank/list', key: 'finance.upload.zis_multi_bank_list', type: 'list' },
  { group: 'Upload', menu: 'Upload ZIS Non Rutin', path: '/finance/upload/zis-non-routine', key: 'finance.upload.zis_non_routine', type: 'upload' },
  { group: 'Upload', menu: 'Daftar Upload ZIS Non Rutin', path: '/finance/upload/zis-non-routine/list', key: 'finance.upload.zis_non_routine_list', type: 'list' },
  { group: 'Laporan', menu: 'Transaksi Kas/Bank Harian', path: '/finance/reports/daily-cash', key: 'finance.reports.daily_cash', type: 'report' },
  { group: 'Laporan', menu: 'Rekapitulasi Kas/Bank', path: '/finance/reports/cash-summary', key: 'finance.reports.cash_summary', type: 'report', heading: /Rekapitulasi Transaksi Kas\/Bank/i },
  { group: 'Laporan', menu: 'Monitoring Saldo Bulanan', path: '/finance/reports/monthly-balance', key: 'finance.reports.monthly_balance', type: 'report', heading: /Monitoring Saldo Kas\/Bank Bulanan/i },
  { group: 'Laporan', menu: 'Jurnal Harian', path: '/finance/reports/daily-journal', key: 'finance.reports.daily_journal', type: 'report', heading: /Laporan Jurnal Harian/i },
  { group: 'Laporan', menu: 'List Transaksi Umum', path: '/finance/reports/general-transaction', key: 'finance.reports.general_transaction', type: 'report' },
  { group: 'Laporan', menu: 'Trial Balance', path: '/finance/reports/trial-balance', key: 'finance.reports.trial_balance', type: 'report' },
  { group: 'Laporan', menu: 'Neraca', path: '/finance/reports/balance-sheet', key: 'finance.reports.balance_sheet', type: 'report' },
  { group: 'Laporan', menu: 'Arus Kas', path: '/finance/reports/cash-flow', key: 'finance.reports.cash_flow', type: 'report' },
  { group: 'Laporan', menu: 'Buku Besar', path: '/finance/reports/general-ledger', key: 'finance.reports.general_ledger', type: 'report',
    // "Semua akun" butuh > 60 detik di dev; pilih satu akun agar tes tetap cepat.
    extra: async (page) => {
      await page.getByPlaceholder('Cari no. / nama akun…').click()
      await page.keyboard.press('ArrowDown')
      await page.keyboard.press('Enter')
    } },
  { group: 'Laporan', menu: 'Perubahan Dana', path: '/finance/reports/fund-changes', key: 'finance.reports.fund_changes', type: 'report' },
  { group: 'Laporan', menu: 'Perubahan Dana Detail', path: '/finance/reports/fund-changes-detail', key: 'finance.reports.fund_changes_detail', type: 'report', heading: /Perubahan Dana — Rincian per Akun/i },
  { group: 'Laporan', menu: 'Penghimpunan Dana', path: '/finance/reports/fund-collection', key: 'finance.reports.fund_collection', type: 'report' },
  { group: 'Laporan', menu: 'Penyaluran Dana', path: '/finance/reports/fund-distribution', key: 'finance.reports.fund_distribution', type: 'report' },
  { group: 'Laporan', menu: 'Penerimaan Amil', path: '/finance/reports/amil-receipt', key: 'finance.reports.amil_receipt', type: 'report' },
  { group: 'Laporan', menu: 'Pengeluaran Amil', path: '/finance/reports/amil-expense', key: 'finance.reports.amil_expense', type: 'report' },
  { group: 'Laporan', menu: 'Piutang pada Karyawan', path: '/finance/reports/employee-receivable', key: 'finance.reports.employee_receivable', type: 'report' },
  { group: 'Laporan', menu: 'Piutang pada Non-Karyawan', path: '/finance/reports/non-employee-receivable', key: 'finance.reports.non_employee_receivable', type: 'report' },
  { group: 'Laporan', menu: 'Rekapitulasi Uang Muka', path: '/finance/reports/activity-cash-advance', key: 'finance.reports.activity_cash_advance', type: 'report', heading: /Rekapitulasi Uang Muka Kegiatan/i },
  { group: 'Laporan', menu: 'List Transaksi Uang Muka', path: '/finance/reports/cash-advance-list', key: 'finance.reports.cash_advance_list', type: 'report', heading: /List Transaksi Uang Muka Kegiatan/i },
  { group: 'Laporan', menu: 'Realisasi Project (Memo)', path: '/finance/reports/memo-realization', key: 'finance.reports.memo_realization', type: 'report', heading: /Laporan Realisasi Project \(Memo\)/i },
  { group: 'Laporan', menu: 'Piutang Realisasi Penyaluran', path: '/finance/reports/receivable-realization', key: 'finance.reports.receivable_realization', type: 'report' },
  { group: 'Laporan', menu: 'List Transaksi UPZ', path: '/finance/reports/upz', key: 'finance.reports.upz', type: 'report' },
  { group: 'Monitoring', menu: 'Otorisasi', path: '/finance/monitoring/authorization', key: 'finance.monitoring.authorization', type: 'list' },
  { group: 'Monitoring', menu: 'Riwayat Submission', path: '/finance/monitoring/history', key: 'finance.monitoring.history', type: 'list' },
]

const groups = {
  Dashboard: 'dashboard', 'Master Data': 'master', Anggaran: 'budget', Transaksi: 'transaction',
  Inquiry: 'inquiry', Upload: 'upload', Laporan: 'report', Monitoring: 'monitoring',
}

export const scenarios = menuScenarios('finance', groups, menus)
