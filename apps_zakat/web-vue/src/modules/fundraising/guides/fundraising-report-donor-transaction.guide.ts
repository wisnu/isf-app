import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-donor-transaction',
  version: 1,
  title: 'Laporan Transaksi Per Donatur',
  menu_key: 'fundraising.report.donor-transaction',
  steps: [
    {
      title: 'Laporan Transaksi Per Donatur',
      body: 'Riwayat transaksi donasi per donatur, dibagi Rutin dan Non Rutin.',
    },
    {
      target: 'donor-transaction.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Isi Tanggal Dari dan Sampai. Untuk satu donatur saja, ketik minimal 2 karakter di kolom Donatur lalu pilih; kosongkan untuk semua donatur.',
    },
    {
      title: 'Ringkasan total',
      body: 'Setelah data tampil, tiga kartu di atas tabel menampilkan Total Rutin, Total Non Rutin, dan Total.',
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
