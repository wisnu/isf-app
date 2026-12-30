import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-program-non-regular',
  version: 1,
  title: 'Program Non Rutin',
  menu_key: 'distribution.program.non-regular',
  steps: [
    {
      title: 'Rencana bantuan sekali waktu',
      body: 'Halaman ini mencatat program bantuan non rutin untuk setiap mustahiq beserta nominalnya. Program yang dicatat di sini nanti dipilih saat membuat Memo Penyaluran Non Rutin.',
    },
    {
      target: 'program.filters',
      title: 'Saring daftar',
      body: 'Saat dibuka, daftar memuat program dengan tanggal dalam dua bulan terakhir. Cari menurut mustahiq atau nama program, pilih program, atau ubah tanggalnya; daftar menyesuaikan sendiri. Reset mengembalikan saringan ke awal.',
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
      body: 'Setiap baris menampilkan tanggal program, nama program, mustahiq, dan nominalnya. Aksi yang tampil di ujung baris mengikuti hak akses Anda.',
    },
    {
      target: 'program.add',
      title: 'Tambah program non rutin',
      body: 'Pilih Mustahiq dan Nama Program, lalu isi keterangan, Nominal, dan Tanggal Program. Tanggal Selesai dan ID Proposal boleh dikosongkan. Data langsung tersimpan tanpa melalui Otorisasi.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
