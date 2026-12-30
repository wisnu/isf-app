import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Laporan Penyaluran Dana. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-fund-distribution',
  version: 1,
  title: 'Laporan Penyaluran Dana',
  menu_key: 'finance.reports.fund_distribution',
  steps: [
    {
      title: 'Laporan Penyaluran Dana',
      body: 'Laporan ini menampilkan daftar transaksi penyaluran dana per ashnaf, program dan jenis dana.',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Jenis Dana, serta Tanggal Awal dan Tanggal Akhir.',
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
      body: 'Batasi ke satu jenis dana, atau biarkan pilihan semua dana. Pilihan ini berlaku untuk tabel dan file Excel.',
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
      body: 'Satu baris per transaksi: Tanggal, Dana, Ashnaf, Produk / Akun, Keterangan, No. Transaksi dan Nominal. Navigasi halaman ada di atas tabel.',
    },
  ],
} satisfies GuideDef
