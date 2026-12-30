import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-monitoring-history',
  version: 1,
  title: 'Riwayat Submission',
  menu_key: 'finance.monitoring.history',
  steps: [
    {
      title: 'Submission yang pernah Anda kirim',
      body: 'Halaman ini menampilkan daftar submission yang pernah Anda kirim beserta statusnya.',
    },
    {
      target: 'submission-history.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Saring menurut Dari Tanggal, Sampai Tanggal, Jenis Input, dan Status.',
    },
    {
      target: 'submission-history.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Terapkan filter dan muat ulang daftar.',
    },
    {
      target: 'submission-history.refresh',
      placement: 'bottom',
      title: 'Refresh',
      body: 'Ambil daftar terbaru tanpa mengubah filter.',
    },
    {
      target: 'submission-history.count',
      placement: 'bottom',
      title: 'Jumlah dan paginasi',
      body: 'Menunjukkan jumlah submission; paginasi ada di atas tabel.',
    },
    {
      target: 'submission-history.table',
      placement: 'top',
      title: 'Daftar submission',
      body: 'Status: Draft, Menunggu, Diproses, Terotorisasi, atau Ditolak. "Perlu cek manual" berarti prosesnya dimulai tetapi tidak tercatat selesai, sehingga perlu pemeriksaan manual. Kolom Level menunjukkan tingkat persetujuan saat ini; klik baris untuk membuka detail.',
    },
  ],
} satisfies GuideDef
