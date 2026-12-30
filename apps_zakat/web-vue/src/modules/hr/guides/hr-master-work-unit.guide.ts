import type { GuideDef } from '@/shared/guide/types'

/** HR — Master Bidang Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-master-work-unit',
  version: 1,
  title: 'Bidang Kerja',
  menu_key: 'hr.master.work-unit',
  steps: [
    {
      title: 'Master bidang kerja',
      body: 'Halaman ini mengelola daftar bidang kerja beserta bidang induknya. Data ini dipakai pada data karyawan dan penempatan.',
    },
    {
      target: 'work-unit.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari berdasarkan kode, nama, atau induk. Pilih Status untuk menampilkan hanya bidang kerja Aktif atau Nonaktif.',
    },
    {
      target: 'work-unit.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'work-unit.table',
      placement: 'top',
      title: 'Daftar bidang kerja',
      body: 'Kolom Aksi berisi Detail, Edit, serta Nonaktifkan atau Aktifkan sesuai hak akses Anda. Bidang kerja yang masih punya turunan aktif atau karyawan aktif tidak bisa dinonaktifkan.',
    },
    {
      target: 'work-unit.add',
      placement: 'bottom',
      title: 'Tambah Bidang Kerja',
      body: 'Isi Kode dan Keterangan (wajib), lalu pilih Induk bila berada di bawah bidang lain. Kode tidak dapat diubah setelah disimpan. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
