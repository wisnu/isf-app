import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-history-detail',
  version: 1,
  title: 'Detail Transaksi',
  menu_key: 'finance.transactions.history',
  steps: [
    {
      title: 'Detail satu transaksi',
      body: 'Halaman ini menampilkan data transaksi dan jurnal yang terbentuk. Gunakan tombol panah di kiri atas untuk kembali ke daftar.',
    },
    {
      target: 'transaction-history-detail.header',
      placement: 'bottom',
      title: 'Data transaksi',
      body: 'Berisi nomor, rekening, tanggal, nominal, donatur, cabang, serta status otorisasi dan status Posted.',
    },
    {
      target: 'transaction-history-detail.actions',
      placement: 'bottom',
      title: 'Re-post & Hapus',
      body: 'Re-post Jurnal hanya muncul bila jurnal belum dibuat. Hapus Transaksi meminta konfirmasi; bila transaksi sudah terotorisasi, penghapusan masuk antrean persetujuan supervisor. Tombol tidak muncul untuk transaksi dari sistem lain.',
    },
    {
      target: 'transaction-history-detail.journal',
      placement: 'top',
      title: 'Jurnal',
      body: 'Daftar baris jurnal: kode akun, nama akun, debit, kredit, dan keterangan. Bila kosong, jurnal belum dibuat.',
    },
  ],
} satisfies GuideDef
