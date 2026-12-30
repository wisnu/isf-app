import type { GuideDef } from '@/shared/guide/types'

/** HR — Data Karyawan (daftar). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-employees',
  version: 1,
  title: 'Data Karyawan',
  menu_key: 'hr.employees',
  steps: [
    {
      title: 'Data induk karyawan',
      body: 'Halaman ini menampilkan daftar karyawan. Dari sini Anda dapat membuka detail, mengubah data, atau mencetak kartu karyawan.',
    },
    {
      target: 'employee-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari dengan NIP atau nama, lalu saring menurut Bidang Kerja, Status karyawan, dan keaktifan. Filter Cabang hanya tampil bila Anda berhak memilih cabang.',
    },
    {
      target: 'employee-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'employee-list.table',
      placement: 'top',
      title: 'Aksi per karyawan',
      body: 'Kolom Aksi berisi Detail, Edit (hanya untuk karyawan aktif), dan Kartu Karyawan. Tombol yang tampil mengikuti hak akses Anda.',
    },
    {
      target: 'employee-list.add',
      placement: 'bottom',
      title: 'Tambah Karyawan',
      body: 'Membuka formulir karyawan baru. Data yang diajukan baru berlaku setelah disetujui lewat Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
