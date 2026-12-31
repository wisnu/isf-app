import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-external-relations-islamic-org',
  version: 1,
  title: 'BAZNAS, FOZ & FORSIMTA',
  menu_key: 'generalaffair.external-relations.islamic-org',
  steps: [
    {
      title: 'BAZNAS, FOZ & FORSIMTA',
      body: 'Kelola data BAZNAS, FOZ, FORSIMTA dan organisasi Islam lainnya. Klik angka di kolom Contact Person untuk mengelola narahubungnya.',
    },
    {
      target: 'external-org.search',
      placement: 'bottom',
      title: 'Cari data',
      body: 'Ketik kode, nama, atau kota untuk menyaring daftar.',
    },
    {
      target: 'external-org.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'external-org.table',
      placement: 'top',
      title: 'Tabel data',
      body: 'Kolom Contact Person berisi jumlahnya; klik angkanya untuk membuka daftar Contact Person organisasi tersebut.',
    },
    {
      target: 'external-org.row-actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Ikon orang mengelola Contact Person. Ikon pensil mengubah data, ikon tempat sampah menghapusnya setelah konfirmasi. Data yang masih memiliki Contact Person tidak dapat dihapus.',
    },
    {
      target: 'external-org.add',
      placement: 'bottom',
      title: 'Tambah data baru',
      body: 'Hanya Nama yang wajib diisi; Kode, Kota, Alamat, dan Keterangan boleh dikosongkan. Data langsung tersimpan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
