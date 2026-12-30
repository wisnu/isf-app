import type { GuideDef } from '@/shared/guide/types'

/** HR — Detail Penilaian Kinerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-appraisal-detail',
  version: 1,
  title: 'Detail Penilaian Kinerja',
  menu_key: 'hr.performance.appraisals',
  steps: [
    {
      title: 'Detail Penilaian Kinerja',
      body: 'Halaman ini menampilkan hasil lengkap satu penilaian kinerja karyawan.',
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
