import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Laporan Penghimpunan Dana. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-fund-collection',
  version: 1,
  title: 'Laporan Penghimpunan Dana',
  menu_key: 'finance.reports.fund_collection',
  steps: [
    {
      title: 'Laporan Penghimpunan Dana',
      body: 'Laporan ini menampilkan rekap penghimpunan per jenis dana (saldo awal, mutasi penerimaan, saldo akhir, jumlah donatur) dan daftar transaksi penerimaannya.',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Jenis Dana (Semua Dana, Zakat, Infaq, Wakaf, Amil, atau Non Halal), serta Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'report.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pilih cabang. Pengguna dengan akses semua cabang bisa memilih "Konsolidasi (Semua Cabang)"; pengguna lain terkunci pada cabangnya sendiri dan pilihan ini tidak bisa diubah.',
    },
    {
      target: 'report.fund',
      placement: 'bottom',
      title: 'Jenis Dana',
      body: 'Batasi ke satu jenis dana, atau biarkan "Semua Dana". Pilihan ini berlaku untuk daftar transaksi dan file Excel.',
    },
    {
      target: 'report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Tabel rekap per dana dan daftar transaksi tampil sekaligus. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
    },
    {
      target: 'report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh hasil laporan ke file Excel dengan filter yang sedang dipakai. Tombol aktif setelah laporan tampil dan ada datanya.',
    },
    {
      target: 'report.fund-recap',
      placement: 'top',
      title: 'Rekap per dana',
      body: 'Rekap per jenis dana dengan baris TOTAL: Saldo Awal, Mutasi (Penerimaan), Saldo Akhir dan Jml Donatur.',
    },
    {
      target: 'report.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Detail transaksi: Tanggal, Dana, Akun, Donatur, Keterangan, Channel, No. Transaksi dan Nominal. Navigasi halaman ada di atas tabel.',
    },
  ],
} satisfies GuideDef
