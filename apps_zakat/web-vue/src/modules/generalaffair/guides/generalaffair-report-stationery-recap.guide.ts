import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-report-stationery-recap',
  version: 1,
  title: 'Lap. Rekap ATK',
  menu_key: 'generalaffair.report.stationery-recap',
  steps: [
    {
      title: 'Rekap stok dan mutasi ATK',
      body: 'Laporan per ATK: Stok Awal, Penerimaan, Retur, Pemakaian, Hilang/Rusak, dan Stok Akhir pada periode tertentu. Data tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'stationery-recap.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Tanggal Awal dan Tanggal Akhir wajib diisi. Kolom Cari ATK menyaring menurut kode atau nama. Pengguna akses semua cabang juga dapat memilih Cabang.',
    },
    {
      target: 'stationery-recap.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat rekap sesuai filter. Bila ada catatan periode efektif, banner informasi muncul di atas tabel.',
    },
    {
      target: 'stationery-recap.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Aktif setelah laporan ditampilkan. Mengunduh hasil laporan ke file Excel.',
    },
    {
      target: 'stationery-recap.empty',
      placement: 'top',
      title: 'Area laporan',
      body: 'Sebelum Tampilkan, area ini kosong. Setelahnya berisi tabel rekap berhalaman.',
    },
  ],
} satisfies GuideDef
