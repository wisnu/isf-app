import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-export-website-new',
  version: 1,
  title: 'Export Donasi Website (Range Tanggal)',
  menu_key: 'fundraising.report.export-penghimpunan-website-new',
  steps: [
    {
      title: 'Export Donasi Website',
      body: 'Mengekspor data donasi berdasarkan rentang tanggal transaksi, lengkap dengan detail donor dan rincian produk, ke file Excel.',
    },
    {
      target: 'export-website.filters',
      placement: 'bottom',
      title: 'Atur rentang tanggal',
      body: 'Isi Periode Tanggal dan s/d. Keduanya wajib diisi.',
    },
    {
      target: 'export-website.download',
      placement: 'top',
      title: 'Download Excel',
      body: 'Aktif setelah kedua tanggal terisi. Klik untuk mengunduh file Excel.',
    },
  ],
} satisfies GuideDef
