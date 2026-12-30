import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-notification-sms-template-birthday',
  version: 1,
  title: 'Template SMS Ulang Tahun',
  menu_key: 'fundraising.sms.template-birthday',
  steps: [
    {
      title: 'Template SMS Ulang Tahun',
      body: 'Mengubah isi template SMS. Hanya isi pesan yang diubah; pengiriman belum diaktifkan.',
    },
    {
      target: 'template.editor',
      placement: 'top',
      title: 'Isi pesan',
      body: 'Edit Isi Pesan. Penghitung karakter di bawah kolom menunjukkan batas panjang; melebihi batas membuat Simpan tidak aktif.',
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
