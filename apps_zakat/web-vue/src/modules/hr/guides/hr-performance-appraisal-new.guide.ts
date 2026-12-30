import type { GuideDef } from '@/shared/guide/types'

/** HR — Buat Penilaian Kinerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-appraisal-new',
  version: 1,
  title: 'Buat Penilaian Kinerja',
  menu_key: 'hr.performance.appraisals',
  steps: [
    {
      title: 'Membuat penilaian',
      body: 'Pilih karyawan yang dinilai, isi periode penilaian, lalu beri nilai pada tiap faktor penilaian. Penilaian disimpan lewat tombol Simpan Penilaian.',
    },
    {
      target: 'appraisal-form.employee',
      placement: 'bottom',
      title: 'Karyawan yang dinilai',
      body: 'Cari NIP atau nama. Setelah dipilih, ringkasan bidang kerja, jabatan, dan golongan tampil, dan daftar faktor penilaian dimuat sesuai bidang kerjanya.',
    },
    {
      target: 'appraisal-form.period',
      placement: 'bottom',
      title: 'Periode dan tanggal',
      body: 'Periode Awal, Periode Akhir, dan Tanggal Penilaian wajib diisi.',
    },
    {
      target: 'appraisal-form.items',
      placement: 'top',
      title: 'Nilai tiap faktor',
      body: 'Isi nilai angka 0 sampai 5 untuk setiap faktor, dikelompokkan menurut induknya. Semua faktor wajib diisi. Bila bidang kerja belum punya indikator, daftar ini kosong.',
    },
    {
      target: 'appraisal-form.submit',
      placement: 'top',
      title: 'Simpan',
      body: 'Simpan Penilaian menyimpan nilai lalu membuka halaman detail penilaian. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
