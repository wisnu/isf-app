import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-hc-upload',
  version: 1,
  title: 'Laporan Upload Data Human Capital',
  menu_key: 'fundraising.report.hc-upload',
  steps: [
    {
      title: 'Laporan Upload Data Human Capital',
      body: 'Hasil upload donasi karyawan per batch: donasi, donatur baru, resign, dan belum SI.',
    },
    {
      target: 'hc-upload.filters',
      placement: 'bottom',
      title: 'Pilih batch',
      body: 'Pilih satu Batch Upload dari daftar. Laporan ini menampilkan satu batch pada satu waktu.',
    },
    {
      target: 'hc-upload.tabs',
      placement: 'bottom',
      title: 'Tab hasil',
      body: 'Setelah data tampil, pindah antar tab: Data Donasi, Donatur Baru, Donatur Resign, dan Donatur Belum SI.',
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
