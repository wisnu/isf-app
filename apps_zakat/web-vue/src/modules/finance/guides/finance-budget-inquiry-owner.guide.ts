import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-inquiry-owner',
  version: 1,
  title: 'Detail Anggaran Pemilik',
  menu_key: 'finance.budget.inquiry',
  steps: [
    {
      title: 'Rincian per item',
      body: 'Halaman ini menampilkan anggaran, realisasi, sisa, dan persentase serap untuk setiap item anggaran milik satu pemilik pada tahun terpilih.',
    },
    {
      target: 'budget-owner.back',
      placement: 'bottom',
      title: 'Kembali',
      body: 'Kembali ke Inquiry Anggaran (daftar semua pemilik).',
    },
    {
      target: 'budget-owner.summary',
      placement: 'bottom',
      title: 'Ringkasan pemilik',
      body: 'Total anggaran, total realisasi, dan jumlah item yang melebihi anggaran untuk pemilik ini.',
    },
    {
      target: 'budget-owner.search',
      placement: 'bottom',
      title: 'Cari item',
      body: 'Cari berdasarkan kode, kegiatan, atau rincian kebutuhan.',
    },
    {
      target: 'budget-owner.table',
      placement: 'top',
      title: 'Tabel item anggaran',
      body: 'Klik baris untuk melihat transaksi realisasi item tersebut.',
    },
  ],
} satisfies GuideDef
