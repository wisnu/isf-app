import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-asset-detail',
  version: 1,
  title: 'Detail Asset',
  menu_key: 'generalaffair.asset.list',
  steps: [
    {
      title: 'Detail satu aset',
      body: 'Halaman ini hanya untuk melihat data aset, nilai bukunya, dan riwayat penyusutannya.',
    },
    {
      target: 'asset-detail.tabs',
      placement: 'bottom',
      title: 'Dua tab',
      body: 'Data Aset berisi identitas dan nilai aset. Info Penyusutan berisi jadwal proses, akumulasi penyusutan, dan riwayat proses per periode.',
    },
    {
      target: 'asset-detail.data',
      placement: 'top',
      title: 'Data Aset',
      body: 'Nilai Perolehan adalah harga awal, Nilai Buku adalah nilai saat ini. Aset berstatus Dihapuskan menampilkan tambahan Informasi Penghapusan.',
    },
    {
      target: 'asset-detail.edit',
      placement: 'bottom',
      title: 'Ubah Asset',
      body: 'Membuka formulir ubah untuk aset ini.',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
