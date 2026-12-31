import type { GuideDef } from '@/shared/guide/types'

/** HR — Absensi Manual HRD (view sama dengan hr-attendance-list, menu_key berbeda). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-attendance-manual',
  version: 1,
  title: 'Absensi Manual HRD',
  menu_key: 'hr.attendance.manual',
  steps: [
    {
      title: 'Mencatat absensi karyawan',
      body: 'Halaman ini dipakai HRD untuk mencatat atau mengoreksi absensi karyawan. Formulir Absensi Manual HRD terbuka otomatis saat halaman dibuka; tekan Batal untuk melihat daftar kehadiran di belakangnya.',
    },
    {
      target: 'attendance-list.manual',
      placement: 'left',
      title: 'Absensi Manual',
      body: 'Membuka lagi formulirnya. Pilih Karyawan dan Tanggal (tidak boleh melewati hari ini), lalu isi Status, jam masuk dan pulang (HH:MM), Simbol Absensi, dan Catatan. Simpan langsung menyimpan data, tanpa Otorisasi.',
    },
    {
      target: 'attendance-list.filters',
      placement: 'bottom',
      title: 'Cari data yang sudah ada',
      body: 'Atur Tanggal Awal, Tanggal Akhir, Status, dan Karyawan, lalu tekan Tampilkan. Periksa dulu di sini, karena satu karyawan hanya punya satu absensi per tanggal.',
    },
    {
      target: 'attendance-list.table',
      placement: 'top',
      title: 'Koreksi absensi',
      body: 'Ikon pensil pada kolom Aksi membuka Koreksi Absensi. Status, jam, simbol, dan catatan bisa diubah; karyawan dan tanggal tidak. Simpan Koreksi langsung berlaku.',
    },
  ],
} satisfies GuideDef
