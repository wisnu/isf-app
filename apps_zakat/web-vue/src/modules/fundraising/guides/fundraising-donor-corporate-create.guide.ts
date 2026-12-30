import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-corporate-create',
  version: 1,
  title: 'Formulir Donatur Korporat',
  routes: ['fundraising-donor-corporate-edit'],
  menu_key: 'fundraising.donor.corporate',
  steps: [
    {
      title: 'Formulir donatur korporat',
      body: 'Isi data perusahaan lalu ajukan. Data tidak langsung tersimpan: pengajuan menunggu otorisasi supervisor. Kolom bertanda * wajib diisi.',
    },
    {
      target: 'donor-corporate-form.profile',
      placement: 'right',
      title: 'Profil perusahaan',
      body: 'Nama Perusahaan wajib diisi. Lengkapi Tipe Korporat, Jenis Bidang Usaha, SIUPP, NPWP, serta ZIS Account Manager bila ada.',
    },
    {
      target: 'donor-corporate-form.address',
      placement: 'right',
      title: 'Alamat perusahaan',
      body: 'Alamat, kota, kode pos, telepon, dan fax perusahaan.',
    },
    {
      target: 'donor-corporate-form.contact',
      placement: 'right',
      title: 'Contact Person',
      body: 'Nama, telepon, HP, dan email narahubung di perusahaan.',
    },
    {
      target: 'donor-corporate-form.bank',
      placement: 'right',
      title: 'Rekening bank',
      body: 'Opsional. Klik Tambah Rekening untuk mengisi rekening bank.',
    },
    {
      target: 'donor-corporate-form.commitment',
      placement: 'right',
      title: 'Komitmen donasi',
      body: 'Opsional. Klik Tambah Komitmen untuk mengisi komitmen donasi.',
    },
    {
      target: 'donor-corporate-form.submit',
      placement: 'top',
      title: 'Simpan dan ajukan',
      body: 'Klik Simpan & Ajukan. Setelah berhasil Anda kembali ke daftar; pengajuan menunggu otorisasi.',
    },
  ],
} satisfies GuideDef
