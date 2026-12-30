import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donor-individual-create',
  version: 1,
  title: 'Formulir Donatur Individu',
  routes: ['fundraising-donor-individual-edit'],
  menu_key: 'fundraising.donor.individual',
  steps: [
    {
      title: 'Formulir donatur individu',
      body: 'Isi data donatur lalu ajukan. Data tidak langsung tersimpan: pengajuan menunggu otorisasi supervisor, dan donatur baru mendapat nomor setelah disetujui. Kolom bertanda * wajib diisi.',
    },
    {
      target: 'donor-individual-form.personal',
      placement: 'right',
      title: 'Data Personal',
      body: 'Nama wajib diisi. Pilih Jenis Donatur: bila Karyawan Internal, NIP wajib diisi dan muncul bagian Data Kepegawaian. Status tidak bisa diubah di sini saat mengubah data; gunakan Aktifkan/NonAktifkan dari daftar.',
    },
    {
      target: 'donor-individual-form.work',
      placement: 'right',
      title: 'Data Pekerjaan',
      body: 'Bidang Pekerjaan dan Jenis Bidang Usaha, bersama NPWP, dipakai membentuk NPWZ donatur.',
    },
    {
      target: 'donor-individual-form.address',
      placement: 'right',
      title: 'Alamat dan kontak',
      body: 'Alamat tinggal, telepon, HP, dan email donatur.',
    },
    {
      target: 'donor-individual-form.bank',
      placement: 'right',
      title: 'Rekening bank',
      body: 'Opsional. Klik Tambah Rekening untuk mengisi nomor rekening, atas nama, dan kode bank.',
    },
    {
      target: 'donor-individual-form.commitment',
      placement: 'right',
      title: 'Komitmen donasi',
      body: 'Opsional. Klik Tambah Komitmen untuk mengisi nomor rekening kas/bank dan nominal komitmen.',
    },
    {
      target: 'donor-individual-form.submit',
      placement: 'top',
      title: 'Simpan dan ajukan',
      body: 'Klik Simpan & Ajukan. Setelah berhasil Anda kembali ke daftar; pengajuan menunggu otorisasi.',
    },
  ],
} satisfies GuideDef
