import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-cash-flow',
  version: 1,
  title: 'Laporan Arus Kas',
  menu_key: 'finance.reports.cash_flow',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Arus kas dari aktivitas Operasi, Investasi, dan Pendanaan, ditutup dengan rekonsiliasi saldo kas awal dan akhir periode.',
    },
    {
      target: 'cash-flow.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih cabang. "Konsolidasi (Semua Cabang)" menggabungkan seluruh cabang dan hanya tersedia bila akun Anda boleh melihat semua cabang; selain itu pilihan terkunci pada cabang Anda.\nIsi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'cash-flow.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'cash-flow.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Setiap aktivitas punya daftar baris dan baris Jumlah. Di bawahnya: Kenaikan (Penurunan) Kas Bersih, Saldo Kas & Setara Kas Awal Periode, dan Saldo Kas & Setara Kas Akhir Periode. Nilai negatif berwarna merah.',
    },
    {
      target: 'cash-flow.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
