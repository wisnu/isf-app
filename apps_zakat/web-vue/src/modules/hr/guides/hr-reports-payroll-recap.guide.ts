import type { GuideDef } from '@/shared/guide/types'

/** HR — Laporan Rekap Gaji Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-reports-payroll-recap',
  version: 1,
  title: 'Laporan Rekap Gaji Karyawan',
  menu_key: 'hr.report.payroll-recap',
  steps: [
    {
      title: 'Rekap gaji per periode',
      body: 'Laporan ini merangkum slip gaji karyawan untuk satu bulan. Data tidak dimuat otomatis; tentukan filter lalu tekan Tampilkan.',
    },
    {
      target: 'payroll-recap.filters',
      placement: 'bottom',
      title: 'Pilih periode',
      body: 'Bulan dan Tahun wajib diisi, dan awalnya terisi bulan berjalan. Bidang Kerja boleh dipilih untuk mempersempit hasil. Filter Cabang hanya tampil bila Anda berhak memilih cabang.',
    },
    {
      target: 'payroll-recap.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Menampilkan satu baris per slip dengan kolom tunjangan, Gaji Kotor, potongan, Total Potongan, dan Gaji Bersih. Geser tabel ke samping untuk melihat semua kolom. Baris Total ada di bagian bawah.',
    },
    {
      target: 'payroll-recap.export',
      placement: 'left',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol aktif setelah data ditampilkan. File berisi data gaji, jadi simpan di tempat yang aman.',
    },
  ],
} satisfies GuideDef
