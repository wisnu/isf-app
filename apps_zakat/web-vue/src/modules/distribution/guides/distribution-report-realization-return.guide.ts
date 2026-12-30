import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-realization-return',
  version: 1,
  title: 'Laporan Pengembalian Realisasi',
  menu_key: 'distribution.report.realization-return',
  steps: [
    {
      title: 'Dana yang dikembalikan',
      body: 'Laporan ini menampilkan pengembalian dana realisasi beserta rincian biayanya. Data tidak dimuat otomatis.',
    },
    {
      target: 'dist-report.filters',
      title: 'Atur saringan',
      body: 'Isi awal periode dan akhir periode. Saat dibuka keduanya berisi tanggal hari ini, jadi lebarkan dulu rentangnya.',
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
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Pengembalian terbaru ada di baris atas. Bila di sebelah Nominal Kembali ada tulisan jumlah item, klik untuk membuka rincian biayanya.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Pengembalian terbaru ada di baris atas. Bila di sebelah Nominal Kembali ada tulisan jumlah item, klik untuk membuka rincian biayanya.',
    },
    {
      target: 'dist-report.export',
      title: 'Unduh Excel',
      body: 'Tombol ini aktif setelah laporan ditampilkan. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
