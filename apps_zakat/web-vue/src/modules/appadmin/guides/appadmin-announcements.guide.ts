import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — Pengumuman. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-announcements',
  version: 1,
  title: 'Pengumuman',
  menu_key: 'appadmin.announcement',
  steps: [
    {
      title: 'Pengumuman untuk user',
      body: 'Pengumuman tampil sekali kepada user setelah login. Halaman ini mengatur isi, target, dan masa tayangnya.',
    },
    {
      target: 'announcements.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut judul atau isi. Saring menurut status (Tayang, Terjadwal, Berakhir, Nonaktif) dan level (Info, Peringatan, Kritis).',
    },
    {
      target: 'announcements.table',
      placement: 'top',
      title: 'Tabel pengumuman',
      body: 'Kolom Target menunjukkan penerimanya: Semua user atau role tertentu. Kolom Dibaca berisi jumlah user yang sudah membaca.',
    },
    {
      target: 'announcements.row-actions',
      placement: 'left',
      title: 'Ubah dan nonaktifkan',
      body: 'Ikon pensil mengubah pengumuman. Ikon mata menonaktifkan atau mengaktifkannya tanpa konfirmasi.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'announcements.row-actions',
      placement: 'left',
      title: 'Hapus',
      body: 'Ikon tempat sampah menghapus pengumuman secara permanen setelah konfirmasi, termasuk catatan sudah dibaca. Bila hanya ingin menyembunyikannya, gunakan Nonaktifkan.',
      audience: { actions: ['hapus'] },
    },
    {
      target: 'announcements.add',
      placement: 'bottom',
      title: 'Tambah Pengumuman',
      body: 'Judul dan Isi wajib diisi; pilih juga Level, masa tayang, dan Target. Mulai tayang yang kosong berarti hari ini, dan Sampai yang kosong berarti tanpa batas akhir. Pengumuman aktif langsung tayang sesuai tanggalnya setelah disimpan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
