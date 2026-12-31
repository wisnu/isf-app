import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-petty-cash-create',
  version: 1,
  title: 'Tambah / Ubah Rekening Kas Kecil',
  routes: ['finance-petty-cash-edit'],
  menu_key: 'finance.petty_cash',
  steps: [
    {
      title: 'Tambah / ubah rekening kas kecil',
      body: 'Formulir ini dipakai untuk mengajukan rekening kas kecil baru atau perubahannya. Permintaan diproses melalui otorisasi supervisor. No. Rekening dibuat otomatis.',
    },
    {
      target: 'cash-account-form.name',
      placement: 'bottom',
      title: 'Nama Rekening',
      body: 'Wajib diisi, maksimal 50 karakter.',
    },
    {
      target: 'cash-account-form.branch',
      placement: 'bottom',
      title: 'Cabang dan Valuta',
      body: 'Keduanya wajib dipilih saat menambah rekening. Saat mengubah, Cabang dan Valuta tidak bisa diganti.',
    },
    {
      target: 'cash-account-form.gl',
      placement: 'bottom',
      title: 'GL Interface dan Kode Kas',
      body: 'GL Interface wajib dipilih dari daftar akun GL. Kode Kas opsional, maksimal 10 karakter.',
    },
    {
      target: 'cash-account-form.holder',
      placement: 'bottom',
      title: 'Pemegang Kas dan Jenis Dana Default',
      body: 'Keduanya opsional. Pemegang Kas dicari dari daftar user.',
    },
    {
      target: 'cash-account-form.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Klik Ajukan Penambahan atau Ajukan Perubahan untuk mengirim permintaan ke Otorisasi. Setelah terkirim Anda kembali ke daftar rekening. Batal menutup formulir tanpa mengirim.',
    },
  ],
} satisfies GuideDef
