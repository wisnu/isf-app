import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-account-manager-internal-new',
  version: 1,
  title: 'Formulir ZIS Account Manager Internal',
  routes: ['fundraising-account-manager-internal-detail', 'fundraising-account-manager-internal-edit'],
  menu_key: 'fundraising.account-manager.internal',
  steps: [
    {
      title: 'Formulir ZIS Account Manager Internal',
      body: 'Halaman ini dipakai untuk membuat baru, melihat, dan mengubah. Mode lihat bersifat hanya-baca. Pengajuan tidak langsung tersimpan dan menunggu otorisasi supervisor.',
    },
    {
      target: 'account-manager-form.main',
      placement: 'right',
      title: 'Data karyawan',
      body: 'Cari dan pilih Karyawan (NIP atau nama); nama, HP, dan alamat terisi dari data karyawan. Bila No HP karyawan tidak valid, pengajuan tidak bisa disimpan. Lalu isi Supervisor dan Tanggal Bergabung.',
    },
    {
      target: 'account-manager-form.targets',
      placement: 'right',
      title: 'Target tahunan',
      body: 'Klik Tambah Target lalu isi Tahun dan Target. Kolom Realisasi hanya tampil pada data yang sudah ada.',
    },
    {
      target: 'account-manager-form.submit',
      placement: 'top',
      title: 'Simpan dan ajukan',
      body: 'Klik Simpan & Ajukan. Tidak bisa diajukan bila data ini masih punya perubahan yang menunggu otorisasi.',
    },
    {
      target: 'account-manager-form.edit',
      placement: 'bottom',
      title: 'Ubah',
      body: 'Di mode lihat, tombol Ubah membuka mode ubah (hanya untuk yang berhak mengubah).',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
