import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-monitoring',
  version: 1,
  title: 'Monitoring Program Penyaluran',
  menu_key: 'distribution.monitoring.list',
  steps: [
    {
      title: 'Catatan kunjungan ke mustahiq',
      body: 'Halaman ini mencatat kunjungan monitoring: siapa yang ditemui, tujuan, hasil, dan tindak lanjutnya.',
    },
    {
      target: 'monitoring.filters',
      title: 'Pilih periode',
      body: 'Saat dibuka, daftar memuat kunjungan dua bulan terakhir. Ubah Tanggal Awal dan Tanggal Akhir, lalu klik Tampilkan Data untuk melihat periode lain.',
    },
    {
      target: 'monitoring.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'monitoring.table',
      placement: 'top',
      title: 'Daftar kunjungan',
      body: 'Setiap baris adalah satu kunjungan. Aksi yang tampil di ujung baris mengikuti hak akses Anda.',
    },
    {
      target: 'monitoring.add',
      title: 'Tambah kunjungan: Data Utama',
      body: 'Pilih Nama Mustahiq; Alamat terisi dari data mustahiq tersebut. Isi juga Tempat Pertemuan dan Tanggal Pelaksanaan.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'monitoring.add',
      title: 'Tambah kunjungan: tab lainnya',
      body: 'Di Pihak Yang Bertemu, isi minimal satu orang dari pihak BPZIS dan satu dari pihak mustahiq atau yayasan. Tujuan Kunjungan, Hasil Kunjungan, dan Tindak Lanjut juga minimal satu baris. Data langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
