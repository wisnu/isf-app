import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-marketer-data',
  version: 1,
  title: 'Laporan Data ZIS Account Manager',
  menu_key: 'fundraising.report.marketer-data',
  steps: [
    {
      title: 'Laporan Data ZIS Account Manager',
      body: 'Daftar ZIS Account Manager internal atau eksternal.',
    },
    {
      target: 'marketer-data.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Pilih Jenis (Internal atau Eksternal). Rentang Tanggal Bergabung bersifat opsional.',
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
