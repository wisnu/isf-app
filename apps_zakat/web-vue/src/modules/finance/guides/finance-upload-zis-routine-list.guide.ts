import type { GuideDef } from '@/shared/guide/types'

/** Daftar Upload ZIS Rutin. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-routine-list',
  version: 1,
  title: 'Daftar Upload ZIS Rutin',
  menu_key: 'finance.upload.zis_routine_list',
  steps: [
    {
      title: 'Riwayat upload ZIS Rutin',
      body: 'Halaman ini menampilkan batch yang pernah diupload beserta status otorisasinya. Klik satu baris untuk melihat rincian itemnya.',
    },
    {
      target: 'upload-zis-routine-list.filters',
      placement: 'bottom',
      title: 'Saring daftar',
      body: 'Batasi menurut tanggal (Dari, Sampai) atau cari Periode, lalu klik Tampilkan.',
    },
    {
      target: 'upload-zis-routine-list.table',
      placement: 'top',
      title: 'Daftar batch',
      body: 'Setiap baris adalah satu upload: periode, tanggal transaksi, file, jumlah record, dan total. Klik baris untuk membuka detail.',
    },
    {
      target: 'upload-zis-routine-list.status',
      placement: 'left',
      title: 'Arti status',
      body: 'Menunggu: belum disetujui supervisor.\nDiproses: sedang diposting.\nTerotorisasi: sudah diposting.\nDitolak: ditolak supervisor.\nLegacy: batch dari aplikasi lama, tanpa pengajuan otorisasi.',
    },
    {
      target: 'upload-zis-routine-list.actions',
      placement: 'left',
      title: 'Update Tanggal / Hapus',
      body: 'Hanya muncul untuk batch Terotorisasi dan bila Anda berhak. Keduanya tidak langsung berjalan, tetapi dikirim ke otorisasi.',
    },
  ],
} satisfies GuideDef
