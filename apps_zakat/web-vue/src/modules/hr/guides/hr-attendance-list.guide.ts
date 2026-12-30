import type { GuideDef } from '@/shared/guide/types'

/** Daftar & Rekap Kehadiran (+ Absensi Manual HRD, view sama). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-attendance-list',
  version: 1,
  title: 'Daftar & Rekap Kehadiran',
  menu_key: 'hr.attendance.list',
  steps: [
    {
      title: 'Melihat kehadiran karyawan',
      body: 'Halaman ini menampilkan detail dan rekap kehadiran. Saat dibuka, data dari awal bulan sampai hari ini langsung dimuat.',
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
      body: 'Tab Detail memuat satu baris per karyawan per hari. Tab Rekap per Karyawan menjumlahkan hadir, cuti, izin, sakit, alpa, keterlambatan, dan lembur pada periode yang sama.',
    },
    {
      target: 'attendance-list.table',
      placement: 'top',
      title: 'Tabel kehadiran',
      body: 'Ikon mata pada kolom Aksi membuka detail absensi. Pengguna dengan akses Absensi Manual HRD juga melihat kolom Makan Malam dan ikon pensil untuk Koreksi.',
    },
    {
      target: 'attendance-list.manual',
      placement: 'left',
      title: 'Absensi Manual',
      body: 'Mencatat absensi karyawan secara manual: pilih karyawan dan tanggal, lalu isi status, jam, simbol, dan catatan. Data langsung tersimpan, tanpa Otorisasi.',
      audience: { menu_key: 'hr.attendance.manual' },
    },
  ],
} satisfies GuideDef
