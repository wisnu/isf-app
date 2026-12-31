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
      body: 'Pilih karyawan yang dinilai, isi periode, lalu beri nilai pada tiap faktor penilaian. Hanya atasan karyawan atau HR yang dapat menilai, dan tidak boleh menilai diri sendiri.',
    },
    {
      target: 'appraisal-form.employee',
      placement: 'bottom',
      title: 'Karyawan yang dinilai',
      body: 'Cari NIP atau nama karyawan. Setelah dipilih, tabel Faktor Penilaian sesuai bidang kerjanya muncul di bawah. Bila bidang kerja itu belum punya indikator, penilaian belum bisa disimpan.',
    },
    {
      target: 'appraisal-form.period',
      placement: 'bottom',
      title: 'Periode dan tanggal',
      body: 'Periode Awal, Periode Akhir, dan Tanggal Penilaian wajib diisi. Periode Awal dan Periode Akhir harus dalam tahun yang sama.',
    },
    {
      target: 'appraisal-form.items',
      placement: 'top',
      title: 'Nilai tiap faktor',
      body: 'Isi nilai 0 sampai 5 untuk setiap faktor. Semua faktor wajib diisi.',
    },
    {
      target: 'appraisal-form.submit',
      placement: 'top',
      title: 'Simpan',
      body: 'Isi nilai 0 sampai 5 untuk semua faktor, lalu tekan Simpan Penilaian. Penilaian langsung tersimpan tanpa Otorisasi dan halaman detailnya terbuka. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
