import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-individual-list',
  version: 1,
  title: 'Data Donatur Individu',
  menu_key: 'fundraising.donor.individual',
  steps: [
    {
      title: 'Data Donatur Individu',
      body: 'Daftar donatur individu. Tambah dan ubah data tidak langsung berlaku: pengajuannya menunggu otorisasi supervisor.',
    },
    {
      target: 'donor-individual-list.search',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Ketik nama, nomor donatur, atau nomor kontak untuk mencari. Pilih status Aktif atau NonAktif untuk menyaring.',
    },
    {
      target: 'donor-individual-list.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel. Ukuran halaman bisa diubah.',
    },
    {
      target: 'donor-individual-list.table',
      placement: 'top',
      title: 'Daftar donatur',
      body: 'Baris bertanda "Menunggu otorisasi" masih punya perubahan yang belum diputuskan dan tidak bisa diubah lagi sampai diputuskan.',
    },
    {
      target: 'donor-individual-list.actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Ikon di kanan baris: Ubah, NonAktifkan atau Aktifkan, serta (bila ada hak akses) Generate NPWZ dan Histori Transaksi.',
    },
    {
      target: 'donor-individual-list.add',
      placement: 'bottom',
      title: 'Tambah donatur',
      body: 'Buka formulir donatur baru. Nomor donatur diberikan setelah pengajuan disetujui.',
    },
  ],
} satisfies GuideDef
