import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-receivable-create',
  version: 1,
  title: 'Input Piutang',
  routes: ['finance-transactions-receivable-edit'],
  menu_key: 'finance.transactions.receivable',
  steps: [
    {
      title: 'Mencatat pinjam atau bayar piutang',
      body: 'Halaman ini membuat atau mengubah transaksi pinjam dan bayar piutang. Halaman yang sama dipakai saat Edit.',
    },
    {
      target: 'receivable.type',
      placement: 'bottom',
      title: 'Jenis Transaksi & tanggal',
      body: 'Pilih Pinjam (EAR) atau Bayar (PEAR), lalu isi Tanggal Transaksi.',
    },
    {
      target: 'receivable.channel',
      placement: 'bottom',
      title: 'Channel',
      body: 'Pilih Kas/Bank lalu cari rekeningnya, atau Rekening Ledger lalu isi kode GL Account. Isian ini wajib.',
    },
    {
      target: 'receivable.debtor',
      placement: 'top',
      title: 'Debitur',
      body: 'Cari debitur berdasarkan nama atau kode. Tipe Debitur (Karyawan atau Non-Karyawan) terisi otomatis dari pilihan.',
    },
    {
      target: 'receivable.form',
      placement: 'right',
      title: 'Isian lain',
      body: 'Nominal wajib dan harus lebih dari 0. No. Referensi, Kasir, dan Keterangan opsional. Transaksi yang dibatalkan tidak bisa diubah.',
    },
    {
      target: 'receivable.submit',
      placement: 'top',
      title: 'Simpan Piutang',
      body: 'Bila langsung disetujui, transaksi tercatat; bila tidak, dikirim untuk otorisasi dan statusnya ditampilkan.',
    },
  ],
} satisfies GuideDef
