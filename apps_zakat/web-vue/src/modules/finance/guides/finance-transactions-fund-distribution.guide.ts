import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-fund-distribution',
  version: 1,
  title: 'Penyaluran Dana',
  menu_key: 'finance.transactions.fund_distribution',
  steps: [
    {
      title: 'Daftar penyaluran dana',
      body: 'Halaman ini menampilkan transaksi pengeluaran ZIS beserta draft dan pengajuan Anda yang belum selesai diotorisasi.',
    },
    {
      target: 'fund-distribution-list.filters',
      placement: 'bottom',
      title: 'Atur periode & cari',
      body: 'Data hari ini langsung dimuat saat halaman dibuka. Untuk periode lain, pilih tanggal Dari dan Sampai atau ketik No. Transaksi, lalu klik Tampilkan.',
    },
    {
      target: 'fund-distribution-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah transaksi pada periode terpilih. Angka "+ N draft/pending" adalah pengajuan Anda yang belum disetujui.',
    },
    {
      target: 'fund-distribution-list.table',
      placement: 'top',
      title: 'Draft dan transaksi',
      body: 'Baris berlatar kuning adalah Draft/pengajuan: Draft bisa di-Submit atau di-Edit, pengajuan yang ditolak bisa di-Revisi atau di-Hapus. Baris lain adalah transaksi yang sudah tercatat; klik untuk melihat rinciannya.',
    },
    {
      target: 'fund-distribution-list.create',
      placement: 'left',
      title: 'Input Penyaluran',
      body: 'Buka formulir untuk mencatat penyaluran dana baru.',
    },
  ],
} satisfies GuideDef
