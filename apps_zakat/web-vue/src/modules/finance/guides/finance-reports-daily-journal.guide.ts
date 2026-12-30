import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-daily-journal',
  version: 1,
  title: 'Laporan Jurnal Harian',
  menu_key: 'finance.reports.daily_journal',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Daftar jurnal transaksi per cabang dan periode. Atur filter, klik Tampilkan, lalu baca atau ekspor hasilnya.',
    },
    {
      target: 'daily-journal.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Cabang: pilih satu cabang atau "Semua cabang" (bila akun Anda diizinkan). Bila akun Anda hanya punya satu cabang, pilihan ini terkunci pada cabang tersebut.\nIsi Dari Tanggal dan Sampai Tanggal untuk periode jurnal.',
    },
    {
      target: 'daily-journal.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'daily-journal.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Menampilkan tiap baris jurnal: tanggal, no. transaksi, akun, sub-akun, keterangan, debet, kredit, dan inputer. Gunakan navigasi halaman di atas tabel bila datanya banyak.',
    },
    {
      target: 'daily-journal.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Hasil melebihi 50.000 baris akan diberi peringatan: persempit tanggal atau pilih satu cabang sebelum export.',
    },
  ],
} satisfies GuideDef
