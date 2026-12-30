import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-asset-type',
  version: 1,
  title: 'Jenis Asset',
  menu_key: 'generalaffair.parameter.asset-type',
  steps: [
    {
      title: 'Master jenis aset',
      body: 'Jenis dan grup aset menentukan masa manfaat, status penyusutan, dan akun GL yang dipakai saat proses depresiasi.',
    },
    {
      target: 'asset-type.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut nama atau kode jenis aset, dan saring menurut Grup Aset. Klik Filter untuk menerapkan.',
    },
    {
      target: 'asset-type.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'asset-type.table',
      placement: 'top',
      title: 'Tabel jenis aset',
      body: 'Kolom Penyusutan menunjukkan apakah jenis tersebut Disusutkan atau Non-Depresiasi. Ikon mata membuka detail, ikon pensil membuka formulir ubah.',
    },
    {
      target: 'asset-type.add',
      placement: 'bottom',
      title: 'Tambah Jenis Aset',
      body: 'Isi Grup Aset dan Nama wajib. List GL Interface wajib terisi sebelum proses depresiasi dijalankan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
