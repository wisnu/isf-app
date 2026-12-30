import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-cash-advance',
  version: 1,
  title: 'Penyerahan Uang Muka',
  menu_key: 'finance.transactions.cash_advance',
  steps: [
    {
      title: 'Daftar penyerahan uang muka',
      body: 'Halaman ini menampilkan transaksi penyerahan uang muka kepada karyawan.',
    },
    {
      target: 'cash-advance-list.filters',
      placement: 'bottom',
      title: 'Atur periode & karyawan',
      body: 'Pilih tanggal Dari dan Sampai. Karyawan bersifat opsional: ketik nama atau nomor karyawan untuk mempersempit daftar. Lalu klik Tampilkan; data tidak dimuat otomatis.',
    },
    {
      target: 'cash-advance-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah data pada periode terpilih. Gunakan tombol halaman bila datanya banyak.',
    },
    {
      target: 'cash-advance-list.table',
      placement: 'top',
      title: 'Tabel penyerahan',
      body: 'Setiap baris menampilkan No. Transaksi, tanggal, karyawan, nominal, dan status. Status Menunggu berarti belum diotorisasi; Disetujui berarti sudah tercatat.',
    },
    {
      target: 'cash-advance-list.create',
      placement: 'left',
      title: 'Input Baru',
      body: 'Buka formulir untuk mencatat penyerahan uang muka baru.',
    },
  ],
} satisfies GuideDef
