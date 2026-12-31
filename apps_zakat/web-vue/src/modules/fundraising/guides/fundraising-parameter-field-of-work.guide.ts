import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-parameter-field-of-work',
  version: 1,
  title: 'Bidang Pekerjaan Donatur',
  menu_key: 'fundraising.parameter.field-of-work',
  steps: [
    {
      title: 'Bidang Pekerjaan Donatur',
      body: 'Parameter bidang pekerjaan donatur individu. Kode NPWZ (opsional, 1–3 digit) dipakai membentuk NPWZ donatur.',
    },
    {
      target: 'field-of-work.search',
      placement: 'bottom',
      title: 'Cari',
      body: 'Ketik nama untuk menyaring daftar.',
    },
    {
      target: 'field-of-work.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'field-of-work.table',
      placement: 'top',
      title: 'Daftar',
      body: 'Data parameter yang tersedia.',
    },
    {
      target: 'field-of-work.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Ikon pensil mengubah dan ikon tempat sampah menghapus permanen; keduanya sesuai hak akses.',
      audience: { actions: ['edit', 'hapus'] },
    },
    {
      target: 'field-of-work.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Buka isian data baru (hanya untuk yang berhak menambah).',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
