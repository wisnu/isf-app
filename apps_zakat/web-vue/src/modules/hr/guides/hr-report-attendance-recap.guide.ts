import type { GuideDef } from '@/shared/guide/types'

/** Laporan Rekapitulasi Absensi. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-report-attendance-recap',
  version: 1,
  title: 'Laporan Rekapitulasi Absensi',
  menu_key: 'hr.report.attendance-recap',
  steps: [
    {
      title: 'Rekap absensi per karyawan',
      body: 'Laporan ini merangkum kehadiran setiap karyawan pada satu periode. Data tidak dimuat otomatis; tentukan filter lalu tekan Tampilkan.',
    },
    {
      target: 'attendance-recap.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Isi Tanggal Awal dan Tanggal Akhir, lalu boleh dipersempit menurut Bidang Kerja. Pengguna dengan akses semua cabang juga melihat filter Cabang.',
    },
    {
      target: 'attendance-recap.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Menampilkan jumlah Hadir, Cuti, Izin, Sakit, Alpa, Tdk Efektif, Lembur (jam), dan Total Hari per karyawan.',
    },
    {
      target: 'attendance-recap.export',
      placement: 'left',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol aktif setelah data ditampilkan.',
    },
  ],
} satisfies GuideDef
