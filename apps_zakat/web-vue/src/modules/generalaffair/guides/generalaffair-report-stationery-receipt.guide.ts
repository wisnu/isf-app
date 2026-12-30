import type { GuideDef } from '@/shared/guide/types'

/** Satu komponen (StationeryTxReportPage) dipakai empat laporan transaksi ATK. */
export default {
  id: 'generalaffair-report-stationery-receipt',
  version: 1,
  title: 'Laporan Transaksi ATK',
  menu_key: 'generalaffair.report.stationery-receipt',
  routes: [
    'generalaffair-report-stationery-return',
    'generalaffair-report-stationery-usage',
    'generalaffair-report-stationery-disposal',
  ],
  steps: [
    {
      title: 'Laporan transaksi ATK',
      body: 'Laporan per baris ATK untuk satu jenis transaksi pada periode tertentu (Penerimaan, Retur, Pemakaian, atau ATK Hilang/Rusak, sesuai menu yang Anda buka). Data tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'stationery-report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Tanggal Awal dan Tanggal Akhir wajib diisi. ATK dapat dikosongkan untuk semua ATK. Pengguna akses semua cabang juga dapat memilih Cabang.',
    },
    {
      target: 'stationery-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat laporan sesuai filter.',
    },
    {
      target: 'stationery-report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Aktif setelah laporan ditampilkan. Mengunduh hasil laporan ke file Excel.',
    },
    {
      target: 'stationery-report.empty',
      placement: 'top',
      title: 'Area laporan',
      body: 'Sebelum Tampilkan, area ini kosong. Setelahnya berisi tabel laporan berhalaman.',
    },
  ],
} satisfies GuideDef
