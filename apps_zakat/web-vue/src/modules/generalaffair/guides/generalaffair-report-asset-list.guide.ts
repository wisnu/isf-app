import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-report-asset-list',
  version: 1,
  title: 'Laporan Daftar Aset',
  menu_key: 'generalaffair.report.asset-list',
  steps: [
    {
      title: 'Laporan daftar aset',
      body: 'Data laporan tidak dimuat otomatis. Atur filter lebih dulu, lalu klik Tampilkan.',
    },
    {
      target: 'asset-report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Saring menurut Jenis Asset, Kategori Aset, Status, dan rentang Tgl Perolehan. Pengguna akses semua cabang juga bisa memilih Cabang.',
    },
    {
      target: 'asset-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat laporan sesuai filter. Sebelum ini tabel masih kosong.',
    },
    {
      target: 'asset-report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Aktif setelah laporan ditampilkan. Mengunduh hasil laporan ke file Excel.',
    },
    {
      target: 'asset-report.empty',
      placement: 'top',
      title: 'Area laporan',
      body: 'Setelah Tampilkan, area ini berisi ringkasan total dan tabel laporan berhalaman.',
    },
  ],
} satisfies GuideDef
