import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-notification-email-template-birthday',
  version: 1,
  title: 'Template Email Ulang Tahun',
  menu_key: 'fundraising.email.template-birthday',
  steps: [
    {
      title: 'Template Email Ulang Tahun',
      body: 'Mengubah isi template email. Hanya isi pesan yang diubah; pengiriman belum diaktifkan.',
    },
    {
      target: 'template.editor',
      placement: 'top',
      title: 'Isi pesan',
      body: 'Edit Isi Pesan dan Subjek. Penghitung karakter di bawah kolom menunjukkan batas panjang; melebihi batas membuat Simpan tidak aktif.',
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
