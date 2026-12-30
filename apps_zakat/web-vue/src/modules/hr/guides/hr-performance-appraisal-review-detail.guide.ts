import type { GuideDef } from '@/shared/guide/types'

/** HR — Detail Tinjauan PA. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-appraisal-review-detail',
  version: 1,
  title: 'Detail Tinjauan PA',
  menu_key: 'hr.performance.appraisal-reviews',
  steps: [
    {
      title: 'Detail Tinjauan PA',
      body: 'Tinjau hasil penilaian kinerja Anda di sini. Bila Anda adalah karyawan yang dinilai dan belum menanggapi, form tanggapan muncul di bagian bawah.',
    },
    {
      target: 'appraisal-detail.actions',
      placement: 'bottom',
      title: 'Unduh dan cetak',
      body: 'File Legal (bila ada), Export Excel, dan Cetak tersedia di bagian atas halaman.',
    },
    {
      target: 'appraisal-detail.summary',
      placement: 'bottom',
      title: 'Ringkasan',
      body: 'Identitas karyawan, periode, penilai, serta Total Nilai beserta skalanya.',
    },
    {
      target: 'appraisal-detail.items',
      placement: 'top',
      title: 'Rincian penilaian',
      body: 'Tiap faktor ditampilkan dengan Nilai, Bobot (%), Subtotal, dan Skala.',
    },
    {
      target: 'appraisal-detail.opinion',
      placement: 'top',
      title: 'Tanggapan karyawan',
      body: 'Karyawan yang dinilai dapat memilih Setuju, Setuju dengan catatan, atau Tidak setuju. Catatan wajib diisi bila memilih Setuju dengan catatan atau Tidak setuju. Tanggapan hanya dapat dikirim sekali dan tidak dapat diubah.',
    },
  ],
} satisfies GuideDef
