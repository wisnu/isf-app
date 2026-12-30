import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-trial-balance',
  version: 1,
  title: 'Trial Balance',
  menu_key: 'finance.reports.trial_balance',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Neraca saldo per akun detail: saldo awal, mutasi debet/kredit, dan saldo akhir untuk periode yang dipilih.',
    },
    {
      target: 'trial-balance.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih cabang. "Konsolidasi (Semua Cabang)" menggabungkan seluruh cabang dan hanya tersedia bila akun Anda boleh melihat semua cabang; selain itu pilihan terkunci pada cabang Anda.\nIsi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'trial-balance.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'trial-balance.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Akun dikelompokkan per jenis dengan baris total tiap kelompok dan GRAND TOTAL di bawah. Pada mode konsolidasi muncul kolom Cabang. Bila periode mencakup hari ini atau sesudahnya, ada catatan bahwa mutasi memakai jurnal harian.',
    },
    {
      target: 'trial-balance.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
