import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-top-donor',
  version: 1,
  title: 'Laporan Top Donatur',
  menu_key: 'fundraising.report.top-donor',
  steps: [
    {
      title: 'Laporan Top Donatur',
      body: 'Donatur dengan total donasi terbesar pada rentang tanggal tertentu.',
    },
    {
      target: 'top-donor.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Isi Tanggal Dari dan Sampai. Limit (opsional, 1–1000) membatasi jumlah donatur teratas; kosongkan untuk menampilkan semua.',
    },
    {
      target: 'report.actions',
      placement: 'top',
      title: 'Tampilkan dan Export Excel',
      body: 'Data tidak dimuat otomatis. Klik Tampilkan untuk memuat hasil; tombol Export Excel baru aktif setelah data tampil.',
    },
    {
      target: 'report.table',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Hasil tampil di tabel dengan paginasi di atas tabel. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
    },
  ],
} satisfies GuideDef
