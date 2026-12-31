import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-parameter-work-sector',
  version: 1,
  title: 'Bidang Pekerjaan',
  menu_key: 'distribution.parameter.work-sector',
  steps: [
    {
      title: 'Daftar bidang pekerjaan',
      body: 'Halaman ini mengatur daftar bidang pekerjaan beserta kodenya. Daftar langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'param-work-sector.search',
      title: 'Cari data',
      body: 'Ketik kata kunci; daftar menyesuaikan sendiri saat Anda mengetik.',
    },
    {
      target: 'param-work-sector.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'param-work-sector.table',
      placement: 'top',
      title: 'Ubah atau hapus',
      body: 'Ubah atau hapus data dari ujung baris. Aplikasi tidak memeriksa apakah datanya masih dipakai, jadi pastikan dulu sebelum menghapus.',
    },
    {
      target: 'param-work-sector.add',
      title: 'Tambah data',
      body: 'Isi Kode dan Nama Bidang Pekerjaan. Data langsung tersimpan tanpa melalui Otorisasi.',
    },
  ],
} satisfies GuideDef
