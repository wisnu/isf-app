import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-stationery-unit',
  version: 1,
  title: 'Satuan Unit ATK',
  menu_key: 'generalaffair.parameter.stationery-unit',
  steps: [
    {
      title: 'Master satuan ATK',
      body: 'Daftar satuan (mis. kode dan nama satuan) yang dipilih saat mendaftarkan alat tulis kantor.',
    },
    {
      target: 'stationery-unit.filters',
      placement: 'bottom',
      title: 'Cari dan saring status',
      body: 'Cari menurut kode atau nama satuan, dan saring menurut Status: Semua Status, Aktif, atau Non-Aktif.',
    },
    {
      target: 'stationery-unit.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'stationery-unit.table',
      placement: 'top',
      title: 'Tabel satuan',
      body: 'Kolom Status menunjukkan satuan Aktif atau Non-Aktif.',
    },
    {
      target: 'stationery-unit.row-actions',
      placement: 'left',
      title: 'Edit dan aktif/nonaktif',
      body: 'Ikon pensil mengubah data satuan. Ikon daya menonaktifkan atau mengaktifkan kembali satuan tanpa konfirmasi. Satuan yang masih dipakai data ATK tidak dapat dinonaktifkan.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'stationery-unit.add',
      placement: 'bottom',
      title: 'Tambah Satuan',
      body: 'Kode Satuan dan Nama Satuan wajib diisi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
