import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-fund-transfer',
  version: 1,
  title: 'Transfer Antar Rekening',
  menu_key: 'finance.transactions.fund_transfer',
  steps: [
    {
      title: 'Daftar transfer antar rekening',
      body: 'Halaman ini menampilkan transfer dana antara rekening kas dan bank.',
    },
    {
      target: 'fund-transfer-list.filters',
      placement: 'bottom',
      title: 'Atur periode',
      body: 'Pilih Dari Tanggal dan Sampai Tanggal, lalu klik Tampilkan. Data tidak dimuat otomatis.',
    },
    {
      target: 'fund-transfer-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data & halaman',
      body: 'Menunjukkan jumlah transfer pada periode terpilih. Gunakan tombol halaman bila datanya banyak.',
    },
    {
      target: 'fund-transfer-list.table',
      placement: 'top',
      title: 'Tabel transfer',
      body: 'Setiap baris menampilkan rekening sumber, rekening tujuan, nominal, status, dan inputer.',
    },
    {
      target: 'fund-transfer-list.create',
      placement: 'left',
      title: 'Input Baru',
      body: 'Buka formulir untuk membuat transfer baru.',
    },
  ],
} satisfies GuideDef
