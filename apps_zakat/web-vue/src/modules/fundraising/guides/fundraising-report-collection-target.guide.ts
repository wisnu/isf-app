import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-report-collection-target',
  version: 1,
  title: 'Laporan Target Penghimpunan',
  menu_key: 'fundraising.report.collection-target',
  steps: [
    {
      title: 'Laporan Target Penghimpunan',
      body: 'Target dan realisasi penghimpunan per produk dalam satu tahun.',
    },
    {
      target: 'collection-target.filters',
      placement: 'bottom',
      title: 'Filter tahun',
      body: 'Isi Tahun laporan. Realisasi mengikuti cabang pengguna, sedangkan target bersifat global.',
    },
    {
      title: 'Ringkasan',
      body: 'Setelah data tampil, kartu di atas tabel menampilkan Total Target, Total Realisasi, dan Pencapaian (%).',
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
