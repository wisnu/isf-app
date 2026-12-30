import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'dashboard-consolidated',
  version: 1,
  title: 'Dashboard Konsolidasi',
  menu_key: 'dashboard.consolidated',
  steps: [
    {
      title: 'Gabungan seluruh cabang',
      body: 'Halaman ini menampilkan angka gabungan seluruh cabang untuk satu periode. Tidak ada filter cabang di sini; yang bisa dipilih hanya Bulan dan Tahun.',
    },
    {
      target: 'dashboard-consolidated.filters',
      placement: 'bottom',
      title: 'Periode',
      body: 'Pilih Bulan dan Tahun. Bila belum ada transaksi di periode itu, muncul pemberitahuan biru.',
    },
    {
      target: 'dashboard-consolidated.kpi',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Penerimaan, Penyaluran, Saldo Kas/Bank, dan Pending Otorisasi, semuanya total seluruh cabang.',
    },
    {
      target: 'dashboard-consolidated.widgets',
      placement: 'top',
      title: 'Komposisi dan anggaran',
      body: 'Grafik komposisi asnaf dan realisasi anggaran. Ringkasan per cabang dan grafik tren ada di atas panel ini.',
    },
  ],
} satisfies GuideDef
