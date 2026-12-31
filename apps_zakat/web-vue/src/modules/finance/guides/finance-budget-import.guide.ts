import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-import',
  version: 1,
  title: 'Buat Anggaran Baru (Impor Excel)',
  menu_key: 'finance.budget.import',
  steps: [
    {
      title: 'Impor anggaran dari Excel',
      body: 'Pilih tahun anggaran dan file Excel, baca & validasi, periksa hasilnya, lalu Simpan. Anggaran diajukan ke Otorisasi.',
    },
    {
      target: 'budget-import.template',
      placement: 'bottom',
      title: 'Download Template',
      body: 'Unduh file template Excel yang formatnya sesuai, lalu isi dengan data anggaran.',
    },
    {
      target: 'budget-import.period',
      placement: 'bottom',
      title: 'Tahun Anggaran',
      body: 'Pilih tahun anggaran tujuan impor.',
    },
    {
      target: 'budget-import.file',
      placement: 'bottom',
      title: 'File Excel',
      body: 'Kolom yang dibutuhkan: Kode Pemilik, Kelompok Kegiatan, Rincian Kebutuhan, Kode Budget, Nilai Anggaran (angka tanpa Rp). Maksimal 10 MB.',
    },
    {
      target: 'budget-import.parse',
      placement: 'top',
      title: 'Baca & Validasi File',
      body: 'Sistem membaca file dan menampilkan pratinjau per baris. Data belum disimpan pada tahap ini.',
    },
    {
      target: 'budget-import.summary',
      placement: 'bottom',
      title: 'Hasil validasi',
      body: 'Total baris, baris error, dan total nilai baris valid. Impor bersifat all-or-nothing: bila ada baris error, perbaiki file lalu baca ulang.',
    },
    {
      target: 'budget-import.save',
      placement: 'left',
      title: 'Simpan',
      body: 'Mengirim impor ke antrean Otorisasi. Tombol aktif bila tidak ada baris error.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
