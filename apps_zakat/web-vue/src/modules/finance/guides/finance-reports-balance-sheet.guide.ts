import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-balance-sheet',
  version: 1,
  title: 'Neraca',
  menu_key: 'finance.reports.balance_sheet',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Posisi aktiva dan pasiva per tanggal tertentu, dengan pembanding periode sebelumnya.',
    },
    {
      target: 'balance-sheet.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih cabang. "Konsolidasi (Semua Cabang)" menggabungkan seluruh cabang dan hanya tersedia bila akun Anda boleh melihat semua cabang; selain itu pilihan terkunci pada cabang Anda.\nIsi Per Tanggal. Periode Pembanding: Tahunan (akhir tahun lalu) atau Bulanan (akhir bulan lalu). Level mengatur kedalaman akun yang ditampilkan.',
    },
    {
      target: 'balance-sheet.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'balance-sheet.status',
      placement: 'bottom',
      title: 'Status keseimbangan',
      body: 'Menunjukkan apakah Aktiva dan Pasiva BALANCE beserta Selisih Aktiva − Pasiva, tanggal laporan, dan tanggal pembandingnya. Bila tidak BALANCE, periksa selisihnya sebelum laporan dipakai.',
    },
    {
      target: 'balance-sheet.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Tabel AKTIVA dan PASIVA dengan akun bertingkat. Kolom nilai menampilkan posisi per tanggal laporan dan per tanggal pembanding.',
    },
    {
      target: 'balance-sheet.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
