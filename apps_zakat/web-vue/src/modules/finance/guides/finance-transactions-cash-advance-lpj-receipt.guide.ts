import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-cash-advance-lpj-receipt',
  version: 1,
  title: 'Kwitansi LPJ Uang Muka',
  menu_key: 'finance.transactions.cash_advance_lpj',
  steps: [
    {
      title: 'Kwitansi pengembalian uang muka',
      body: 'Halaman ini menampilkan kwitansi pengembalian uang muka yang siap dicetak.',
    },
    {
      target: 'cash-advance-lpj-receipt.receipt',
      placement: 'top',
      title: 'Isi kwitansi',
      body: 'Memuat nomor transaksi, penerima, referensi penyerahan, nilai beserta terbilang, rincian akun, dan jumlah yang dikembalikan ke kas.',
    },
    {
      target: 'cash-advance-lpj-receipt.print',
      placement: 'bottom',
      title: 'Cetak Kwitansi',
      body: 'Membuka dialog cetak browser. Tombol Kembali dan tombol cetak tidak ikut tercetak.',
    },
  ],
} satisfies GuideDef
