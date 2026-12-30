import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-bsz-create',
  version: 1,
  title: 'Buat Bukti Setor Zakat',
  menu_key: 'fundraising.donation.bsz',
  steps: [
    {
      title: 'Buat BSZ',
      body: 'Alurnya: pilih donatur, tentukan periode, muat transaksi, atur objek zakat tiap transaksi, lalu simpan.',
    },
    {
      target: 'bsz-form.donor',
      placement: 'right',
      title: '1. Donatur',
      body: 'Ketik nama atau nomor donatur lalu pilih. Klik Ganti donatur untuk memilih ulang.',
    },
    {
      target: 'bsz-form.period',
      placement: 'right',
      title: '2. Periode',
      body: 'Isi Dari Tanggal dan Sampai Tanggal, lalu klik Muat Transaksi (aktif setelah donatur dan kedua tanggal terisi).',
    },
    {
      target: 'bsz-form.transactions',
      placement: 'left',
      title: '3. Transaksi',
      body: 'Pada tiap transaksi pilih Objek Zakat-nya. Pilihan ini menentukan rincian di bawahnya.',
    },
    {
      target: 'bsz-form.details',
      placement: 'left',
      title: '4. Rincian objek zakat',
      body: 'Periksa Dasar Pengenaan dan Jumlah Zakat tiap objek. Tahun dapat diubah pada kolom Tahun.',
    },
    {
      target: 'bsz-form.summary',
      placement: 'right',
      title: '5. Ringkasan dan simpan',
      body: 'Simpan BSZ hanya aktif bila Total Transaksi sama dengan Total Detail; bila tidak, muncul peringatan "Total tidak sesuai".',
    },
  ],
} satisfies GuideDef
