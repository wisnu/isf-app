import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-realization-by-mustahiq',
  version: 1,
  title: 'Laporan Penyaluran Per Mustahiq',
  menu_key: 'distribution.report.realization-by-mustahiq',
  steps: [
    {
      title: 'Bantuan yang diterima mustahiq',
      body: 'Laporan ini menampilkan bantuan yang sudah direalisasi untuk setiap mustahiq. Data tidak dimuat otomatis.',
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
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Baris diurutkan menurut nama mustahiq. Satu mustahiq dapat muncul beberapa kali bila menerima lebih dari satu bantuan.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Baris diurutkan menurut nama mustahiq. Satu mustahiq dapat muncul beberapa kali bila menerima lebih dari satu bantuan.',
    },
    {
      target: 'dist-report.export',
      title: 'Export Excel',
      body: 'Tombol ini aktif bila laporan yang tampil ada isinya. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
