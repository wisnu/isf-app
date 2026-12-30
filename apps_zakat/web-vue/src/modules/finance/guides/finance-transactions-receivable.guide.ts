import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-receivable',
  version: 1,
  title: 'Piutang (Pinjam/Bayar)',
  menu_key: 'finance.transactions.receivable',
  steps: [
    {
      title: 'Daftar piutang',
      body: 'Halaman ini mengelola transaksi pinjam dan bayar piutang kepada karyawan maupun pihak eksternal (non-karyawan).',
    },
    {
      target: 'receivable-list.filters',
      placement: 'bottom',
      title: 'Atur periode & jenis',
      body: 'Pilih tanggal Dari dan Sampai, lalu saring menurut Jenis Transaksi (Pinjam atau Bayar) dan Tipe Debitur (Karyawan atau Non-Karyawan). Klik Tampilkan untuk menerapkan filter. Data hari ini langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'receivable-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah transaksi pada periode terpilih. Angka "+ N draft/pending" adalah pengajuan yang belum disetujui.',
    },
    {
      target: 'receivable-list.table',
      placement: 'top',
      title: 'Draft dan transaksi',
      body: 'Baris berlatar kuning adalah draft/pengajuan: Draft bisa di-Submit, pengajuan yang ditolak bisa di-Revisi atau di-Hapus. Pada transaksi yang sudah tercatat, tombol Edit membuka formulir perubahan.',
    },
    {
      target: 'receivable-list.edit',
      placement: 'left',
      title: 'Edit transaksi',
      body: 'Tombol Edit mengubah transaksi piutang tersebut. Transaksi berstatus dibatalkan tidak bisa diedit.',
    },
    {
      target: 'receivable-list.create',
      placement: 'left',
      title: 'Input Piutang',
      body: 'Buka formulir untuk mencatat pinjam atau bayar piutang baru.',
    },
  ],
} satisfies GuideDef
