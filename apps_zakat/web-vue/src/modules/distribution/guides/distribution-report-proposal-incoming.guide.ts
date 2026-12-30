import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-proposal-incoming',
  version: 1,
  title: 'Laporan Proposal Masuk',
  menu_key: 'distribution.report.proposal-incoming',
  steps: [
    {
      title: 'Proposal dan realisasinya',
      body: 'Laporan ini menampilkan proposal yang masuk beserta realisasinya bila sudah ada. Data tidak dimuat otomatis.',
    },
    {
      target: 'dist-report.filters',
      title: 'Atur saringan',
      body: 'Rentangnya memakai tanggal proposal dan awalnya berisi awal bulan sampai hari ini. Mustahiq boleh dikosongkan untuk melihat semuanya.',
    },
    {
      target: 'dist-report.show',
      title: 'Tampilkan laporan',
      body: 'Klik Tampilkan setiap kali saringan selesai diubah.',
    },
    {
      target: 'dist-report.empty',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Proposal terbaru ada di baris atas. Tanggal realisasi, nominal realisasi, dan nomor memo hanya terisi untuk proposal yang sudah direalisasi.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Proposal terbaru ada di baris atas. Tanggal realisasi, nominal realisasi, dan nomor memo hanya terisi untuk proposal yang sudah direalisasi.',
    },
    {
      target: 'dist-report.export',
      title: 'Export Excel',
      body: 'Tombol ini aktif bila laporan yang tampil ada isinya. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
