import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-fund-transfer-create',
  version: 1,
  title: 'Input Transfer Antar Rekening',
  menu_key: 'finance.transactions.fund_transfer',
  steps: [
    {
      title: 'Memindahkan dana antar rekening',
      body: 'Halaman ini mencatat transfer dana dari satu rekening kas/bank ke rekening kas/bank lain.',
    },
    {
      target: 'fund-transfer.form',
      placement: 'right',
      title: 'Formulir',
      body: 'Tanggal Transaksi, Rekening Sumber, Rekening Tujuan, dan Nominal wajib diisi. Keterangan dan No. Referensi opsional.',
    },
    {
      target: 'fund-transfer.source',
      placement: 'right',
      title: 'Rekening Sumber',
      body: 'Cari berdasarkan nama atau nomor rekening. Nomor dan saldo rekening tampil di bawah pilihan.',
    },
    {
      target: 'fund-transfer.dest',
      placement: 'right',
      title: 'Rekening Tujuan',
      body: 'Harus berbeda dengan rekening sumber.',
    },
    {
      target: 'fund-transfer.amount',
      placement: 'right',
      title: 'Nominal',
      body: 'Jumlah transfer dalam rupiah; harus lebih dari 0.',
    },
    {
      target: 'fund-transfer.submit',
      placement: 'top',
      title: 'Simpan Transfer',
      body: 'Mengirim transfer. Bila langsung disetujui, nomor transaksi tersimpan; bila tidak, transfer menunggu otorisasi di menu Otorisasi.',
    },
  ],
} satisfies GuideDef
