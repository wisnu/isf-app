import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Piutang pada Non-Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-non-employee-receivable',
  version: 1,
  title: 'Piutang pada Non-Karyawan',
  menu_key: 'finance.reports.non_employee_receivable',
  steps: [
    {
      title: 'Piutang pada Non-Karyawan',
      body: 'Halaman ini menampilkan ringkasan piutang non-karyawan per akun: saldo awal, debet, kredit, dan saldo akhir pada periode yang dipilih.',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'report.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pilih cabang. Pengguna dengan akses semua cabang bisa memilih "Konsolidasi (Semua Cabang)"; pengguna lain terkunci pada cabangnya sendiri dan pilihan ini tidak bisa diubah.',
    },
    {
      target: 'report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Ringkasan per akun tampil dengan baris TOTAL di bagian bawah. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
    },
    {
      target: 'report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh hasil laporan ke file Excel dengan filter yang sedang dipakai. Tombol aktif setelah laporan tampil dan ada datanya.',
    },
    {
      target: 'report.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Per akun: Saldo Awal, Debet, Kredit dan Saldo Akhir. Baris TOTAL di bawah menjumlahkan semua akun. Kolom Keterangan berisi keterangan debitur.',
    },
  ],
} satisfies GuideDef
