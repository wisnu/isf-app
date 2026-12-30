import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-item',
  version: 1,
  title: 'Item Anggaran',
  menu_key: 'finance.parameter.budget.item',
  steps: [
    {
      title: 'Master item anggaran',
      body: 'Halaman ini berisi daftar item dan kelompok kegiatan anggaran. Setiap item punya Kode, Nama, Level (Kelompok atau Detail), dan Induk.',
    },
    {
      target: 'budget-item.search',
      placement: 'bottom',
      title: 'Cari item',
      body: 'Ketik kode atau nama item untuk menyaring daftar.',
    },
    {
      target: 'budget-item.add',
      placement: 'bottom',
      title: 'Tambah item',
      body: 'Membuka form Tambah Item Anggaran. Kode Item dan Nama Item wajib diisi.',
    },
    {
      target: 'budget-item.table',
      placement: 'top',
      title: 'Daftar item',
      body: 'Kolom Level membedakan Kelompok dan Detail; kolom Induk menunjukkan kelompok induknya. Gunakan ikon pensil untuk Ubah dan ikon tempat sampah untuk Hapus. Hapus bersifat permanen dan perlu konfirmasi.',
    },
  ],
} satisfies GuideDef
