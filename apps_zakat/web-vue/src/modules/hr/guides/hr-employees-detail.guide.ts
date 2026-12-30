import type { GuideDef } from '@/shared/guide/types'

/** HR — Detail Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-employees-detail',
  version: 1,
  title: 'Detail Karyawan',
  menu_key: 'hr.employees',
  steps: [
    {
      title: 'Profil lengkap karyawan',
      body: 'Halaman ini menampilkan data karyawan, riwayat karier, grade, kontrak, pelatihan, dan prestasinya. Untuk akses terbatas, data pribadi yang sensitif tidak ditampilkan.',
    },
    {
      target: 'employee-detail.header',
      placement: 'bottom',
      title: 'Ringkasan karyawan',
      body: 'Menampilkan foto, nama, status Aktif/Nonaktif, NIP, jabatan, dan bidang kerja.',
    },
    {
      target: 'employee-detail.actions',
      placement: 'bottom',
      title: 'Aksi karyawan',
      body: 'Edit membuka formulir (untuk karyawan aktif), Nonaktifkan/Aktifkan mengubah status keaktifan, Kartu Pelatihan mengunduh Excel, dan Cetak Kartu membuka kartu karyawan.',
    },
    {
      target: 'employee-detail.tabs',
      placement: 'bottom',
      title: 'Tab riwayat',
      body: 'Profil, Karier, Grade, Kontrak, Pelatihan, Prestasi, dan Riwayat Aktivasi. Tombol tambah, edit, hapus di tiap tab muncul sesuai hak akses menu terkait.',
    },
  ],
} satisfies GuideDef
