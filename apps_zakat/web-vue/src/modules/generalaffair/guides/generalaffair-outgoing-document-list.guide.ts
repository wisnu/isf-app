import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-outgoing-document-list',
  version: 1,
  title: 'Dokumen Keluar',
  menu_key: 'generalaffair.document.outgoing',
  steps: [
    {
      title: 'Dokumen Keluar',
      body: 'Daftar dokumen yang dikirim keluar dari organisasi. Dari sini Anda dapat mencari, mengubah, dan mencatat dokumen keluar baru.',
    },
    {
      target: 'outgoing-doc-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari dengan kata kunci, lalu batasi dengan rentang tanggal (Dari / Sampai) dan Jenis dokumen. Daftar langsung menyesuaikan setiap kali saringan diubah.',
    },
    {
      target: 'outgoing-doc-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'outgoing-doc-list.table',
      placement: 'top',
      title: 'Tabel dokumen',
      body: 'Kolom yang ditampilkan: Nomor, PIC, Tujuan, Perihal, Tgl Dokumen, Tgl Kirim, Unit Kerja, Jenis, dan Status.',
    },
    {
      target: 'outgoing-doc-list.row-actions',
      placement: 'left',
      title: 'Edit dan Hapus',
      body: 'Ikon pensil membuka formulir ubah. Ikon tempat sampah meminta konfirmasi sebelum menghapus.',
    },
    {
      target: 'outgoing-doc-list.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Membuka formulir pencatatan dokumen keluar baru.',
    },
  ],
} satisfies GuideDef
