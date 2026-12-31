import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'dashboard',
  version: 1,
  title: 'Dashboard',
  menu_key: 'dashboard.overview',
  steps: [
    {
      title: 'Ringkasan keuangan',
      body: 'Halaman ini merangkum penerimaan, penyaluran, saldo kas/bank, dan antrean otorisasi untuk satu periode. Data dimuat per bagian, jadi satu bagian yang gagal tidak mengganggu bagian lain.',
    },
    {
      target: 'dashboard.filters',
      placement: 'bottom',
      title: 'Cabang dan periode',
      body: 'Pilih Cabang dan Bulan/Tahun untuk mengganti data yang ditampilkan. Bila periode belum punya transaksi, muncul pemberitahuan biru; pilih periode lain.',
    },
    {
      target: 'dashboard.kpi',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Penerimaan dan Penyaluran menampilkan total periode beserta perubahan dibanding periode sebelumnya. Saldo Kas/Bank adalah total saldo rekening aktif. Pending Otorisasi adalah jumlah pengajuan yang menunggu persetujuan.',
    },
    {
      target: 'dashboard.widgets',
      placement: 'top',
      title: 'Komposisi dan anggaran',
      body: 'Di bagian ini terdapat grafik komposisi asnaf dan kemajuan realisasi anggaran per pemilik anggaran.',
    },
  ],
} satisfies GuideDef
