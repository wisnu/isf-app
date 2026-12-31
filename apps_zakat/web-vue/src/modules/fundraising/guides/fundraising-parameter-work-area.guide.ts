import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-parameter-work-area',
  version: 1,
  title: 'Kantor Wilayah Bank Mandiri',
  menu_key: 'fundraising.parameter.work-area',
  steps: [
    {
      title: 'Kantor Wilayah Bank Mandiri',
      body: 'Parameter wilayah kerja donatur individu. Kode dan nama wilayah.',
    },
    {
      target: 'work-area.search',
      placement: 'bottom',
      title: 'Cari',
      body: 'Ketik nama untuk menyaring daftar.',
    },
    {
      target: 'work-area.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'work-area.table',
      placement: 'top',
      title: 'Daftar',
      body: 'Data parameter yang tersedia.',
    },
    {
      target: 'work-area.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Ikon pensil mengubah dan ikon tempat sampah menghapus permanen; keduanya sesuai hak akses.',
      audience: { actions: ['edit', 'hapus'] },
    },
    {
      target: 'work-area.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Buka isian data baru (hanya untuk yang berhak menambah).',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
