import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-realization-non-regular',
  version: 1,
  title: 'Realisasi Program Non Rutin',
  menu_key: 'distribution.realization.non-regular.list',
  steps: [
    {
      title: 'Catatan bantuan yang direalisasi',
      body: 'Halaman ini mencatat realisasi bantuan berdasarkan Memo Penyaluran Non Rutin. Buat memonya lebih dulu sebelum mencatat realisasi di sini.',
    },
    {
      target: 'realization.filters',
      title: 'Pilih periode',
      body: 'Saat dibuka, daftar memuat realisasi dua bulan terakhir. Ubah Dari dan Sampai, lalu klik Tampilkan untuk melihat periode lain.',
    },
    {
      target: 'realization.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'realization.table',
      placement: 'top',
      title: 'Piutang dan LPJ',
      body: 'Status Piutang menunjukkan apakah realisasi dicatat sebagai piutang, dan Status LPJ menunjukkan apakah LPJ-nya sudah ada. Realisasi piutang yang sudah punya LPJ, atau yang sudah punya data pengembalian, tidak bisa diubah maupun dihapus.',
    },
    {
      target: 'realization.add',
      title: 'Tambah realisasi: data utama',
      body: 'Isi Tanggal Realisasi, Status Piutang, Deskripsi, dan Lokasi. Bila Status Piutang diisi Ya, Karyawan PJ Piutang juga wajib dipilih.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'realization.add',
      title: 'Tambah realisasi: pilih memo',
      body: 'Ketik di Cari Memo sampai daftarnya muncul, lalu pilih memonya. Nominal Realisasi terisi sama dengan Nominal Memo; sesuaikan bila berbeda dan hapus baris yang tidak direalisasi. Realisasi langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
