import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-personal-create',
  version: 1,
  title: 'Formulir Mustahiq Individu',
  routes: ['distribution-mustahiq-personal-edit'],
  menu_key: 'distribution.mustahiq.personal',
  steps: [
    {
      title: 'Mengisi data mustahiq',
      body: 'Formulir ini dipakai untuk menambah maupun mengubah mustahiq individu. Isian terbagi menjadi data identitas, alamat dan kontak, serta rekening bank.',
    },
    {
      target: 'mustahiq-form.identity',
      title: 'Data identitas',
      body: 'Hanya Nama yang wajib diisi. Lengkapi juga Ashnaf, nomor identitas, dan pendapatan bila datanya sudah ada. Pendapatan / Bulan diisi dalam rupiah.',
    },
    {
      target: 'mustahiq-form.address',
      title: 'Alamat dan kontak',
      body: 'Isi tempat tinggal dan nomor yang bisa dihubungi. Alamat ini juga bisa dipakai untuk mencari mustahiq di daftar.',
    },
    {
      target: 'mustahiq-form.bank',
      placement: 'top',
      title: 'Rekening bank',
      body: 'Tambahkan rekening bila mustahiq memilikinya. Boleh lebih dari satu, tetapi hanya satu yang menjadi Default.',
    },
    {
      target: 'mustahiq-form.save',
      title: 'Simpan',
      body: 'Data langsung tersimpan tanpa melalui Otorisasi. Keluar dari halaman sebelum menyimpan membuat isian hilang.',
    },
  ],
} satisfies GuideDef
