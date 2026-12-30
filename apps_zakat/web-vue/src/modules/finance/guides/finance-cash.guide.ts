import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-cash',
  version: 1,
  title: 'Manajemen Kas',
  menu_key: 'finance.cash',
  steps: [
    {
      title: 'Rekening kas besar',
      body: 'Halaman ini menampilkan rekening kas besar per cabang dan valuta, lengkap dengan saldonya.',
    },
    {
      target: 'cash.page',
      placement: 'top',
      title: 'Cari, ubah, dan hapus',
      body: 'Gunakan kolom cari (no., nama, kode kas) dan pengaturan halaman di atas tabel. Tambah Rekening, Ubah, dan Hapus hanya tampil bila Anda berhak; semuanya diajukan lewat otorisasi supervisor. Rekening yang sudah punya transaksi atau saldo tidak dapat dihapus.',
    },
  ],
} satisfies GuideDef
