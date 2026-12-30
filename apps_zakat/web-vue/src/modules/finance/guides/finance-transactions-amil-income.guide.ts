import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-amil-income',
  version: 1,
  title: 'Penerimaan Amil',
  menu_key: 'finance.transactions.amil_income',
  steps: [
    {
      title: 'Daftar penerimaan amil',
      body: 'Halaman ini menampilkan transaksi penerimaan dana amil.',
    },
    {
      target: 'amil-income-list.filters',
      placement: 'bottom',
      title: 'Atur periode',
      body: 'Data hari ini langsung dimuat saat halaman dibuka. Untuk periode lain, pilih tanggal Dari dan Sampai, lalu klik Tampilkan.',
    },
    {
      target: 'amil-income-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah data pada periode terpilih. Gunakan tombol halaman bila datanya banyak.',
    },
    {
      target: 'amil-income-list.table',
      placement: 'top',
      title: 'Tabel penerimaan',
      body: 'Klik baris, atau ikon mata di kolom Aksi, untuk melihat rincian akun pendapatan dan jumlahnya.',
    },
    {
      target: 'amil-income-list.create',
      placement: 'left',
      title: 'Tambah Penerimaan Amil',
      body: 'Buka formulir untuk mencatat penerimaan amil baru.',
    },
  ],
} satisfies GuideDef
