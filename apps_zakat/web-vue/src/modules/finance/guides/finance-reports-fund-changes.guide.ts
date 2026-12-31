import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-fund-changes',
  version: 1,
  title: 'Laporan Perubahan Dana',
  menu_key: 'finance.reports.fund_changes',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Penerimaan, penyaluran, surplus/defisit, dan saldo untuk tiap jenis dana (Zakat, Infaq, Non-Halal, Amil).',
    },
    {
      target: 'fund-changes.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih cabang. "Konsolidasi (Semua Cabang)" menggabungkan seluruh cabang dan hanya tersedia bila akun Anda boleh melihat semua cabang; selain itu pilihan terkunci pada cabang Anda.\nIsi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'fund-changes.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'fund-changes.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Satu kartu per jenis dana: rincian Penerimaan, Penyaluran/Penggunaan, Surplus (Defisit), Saldo Awal Dana, dan Saldo Akhir Dana. Di bagian bawah ada Total Saldo Akhir Seluruh Dana. Untuk rincian per akun, buka Perubahan Dana Detail.',
    },
    {
      target: 'fund-changes.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
