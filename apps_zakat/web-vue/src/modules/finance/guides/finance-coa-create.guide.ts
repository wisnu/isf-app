import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-coa-create',
  version: 1,
  title: 'Tambah Rekening COA',
  menu_key: 'finance.coa',
  steps: [
    {
      title: 'Mengajukan rekening baru',
      body: 'Isi data rekening lalu Submit Otorisasi. Rekening baru aktif setelah disetujui supervisor.',
    },
    {
      target: 'coa.type',
      placement: 'right',
      title: 'Tipe dan sifat',
      body: 'Pilih Tipe Rekening. Centang Rekening Detail bila akun ini akan dipakai untuk transaksi; Rekening Detail otomatis dibuatkan untuk seluruh cabang.',
    },
    {
      target: 'coa.parent',
      placement: 'right',
      title: 'Rekening Induk',
      body: 'Pilih rekening induk berupa grup dengan tipe yang sama.',
    },
    {
      target: 'coa.code-name',
      placement: 'right',
      title: 'Kode dan nama',
      body: 'Isi Kode Rekening dan Nama Rekening (keduanya wajib). Untuk tipe tertentu muncul isian Keterhubungan CPA yang juga wajib.',
    },
    {
      target: 'coa.submit',
      placement: 'top',
      title: 'Submit Otorisasi',
      body: 'Mengirim pengajuan ke supervisor. Pantau statusnya di daftar Chart of Accounts atau menu Otorisasi.',
    },
  ],
  hints: {
    detail: {
      title: 'Rekening Detail',
      body: 'Rekening Detail adalah akun yang dapat dipakai pada transaksi. Rekening detail otomatis dibuatkan instance untuk seluruh cabang setelah disetujui.',
    },
  },
} satisfies GuideDef
