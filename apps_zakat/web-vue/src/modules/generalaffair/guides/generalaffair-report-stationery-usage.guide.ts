import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — Lap. Pemakaian ATK. Komponen halaman: StationeryTxReportPage. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-report-stationery-usage',
  version: 1,
  title: 'Lap. Pemakaian ATK',
  menu_key: 'generalaffair.report.stationery-usage',
  steps: [
    {
      title: 'Lap. Pemakaian ATK',
      body: 'Laporan pemakaian ATK pada periode tertentu, satu baris per ATK. Data tidak dimuat otomatis; atur filter lalu klik Tampilkan.',
    },
    {
      target: 'stationery-report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Tanggal Awal dan Tanggal Akhir wajib diisi. ATK boleh dikosongkan untuk semua ATK. Pilihan Cabang hanya tampil bila Anda punya akses semua cabang.',
    },
    {
      target: 'stationery-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat laporan sesuai filter. Tabel berisi No. Transaksi, Tanggal, Cabang, Kode dan Nama ATK, Satuan, Qty, Keterangan, dan Diinput.',
    },
    {
      target: 'stationery-report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke file Excel. Tombol aktif setelah laporan ditampilkan.',
    },
  ],
} satisfies GuideDef
