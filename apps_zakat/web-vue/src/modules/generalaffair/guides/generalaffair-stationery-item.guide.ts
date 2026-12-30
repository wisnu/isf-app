import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-stationery-item',
  version: 1,
  title: 'Daftar Alat Tulis Kantor',
  menu_key: 'generalaffair.parameter.stationery-item',
  steps: [
    {
      title: 'Master alat tulis kantor (ATK)',
      body: 'Daftar ATK beserta satuan dan jumlah stoknya. ATK yang didaftarkan di sini dipilih pada transaksi Penerimaan, Retur, Pemakaian, ATK Hilang/Rusak, dan Stock Opname.',
    },
    {
      target: 'stationery-item.filters',
      placement: 'bottom',
      title: 'Cari ATK',
      body: 'Cari menurut kode atau nama ATK. Pengguna akses semua cabang juga dapat memilih Cabang.',
    },
    {
      target: 'stationery-item.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'stationery-item.table',
      placement: 'top',
      title: 'Tabel ATK',
      body: 'Kolom Stok menunjukkan jumlah stok saat ini. Stok berubah lewat transaksi ATK dan Stock Opname, bukan dari halaman ini.',
    },
    {
      target: 'stationery-item.row-actions',
      placement: 'left',
      title: 'Edit ATK',
      body: 'Ikon pensil membuka formulir ubah Kode ATK, Satuan, dan Nama ATK.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'stationery-item.add',
      placement: 'bottom',
      title: 'Tambah ATK',
      body: 'Kode ATK, Satuan, dan Nama ATK wajib diisi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
