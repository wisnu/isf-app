import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-parameter-cost-item',
  version: 1,
  title: 'Rincian Biaya Realisasi',
  menu_key: 'distribution.parameter.cost-item',
  steps: [
    {
      title: 'Pilihan jenis biaya',
      body: 'Isi halaman ini menjadi pilihan Jenis Biaya saat mencatat Pengembalian Realisasi Program.',
    },
    {
      target: 'param-cost-item.search',
      title: 'Cari data',
      body: 'Ketik kata kunci; daftar menyesuaikan sendiri saat Anda mengetik.',
    },
    {
      target: 'param-cost-item.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'param-cost-item.table',
      placement: 'top',
      title: 'Ubah atau hapus',
      body: 'Ubah atau hapus data dari ujung baris. Jenis biaya yang sudah dipakai tidak bisa dihapus.',
    },
    {
      target: 'param-cost-item.add',
      title: 'Tambah data',
      body: 'Isi Kode paling banyak 3 karakter dan Deskripsi. Data langsung tersimpan tanpa melalui Otorisasi.',
    },
  ],
} satisfies GuideDef
