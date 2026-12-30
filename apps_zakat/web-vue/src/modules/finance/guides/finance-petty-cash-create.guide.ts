import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-petty-cash-create',
  version: 1,
  title: 'Rekening Kas Kecil',
  routes: ['finance-petty-cash-edit'],
  menu_key: 'finance.petty_cash',
  steps: [
    {
      title: 'Tambah / ubah rekening kas kecil',
      body: 'Isi data rekening lalu ajukan. Permintaan diproses lewat Otorisasi supervisor. Saat mengubah, Cabang dan Valuta tidak bisa diganti.',
    },
    {
      target: 'petty-cash-form.page',
      placement: 'top',
      title: 'Isian rekening',
      body: 'Kolom bertanda * wajib diisi (Nama Rekening, Cabang, Valuta, GL Interface). Pemegang Kas, Jenis Dana Default, dan Kode Kas opsional. Tombol Ajukan Penambahan / Ajukan Perubahan ada di bagian bawah formulir.',
    },
  ],
} satisfies GuideDef
