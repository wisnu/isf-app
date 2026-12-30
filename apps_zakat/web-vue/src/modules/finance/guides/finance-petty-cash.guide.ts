import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-petty-cash',
  version: 1,
  title: 'Rekening Kas Kecil',
  menu_key: 'finance.petty_cash',
  steps: [
    {
      title: 'Daftar rekening kas kecil',
      body: 'Halaman ini menampilkan rekening kas kecil (petty cash) milik LAZ beserta pemegang, jenis dana, dan saldonya. Perubahan data diajukan lewat Otorisasi.',
    },
    {
      target: 'petty-cash-list.page',
      placement: 'top',
      title: 'Cari, tambah, ubah',
      body: 'Gunakan kolom pencarian untuk menyaring rekening. Tombol Tambah Rekening, ikon pensil (Ubah), dan ikon tempat sampah (Hapus) hanya tampil bila Anda berhak. Jumlah rekening dan halaman ada di atas tabel.',
    },
  ],
} satisfies GuideDef
