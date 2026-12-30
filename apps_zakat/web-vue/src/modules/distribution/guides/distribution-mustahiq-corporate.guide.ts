import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-corporate',
  version: 1,
  title: 'Mustahiq Lembaga',
  menu_key: 'distribution.mustahiq.corporate',
  steps: [
    {
      title: 'Data penerima berbentuk lembaga',
      body: 'Halaman ini memuat daftar mustahiq yang berbentuk lembaga. Data di sini dipilih saat mengisi proposal dan program penyaluran. Daftar langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'mustahiq-corporate-list.search',
      title: 'Cari lembaga',
      body: 'Pilih dulu kriterianya, misalnya Nama Mustahiq, Kota/Kab, atau Nama CP, lalu ketik kata kuncinya. Hasil menyesuaikan sendiri saat Anda mengetik. Untuk kriteria ID Mustahiq, isi angka ID secara lengkap.',
    },
    {
      target: 'mustahiq-corporate-list.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'mustahiq-corporate-list.table',
      placement: 'top',
      title: 'Aksi di setiap baris',
      body: 'Setiap baris punya aksi Detail, Ubah, NonAktifkan atau Aktifkan, dan Hapus. Hapus menghilangkan data beserta rekening banknya secara permanen. Data yang sudah dipakai tidak bisa dihapus, jadi gunakan NonAktifkan.',
    },
    {
      target: 'mustahiq-corporate-list.add',
      title: 'Tambah lembaga baru',
      body: 'Tombol ini membuka formulir mustahiq lembaga di halaman tersendiri. Cari dulu namanya di daftar supaya tidak tercatat dua kali.',
    },
  ],
} satisfies GuideDef
