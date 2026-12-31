import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-general-transaction',
  version: 1,
  title: 'List Transaksi Umum',
  menu_key: 'finance.reports.general_transaction',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Daftar transaksi umum per cabang dan periode. Atur filter, klik Tampilkan, lalu baca atau ekspor hasilnya.',
    },
    {
      target: 'general-transaction.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Cabang: pilih satu cabang atau "Semua cabang" (bila akun Anda diizinkan).\nIsi Dari Tanggal dan Sampai Tanggal untuk periode transaksi.',
    },
    {
      target: 'general-transaction.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'general-transaction.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Setiap transaksi tampil sebagai satu kartu: no. transaksi, tanggal, inputer, dan keterangan di bagian atas, lalu daftar itemnya (akun, D/K, nominal, keterangan, budget).',
    },
    {
      target: 'general-transaction.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Hasil melebihi 50.000 baris akan diberi peringatan: persempit tanggal atau pilih satu cabang sebelum export.',
    },
  ],
} satisfies GuideDef
