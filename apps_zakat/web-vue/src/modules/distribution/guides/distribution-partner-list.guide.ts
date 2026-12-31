import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-partner-list',
  version: 1,
  title: 'Mitra',
  menu_key: 'distribution.partner.list',
  steps: [
    {
      title: 'Data mitra penyaluran',
      body: 'Halaman ini memuat daftar mitra beserta orang yang bisa dihubungi. Daftar langsung dimuat saat halaman dibuka.',
    },
    {
      target: 'partner-list.search',
      title: 'Cari mitra',
      body: 'Ketik sebagian nama, alamat, atau nomor telepon mitra.',
    },
    {
      target: 'partner-list.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah mitra yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'partner-list.table',
      placement: 'top',
      title: 'Aksi di setiap baris',
      body: 'Gunakan Detail untuk membaca data lengkap, Ubah untuk memperbaikinya, dan Hapus untuk membuangnya dari daftar.',
    },
    {
      target: 'partner-list.add',
      title: 'Tambah mitra',
      body: 'Formulirnya terdiri dari Data Mitra dan Info Contact Person. Hanya Nama Mitra yang wajib diisi. Data langsung tersimpan tanpa melalui Otorisasi.',
    },
  ],
} satisfies GuideDef
