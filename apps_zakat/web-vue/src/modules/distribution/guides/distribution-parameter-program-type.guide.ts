import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-parameter-program-type',
  version: 1,
  title: 'Jenis Program',
  menu_key: 'distribution.parameter.program-type',
  steps: [
    {
      title: 'Pengelompokan program',
      body: 'Jenis Program adalah kelompok besar program penyaluran. Isinya dipilih sebagai Grup Program di Program Penyaluran dan sebagai Jenis Program di proposal.',
    },
    {
      target: 'param-program-type.search',
      title: 'Cari data',
      body: 'Ketik kata kunci; daftar menyesuaikan sendiri saat Anda mengetik.',
    },
    {
      target: 'param-program-type.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'param-program-type.table',
      placement: 'top',
      title: 'Ubah atau hapus',
      body: 'Ubah atau hapus data dari ujung baris. Jenis program yang sudah dipakai oleh program tidak bisa dihapus.',
    },
    {
      target: 'param-program-type.add',
      title: 'Tambah data',
      body: 'Isi Kode paling banyak 10 karakter dan Nama Jenis Program. Kode tidak boleh sama dengan yang sudah ada. Data langsung tersimpan tanpa melalui Otorisasi.',
    },
  ],
} satisfies GuideDef
