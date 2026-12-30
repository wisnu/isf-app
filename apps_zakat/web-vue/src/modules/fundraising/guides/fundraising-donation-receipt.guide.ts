import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donation-receipt',
  version: 1,
  title: 'Kwitansi Donasi',
  menu_key: 'fundraising.donation.confirm',
  steps: [
    {
      title: 'Kwitansi',
      body: 'Tampilan kwitansi satu transaksi donasi. Transaksi yang belum diotorisasi diberi tanda "Belum diotorisasi".',
    },
    {
      target: 'donation-receipt.document',
      placement: 'top',
      title: 'Isi kwitansi',
      body: 'Penerimaan dari, terbilang, tanggal bayar, kas/bank, dan rincian akun beserta total.',
    },
    {
      target: 'donation-receipt.print',
      placement: 'bottom',
      title: 'Cetak Kwitansi',
      body: 'Klik untuk mencetak. Tombol Kembali membawa Anda ke daftar konfirmasi donasi.',
    },
  ],
} satisfies GuideDef
