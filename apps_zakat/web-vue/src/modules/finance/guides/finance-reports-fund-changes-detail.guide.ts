import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-fund-changes-detail',
  version: 1,
  title: 'Perubahan Dana — Rincian per Akun',
  menu_key: 'finance.reports.fund_changes_detail',
  steps: [
    {
      title: 'Tentang laporan',
      body: 'Rincian penerimaan dan penyaluran per akun untuk tiap jenis dana. Versi ringkasnya ada di laporan Perubahan Dana.',
    },
    {
      target: 'fund-changes-detail.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih cabang. "Konsolidasi (Semua Cabang)" menggabungkan seluruh cabang dan hanya tersedia bila akun Anda boleh melihat semua cabang; selain itu pilihan terkunci pada cabang Anda.\nIsi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'fund-changes-detail.show',
      placement: 'bottom',
      title: 'Tampilkan laporan',
      body: 'Laporan tidak tampil otomatis saat halaman dibuka. Klik Tampilkan setelah filter siap; bila filter diubah lagi, klik Tampilkan ulang.',
    },
    {
      target: 'fund-changes-detail.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Satu kartu per jenis dana, berisi bagian-bagian dengan daftar kode akun, nama akun, nilai, dan baris Total tiap bagian.',
    },
    {
      target: 'fund-changes-detail.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh laporan ke Excel. Tombol baru aktif setelah laporan tampil.',
    },
  ],
} satisfies GuideDef
