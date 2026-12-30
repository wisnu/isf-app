import type { GuideDef } from '@/shared/guide/types'

/** Satu komponen (StationeryTransactionPage) dipakai lima menu transaksi ATK. */
export default {
  id: 'generalaffair-stationery-receipt',
  version: 1,
  title: 'Transaksi ATK',
  menu_key: 'generalaffair.stationery.receipt',
  routes: [
    'generalaffair-stationery-return',
    'generalaffair-stationery-usage',
    'generalaffair-stationery-disposal',
    'generalaffair-stationery-stock-opname',
  ],
  steps: [
    {
      title: 'Daftar transaksi ATK',
      body: 'Halaman ini mencatat satu jenis transaksi alat tulis kantor (Penerimaan, Retur, Pemakaian, ATK Hilang/Rusak, atau Stock Opname, sesuai menu yang Anda buka). Tiap transaksi berisi satu atau beberapa baris ATK.',
    },
    {
      target: 'stationery-tx.filters',
      placement: 'bottom',
      title: 'Cari dan saring tanggal',
      body: 'Cari menurut no. transaksi atau keterangan, dan batasi dengan rentang tanggal. Pengguna akses semua cabang juga dapat memilih Cabang.',
    },
    {
      target: 'stationery-tx.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'stationery-tx.table',
      placement: 'top',
      title: 'Tabel transaksi',
      body: 'Menampilkan No. Transaksi, Tanggal, jumlah Item dan Total Qty. Khusus Penerimaan ada kolom No. PO / Invoice dan Penerima.',
    },
    {
      target: 'stationery-tx.detail',
      placement: 'left',
      title: 'Lihat detail',
      body: 'Ikon mata membuka rincian transaksi dan daftar ATK-nya. Dari jendela detail, tombol Edit tersedia bila transaksi masih boleh diubah; Stock Opname tidak dapat diubah, jadi untuk koreksi buat Stock Opname baru.',
    },
    {
      target: 'stationery-tx.add',
      placement: 'bottom',
      title: 'Tambah transaksi',
      body: 'Isi Tanggal, lalu tambahkan baris ATK dengan jumlahnya pada Daftar ATK. No. Transaksi dibuat otomatis oleh sistem. Satu ATK tidak boleh muncul dua kali dalam satu transaksi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
