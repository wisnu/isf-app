import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-cash-advance-lpj',
  version: 1,
  title: 'LPJ Uang Muka',
  menu_key: 'finance.transactions.cash_advance_lpj',
  steps: [
    {
      title: 'Daftar pengembalian (LPJ) uang muka',
      body: 'Halaman ini menampilkan pertanggungjawaban (LPJ) dan pengembalian uang muka karyawan.',
    },
    {
      target: 'cash-advance-lpj-list.filters',
      placement: 'bottom',
      title: 'Atur periode & karyawan',
      body: 'Data hari ini langsung dimuat saat halaman dibuka. Untuk periode lain, pilih tanggal Dari dan Sampai, lalu klik Tampilkan. Karyawan bersifat opsional: ketik nama atau nomor karyawan untuk mempersempit daftar.',
    },
    {
      target: 'cash-advance-lpj-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah data pada periode terpilih. Gunakan tombol halaman bila datanya banyak.',
    },
    {
      target: 'cash-advance-lpj-list.table',
      placement: 'top',
      title: 'Tabel pengembalian',
      body: 'Setiap baris menampilkan No. Transaksi, tanggal, karyawan, nominal, dan status persetujuan.',
    },
    {
      target: 'cash-advance-lpj-list.receipt',
      placement: 'left',
      title: 'Cetak Kwitansi',
      body: 'Untuk transaksi yang sudah disetujui, ikon printer membuka kwitansi pengembalian yang siap dicetak.',
    },
    {
      target: 'cash-advance-lpj-list.create',
      placement: 'left',
      title: 'Input Baru',
      body: 'Buka formulir untuk mencatat LPJ uang muka baru.',
    },
  ],
} satisfies GuideDef
