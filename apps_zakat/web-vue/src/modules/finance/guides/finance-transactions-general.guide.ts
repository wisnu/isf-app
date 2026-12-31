import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-general',
  version: 1,
  title: 'Transaksi Umum',
  menu_key: 'finance.transactions.general',
  steps: [
    {
      title: 'Daftar transaksi umum',
      body: 'Halaman ini menampilkan transaksi umum (jurnal manual) beserta status posting jurnalnya, termasuk draft dan pengajuan Anda.',
    },
    {
      target: 'general-transaction-list.filters',
      placement: 'bottom',
      title: 'Atur periode, status & cari',
      body: 'Pilih tanggal Dari dan Sampai, Status (Semua, Posted, atau Draft / Pending), dan kata kunci No. transaksi atau deskripsi, lalu klik Tampilkan. Data hari ini langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'general-transaction-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah transaksi pada periode terpilih. Angka "+ N draft/pending" adalah pengajuan yang belum disetujui.',
    },
    {
      target: 'general-transaction-list.table',
      placement: 'top',
      title: 'Draft dan transaksi',
      body: 'Baris berlatar kuning adalah draft/pengajuan; draft bisa dihapus lewat ikon tong sampah. Pada baris Posted, ikon pensil membuka detail dan ikon tong sampah membuka konfirmasi hapus.',
    },
    {
      target: 'general-transaction-list.create',
      placement: 'left',
      title: 'Input Transaksi',
      body: 'Buka formulir untuk membuat transaksi umum baru.',
    },
  ],
} satisfies GuideDef
