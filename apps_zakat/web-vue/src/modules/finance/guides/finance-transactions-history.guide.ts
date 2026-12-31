import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-history',
  version: 1,
  title: 'Histori Transaksi',
  menu_key: 'finance.transactions.history',
  steps: [
    {
      title: 'Telusuri histori transaksi',
      body: 'Halaman ini mencari transaksi keuangan berdasarkan periode dan filter. Pilih filter di panel kiri lalu klik Tampilkan.',
    },
    {
      target: 'transaction-history.filters',
      placement: 'right',
      title: 'Panel filter',
      body: 'Atur Periode, Tipe Tanggal (Aktual atau Transaksi), Urut Berdasar, kolom pencarian beserta kata kuncinya, dan Rekening Kas/Bank. Tombol reset mengembalikan filter ke awal.',
    },
    {
      target: 'transaction-history.search',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Menjalankan pencarian. Data tidak dimuat otomatis saat halaman dibuka.',
    },
    {
      target: 'transaction-history.export',
      placement: 'bottom',
      title: 'Export XLSX',
      body: 'Muncul setelah ada hasil; mengunduh hasil pencarian ke berkas Excel.',
    },
    {
      target: 'transaction-history.table',
      placement: 'top',
      title: 'Daftar transaksi',
      body: 'Klik baris untuk membuka detail transaksi dan jurnalnya. Kolom Status menunjukkan status otorisasi, kolom Posted menunjukkan apakah jurnal sudah dibuat.',
    },
    {
      target: 'transaction-history.delete',
      placement: 'left',
      title: 'Hapus transaksi',
      body: 'Tombol Hapus meminta konfirmasi dulu. Tidak tersedia untuk transaksi yang berasal dari sistem lain atau yang sudah dalam proses penghapusan.',
    },
  ],
} satisfies GuideDef
