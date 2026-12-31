import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — Stock Opname ATK. Komponen halaman: StationeryTransactionPage. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-stationery-stock-opname',
  version: 1,
  title: 'Stock Opname ATK',
  menu_key: 'generalaffair.stationery.stock-opname',
  steps: [
    {
      title: 'Stock Opname ATK',
      body: 'Catat hasil hitung fisik ATK. Stok ATK yang dicatat diganti dengan jumlah fisiknya. Satu transaksi dapat berisi beberapa ATK.',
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
      body: 'Ikon mata membuka rincian transaksi, termasuk Qty Sistem dan Qty Fisik. Stock Opname tidak dapat diubah; untuk koreksi, buat Stock Opname baru.',
    },
    {
      target: 'stationery-tx.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Isi Tanggal, lalu pilih ATK dan isi Qty Fisik; Qty Sistem ditampilkan sebagai pembanding. Tanggal tidak boleh sebelum Stock Opname terakhir. Simpan langsung mengubah stok tanpa otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
