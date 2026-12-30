import type { GuideDef } from '@/shared/guide/types'

/** Daftar & Rekap Kehadiran (+ Absensi Manual HRD, view sama). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-attendance-list',
  version: 1,
  title: 'Daftar & Rekap Kehadiran',
  routes: ['hr-attendance-manual'],
  menu_key: 'hr.attendance.list',
  steps: [
    {
      title: 'Melihat kehadiran karyawan',
      body: 'Halaman ini menampilkan detail kehadiran dan rekap per karyawan untuk satu periode tanggal. Ubah filter, lalu tekan Tampilkan untuk memperbarui daftar.',
    },
    {
      target: 'attendance-list.filters',
      placement: 'bottom',
      title: 'Tentukan periode dan filter',
      body: 'Atur Tanggal Awal dan Tanggal Akhir. Anda juga bisa menyaring menurut Status dan Karyawan (cari NIP atau nama).',
    },
    {
      target: 'attendance-list.apply',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Tekan Tampilkan setelah mengubah filter agar daftar diperbarui.',
    },
    {
      target: 'attendance-list.tabs',
      placement: 'bottom',
      title: 'Detail atau Rekap',
      body: 'Tab Detail memuat satu baris per hari per karyawan. Tab Rekap per Karyawan menjumlahkan hadir, cuti, izin, sakit, alpa, telat, dan lembur pada periode yang sama.',
    },
    {
      target: 'attendance-list.table',
      placement: 'top',
      title: 'Tabel kehadiran',
      body: 'Ikon mata membuka detail absensi. Pengguna HRD juga melihat kolom Makan Malam dan ikon pensil untuk Koreksi absensi.',
    },
    {
      target: 'attendance-list.manual',
      placement: 'left',
      title: 'Absensi Manual',
      body: 'Khusus HRD: mencatat absensi karyawan secara manual (karyawan, tanggal, status, jam masuk/pulang, simbol, catatan).',
      audience: { menu_key: 'hr.attendance.manual' },
    },
  ],
} satisfies GuideDef
