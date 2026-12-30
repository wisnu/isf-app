import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Laporan Pengeluaran Amil. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-amil-expense',
  version: 1,
  title: 'Laporan Pengeluaran Amil',
  menu_key: 'finance.reports.amil_expense',
  steps: [
    {
      title: 'Laporan Pengeluaran Amil',
      body: 'Halaman ini menampilkan daftar transaksi beban/pengeluaran dana amil. Pilih periode, klik Tampilkan, lalu ekspor bila perlu.',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Tanggal Awal dan Tanggal Akhir. Tanggal awal otomatis 1 Januari tahun ini dan tanggal akhir hari ini.',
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
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Total transaksi dan total nominal tampil di atas tabel. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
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
      body: 'Satu baris per transaksi: Tanggal, Akun, Keterangan, Channel, No. Transaksi dan Nominal. Kolom Anggaran menunjukkan anggaran yang dipakai transaksi itu. Gunakan navigasi halaman di atas tabel bila datanya banyak.',
    },
  ],
} satisfies GuideDef
