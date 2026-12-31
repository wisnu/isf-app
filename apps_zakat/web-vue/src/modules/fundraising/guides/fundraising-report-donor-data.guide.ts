import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-donor-data',
  version: 1,
  title: 'Laporan Data Donatur',
  menu_key: 'fundraising.report.donor-data',
  steps: [
    {
      title: 'Laporan Data Donatur',
      body: 'Daftar donatur individu dan korporat beserta data profilnya.',
    },
    {
      target: 'donor-data.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Pilih Jenis Donatur (Semua, Individu, atau Korporat) dan, bila perlu, rentang Tanggal Bergabung. Kedua tanggal boleh dikosongkan.',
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
