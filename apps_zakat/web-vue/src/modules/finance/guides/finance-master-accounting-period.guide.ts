import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-master-accounting-period',
  version: 1,
  title: 'Periode Akuntansi',
  menu_key: 'finance.parameter.accounting_period',
  steps: [
    {
      title: 'Tahun, bulan, dan hari akuntansi',
      body: 'Halaman ini menampilkan tahun, bulan, dan hari akuntansi beserta statusnya (Aktif, Buka, Tutup). Pilih tahun lalu bulan untuk melihat hari-harinya.',
    },
    {
      target: 'accounting-period.create-year',
      placement: 'bottom',
      title: 'Buat tahun baru',
      body: 'Mengajukan pembuatan tahun akuntansi berikutnya. Tombol nonaktif selama masih ada pengajuan tahun yang menunggu otorisasi.',
      audience: { menu_key: 'finance.parameter.accounting_period.create_year' },
    },
    {
      target: 'accounting-period.refresh',
      placement: 'bottom',
      title: 'Refresh',
      body: 'Memuat ulang data periode dan pengajuan yang berjalan.',
    },
    {
      target: 'accounting-period.active',
      placement: 'bottom',
      title: 'Tanggal akuntansi aktif',
      body: 'Hari akuntansi yang sedang berjalan beserta periode dan tahunnya. Bila tertinggal dari hari ini, muncul peringatan bahwa penutupan periode belum dijalankan.',
    },
    {
      target: 'accounting-period.years',
      placement: 'right',
      title: 'Tahun akuntansi',
      body: 'Klik satu tahun untuk melihat bulannya. Kolom "Bulan ditutup" menunjukkan jumlah bulan yang sudah ditutup dari total bulan tahun itu.',
    },
    {
      target: 'accounting-period.months',
      placement: 'top',
      title: 'Periode bulan',
      body: 'Berisi rentang tanggal, jumlah hari kerja, dan hari yang sudah ditutup per bulan. Klik satu bulan untuk menampilkan kalender harinya.',
    },
    {
      target: 'accounting-period.days',
      placement: 'top',
      title: 'Kalender hari',
      body: 'Warna menandai Aktif, Buka, Tutup, dan Libur. Hari setelah tanggal aktif yang berstatus Buka (atau Tutup yang libur) bisa diklik untuk diubah dan diajukan lewat otorisasi.',
      audience: { menu_key: 'finance.parameter.accounting_period.edit_day' },
    },
  ],
} satisfies GuideDef
