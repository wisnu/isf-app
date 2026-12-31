import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-corporate-list',
  version: 1,
  title: 'Data Donatur Korporat',
  menu_key: 'fundraising.donor.corporate',
  steps: [
    {
      title: 'Data Donatur Korporat',
      body: 'Daftar donatur korporat. Tambah dan ubah data tidak langsung berlaku: pengajuannya menunggu otorisasi supervisor.',
    },
    {
      target: 'donor-corporate-list.search',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Ketik nama, nomor donatur, atau nomor kontak untuk mencari. Pilih status Aktif atau NonAktif untuk menyaring.',
    },
    {
      target: 'donor-corporate-list.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel. Ukuran halaman bisa diubah.',
    },
    {
      target: 'donor-corporate-list.table',
      placement: 'top',
      title: 'Daftar donatur',
      body: 'Baris bertanda "Menunggu otorisasi" masih punya perubahan yang belum diputuskan dan tidak bisa diubah lagi sampai diputuskan.',
    },
    {
      target: 'donor-corporate-list.actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Ikon di kanan baris: Ubah, NonAktifkan atau Aktifkan, serta (bila ada hak akses) Generate NPWZ dan Histori Transaksi.',
    },
    {
      target: 'donor-corporate-list.add',
      placement: 'bottom',
      title: 'Tambah donatur',
      body: 'Buka formulir donatur baru. Nomor donatur diberikan setelah pengajuan disetujui.',
    },
  ],
} satisfies GuideDef
