import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-hc-recap',
  version: 1,
  title: 'Laporan Rekap Data Human Capital',
  menu_key: 'fundraising.report.hc-recap',
  steps: [
    {
      title: 'Laporan Rekap Data Human Capital',
      body: 'Rekap donasi karyawan (upload HC) per donatur pada rentang tanggal batch.',
    },
    {
      target: 'hc-recap.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Isi Tanggal Dari dan Sampai untuk rentang tanggal batch upload.',
    },
    {
      title: 'Total Donasi',
      body: 'Setelah data tampil, kartu Total Donasi menjumlahkan seluruh hasil.',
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
