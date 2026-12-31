import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-realization-regular',
  version: 1,
  title: 'Laporan Program Penyaluran Rutin',
  menu_key: 'distribution.report.realization-regular',
  steps: [
    {
      title: 'Realisasi program rutin',
      body: 'Laporan ini menampilkan realisasi program rutin beserta keadaan piutang dan LPJ-nya. Data tidak dimuat otomatis.',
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
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Realisasi terbaru ada di baris atas. Geser tabel ke samping untuk melihat semua kolom.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Realisasi terbaru ada di baris atas. Geser tabel ke samping untuk melihat semua kolom.',
    },
    {
      target: 'dist-report.export',
      title: 'Export Excel',
      body: 'Tombol ini aktif bila laporan yang tampil ada isinya. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
