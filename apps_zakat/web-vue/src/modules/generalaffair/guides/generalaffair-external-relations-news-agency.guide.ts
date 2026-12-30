import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-external-relations-news-agency',
  version: 1,
  title: 'Kantor Berita',
  menu_key: 'generalaffair.external-relations.news-agency',
  steps: [
    {
      title: 'Kantor Berita',
      body: 'Kelola data kantor berita dan narahubungnya. Klik angka di kolom Wartawan untuk mengelola wartawannya.',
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
      body: 'Kolom Wartawan berisi jumlahnya; klik angkanya untuk membuka daftar wartawan kantor berita tersebut.',
    },
    {
      target: 'external-org.row-actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Ikon orang mengelola wartawan. Ikon pensil mengubah data, ikon tempat sampah menghapusnya setelah konfirmasi. Data yang masih memiliki wartawan tidak dapat dihapus.',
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
