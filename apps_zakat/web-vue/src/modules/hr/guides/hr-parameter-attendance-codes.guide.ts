import type { GuideDef } from '@/shared/guide/types'

/** HR — Parameter Kode Absensi. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-parameter-attendance-codes',
  version: 1,
  title: 'Kode Absensi',
  menu_key: 'hr.parameter.attendance-codes',
  steps: [
    {
      title: 'Kode dan keterangan absensi',
      body: 'Halaman ini mengelola kode absensi beserta keterangan dan Status Absensi-nya, yang dipakai pada modul kehadiran.',
    },
    {
      target: 'attendance-code.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari berdasarkan kode atau keterangan, lalu saring menurut Status Absensi.',
    },
    {
      target: 'attendance-code.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'attendance-code.table',
      placement: 'top',
      title: 'Daftar kode',
      body: 'Kolom Aksi berisi Edit dan Hapus sesuai hak akses Anda. Kode tidak dapat diubah saat Edit. Kode yang sudah dipakai pada data kehadiran tidak dapat dihapus.',
    },
    {
      target: 'attendance-code.add',
      placement: 'bottom',
      title: 'Tambah Kode',
      body: 'Isi Kode (maksimal 10 karakter), Keterangan, dan Status Absensi, semuanya wajib. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
