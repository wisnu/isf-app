import type { GuideDef } from '@/shared/guide/types'

/** Grup Parameter Gaji. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-parameter-groups',
  version: 1,
  title: 'Grup Parameter Gaji',
  menu_key: 'hr.payroll.parameter-groups',
  steps: [
    {
      title: 'Pengelompokan komponen gaji',
      body: 'Halaman ini berisi grup untuk mengelompokkan komponen gaji dan tunjangan. Setiap grup punya Kode Grup dan Keterangan.',
    },
    {
      target: 'param-group.search',
      placement: 'bottom',
      title: 'Cari grup',
      body: 'Ketik kode atau keterangan untuk menyaring daftar.',
    },
    {
      target: 'param-group.table',
      placement: 'top',
      title: 'Daftar grup',
      body: 'Ikon pensil mengedit keterangan grup, ikon tempat sampah mengajukan penghapusan. Kode Grup tidak bisa diubah saat edit.',
    },
    {
      target: 'param-group.add',
      placement: 'left',
      title: 'Tambah Grup',
      body: 'Isi Kode Grup dan Keterangan (wajib), lalu tekan Ajukan. Perubahan tidak langsung berlaku: diajukan ke SPVGA dan berlaku setelah diotorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
