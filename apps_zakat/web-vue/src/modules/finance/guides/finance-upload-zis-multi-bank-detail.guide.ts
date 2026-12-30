import type { GuideDef } from '@/shared/guide/types'

/** Detail batch Upload ZIS Multi Bank. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-multi-bank-detail',
  version: 1,
  title: 'Detail Batch Upload ZIS Multi Bank',
  menu_key: 'finance.upload.zis_multi_bank_list',
  steps: [
    {
      title: 'Rincian satu batch',
      body: 'Halaman ini menampilkan isi satu batch upload ZIS Multi Bank. Gunakan Kembali untuk ke daftar.',
    },
    {
      target: 'upload-zis-multi-bank-detail.info',
      placement: 'bottom',
      title: 'Informasi batch',
      body: 'Status batch di pojok kanan atas, lalu nama file, tanggal dan pengunggah, yang mengotorisasi, keterangan, total data, dan total nominal.',
    },
    {
      target: 'upload-zis-multi-bank-detail.items',
      placement: 'top',
      title: 'Isi batch',
      body: 'Satu baris per transaksi: nomor transaksi, rekening, nominal, nama donatur, Status Donatur (Terdaftar, Donatur Baru, atau Default), dan rincian per produk.',
    },
    {
      target: 'upload-zis-multi-bank-detail.delete',
      placement: 'bottom',
      title: 'Hapus Batch',
      body: 'Mengajukan penghapusan dan rollback semua transaksi batch ini. Pengajuan dikirim untuk diotorisasi lebih dulu; transaksi dan jurnal baru dihapus setelah disetujui.',
    },
  ],
} satisfies GuideDef
