import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-inquiry',
  version: 1,
  title: 'Inquiry Anggaran',
  menu_key: 'finance.budget.inquiry',
  steps: [
    {
      title: 'Penyerapan anggaran',
      body: 'Halaman ini menampilkan anggaran, realisasi, sisa, dan persentase penyerapan per pemilik anggaran dalam satu tahun. Data dimuat otomatis.',
    },
    {
      target: 'budget-inquiry.year',
      placement: 'bottom',
      title: 'Pilih tahun',
      body: 'Ganti Tahun untuk melihat penyerapan anggaran tahun lain.',
    },
    {
      target: 'budget-inquiry.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh data tahun yang sedang tampil. Tombol nonaktif bila belum ada data.',
    },
    {
      target: 'budget-inquiry.summary',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Menampilkan total anggaran, total realisasi, dan jumlah yang melebihi anggaran untuk tahun terpilih.',
    },
    {
      target: 'budget-inquiry.search',
      placement: 'bottom',
      title: 'Cari pemilik anggaran',
      body: 'Ketik nama pemilik anggaran untuk menyaring tabel.',
    },
    {
      target: 'budget-inquiry.table',
      placement: 'top',
      title: 'Tabel per pemilik',
      body: 'Klik judul kolom untuk mengurutkan. Sisa berwarna merah berarti realisasi melebihi anggaran. Klik baris untuk melihat rincian per item.',
    },
  ],
} satisfies GuideDef
