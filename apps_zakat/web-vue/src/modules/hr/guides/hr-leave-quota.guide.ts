import type { GuideDef } from '@/shared/guide/types'

/** Plafond & Tutup Tahun Cuti (HRD). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-leave-quota',
  version: 1,
  title: 'Plafond & Tutup Tahun Cuti',
  menu_key: 'hr.leave.quota',
  steps: [
    {
      title: 'Plafond cuti karyawan',
      body: 'Halaman ini menampilkan jatah (plafond) cuti setiap karyawan per tahun, dan dipakai HRD untuk mengelolanya serta memproses tutup tahun.',
    },
    {
      target: 'leave-quota.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut NIP atau nama, isi Tahun (YYYY), atau saring Tunjangan Sudah/Belum diambil. Tekan Tampilkan untuk menerapkan.',
    },
    {
      target: 'leave-quota.add',
      placement: 'left',
      title: 'Tambah Plafond',
      body: 'Menambahkan plafond untuk satu karyawan: pilih karyawan, isi Tahun dan Plafond (hari).',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'leave-quota.actions',
      placement: 'bottom',
      title: 'Sinkron, Reset, dan Tutup Tahun',
      body: 'Sinkron Karyawan Baru membuat plafond bagi karyawan yang belum punya. Reset Plafond Tahun Lalu mengosongkan plafond tahun lalu. Tutup Tahun memindahkan sisa plafond ke tahun berikutnya dan menghitung ulang menurut masa kerja. Tiap tahun hanya bisa ditutup sekali per cabang, dan ada konfirmasi sebelum dijalankan.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'leave-quota.table',
      placement: 'top',
      title: 'Tabel plafond',
      body: 'Menampilkan plafond tahun lalu dan tahun ini, status tunjangan, serta penanda Cuti Besar. Ikon pensil mengubah plafond dan status tunjangan seorang karyawan.',
    },
  ],
} satisfies GuideDef
