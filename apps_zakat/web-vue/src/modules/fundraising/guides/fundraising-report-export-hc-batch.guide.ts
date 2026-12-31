import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-export-hc-batch',
  version: 1,
  title: 'Export Donasi HC Batch',
  menu_key: 'fundraising.report.export-penghimpunan-website-hc-batch',
  steps: [
    {
      title: 'Export Donasi HC Batch',
      body: 'Mengekspor data donasi berdasarkan periode batch upload HC ke file Excel. Halaman ini tidak menampilkan tabel.',
    },
    {
      target: 'export-hc-batch.filters',
      placement: 'bottom',
      title: 'Pilih periode upload',
      body: 'Pilih Periode Upload (batch) dari daftar. Bila daftar kosong, belum ada batch upload yang tersedia.',
    },
    {
      target: 'export-hc-batch.download',
      placement: 'top',
      title: 'Download Excel',
      body: 'Aktif setelah batch dipilih. Klik untuk mengunduh file Excel.',
    },
  ],
} satisfies GuideDef
