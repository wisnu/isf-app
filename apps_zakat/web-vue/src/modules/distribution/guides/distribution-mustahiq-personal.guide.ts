import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-personal',
  version: 1,
  title: 'Mustahiq Individu',
  menu_key: 'distribution.mustahiq.personal',
  steps: [
    {
      title: 'Data penerima perorangan',
      body: 'Halaman ini memuat daftar mustahiq perorangan. Data di sini dipilih saat mengisi proposal dan program penyaluran. Daftar langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'mustahiq-personal-list.search',
      title: 'Cari mustahiq',
      body: 'Ketik sebagian nama, nomor, atau alamat. Hasil menyesuaikan sendiri saat Anda mengetik.',
    },
    {
      target: 'mustahiq-personal-list.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'mustahiq-personal-list.table',
      placement: 'top',
      title: 'Aksi di setiap baris',
      body: 'Setiap baris punya aksi Detail, Ubah, NonAktifkan atau Aktifkan, dan Hapus. Hapus menghilangkan data beserta rekening banknya secara permanen. Data yang sudah dipakai tidak bisa dihapus, jadi gunakan NonAktifkan.',
    },
    {
      target: 'mustahiq-personal-list.add',
      title: 'Tambah mustahiq baru',
      body: 'Tombol ini membuka formulir mustahiq individu di halaman tersendiri. Cari dulu namanya di daftar supaya tidak tercatat dua kali.',
    },
  ],
} satisfies GuideDef
