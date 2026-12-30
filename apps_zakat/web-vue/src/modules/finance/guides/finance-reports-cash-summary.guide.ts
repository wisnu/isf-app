import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-cash-summary',
  version: 1,
  title: 'Rekapitulasi Transaksi Kas/Bank',
  menu_key: 'finance.reports.cash_summary',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Ringkasan saldo awal, mutasi, dan saldo akhir untuk setiap rekening kas/bank dalam satu cabang. Atur filter lalu klik Tampilkan.',
    },
    {
      target: 'cash-summary.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih Cabang (wajib), lalu isi Dari Tanggal dan Sampai Tanggal. Tombol Tampilkan baru aktif setelah cabang terpilih.',
    },
    {
      target: 'cash-summary.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'cash-summary.summary',
      placement: 'bottom',
      title: 'Total keseluruhan',
      body: 'Kartu Total Saldo Awal, Total Debet, Total Kredit, dan Total Saldo Akhir dari semua rekening. Muncul setelah Tampilkan.',
    },
    {
      target: 'cash-summary.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Rekening dikelompokkan per valuta. Tiap baris menampilkan Saldo Awal, Debet, Kredit, Total, dan Saldo Akhir; baris subtotal mengikuti tiap kelompok.',
    },
    {
      target: 'cash-summary.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
