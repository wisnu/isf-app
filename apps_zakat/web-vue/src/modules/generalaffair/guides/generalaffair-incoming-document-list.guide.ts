import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-incoming-document-list',
  version: 1,
  title: 'Dokumen Masuk',
  menu_key: 'generalaffair.document.incoming',
  steps: [
    {
      title: 'Dokumen Masuk',
      body: 'Daftar dokumen yang masuk ke organisasi. Dari sini Anda dapat mencari, mengubah, dan mencatat dokumen masuk baru.',
    },
    {
      target: 'incoming-doc-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari dengan kata kunci, lalu batasi dengan rentang tanggal (Dari / Sampai) dan Jenis dokumen. Daftar langsung menyesuaikan setiap kali saringan diubah.',
    },
    {
      target: 'incoming-doc-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'incoming-doc-list.table',
      placement: 'top',
      title: 'Tabel dokumen',
      body: 'Kolom yang ditampilkan: Nomor, Pengirim, Perihal, Tgl Dokumen, Tgl Terima, Jenis, dan Cabang.',
    },
    {
      target: 'incoming-doc-list.row-actions',
      placement: 'left',
      title: 'Edit dan Hapus',
      body: 'Ikon pensil membuka formulir ubah. Ikon tempat sampah meminta konfirmasi sebelum menghapus.',
    },
    {
      target: 'incoming-doc-list.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Membuka formulir pencatatan dokumen masuk baru.',
    },
  ],
} satisfies GuideDef
