import type { GuideDef } from '@/shared/guide/types'

/** HR — Parameter Jam Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-parameter-work-hours',
  version: 1,
  title: 'Jam Kerja',
  menu_key: 'hr.parameter.work-hours',
  steps: [
    {
      title: 'Jam kerja standar',
      body: 'Halaman ini menyimpan jam masuk dan jam pulang standar yang dipakai modul kehadiran.',
    },
    {
      target: 'work-hours.form',
      placement: 'right',
      title: 'Jam Masuk dan Jam Pulang',
      body: 'Isi keduanya dengan format 24 jam (HH:MM). Jam Pulang harus lebih besar dari Jam Masuk. Tanpa hak edit, isian ini hanya bisa dilihat.',
    },
    {
      target: 'work-hours.save',
      placement: 'top',
      title: 'Simpan',
      body: 'Tekan Simpan setelah mengubah jam kerja. Perubahan langsung tersimpan, tanpa Otorisasi.',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
