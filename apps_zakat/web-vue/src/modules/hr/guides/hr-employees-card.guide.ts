import type { GuideDef } from '@/shared/guide/types'

/** HR — Kartu Karyawan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-employees-card',
  version: 1,
  title: 'Kartu Karyawan',
  menu_key: 'hr.employees',
  steps: [
    {
      title: 'Pratinjau kartu',
      body: 'Halaman ini menampilkan kartu karyawan yang siap dicetak.',
    },
    {
      target: 'employee-card.card',
      placement: 'right',
      title: 'Isi kartu',
      body: 'Berisi foto, NIP, nama, dan data karyawan lainnya. Periksa sebelum mencetak.',
    },
    {
      target: 'employee-card.print',
      placement: 'bottom',
      title: 'Cetak',
      body: 'Membuka dialog cetak peramban. Tombol dan tautan di halaman ini tidak ikut tercetak.',
    },
  ],
} satisfies GuideDef
