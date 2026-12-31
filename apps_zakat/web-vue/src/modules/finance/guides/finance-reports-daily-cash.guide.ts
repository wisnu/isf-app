import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-daily-cash',
  version: 1,
  title: 'Transaksi Kas/Bank Harian',
  menu_key: 'finance.reports.daily_cash',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Mutasi satu rekening kas/bank beserta saldo berjalannya dalam satu periode. Pilih rekening, klik Tampilkan, lalu baca atau ekspor hasilnya.',
    },
    {
      target: 'daily-cash.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih Cabang, lalu Rekening (ketik no. atau nama untuk mencari), lalu isi Dari Tanggal dan Sampai Tanggal. Rekening wajib dipilih sebelum Tampilkan bisa diklik.',
    },
    {
      target: 'daily-cash.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'daily-cash.summary',
      placement: 'bottom',
      title: 'Ringkasan saldo',
      body: 'Kartu Saldo Awal, Total Debet, Total Kredit, dan Saldo Akhir untuk rekening dan periode yang dipilih. Muncul setelah Tampilkan.',
    },
    {
      target: 'daily-cash.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Rincian mutasi per baris: tanggal, no. transaksi, D/K, nominal, saldo, keterangan, referensi, inputer, dan status. Kolom Saldo adalah saldo berjalan setelah mutasi tersebut.',
    },
    {
      target: 'daily-cash.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Hasil melebihi 50.000 baris akan diberi peringatan: persempit tanggal sebelum export.',
    },
  ],
} satisfies GuideDef
