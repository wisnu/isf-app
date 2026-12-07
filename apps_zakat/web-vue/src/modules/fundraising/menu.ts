import { Inbox, BookOpen, FileDown, MessageSquare, Settings2, UserCog, LayoutDashboard } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

export const fundraisingMenu: DomainConfig = {
  id: 'fundraising',
  label: 'Penghimpunan',
  sub: 'Data muzakki, donatur & penghimpunan dana',
  icon: Inbox,
  locked: false,
  defaultRoute: '/fundraising',
  groups: [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard,
      items: [
        { label: 'Overview', to: '/fundraising' },
      ],
    },
    {
      id: 'kegiatan',
      label: 'Kegiatan',
      icon: BookOpen,
      items: [
        { label: 'Data Donatur Korporat', to: '/fundraising/donors/corporate', menu_key: 'fundraising.donor.corporate' },
        { label: 'Data Donatur Individu', to: '/fundraising/donors/individual', menu_key: 'fundraising.donor.individual' },
        { label: 'Konfirmasi Donasi', to: '/fundraising/donation-confirm', menu_key: 'fundraising.donation.confirm' },
        { label: 'Cetak Bukti Setor Zakat', to: '/fundraising/bsz', menu_key: 'fundraising.donation.bsz' },
        // [FUND-MIGRATION 009]
        { label: 'Target Penghimpunan', to: '/fundraising/targets/collection', menu_key: 'fundraising.target.collection' },
        // FUND-MIGRATION 010
        { label: 'Histori Transaksi Donatur', to: '/fundraising/donors/history', menu_key: 'fundraising.donor.history' },
        { label: 'Non Aktivasi Donatur', to: '/fundraising/donors/inactivation', menu_key: 'fundraising.donor.inactivation' },
      ],
    },
    // [FUND-ZISAM] ZIS Account Manager
    {
      id: 'zisam',
      label: 'ZIS Account Manager',
      icon: UserCog,
      items: [
        { label: 'Data ZIS Account Manager Internal', to: '/fundraising/account-managers/internal', menu_key: 'fundraising.account-manager.internal' },
        { label: 'Data ZIS Account Manager Independen', to: '/fundraising/account-managers/external', menu_key: 'fundraising.account-manager.external' },
      ],
    },
    // FUND-GATEWAY: Notifikasi (Opsi A — template + log read-only)
    {
      id: 'notifikasi',
      label: 'Notifikasi',
      icon: MessageSquare,
      items: [
        { label: 'Pesan SMS Notifikasi', to: '/fundraising/notification/sms/template-donation', menu_key: 'fundraising.sms.template-donation' },
        { label: 'Pesan SMS Ulang Tahun', to: '/fundraising/notification/sms/template-birthday', menu_key: 'fundraising.sms.template-birthday' },
        { label: 'Pesan Email Notifikasi', to: '/fundraising/notification/email/template-donation', menu_key: 'fundraising.email.template-donation' },
        { label: 'Pesan Email Ulang Tahun', to: '/fundraising/notification/email/template-birthday', menu_key: 'fundraising.email.template-birthday' },
        { label: 'Pengaturan Pengirim Email', to: '/fundraising/notification/email/sender', menu_key: 'fundraising.email.sender-setting' },
        { label: 'SMS Log', to: '/fundraising/notification/sms/log', menu_key: 'fundraising.sms.log' },
        { label: 'SMS Log Dihapus', to: '/fundraising/notification/sms/log-deleted', menu_key: 'fundraising.sms.log-deleted' },
      ],
    },
    {
      id: 'laporan',
      label: 'Laporan',
      icon: FileDown,
      items: [
        { label: 'Export Donasi HC Batch', to: '/fundraising/report/export-collection-website-hc-batch', menu_key: 'fundraising.report.export-penghimpunan-website-hc-batch' },
        { label: 'Export Donasi Website (Baru)', to: '/fundraising/report/export-collection-website-new', menu_key: 'fundraising.report.export-penghimpunan-website-new' },
        // [FUND-MIGRATION 009] laporan
        { label: 'Laporan Data Donatur', to: '/fundraising/report/donor-data', menu_key: 'fundraising.report.donor-data' },
        { label: 'Laporan Top Donatur', to: '/fundraising/report/top-donor', menu_key: 'fundraising.report.top-donor' },
        { label: 'Laporan Transaksi Per Donatur', to: '/fundraising/report/donor-transaction', menu_key: 'fundraising.report.donor-transaction' },
        { label: 'Laporan Target Penghimpunan', to: '/fundraising/report/collection-target', menu_key: 'fundraising.report.collection-target' },
        { label: 'Laporan Upload Data Human Capital', to: '/fundraising/report/hc-upload', menu_key: 'fundraising.report.hc-upload' },
        { label: 'Laporan Rekap Data Human Capital', to: '/fundraising/report/hc-recap', menu_key: 'fundraising.report.hc-recap' },
        { label: 'Laporan Data ZIS Account Manager', to: '/fundraising/report/marketer-data', menu_key: 'fundraising.report.marketer-data' },
        { label: 'Laporan Target ZIS Account Manager', to: '/fundraising/report/marketer-target', menu_key: 'fundraising.report.marketer-target' },
      ],
    },
    // [FUND-MIGRATION 007] grup Parameter (grup fund lain: tambahkan item ke grup ini, jangan buat grup ganda)
    {
      id: 'parameter',
      label: 'Parameter',
      icon: Settings2,
      items: [
        { label: 'Kantor Wilayah Bank Mandiri', to: '/fundraising/parameter/work-area', menu_key: 'fundraising.parameter.work-area' },
        { label: 'Bidang Pekerjaan Donatur', to: '/fundraising/parameter/field-of-work', menu_key: 'fundraising.parameter.field-of-work' },
      ],
    },
  ],
}
