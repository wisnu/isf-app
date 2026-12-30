import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-bank-create',
  version: 1,
  title: 'Tambah Rekening Bank',
  menu_key: 'finance.bank',
  steps: [
    {
      title: 'Menambah rekening bank',
      body: 'Isi data rekening, lalu kirim lewat Submit Otorisasi. Rekening aktif setelah disetujui supervisor.',
    },
    {
      target: 'bank-create.form',
      placement: 'right',
      title: 'Data rekening',
      body: 'Kolom bertanda * wajib diisi: Nama Rekening, No Rekening Bank (min. 8 karakter), Nama Bank, Cabang BPZIS, Valuta, dan GL Interface. Tgl Buka dan Kode Kas bersifat opsional.',
    },
    {
      target: 'bank-create.submit',
      placement: 'top',
      title: 'Submit Otorisasi',
      body: 'Mengirim permintaan ke Otorisasi. Setelah berhasil, Anda dikembalikan ke daftar Rekening Bank. Batal membatalkan tanpa menyimpan.',
    },
  ],
  hints: {
    'gl-interface': {
      title: 'GL Interface',
      body: 'Akun GL (buku besar) yang dihubungkan dengan rekening bank ini. Cari berdasarkan kode atau nama akun.',
    },
    amil: {
      title: 'Rekening Amil?',
      body: 'Bila dicentang, isian Default Produk / Program dinonaktifkan.',
    },
  },
} satisfies GuideDef
