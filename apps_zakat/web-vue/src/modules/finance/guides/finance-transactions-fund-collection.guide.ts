import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-fund-collection',
  version: 1,
  title: 'Penghimpunan Dana',
  menu_key: 'finance.transactions.fund_collection',
  steps: [
    {
      title: 'Daftar penghimpunan dana',
      body: 'Halaman ini menampilkan transaksi penerimaan ZIS beserta draft dan pengajuan Anda yang belum selesai diotorisasi.',
    },
    {
      target: 'fund-collection-list.filters',
      placement: 'bottom',
      title: 'Atur periode & cari',
      body: 'Data hari ini langsung dimuat saat halaman dibuka. Untuk periode lain, pilih tanggal Dari dan Sampai atau ketik No. Transaksi, lalu klik Tampilkan.',
    },
    {
      target: 'fund-collection-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah transaksi pada periode terpilih. Angka "+ N draft/pending" adalah pengajuan Anda yang belum disetujui.',
    },
    {
      target: 'fund-collection-list.table',
      placement: 'top',
      title: 'Draft dan transaksi',
      body: 'Baris berlatar kuning adalah Draft/pengajuan. Draft bisa di-Submit atau di-Edit; pengajuan yang ditolak bisa di-Revisi atau di-Hapus (arahkan kursor ke "Alasan" untuk melihat alasan penolakan). Klik baris transaksi untuk membuka rincian dan jurnalnya.',
    },
    {
      target: 'fund-collection-list.create',
      placement: 'left',
      title: 'Input Penghimpunan',
      body: 'Buka formulir untuk mencatat penerimaan dana baru.',
    },
  ],
} satisfies GuideDef
