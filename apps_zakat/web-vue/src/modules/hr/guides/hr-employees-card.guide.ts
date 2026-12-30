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
      body: 'Berisi foto, NIP, Nama, Bidang Kerja, Jabatan, dan Status. Periksa sebelum mencetak.',
    },
    {
      target: 'employee-card.print',
      placement: 'bottom',
      title: 'Cetak',
      body: 'Cetak membuka dialog cetak browser. Tautan Kembali ke detail dan tombol ini berada di luar kartu.',
    },
  ],
} satisfies GuideDef
