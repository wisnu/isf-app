import type { GuideDef } from '@/shared/guide/types'

/** HR — Laporan Daftar Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-reports-employee-list',
  version: 1,
  title: 'Laporan Daftar Karyawan',
  menu_key: 'hr.report.employee-list',
  steps: [
    {
      title: 'Daftar karyawan menurut filter',
      body: 'Laporan ini menampilkan daftar karyawan menurut Bidang Kerja, Status Karyawan, Keaktifan, dan Cabang. Data tidak dimuat otomatis.',
    },
    {
      target: 'employee-report.filters',
      placement: 'bottom',
      title: 'Pilih filter',
      body: 'Pilih Bidang Kerja, Status Karyawan, dan Keaktifan. Filter Cabang hanya tampil bila Anda berhak memilih cabang.',
    },
    {
      target: 'employee-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Klik Tampilkan untuk memuat laporan sesuai filter.',
    },
    {
      target: 'employee-report.export',
      placement: 'left',
      title: 'Export Excel',
      body: 'Aktif setelah data ditampilkan. Mengunduh laporan dalam format Excel.',
    },
  ],
} satisfies GuideDef
