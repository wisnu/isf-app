import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — Penerimaan ATK. Komponen halaman: StationeryTransactionPage. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-stationery-receipt',
  version: 1,
  title: 'Penerimaan ATK',
  menu_key: 'generalaffair.stationery.receipt',
  steps: [
    {
      title: 'Penerimaan ATK',
      body: 'Catat ATK yang diterima ke persediaan. Setiap penerimaan menambah stok ATK di cabang. Satu transaksi dapat berisi beberapa ATK.',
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
      body: 'Tabel menampilkan No. Transaksi, Tanggal, No. PO / Invoice, Penerima, Keterangan, jumlah Item, Total Qty, dan Cabang.',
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
      body: 'Tanggal dan Penerima wajib diisi, lalu isi ATK dan Qty Diterima pada Daftar ATK. Tanggal tidak boleh sebelum Stock Opname terakhir. Simpan langsung menambah stok tanpa otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
