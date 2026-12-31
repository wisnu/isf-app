import type { GuideDef } from '@/shared/guide/types'

/** Laporan — List Transaksi Uang Muka Kegiatan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-cash-advance-list',
  version: 1,
  title: 'List Transaksi Uang Muka Kegiatan',
  menu_key: 'finance.reports.cash_advance_list',
  steps: [
    {
      title: 'List Transaksi Uang Muka Kegiatan',
      body: 'Laporan ini menampilkan daftar pencairan uang muka karyawan beserta status LPJ-nya.',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Status LPJ, serta Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'report.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pilih cabang. Pengguna dengan akses semua cabang bisa memilih "Konsolidasi (Semua Cabang)"; pengguna lain terkunci pada cabangnya sendiri dan pilihan ini tidak bisa diubah.',
    },
    {
      target: 'report.lpj-status',
      placement: 'bottom',
      title: 'Status LPJ',
      body: 'Saring uang muka menurut status LPJ-nya. Di tabel, "Sudah Ada LPJ" ditampilkan hijau dan yang belum ditampilkan kuning.',
    },
    {
      target: 'report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Total transaksi dan nominal tampil di atas tabel. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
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
      body: 'Satu baris per pencairan: Tanggal, No. Transaksi, Keterangan, Nominal dan Status LPJ. Navigasi halaman ada di atas tabel.',
    },
  ],
} satisfies GuideDef
