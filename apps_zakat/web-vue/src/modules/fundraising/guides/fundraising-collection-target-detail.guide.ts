import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-collection-target-detail',
  version: 1,
  title: 'Detail Target Penghimpunan',
  menu_key: 'fundraising.target.collection',
  steps: [
    {
      title: 'Detail target',
      body: 'Target penghimpunan per program untuk satu tahun. Dalam mode ubah, perubahan tidak langsung berlaku: pengajuan diperiksa dan disetujui supervisor terlebih dahulu.',
    },
    {
      target: 'collection-target-detail.table',
      placement: 'top',
      title: 'Target per program',
      body: 'Setiap baris adalah satu program. Dalam mode ubah, isi nominal target pada kolom kanan.',
    },
    {
      target: 'collection-target-detail.total',
      placement: 'top',
      title: 'Total Target',
      body: 'Jumlah seluruh target program.',
    },
    {
      target: 'collection-target-detail.submit',
      placement: 'top',
      title: 'Ajukan',
      body: 'Hanya di mode ubah. Klik Ajukan untuk mengirim perubahan ke persetujuan, atau Batal untuk kembali.',
      audience: { actions: ['edit'] },
    },
  ],
} satisfies GuideDef
