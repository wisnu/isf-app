import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-inactivation',
  version: 1,
  title: 'Non Aktivasi Donatur (Autodebet)',
  menu_key: 'fundraising.donor.inactivation',
  steps: [
    {
      title: 'Non Aktivasi Donatur',
      body: 'Menampilkan donatur individu aktif yang donasi terakhirnya pada atau sebelum batas tanggal, lalu menonaktifkannya sekaligus. Daftar mencakup seluruh donatur individu aktif (bukan karyawan internal), tidak hanya autodebet.',
    },
    {
      target: 'donor-inactivation.cutoff',
      placement: 'bottom',
      title: 'Batas tanggal',
      body: 'Isi Batas Tanggal Donasi Terakhir. Donatur yang donasi terakhirnya pada atau sebelum tanggal ini menjadi kandidat.',
    },
    {
      target: 'donor-inactivation.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Klik untuk memuat daftar kandidat. Daftar tidak dimuat otomatis.',
    },
    {
      target: 'donor-inactivation.table',
      placement: 'top',
      title: 'Kandidat donatur',
      body: 'Tanggal transaksi terakhir, ID, dan nama donatur. Periksa daftar ini sebelum memproses.',
    },
    {
      target: 'donor-inactivation.export',
      placement: 'bottom',
      title: 'Ekspor Excel',
      body: 'Simpan daftar kandidat ke Excel. Aktif bila ada data.',
    },
    {
      target: 'donor-inactivation.process',
      placement: 'bottom',
      title: 'Proses Nonaktifasi',
      body: 'Menonaktifkan semua donatur dalam daftar. Anda harus mengetik jumlah donatur untuk konfirmasi. Donatur bisa diaktifkan kembali satu per satu dari daftar donatur.',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
