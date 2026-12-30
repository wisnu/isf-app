import type { GuideDef } from '@/shared/guide/types'

/** Import Absensi Excel (HRD). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-attendance-import',
  version: 1,
  title: 'Import Absensi Excel',
  menu_key: 'hr.attendance.import',
  steps: [
    {
      title: 'Mengimpor absensi dari Excel',
      body: 'Halaman ini memasukkan absensi satu karyawan dari file Excel. Urutannya: unggah file, tinjau pratinjau, lalu Commit baris yang valid.',
    },
    {
      target: 'attendance-import.upload',
      placement: 'bottom',
      title: '1. Unggah file',
      body: 'Pilih file .xls atau .xlsx sesuai template absensi per karyawan. Tombol Reset mengosongkan pilihan untuk mulai ulang.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'attendance-import.preview',
      placement: 'bottom',
      title: '2. Preview',
      body: 'Preview memeriksa file tanpa menyimpan apa pun. Hasilnya menampilkan jumlah baris valid dan tidak valid, beserta alasan untuk baris yang ditolak.',
      audience: { actions: ['tambah'] },
    },
    {
      title: '3. Commit',
      body: 'Setelah pratinjau muncul, tombol Commit menyimpan baris yang valid saja, tanpa Otorisasi. Tanggal yang sudah ada tidak ditimpa. Jumlah berhasil dan gagal ditampilkan sesudahnya.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
