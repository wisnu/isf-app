import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-asset-list',
  version: 1,
  title: 'Daftar Asset',
  menu_key: 'generalaffair.asset.list',
  steps: [
    {
      title: 'Daftar aset tetap dan aset kelolaan',
      body: 'Halaman ini menampilkan data registrasi aset beserta nilai perolehan dan nilai buku. Dari sini Anda dapat mencari aset, membuka detailnya, dan mendaftarkan aset baru.',
    },
    {
      target: 'asset-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut nama atau no. register, lalu saring menurut Jenis Asset, Kategori, dan Status. Kategori dan Status langsung diterapkan. Untuk kata kunci dan Jenis Asset, klik Filter.',
    },
    {
      target: 'asset-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris per halaman atau pindah halaman dari sini.',
    },
    {
      target: 'asset-list.table',
      placement: 'top',
      title: 'Tabel aset',
      body: 'Label "Menunggu Otorisasi" di samping nama berarti perubahan aset tersebut masih menunggu persetujuan. Status Tersedia atau Dihapuskan ditampilkan di kolom Status.',
    },
    {
      target: 'asset-list.row-actions',
      placement: 'left',
      title: 'Detail dan Ubah',
      body: 'Ikon mata membuka detail aset. Ikon pensil membuka formulir ubah. Tombol hanya tampil bila Anda punya hak aksesnya.',
    },
    {
      target: 'asset-list.add',
      placement: 'bottom',
      title: 'Tambah Asset',
      body: 'Membuka formulir registrasi aset baru. Aset baru langsung tersimpan tanpa otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
