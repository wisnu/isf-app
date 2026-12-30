import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-monthly-balance',
  version: 1,
  title: 'Monitoring Saldo Kas/Bank Bulanan',
  menu_key: 'finance.reports.monthly_balance',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Saldo akhir tiap bulan untuk setiap rekening kas/bank dalam satu tahun, untuk memantau pergerakan saldo.',
    },
    {
      target: 'monthly-balance.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih Cabang (wajib) dan Tahun. Tidak ada filter tanggal: laporan mencakup satu tahun penuh.',
    },
    {
      target: 'monthly-balance.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'monthly-balance.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Satu baris per rekening, satu kolom per bulan, dikelompokkan per jenis rekening dengan baris Total di tiap kelompok. Geser tabel ke samping bila kolom bulan tidak muat.',
    },
    {
      target: 'monthly-balance.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
