import type { GuideDef } from '@/shared/guide/types'

/** Tambah/Edit Rencana Gaji & Tunjangan (view sama). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-schemes-new',
  version: 1,
  title: 'Rencana Gaji & Tunjangan',
  routes: ['hr-payroll-schemes-edit'],
  menu_key: 'hr.payroll.schemes',
  steps: [
    {
      title: 'Menyusun rencana gaji',
      body: 'Halaman ini dipakai untuk menambah atau mengedit rencana gaji: isi data rencana, lalu daftar komponen gajinya. Perubahan tidak langsung berlaku karena diajukan ke SPVGA.',
    },
    {
      target: 'scheme-form.header',
      placement: 'bottom',
      title: 'Data rencana',
      body: 'Nama Rencana dan Level Jabatan wajib diisi. Status menentukan rencana Aktif atau Nonaktif.',
    },
    {
      target: 'scheme-form.items',
      placement: 'top',
      title: 'Komponen rencana',
      body: 'Setiap baris adalah satu komponen: Nama, Jenis (Pendapatan/Potongan), Tipe (Tetap, Persen, atau Rumus), Nilai atau Rumus, dan Status. Tipe Rumus menampilkan kolom rumus sebagai ganti nilai.',
    },
    {
      target: 'scheme-form.add-item',
      placement: 'bottom',
      title: 'Tambah Komponen',
      body: 'Menambah satu baris komponen. Ikon tempat sampah di ujung baris menghapus baris tersebut dari rencana.',
    },
    {
      target: 'scheme-form.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Tekan Ajukan untuk mengirim rencana ke SPVGA. Rencana baru berlaku setelah diotorisasi. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
