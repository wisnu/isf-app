import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-cash-create',
  version: 1,
  title: 'Tambah / Ubah Rekening Kas',
  routes: ['finance-cash-edit'],
  menu_key: 'finance.cash',
  steps: [
    {
      title: 'Mengajukan rekening kas',
      body: 'Formulir ini dipakai untuk menambah atau mengubah rekening kas besar. Permintaan diproses melalui otorisasi supervisor.',
    },
    {
      target: 'cash.form',
      placement: 'right',
      title: 'Isian rekening',
      body: 'Isi Nama Rekening, Cabang, Valuta, dan GL Interface (wajib); Kode Kas dan Tgl Buka opsional. Saat mengubah, Cabang dan Valuta tidak bisa diganti. Klik Ajukan Penambahan atau Ajukan Perubahan di bawah formulir.',
    },
  ],
} satisfies GuideDef
