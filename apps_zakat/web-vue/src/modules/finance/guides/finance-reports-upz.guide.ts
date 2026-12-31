import type { GuideDef } from '@/shared/guide/types'

/** Laporan — List Transaksi UPZ. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-upz',
  version: 1,
  title: 'List Transaksi UPZ',
  menu_key: 'finance.reports.upz',
  steps: [
    {
      title: 'List Transaksi UPZ',
      body: 'Laporan ini menampilkan transaksi pada akun titipan/penampungan UPZ (akun 210302 dan 110109), dikelompokkan per akun.',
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
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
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
      body: 'Satu kartu per akun, berisi total Debet dan Kredit akun tersebut, lalu daftar transaksinya: Tanggal, No. Transaksi, Keterangan, Debet dan Kredit.',
    },
  ],
} satisfies GuideDef
