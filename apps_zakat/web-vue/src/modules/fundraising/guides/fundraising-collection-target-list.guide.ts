import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-collection-target-list',
  version: 1,
  title: 'Target Penghimpunan',
  menu_key: 'fundraising.target.collection',
  steps: [
    {
      title: 'Target Penghimpunan',
      body: 'Daftar target penghimpunan per tahun beserta total targetnya.',
    },
    {
      target: 'collection-target-list.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah data dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'collection-target-list.table',
      placement: 'top',
      title: 'Tahun dan total target',
      body: 'Setiap baris adalah satu tahun target dengan total target penghimpunannya.',
    },
    {
      target: 'collection-target-list.actions',
      placement: 'left',
      title: 'Lihat atau ubah',
      body: 'Ikon mata membuka detail per program. Ikon pensil (bila punya hak ubah) membuka mode ubah.',
    },
  ],
} satisfies GuideDef
