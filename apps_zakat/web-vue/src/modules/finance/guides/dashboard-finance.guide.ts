import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'dashboard-finance',
  version: 1,
  title: 'Dashboard Keuangan',
  menu_key: 'dashboard.finance',
  steps: [
    {
      title: 'Ringkasan keuangan',
      body: 'Halaman ini khusus keuangan dan merangkum penerimaan, penyaluran, saldo kas/bank, dan antrean otorisasi untuk satu periode. Data dimuat per bagian, jadi satu bagian yang gagal tidak mengganggu bagian lain.',
    },
    {
      target: 'dashboard-finance.filters',
      placement: 'bottom',
      title: 'Cabang dan periode',
      body: 'Pilih Cabang dan Bulan/Tahun untuk mengganti data yang ditampilkan. Bila periode belum punya transaksi, muncul pemberitahuan biru; pilih periode lain.',
    },
    {
      target: 'dashboard-finance.kpi',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Penerimaan dan Penyaluran menampilkan total periode beserta perubahan dibanding periode sebelumnya. Saldo Kas/Bank adalah total saldo rekening aktif. Pending Otorisasi adalah jumlah pengajuan yang menunggu persetujuan.',
    },
    {
      target: 'dashboard-finance.widgets',
      placement: 'top',
      title: 'Anggaran dan rekening',
      body: 'Dua panel di bagian ini: kemajuan realisasi anggaran per pemilik anggaran, dan daftar rekening kas/bank. Di atasnya ada grafik tren dan status upload HC.',
    },
  ],
} satisfies GuideDef
