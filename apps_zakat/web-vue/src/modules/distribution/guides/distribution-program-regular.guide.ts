import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-program-regular',
  version: 1,
  title: 'Program Rutin',
  menu_key: 'distribution.program.regular',
  steps: [
    {
      title: 'Rencana bantuan rutin per mustahiq',
      body: 'Halaman ini mencatat program bantuan rutin untuk setiap mustahiq beserta nominal dan masa berlakunya. Program yang dicatat di sini nanti dipilih saat membuat Memo Penyaluran Rutin.',
    },
    {
      target: 'program.filters',
      title: 'Saring daftar',
      body: 'Saat dibuka, daftar memuat program yang mulai dalam dua bulan terakhir. Cari menurut mustahiq atau nama program, pilih program, atau ubah tanggalnya; daftar menyesuaikan sendiri. Reset mengembalikan saringan ke awal.',
    },
    {
      target: 'program.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah data yang cocok tampil di sini. Bila lebih dari satu halaman, pindah halaman juga dari baris ini.',
    },
    {
      target: 'program.table',
      placement: 'top',
      title: 'Isi daftar',
      body: 'Setiap baris menampilkan masa berlaku, program, mustahiq, dan nominalnya. Aksi yang tampil di ujung baris mengikuti hak akses Anda.',
    },
    {
      target: 'program.add',
      title: 'Tambah program rutin',
      body: 'Pilih Mustahiq dan Nama Program, lalu isi keterangan, Nominal, Tanggal Mulai, dan Tanggal Selesai. ID Proposal boleh dikosongkan bila bantuan tidak berasal dari proposal. Data langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
