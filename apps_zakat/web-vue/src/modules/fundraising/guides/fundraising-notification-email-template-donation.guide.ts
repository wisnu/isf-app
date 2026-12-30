import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-notification-email-template-donation',
  version: 1,
  title: 'Template Email Donasi',
  menu_key: 'fundraising.email.template-donation',
  steps: [
    {
      title: 'Template Email Donasi',
      body: 'Mengubah isi template email. Hanya isi pesan yang diubah; pengiriman belum diaktifkan.',
    },
    {
      target: 'template.editor',
      placement: 'top',
      title: 'Isi pesan',
      body: 'Edit Isi Pesan dan Subjek. Penghitung karakter di bawah kolom menunjukkan batas panjang; melebihi batas membuat Simpan tidak aktif.',
    },
    {
      target: 'template.placeholders',
      placement: 'top',
      title: 'Penanda',
      body: 'Klik penanda untuk menambahkannya ke akhir isi pesan. Penanda akan diganti data nyata saat pesan dibuat.',
    },
    {
      target: 'template.save',
      placement: 'top',
      title: 'Simpan',
      body: 'Aktif setelah ada perubahan yang valid. Tanpa hak ubah halaman ini hanya bisa dilihat.',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
