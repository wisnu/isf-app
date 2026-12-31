import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-asset-create',
  version: 1,
  title: 'Tambah / Ubah Asset',
  menu_key: 'generalaffair.asset.list',
  routes: ['generalaffair-asset-edit'],
  steps: [
    {
      title: 'Registrasi dan perubahan aset',
      body: 'Isi data aset, informasi perolehan dan asuransi, lalu simpan. Pada mode ubah, formulir terisi dengan data aset yang dipilih.',
    },
    {
      target: 'asset-form.data',
      placement: 'bottom',
      title: 'Data Aset',
      body: 'Nomor Register, Jenis Asset, Nama Asset dan Kategori Asset wajib diisi. Bila Kategori = Aset Kelolaan, Jenis Dana juga wajib dipilih. Masa Manfaat tampil setelah Jenis Asset dipilih.',
    },
    {
      target: 'asset-form.acquisition',
      placement: 'top',
      title: 'Informasi Perolehan',
      body: 'Isi Tgl Perolehan / Pembelian dan Nilai Perolehan. Keduanya wajib, dan nilainya harus lebih dari 0.',
    },
    {
      target: 'asset-form.insurance',
      placement: 'top',
      title: 'Asuransi & Kendaraan',
      body: 'Bila Status Asuransi = Berasuransi, Tgl Jatuh Tempo Asuransi wajib diisi. Isian Tgl Perpanjangan STNK muncul untuk aset berjenis kendaraan.',
    },
    {
      target: 'asset-form.status',
      placement: 'top',
      title: 'Status Aset (mode ubah)',
      body: 'Ubah Status Asset menjadi Dihapuskan bila aset dijual, dihibahkan, rusak atau hilang. Tanggal dan Alasan Penghapusan lalu wajib diisi.',
    },
    {
      target: 'asset-form.actions',
      placement: 'top',
      title: 'Simpan atau Ajukan Otorisasi',
      body: 'Simpan langsung menyimpan aset baru atau perubahan biasa. Bila nilai perolehan diubah atau aset dihapuskan, tombolnya menjadi Ajukan Otorisasi. Pengajuan itu baru berlaku setelah disetujui SPVGA.',
    },
  ],
} satisfies GuideDef
