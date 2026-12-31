import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-realization-non-regular',
  version: 1,
  title: 'Laporan Program Penyaluran Non Rutin',
  menu_key: 'distribution.report.realization-non-regular',
  steps: [
    {
      title: 'Realisasi program non rutin',
      body: 'Laporan ini menampilkan realisasi program non rutin beserta sumber dana dan proposalnya. Data tidak dimuat otomatis.',
    },
    {
      target: 'dist-report.filters',
      title: 'Atur saringan',
      body: 'Isi awal periode dan akhir periode. Saat dibuka keduanya berisi tanggal hari ini, jadi lebarkan dulu rentangnya. Nominal Max awalnya 3.000.000, jadi naikkan bila ingin melihat realisasi yang lebih besar.',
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
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Bila realisasi yang dicari tidak muncul, periksa lagi Nominal Min dan Nominal Max.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Bila realisasi yang dicari tidak muncul, periksa lagi Nominal Min dan Nominal Max.',
    },
    {
      target: 'dist-report.export',
      title: 'Export Excel',
      body: 'Tombol ini aktif bila laporan yang tampil ada isinya. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
