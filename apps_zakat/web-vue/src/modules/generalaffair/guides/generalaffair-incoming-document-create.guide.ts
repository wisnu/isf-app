import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-incoming-document-create',
  version: 1,
  title: 'Tambah / Edit Dokumen Masuk',
  menu_key: 'generalaffair.document.incoming',
  routes: ['generalaffair-incoming-document-edit'],
  steps: [
    {
      title: 'Mencatat dokumen masuk',
      body: 'Isi data dokumen yang diterima, tambahkan disposisi bila ada, lalu simpan. Pada mode edit, formulir terisi dengan data dokumen yang dipilih.',
    },
    {
      target: 'incoming-doc-form.main',
      placement: 'bottom',
      title: 'Data dokumen',
      body: 'Jenis Dokumen, Pengirim, Perihal, Tanggal Dokumen, dan Tanggal Terima wajib diisi (bertanda *). Nomor Register tidak bisa diisi: dibuat otomatis oleh sistem.',
    },
    {
      target: 'incoming-doc-form.disposition',
      placement: 'top',
      title: 'Disposisi',
      body: 'Klik Tambah Disposisi untuk mencatat tanggal, siapa yang mendisposisi, dan keterangannya. Satu dokumen boleh punya beberapa disposisi, dan baris yang tidak perlu dapat dihapus dengan ikon tempat sampah.',
    },
    {
      target: 'incoming-doc-form.actions',
      placement: 'top',
      title: 'Simpan atau Batal',
      body: 'Simpan Dokumen (Perbarui Dokumen saat mengubah) langsung menyimpan data tanpa otorisasi dan kembali ke daftar. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
