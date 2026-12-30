import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-amil-expense',
  version: 1,
  title: 'Pengeluaran Amil',
  menu_key: 'finance.transactions.amil_expense',
  steps: [
    {
      title: 'Daftar pengeluaran amil',
      body: 'Halaman ini menampilkan transaksi pengeluaran dana amil.',
    },
    {
      target: 'amil-expense-list.filters',
      placement: 'bottom',
      title: 'Atur periode',
      body: 'Pilih tanggal Dari dan Sampai, lalu klik Tampilkan. Data tidak dimuat otomatis.',
    },
    {
      target: 'amil-expense-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah data pada periode terpilih. Gunakan tombol halaman bila datanya banyak.',
    },
    {
      target: 'amil-expense-list.table',
      placement: 'top',
      title: 'Tabel pengeluaran',
      body: 'Klik baris, atau ikon mata di kolom Aksi, untuk melihat rincian akun beban dan jumlahnya.',
    },
    {
      target: 'amil-expense-list.create',
      placement: 'left',
      title: 'Tambah Pengeluaran Amil',
      body: 'Buka formulir untuk mencatat pengeluaran amil baru.',
    },
  ],
} satisfies GuideDef
