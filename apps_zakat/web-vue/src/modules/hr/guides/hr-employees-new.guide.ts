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
      body: 'Formulir dibagi dalam beberapa tab. Isian bertanda * wajib diisi. Data yang diajukan baru berlaku setelah disetujui SPVGA lewat Otorisasi.',
    },
    {
      target: 'employee-form.tabs',
      placement: 'bottom',
      title: 'Tab formulir',
      body: 'Pribadi & Kepegawaian, Keluarga, Pendidikan, Riwayat Kerja & Organisasi, Training & Seminar, dan Foto. Pindah tab tidak menghilangkan isian. Foto baru bisa diunggah lewat Edit setelah karyawan disetujui, dan langsung tersimpan.',
    },
    {
      target: 'employee-form.personal',
      placement: 'top',
      title: 'Data pribadi dan kepegawaian',
      body: 'Isi data pribadi, alamat, lalu bagian Kepegawaian. Saat menambah, NIP dicek apakah sudah dipakai, dan Bidang Kerja serta Jabatan wajib dipilih. Saat edit, NIP, Bidang Kerja, Jabatan, dan Grade terkunci.',
    },
    {
      target: 'employee-form.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Ajukan mengirim data ke Otorisasi, tidak langsung menyimpannya. Setelah berhasil Anda kembali ke daftar karyawan.',
    },
  ],
} satisfies GuideDef
