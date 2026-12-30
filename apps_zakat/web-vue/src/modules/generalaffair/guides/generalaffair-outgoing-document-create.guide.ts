import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-outgoing-document-create',
  version: 1,
  title: 'Tambah / Edit Dokumen Keluar',
  menu_key: 'generalaffair.document.outgoing',
  routes: ['generalaffair-outgoing-document-edit'],
  steps: [
    {
      title: 'Mencatat dokumen keluar',
      body: 'Isi data dokumen yang dikirim keluar organisasi, lalu simpan. Pada mode edit, formulir terisi dengan data dokumen yang dipilih.',
    },
    {
      target: 'outgoing-doc-form.main',
      placement: 'bottom',
      title: 'Data dokumen',
      body: 'Jenis Dokumen, Unit Kerja (Bidang Kerja), PIC, Tanggal Dokumen, Perihal, dan Tujuan wajib diisi (bertanda *). Nomor Register dibuat otomatis oleh sistem. Status Kirim hanya muncul saat mengubah dokumen.',
    },
    {
      target: 'outgoing-doc-form.actions',
      placement: 'top',
      title: 'Simpan atau Batal',
      body: 'Simpan Dokumen (Perbarui Dokumen saat mengubah) langsung menyimpan data tanpa otorisasi dan kembali ke daftar. Batal kembali ke daftar tanpa menyimpan.',
    },
  ],
} satisfies GuideDef
