import type { GuideDef } from '@/shared/guide/types'

/** HR — Penempatan Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-placements',
  version: 1,
  title: 'Penempatan Karyawan',
  menu_key: 'hr.placements',
  steps: [
    {
      title: 'Riwayat penempatan',
      body: 'Halaman ini mencatat penempatan karyawan pada Bidang Kerja dan Jabatan beserta tanggal efektifnya.',
    },
    {
      target: 'placement.filters',
      placement: 'bottom',
      title: 'Cari karyawan',
      body: 'Cari dengan NIP atau nama karyawan.',
    },
    {
      target: 'placement.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'placement.table',
      placement: 'top',
      title: 'Daftar penempatan',
      body: 'Penempatan yang berlaku diberi tanda Saat ini pada kolom Posisi. Pada kolom Aksi, Edit hanya mengubah Tanggal Efektif. Penempatan saat ini tidak bisa dihapus.',
    },
    {
      target: 'placement.add',
      placement: 'bottom',
      title: 'Tambah Penempatan',
      body: 'Pilih Karyawan, Bidang Kerja, Jabatan, dan Tanggal Efektif (semua wajib). Tanggal Efektif harus lebih baru dari penempatan terakhir. Simpan langsung menjadikannya penempatan saat ini, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
