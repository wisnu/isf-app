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
      body: 'Halaman ini dipakai untuk menambah atau mengedit rencana gaji. Isi data rencana, lalu susun daftar komponen gajinya.',
    },
    {
      target: 'scheme-form.header',
      placement: 'bottom',
      title: 'Data rencana',
      body: 'Nama Rencana dan Level Jabatan wajib diisi. Level Jabatan tidak dapat diganti pada rencana yang sudah ada. Status menentukan rencana Aktif atau Nonaktif.',
    },
    {
      target: 'scheme-form.items',
      placement: 'top',
      title: 'Komponen rencana',
      body: 'Setiap baris adalah satu komponen: Nama, Jenis, Tipe (Tetap, Persen, atau Rumus), Nilai / Rumus, dan Status. Penjelasan penulisan rumus ada di Panduan rumus di bawah tabel.',
    },
    {
      target: 'scheme-form.add-item',
      placement: 'bottom',
      title: 'Tambah Komponen',
      body: 'Menambah satu baris komponen. Minimal 1 dan maksimal 60 komponen per rencana. Ikon tempat sampah di ujung baris menghapus baris itu.',
    },
    {
      target: 'scheme-form.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Tekan Ajukan untuk mengirim rencana. Pengajuan masuk ke Otorisasi dan baru berlaku setelah disetujui SPVGA. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
