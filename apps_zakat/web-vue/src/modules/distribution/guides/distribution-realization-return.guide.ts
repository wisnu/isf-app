import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-realization-return',
  version: 1,
  title: 'Pengembalian Realisasi Program',
  menu_key: 'distribution.realization-return.list',
  steps: [
    {
      title: 'Dana realisasi yang dikembalikan',
      body: 'Halaman ini mencatat pengembalian dana dari realisasi program, termasuk rincian biaya yang sudah terpakai. Realisasi yang sudah punya data pengembalian tidak bisa dipilih lagi.',
    },
    {
      target: 'return.filters',
      title: 'Pilih periode',
      body: 'Saat dibuka, daftar memuat pengembalian dua bulan terakhir. Ubah rentang tanggalnya, lalu klik Tampilkan untuk melihat periode lain.',
    },
    {
      target: 'return.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'return.table',
      placement: 'top',
      title: 'Daftar pengembalian',
      body: 'Setiap baris adalah satu pengembalian. Aksi yang tampil di ujung baris mengikuti hak akses Anda.',
    },
    {
      target: 'return.add',
      title: 'Tambah: pilih realisasi',
      body: 'Isi tanggal dan keterangan, lalu pilih realisasinya. Tanggal pengembalian tidak boleh sebelum tanggal realisasi.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'return.add',
      title: 'Tambah: isi nominal',
      body: 'Di Detail Realisasi, isi Nominal Pengembalian, paling banyak sebesar Nominal Realisasi. Biaya yang terpakai diisi di Rincian Biaya.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'return.add',
      title: 'Tambah: cocokkan total',
      body: 'Total Pengembalian ditambah Total Biaya harus sama persis dengan Total Pencairan. Bila sudah cocok, simpan. Data langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
