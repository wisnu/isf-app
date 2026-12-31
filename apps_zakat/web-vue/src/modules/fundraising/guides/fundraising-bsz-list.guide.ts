import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-bsz-list',
  version: 1,
  title: 'Cetak Bukti Setor Zakat',
  menu_key: 'fundraising.donation.bsz',
  steps: [
    {
      title: 'Daftar Bukti Setor Zakat (BSZ)',
      body: 'Daftar BSZ per donatur. Gunakan halaman ini untuk mencari, mencetak, atau menghapus BSZ.',
    },
    {
      target: 'bsz-list.filters',
      placement: 'bottom',
      title: 'Cari BSZ',
      body: 'Cari donatur dengan nama atau nomor, dan/atau isi rentang tanggal Dari dan Sampai. Daftar diperbarui saat tanggal berubah atau tombol Cari diklik.',
    },
    {
      target: 'bsz-list.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Tombol halaman ada di atas tabel.',
    },
    {
      target: 'bsz-list.table',
      placement: 'top',
      title: 'Daftar BSZ',
      body: 'No. BSZ, donatur, tanggal, periode, dan total.',
    },
    {
      target: 'bsz-list.actions',
      placement: 'left',
      title: 'Cetak atau hapus',
      body: 'Ikon printer membuka halaman cetak. Ikon tempat sampah menghapus BSZ; transaksi yang terhubung dilepas dan bisa dipakai lagi.',
    },
    {
      target: 'bsz-list.add',
      placement: 'bottom',
      title: 'Buat BSZ baru',
      body: 'Buka formulir pembuatan BSZ.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
