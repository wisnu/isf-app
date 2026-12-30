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
      body: 'Cari menurut NIP atau nama, isi Tahun (YYYY), atau saring tunjangan tahun ini: Sudah diambil atau Belum diambil. Tekan Tampilkan untuk menerapkan.',
    },
    {
      target: 'leave-quota.add',
      placement: 'left',
      title: 'Tambah Plafond',
      body: 'Pilih Karyawan, lalu isi Tahun dan Plafond (hari) antara 0 sampai 365. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'leave-quota.actions',
      placement: 'bottom',
      title: 'Sinkron, Reset, dan Tutup Tahun',
      body: 'Sinkron Karyawan Baru langsung membuat plafond bagi karyawan yang belum punya.\nReset Plafond Tahun Lalu mengosongkan plafond tahun lalu, dan Tutup Tahun memindahkan sisa plafond ke tahun berikutnya lalu menghitung ulang menurut masa kerja.\nReset dan Tutup Tahun meminta konfirmasi; reset tidak dapat dibatalkan dan tiap tahun hanya bisa ditutup sekali per cabang.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'leave-quota.table',
      placement: 'top',
      title: 'Tabel plafond',
      body: 'Menampilkan plafond tahun lalu dan tahun ini, status tunjangan, serta penanda Cuti Besar. Dengan hak edit, ikon pensil mengubah plafond dan status tunjangan karyawan.',
    },
  ],
} satisfies GuideDef
