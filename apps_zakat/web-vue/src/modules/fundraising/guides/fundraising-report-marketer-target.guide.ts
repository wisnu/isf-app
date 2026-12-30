import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-marketer-target',
  version: 1,
  title: 'Laporan Target ZIS Account Manager',
  menu_key: 'fundraising.report.marketer-target',
  steps: [
    {
      title: 'Laporan Target ZIS Account Manager',
      body: 'Target dan realisasi penghimpunan per ZIS Account Manager dalam satu tahun.',
    },
    {
      target: 'marketer-target.filters',
      placement: 'bottom',
      title: 'Filter tahun',
      body: 'Isi Tahun laporan. Realisasi mengikuti cabang pengguna, sedangkan target bersifat global.',
    },
    {
      title: 'Ringkasan',
      body: 'Setelah data tampil, kartu di atas tabel menampilkan Total Target dan Total Realisasi.',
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
