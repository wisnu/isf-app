import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-account-manager-internal',
  version: 1,
  title: 'ZIS Account Manager Internal',
  menu_key: 'fundraising.account-manager.internal',
  steps: [
    {
      title: 'Data ZIS Account Manager Internal',
      body: 'Daftar ZIS Account Manager dari karyawan. Tambah dan ubah data tidak langsung berlaku: pengajuannya menunggu otorisasi supervisor.',
    },
    {
      target: 'account-manager-list.search',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari dengan kode, nama, atau nomor HP, dan saring menurut status Aktif atau NonAktif.',
    },
    {
      target: 'account-manager-list.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'account-manager-list.table',
      placement: 'top',
      title: 'Daftar',
      body: 'Baris bertanda "Menunggu otorisasi" masih punya perubahan yang belum diputuskan.',
    },
    {
      target: 'account-manager-list.actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Sesuai hak akses: Lihat, Ubah, serta NonAktifkan atau Aktifkan.',
    },
    {
      target: 'account-manager-list.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Buka formulir ZIS Account Manager baru. Kode diberikan setelah disetujui.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
