import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-parameter-program',
  version: 1,
  title: 'Program Penyaluran',
  menu_key: 'distribution.parameter.program',
  steps: [
    {
      title: 'Daftar program',
      body: 'Halaman ini mengatur program yang bisa dipilih saat mencatat Program Rutin dan Program Non Rutin. Siapkan Jenis Program lebih dulu karena dibutuhkan di formulirnya.',
    },
    {
      target: 'param-program.search',
      title: 'Cari data',
      body: 'Ketik kata kunci; daftar menyesuaikan sendiri saat Anda mengetik.',
    },
    {
      target: 'param-program.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'param-program.table',
      placement: 'top',
      title: 'Ubah atau hapus',
      body: 'Kolom Jenis Program menunjukkan Rutin atau Non Rutin, sedangkan kolom Grup menunjukkan kelompok programnya. Program yang sudah dipakai di transaksi realisasi tidak bisa dihapus.',
    },
    {
      target: 'param-program.add',
      title: 'Tambah data',
      body: 'Isi Kode Program, Nama Program, Grup Program, Bentuk Program, dan Jenis Dana. Bentuk Program menentukan apakah program ini Rutin atau Non Rutin. Data langsung tersimpan tanpa melalui Otorisasi.',
    },
  ],
} satisfies GuideDef
