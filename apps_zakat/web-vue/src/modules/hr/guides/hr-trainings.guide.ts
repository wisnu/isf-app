import type { GuideDef } from '@/shared/guide/types'

/** HR — Pelatihan Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-trainings',
  version: 1,
  title: 'Pelatihan Karyawan',
  menu_key: 'hr.trainings',
  steps: [
    {
      title: 'Riwayat pelatihan',
      body: 'Halaman ini mencatat pelatihan yang diikuti karyawan: materi, penyelenggara, tanggal, lokasi, dan biaya.',
    },
    {
      target: 'training.filters',
      placement: 'bottom',
      title: 'Cari dan saring tanggal',
      body: 'Cari dengan NIP, nama, atau materi, lalu batasi menurut rentang tanggal.',
    },
    {
      target: 'training.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'training.table',
      placement: 'top',
      title: 'Daftar pelatihan',
      body: 'Kolom Aksi berisi Edit dan Hapus sesuai hak akses Anda.',
    },
    {
      target: 'training.add',
      placement: 'bottom',
      title: 'Tambah Pelatihan',
      body: 'Pilih Karyawan, isi Tanggal Mulai, Tanggal Selesai, Materi, Penyelenggara, dan Lokasi (wajib). No. Sertifikat dan Biaya opsional. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
