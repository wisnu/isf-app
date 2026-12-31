import type { GuideDef } from '@/shared/guide/types'

/**
 * P2 — Otorisasi (checker). Langkah menyetujui/menolak hanya untuk approver
 * (aksi `edit` pada menu Otorisasi). Draf konten: ditinjau user sebelum merge.
 */
export default {
  id: 'finance-monitoring-authorization',
  version: 1,
  title: 'Otorisasi',
  menu_key: 'finance.monitoring.authorization',
  steps: [
    {
      title: 'Antrean persetujuan',
      body: 'Transaksi dan perubahan data penting tidak langsung berlaku. Setelah inputer menekan Submit, pengajuannya masuk ke daftar ini sampai disetujui atau ditolak.',
    },
    {
      target: 'authorization.filters',
      placement: 'bottom',
      title: 'Saring daftar',
      body: 'Batasi daftar menurut tanggal submit dan jenis input (mis. Penghimpunan, Penyaluran).',
    },
    {
      target: 'authorization.status',
      placement: 'left',
      title: 'Arti status',
      body: 'Menunggu: siap disetujui atau ditolak.\nDiproses: sudah disetujui dan sedang diposting sistem. Daftar diperbarui otomatis tiap 5 detik.\nPerlu cek manual: sistem tidak yakin posting berhasil. Hubungi admin sebelum mengulang.\n\nLevel di bawah status = tingkat persetujuan saat ini dari jumlah tingkat yang dibutuhkan.',
    },
    {
      target: 'authorization.select',
      placement: 'right',
      title: 'Setujui beberapa sekaligus',
      body: 'Centang pengajuan berstatus Menunggu, lalu tombol Otorisasi (N) dan Tolak (N) muncul di atas tabel. Menolak wajib disertai alasan.\n\nPengajuan Anda sendiri (label "Milik Anda") dan yang berstatus Diproses tidak bisa dicentang.',
      audience: { actions: ['edit'] },
    },
    {
      target: 'authorization.detail',
      placement: 'left',
      title: 'Periksa detail dulu',
      body: 'Buka Lihat Detail untuk melihat isi lengkap pengajuan dan riwayat persetujuannya sebelum memutuskan.',
    },
    {
      target: 'authorization.refresh',
      placement: 'bottom',
      title: 'Muat ulang',
      body: 'Ambil daftar terbaru bila ada pengajuan baru masuk.',
    },
  ],
} satisfies GuideDef
