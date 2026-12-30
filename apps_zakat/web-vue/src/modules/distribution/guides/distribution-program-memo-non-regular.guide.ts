import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-program-memo-non-regular',
  version: 1,
  title: 'Memo Penyaluran Non Rutin',
  menu_key: 'distribution.program.memo-non-regular',
  steps: [
    {
      title: 'Memo pencairan bantuan',
      body: 'Memo mengumpulkan satu atau beberapa program non rutin yang akan dicairkan. Memo yang sudah tersimpan dipilih saat mencatat Realisasi Program Non Rutin.',
    },
    {
      target: 'memo.filters',
      title: 'Cari memo',
      body: 'Saat dibuka, daftar memuat memo dua bulan terakhir. Atur Dari dan Sampai, atau isi Cari dengan nomor, perihal, atau pengirim. Klik Tampilkan supaya saringan berlaku.',
    },
    {
      target: 'memo.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'memo.table',
      placement: 'top',
      title: 'Daftar memo',
      body: 'Setiap baris adalah satu memo. Aksi Ubah dan Hapus tampil sesuai hak akses Anda. Menghapus memo ikut menghapus daftar program di dalamnya.',
    },
    {
      target: 'memo.add',
      title: 'Buat memo: data surat',
      body: 'Isi Nomor Memo, Tanggal Memo, Perihal, Dari, dan Kepada. Nomor Memo tidak boleh sama dengan memo lain.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'memo.add',
      title: 'Buat memo: pilih program',
      body: 'Gunakan Cari Program Non Rutin, klik programnya, periksa Nominal, lalu klik Tambah. Memo harus berisi minimal satu program, dan Total Pencairan dihitung sendiri. Memo langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
