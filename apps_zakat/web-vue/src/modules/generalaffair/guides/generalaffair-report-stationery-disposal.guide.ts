import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — Lap. ATK Hilang/Rusak. Komponen halaman: StationeryTxReportPage. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-report-stationery-disposal',
  version: 1,
  title: 'Lap. ATK Hilang/Rusak',
  menu_key: 'generalaffair.report.stationery-disposal',
  steps: [
    {
      title: 'Lap. ATK Hilang/Rusak',
      body: 'Laporan ATK hilang/rusak pada periode tertentu, satu baris per ATK. Data tidak dimuat otomatis; atur filter lalu klik Tampilkan.',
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
