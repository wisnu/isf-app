import type { GuideDef } from '@/shared/guide/types'

/** HR — Master Level Jabatan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-master-position',
  version: 1,
  title: 'Level Jabatan',
  menu_key: 'hr.master.position',
  steps: [
    {
      title: 'Master level jabatan',
      body: 'Halaman ini mengelola daftar level jabatan karyawan. Data ini dipakai pada data karyawan dan pasangan Jabatan Bidang Kerja.',
    },
    {
      target: 'position.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari berdasarkan kode atau nama jabatan. Pilih Status untuk menampilkan jabatan Aktif atau Nonaktif.',
    },
    {
      target: 'position.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'position.table',
      placement: 'top',
      title: 'Daftar jabatan',
      body: 'Kolom Aksi berisi Detail (termasuk bidang kerja yang memakai jabatan), Edit, serta Nonaktifkan atau Aktifkan. Menonaktifkan meminta Tanggal Nonaktif.',
    },
    {
      target: 'position.add',
      placement: 'bottom',
      title: 'Tambah Jabatan',
      body: 'Isi Kode dan Keterangan (wajib). Kode tidak dapat diubah setelah disimpan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
