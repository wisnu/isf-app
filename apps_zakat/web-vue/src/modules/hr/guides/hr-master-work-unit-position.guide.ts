import type { GuideDef } from '@/shared/guide/types'

/** HR — Jabatan Bidang Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-master-work-unit-position',
  version: 1,
  title: 'Jabatan Bidang Kerja',
  menu_key: 'hr.master.work-unit-position',
  steps: [
    {
      title: 'Pasangan jabatan dan bidang kerja',
      body: 'Halaman ini mendaftarkan jabatan apa saja yang ada pada setiap bidang kerja. Satu baris = satu pasangan Bidang Kerja dan Jabatan.',
    },
    {
      target: 'work-unit-position.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari dengan kata kunci, atau batasi menurut bidang kerja dan jabatan tertentu.',
    },
    {
      target: 'work-unit-position.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menampilkan rentang data yang sedang dilihat. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'work-unit-position.table',
      placement: 'top',
      title: 'Daftar pasangan',
      body: 'Kolom Job Desk Khusus menunjukkan file uraian tugas pasangan tersebut dan tempat mengunduhnya. Mengunggah file dan tombol Hapus pada kolom Aksi muncul sesuai hak akses Anda. Pasangan yang sudah dipakai data karyawan atau riwayat karier tidak bisa dihapus.',
    },
    {
      target: 'work-unit-position.add',
      placement: 'bottom',
      title: 'Tambah Pasangan',
      body: 'Pilih Bidang Kerja dan Jabatan (keduanya wajib; hanya yang aktif tersedia). Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
