import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-document-type',
  version: 1,
  title: 'Jenis Dokumen',
  menu_key: 'generalaffair.parameter.document-type',
  steps: [
    {
      title: 'Master jenis dokumen',
      body: 'Daftar jenis dokumen (kode dan nama) yang dipilih saat mencatat Dokumen Masuk dan Dokumen Keluar.',
    },
    {
      target: 'document-type.toolbar',
      placement: 'bottom',
      title: 'Cari dan tambah',
      body: 'Ketik pada kolom Cari untuk menyaring daftar. Tombol Tambah membuka isian Kode dan Nama Jenis Dokumen; keduanya wajib diisi dan langsung tersimpan.',
    },
    {
      target: 'document-type.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'document-type.table',
      placement: 'top',
      title: 'Tabel jenis dokumen',
      body: 'Menampilkan Kode dan Nama Jenis Dokumen.',
    },
    {
      target: 'document-type.row-actions',
      placement: 'left',
      title: 'Edit dan Hapus',
      body: 'Ikon pensil mengubah data, ikon tempat sampah menghapusnya setelah konfirmasi. Jenis dokumen yang sudah dipakai oleh dokumen tidak dapat dihapus.',
    },
  ],
} satisfies GuideDef
