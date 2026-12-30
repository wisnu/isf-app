import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-history',
  version: 1,
  title: 'Histori Transaksi Donatur',
  menu_key: 'fundraising.donor.history',
  steps: [
    {
      title: 'Histori Transaksi Donatur',
      body: 'Melihat riwayat donasi satu donatur pada suatu periode. Data tidak dimuat otomatis.',
    },
    {
      target: 'donor-history.filters',
      placement: 'bottom',
      title: 'Pilih donatur dan periode',
      body: 'Ketik minimal 2 huruf nama atau nomor donatur lalu pilih; isi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'donor-history.actions',
      placement: 'bottom',
      title: 'Tampilkan, ekspor, cetak',
      body: 'Tampilkan aktif setelah donatur dipilih. Ekspor Excel dan Cetak aktif setelah data tampil.',
    },
    {
      target: 'donor-history.donor',
      placement: 'top',
      title: 'Identitas donatur',
      body: 'Menampilkan nama, nomor, NPWZ/NPWP, alamat, dan periode yang dipilih.',
    },
    {
      target: 'donor-history.table',
      placement: 'top',
      title: 'Daftar transaksi',
      body: 'Daftar transaksi donasi dengan paginasi di atas tabel.',
    },
    {
      target: 'donor-history.summary',
      placement: 'top',
      title: 'Total',
      body: 'Total periode (donasi) dan total seluruh donasi donatur ini.',
    },
  ],
} satisfies GuideDef
