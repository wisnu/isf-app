import type { GuideDef } from '@/shared/guide/types'

/** Rencana Gaji & Tunjangan (daftar). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-schemes',
  version: 1,
  title: 'Rencana Gaji & Tunjangan',
  menu_key: 'hr.payroll.schemes',
  steps: [
    {
      title: 'Rencana gaji per level jabatan',
      body: 'Halaman ini berisi rencana gaji dan tunjangan. Setiap rencana terkait Level Jabatan dan memuat sejumlah komponen gaji.',
    },
    {
      target: 'scheme-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut nama rencana, atau saring menurut keaktifan (Aktif / Nonaktif).',
    },
    {
      target: 'scheme-list.table',
      placement: 'top',
      title: 'Daftar rencana',
      body: 'Kolom Komponen menunjukkan jumlah komponen dalam rencana. Status menandai rencana Aktif atau Nonaktif.',
    },
    {
      target: 'scheme-list.actions',
      placement: 'left',
      title: 'Edit, Nonaktifkan, Hapus',
      body: 'Pensil membuka halaman edit rencana. Ikon larangan/centang mengajukan penonaktifan atau pengaktifan. Tempat sampah mengajukan penghapusan, yang ditolak bila rencana sudah dipakai slip gaji. Semua diajukan ke SPVGA dan berlaku setelah diotorisasi.',
      audience: { actions: ['edit', 'hapus'] },
    },
    {
      target: 'scheme-list.add',
      placement: 'left',
      title: 'Tambah Rencana',
      body: 'Membuka formulir untuk menyusun rencana gaji baru.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
