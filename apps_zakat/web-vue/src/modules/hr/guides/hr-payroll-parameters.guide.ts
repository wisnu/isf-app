import type { GuideDef } from '@/shared/guide/types'

/** Komponen Gaji & Tunjangan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-parameters',
  version: 1,
  title: 'Komponen Gaji & Tunjangan',
  menu_key: 'hr.payroll.parameters',
  steps: [
    {
      title: 'Master komponen gaji',
      body: 'Halaman ini berisi komponen gaji dan tunjangan beserta nilai defaultnya. Komponen dipakai saat menyusun Rencana Gaji & Tunjangan.',
    },
    {
      target: 'param-item.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut nama komponen, atau saring menurut Grup, Periode (Harian, Bulanan, Insidentil), dan keaktifan.',
    },
    {
      target: 'param-item.table',
      placement: 'top',
      title: 'Daftar komponen',
      body: 'Kolom Jenis menunjukkan Pendapatan, Potongan, atau keduanya. Komponen bertipe Rumus menampilkan rumusnya di bawah nama.',
    },
    {
      target: 'param-item.actions',
      placement: 'left',
      title: 'Edit, Nonaktifkan, Hapus',
      body: 'Pensil mengedit komponen, ikon larangan atau centang mengubah status, dan tempat sampah menghapus. Semuanya masuk ke Otorisasi dan baru berlaku setelah disetujui SPVGA. Komponen yang masih dipakai rencana gaji tidak bisa dihapus.',
      audience: { actions: ['edit', 'hapus'] },
    },
    {
      target: 'param-item.add',
      placement: 'left',
      title: 'Tambah Komponen',
      body: 'Pilih Grup dan isi Nama Komponen (wajib), lalu lengkapi Jenis, Tipe Nilai, Nilai Default, Periode, dan Status. Tekan Ajukan. Pengajuan masuk ke Otorisasi dan baru berlaku setelah disetujui SPVGA.',
      audience: { actions: ['tambah'] },
    },
  ],
  hints: {
    'item-type': {
      title: 'Tipe Nilai',
      body: 'Tetap: nilai default berupa nominal. Persen: nilai default berupa persentase. Rumus: nilai dihitung dari rumus yang Anda tulis, sehingga Nilai Default dikunci dan kolom Rumus wajib diisi.',
    },
  },
} satisfies GuideDef
