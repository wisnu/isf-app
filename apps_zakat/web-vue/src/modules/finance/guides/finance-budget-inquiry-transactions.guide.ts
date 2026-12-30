import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-inquiry-transactions',
  version: 1,
  title: 'Riwayat Transaksi Anggaran',
  menu_key: 'finance.budget.inquiry',
  steps: [
    {
      title: 'Transaksi per item anggaran',
      body: 'Halaman ini menampilkan transaksi realisasi dan pengembalian untuk satu item anggaran. Data tidak dimuat otomatis.',
    },
    {
      target: 'budget-transactions.info',
      placement: 'bottom',
      title: 'Identitas anggaran',
      body: 'Menampilkan pemilik budget, tahun, kode anggaran, kegiatan, dan rincian kebutuhan yang sedang dilihat.',
    },
    {
      target: 'budget-transactions.period',
      placement: 'bottom',
      title: 'Periode tanggal',
      body: 'Pilih rentang tanggal transaksi yang ingin ditampilkan.',
    },
    {
      target: 'budget-transactions.show',
      placement: 'bottom',
      title: 'Tampilkan Transaksi',
      body: 'Klik untuk memuat transaksi pada periode tersebut.',
    },
    {
      target: 'budget-transactions.table',
      placement: 'top',
      title: 'Daftar transaksi',
      body: 'Di bagian bawah tabel terdapat Total Realisasi, Total Pengembalian, dan Saldo.',
    },
  ],
} satisfies GuideDef
