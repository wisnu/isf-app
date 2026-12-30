import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-external-relations-region',
  version: 1,
  title: 'Perwakilan BPZIS & Kanwil',
  menu_key: 'generalaffair.external-relations.region',
  steps: [
    {
      title: 'Wilayah perwakilan BPZIS dan Kanwil',
      body: 'Daftar wilayah beserta jumlah perwakilan di tiap wilayah. Dari sini Anda dapat mengelola wilayah dan perwakilannya.',
    },
    {
      target: 'region.search',
      placement: 'bottom',
      title: 'Cari wilayah',
      body: 'Ketik kode atau nama wilayah untuk menyaring daftar.',
    },
    {
      target: 'region.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'region.table',
      placement: 'top',
      title: 'Tabel wilayah',
      body: 'Kolom Perwakilan berisi jumlah perwakilan; klik angkanya untuk membuka daftar perwakilan wilayah tersebut.',
    },
    {
      target: 'region.row-actions',
      placement: 'left',
      title: 'Aksi per wilayah',
      body: 'Ikon orang mengelola perwakilan. Ikon pensil mengubah wilayah, ikon tempat sampah menghapusnya setelah konfirmasi. Wilayah yang masih memiliki perwakilan tidak dapat dihapus.',
    },
    {
      target: 'region.add',
      placement: 'bottom',
      title: 'Tambah Wilayah',
      body: 'Kode Wilayah dan Nama Wilayah wajib diisi, dan tidak boleh sama dengan wilayah lain. Data langsung tersimpan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
