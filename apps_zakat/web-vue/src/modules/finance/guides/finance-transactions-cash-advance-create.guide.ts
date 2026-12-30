import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-cash-advance-create',
  version: 1,
  title: 'Input Penyerahan Uang Muka',
  menu_key: 'finance.transactions.cash_advance',
  steps: [
    {
      title: 'Mencatat penyerahan uang muka',
      body: 'Halaman ini mencatat uang muka yang diserahkan kepada karyawan. Isi karyawan, rekening kas, dan nominal, lalu klik Simpan.',
    },
    {
      target: 'cash-advance.form',
      placement: 'right',
      title: 'Formulir',
      body: 'Tanggal, Karyawan, Rekening Kas, dan Nominal wajib diisi. No. Referensi, Keterangan, dan Penerima Dari opsional.',
    },
    {
      target: 'cash-advance.employee',
      placement: 'bottom',
      title: 'Karyawan',
      body: 'Ketik nama atau nomor karyawan untuk mencari, lalu pilih dari daftar.',
    },
    {
      target: 'cash-advance.cash-account',
      placement: 'bottom',
      title: 'Rekening Kas',
      body: 'Pilih rekening kas asal uang muka diberikan.',
    },
    {
      target: 'cash-advance.amount',
      placement: 'bottom',
      title: 'Nominal',
      body: 'Jumlah uang muka dalam rupiah; harus lebih dari 0.',
    },
    {
      target: 'cash-advance.submit',
      placement: 'top',
      title: 'Simpan',
      body: 'Transaksi dikirim ke Otorisasi, lalu Anda kembali ke daftar penyerahan uang muka. Bila nominal tidak melebihi limit Anda, transaksi langsung efektif; bila melebihi, transaksi menunggu persetujuan supervisor di menu Otorisasi.',
    },
  ],
} satisfies GuideDef
