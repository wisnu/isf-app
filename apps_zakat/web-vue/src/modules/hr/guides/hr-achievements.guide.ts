import type { GuideDef } from '@/shared/guide/types'

/** HR — Prestasi Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-achievements',
  version: 1,
  title: 'Prestasi Karyawan',
  menu_key: 'hr.achievements',
  steps: [
    {
      title: 'Daftar prestasi',
      body: 'Halaman ini mencatat prestasi yang diraih karyawan beserta tanggal dan instansi pemberinya.',
    },
    {
      target: 'achievement.filters',
      placement: 'bottom',
      title: 'Cari',
      body: 'Cari dengan NIP, nama karyawan, atau nama prestasi.',
    },
    {
      target: 'achievement.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'achievement.table',
      placement: 'top',
      title: 'Daftar prestasi',
      body: 'Kolom Aksi berisi Edit dan Hapus sesuai hak akses Anda.',
    },
    {
      target: 'achievement.add',
      placement: 'bottom',
      title: 'Tambah Prestasi',
      body: 'Pilih Karyawan, lalu isi Nama Prestasi, Tanggal, dan Instansi (semua wajib). Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
