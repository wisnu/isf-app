import type { GuideDef } from '@/shared/guide/types'

/** HR — Form Tambah/Edit Karyawan (view yang sama). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-employees-new',
  version: 1,
  title: 'Formulir Karyawan',
  routes: ['hr-employees-edit'],
  menu_key: 'hr.employees',
  steps: [
    {
      title: 'Mengisi data karyawan',
      body: 'Formulir dibagi dalam beberapa tab. Isian bertanda * wajib diisi. Data yang diajukan baru berlaku setelah disetujui SPVGA melalui otorisasi.',
    },
    {
      target: 'employee-form.tabs',
      placement: 'bottom',
      title: 'Tab formulir',
      body: 'Pribadi & Kepegawaian, Keluarga, Pendidikan, Riwayat Kerja & Organisasi, Training & Seminar, dan Foto. Pindah tab tidak menghilangkan isian.',
    },
    {
      target: 'employee-form.personal',
      placement: 'top',
      title: 'Data pribadi dan kepegawaian',
      body: 'Isi NIP (sistem mengecek apakah sudah dipakai), Status Karyawan, dan Tanggal Masuk. Saat tambah baru, Jabatan, Grade, dan tanggal penempatan juga diisi di sini; saat edit, NIP tidak dapat diubah.',
    },
    {
      target: 'employee-form.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Ajukan mengirim data ke otorisasi, bukan langsung menyimpan. Setelah berhasil Anda kembali ke daftar karyawan.',
    },
  ],
} satisfies GuideDef
