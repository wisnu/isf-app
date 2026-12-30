import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-mustahiq-corporate-create',
  version: 1,
  title: 'Formulir Mustahiq Lembaga',
  routes: ['distribution-mustahiq-corporate-edit'],
  menu_key: 'distribution.mustahiq.corporate',
  steps: [
    {
      title: 'Mengisi data lembaga',
      body: 'Formulir ini dipakai untuk menambah maupun mengubah mustahiq lembaga. Isian terbagi menjadi data lembaga, kontak person, dan rekening bank.',
    },
    {
      target: 'mustahiq-form.institution',
      title: 'Info lembaga',
      body: 'Hanya Nama Lembaga yang wajib diisi. Lengkapi alamat dan nomor teleponnya bila ada, karena keduanya bisa dipakai untuk mencari lembaga di daftar.',
    },
    {
      target: 'mustahiq-form.contact',
      title: 'Kontak person',
      body: 'Isi data orang yang bisa dihubungi di lembaga ini. Nama dan nomor HP-nya dapat dicari dari daftar mustahiq lembaga.',
    },
    {
      target: 'mustahiq-form.bank',
      placement: 'top',
      title: 'Rekening bank',
      body: 'Klik Tambah Rekening, lalu isi No. Rekening, Nama Rekening, dan Bank. Lembaga boleh punya beberapa rekening, tetapi hanya satu yang menjadi Default.',
    },
    {
      target: 'mustahiq-form.save',
      title: 'Simpan',
      body: 'Data langsung tersimpan tanpa melalui Otorisasi, lalu Anda kembali ke daftar. Keluar dari halaman sebelum menyimpan membuat isian hilang.',
    },
  ],
} satisfies GuideDef
