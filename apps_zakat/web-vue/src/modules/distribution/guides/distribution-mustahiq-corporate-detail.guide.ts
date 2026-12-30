import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-corporate-detail',
  version: 1,
  title: 'Detail Mustahiq Lembaga',
  menu_key: 'distribution.mustahiq.corporate',
  steps: [
    {
      title: 'Data lengkap satu lembaga',
      body: 'Halaman ini menampilkan data satu mustahiq lembaga untuk dibaca. Tidak ada yang bisa diubah langsung di sini.',
    },
    {
      target: 'mustahiq-detail.main',
      title: 'Info lembaga',
      body: 'Bagian ini memuat identitas dan alamat lembaga. Isian yang belum pernah dilengkapi tampil kosong atau bertanda strip.',
    },
    {
      target: 'mustahiq-detail.contact',
      title: 'Kontak person',
      body: 'Lihat di sini siapa yang bisa dihubungi di lembaga tersebut.',
    },
    {
      target: 'mustahiq-detail.bank',
      placement: 'top',
      title: 'Rekening bank',
      body: 'Semua rekening lembaga tampil di sini, termasuk rekening mana yang menjadi default.',
    },
    {
      target: 'mustahiq-detail.edit',
      title: 'Perbaiki data',
      body: 'Klik Ubah untuk membuka formulir dengan data lembaga ini.',
    },
  ],
} satisfies GuideDef
