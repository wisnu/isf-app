import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — ATK Hilang/Rusak. Komponen halaman: StationeryTransactionPage. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-stationery-disposal',
  version: 1,
  title: 'ATK Hilang/Rusak',
  menu_key: 'generalaffair.stationery.disposal',
  steps: [
    {
      title: 'ATK Hilang/Rusak',
      body: 'Catat ATK yang hilang atau rusak. Setiap catatan mengurangi stok ATK di cabang. Satu transaksi dapat berisi beberapa ATK.',
    },
    {
      target: 'stationery-tx.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut no. transaksi atau keterangan, dan batasi dengan rentang tanggal. Pilihan Cabang hanya tampil bila Anda punya akses semua cabang.',
    },
    {
      target: 'stationery-tx.table',
      placement: 'top',
      title: 'Tabel transaksi',
      body: 'Tabel menampilkan No. Transaksi, Tanggal, Keterangan, jumlah Item, Total Qty, dan Cabang.',
    },
    {
      target: 'stationery-tx.detail',
      placement: 'left',
      title: 'Lihat detail',
      body: 'Ikon mata membuka rincian transaksi dan daftar ATK-nya. Tombol Edit ada di jendela itu bila Anda berhak dan transaksinya masih boleh diubah. Bila tidak boleh diubah, alasannya ditampilkan.',
    },
    {
      target: 'stationery-tx.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Isi Tanggal, lalu pilih ATK dan isi Qty Hilang/Rusak pada Daftar ATK. Jumlah tidak boleh melebihi stok, dan tanggal tidak boleh sebelum Stock Opname terakhir. Simpan langsung mengurangi stok tanpa otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
