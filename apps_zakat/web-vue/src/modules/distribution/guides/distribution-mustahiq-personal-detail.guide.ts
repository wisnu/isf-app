import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-personal-detail',
  version: 1,
  title: 'Detail Mustahiq Individu',
  menu_key: 'distribution.mustahiq.personal',
  steps: [
    {
      title: 'Data lengkap satu mustahiq',
      body: 'Halaman ini menampilkan data satu mustahiq individu untuk dibaca. Isinya data pribadi, jadi jangan dibagikan ke pihak yang tidak berkepentingan.',
    },
    {
      target: 'mustahiq-detail.main',
      title: 'Data identitas',
      body: 'Periksa identitas, ashnaf, pekerjaan, dan pendapatan mustahiq di bagian ini.',
    },
    {
      target: 'mustahiq-detail.address',
      title: 'Alamat dan kontak',
      body: 'Alamat dan nomor yang bisa dihubungi tampil di sini.',
    },
    {
      target: 'mustahiq-detail.bank',
      placement: 'top',
      title: 'Rekening bank',
      body: 'Semua rekening mustahiq tampil di sini, termasuk rekening mana yang menjadi default.',
    },
    {
      target: 'mustahiq-detail.edit',
      title: 'Perbaiki data',
      body: 'Klik Ubah untuk membuka formulir dengan data mustahiq ini.',
    },
  ],
} satisfies GuideDef
