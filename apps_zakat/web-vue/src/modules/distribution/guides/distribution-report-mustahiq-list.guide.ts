import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-report-mustahiq-list',
  version: 1,
  title: 'Laporan Daftar Mustahiq',
  menu_key: 'distribution.report.mustahiq-list',
  steps: [
    {
      title: 'Mustahiq dan programnya',
      body: 'Laporan ini menampilkan mustahiq beserta program yang direncanakan untuknya. Data tidak dimuat otomatis.',
    },
    {
      target: 'dist-report.filters',
      title: 'Atur saringan',
      body: 'Pilih Golongan, Program, atau rentang tanggal program. Semua saringan boleh dikosongkan, tetapi hasilnya bisa sangat banyak.',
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
      body: 'Laporan muncul di area ini setelah Anda klik Tampilkan. Satu mustahiq dapat muncul beberapa kali bila punya lebih dari satu program.',
    },
    {
      target: 'dist-report.table',
      placement: 'top',
      title: 'Membaca hasil',
      body: 'Satu mustahiq dapat muncul beberapa kali bila punya lebih dari satu program.',
    },
    {
      target: 'dist-report.export',
      title: 'Export Excel',
      body: 'Tombol ini aktif bila laporan yang tampil ada isinya. File Excel memakai saringan yang sedang terisi, jadi klik Tampilkan lagi bila saringan baru saja diubah.',
    },
  ],
} satisfies GuideDef
