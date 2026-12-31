import type { GuideDef } from '@/shared/guide/types'

/** HR — Buat Slip Gaji. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-slips-new',
  version: 1,
  title: 'Buat Slip Gaji',
  menu_key: 'hr.payroll.slips',
  steps: [
    {
      title: 'Membuat slip gaji',
      body: 'Halaman ini membuat slip gaji satu karyawan untuk satu periode. Urutannya: isi data slip, tekan Hitung Slip, periksa rinciannya, lalu Ajukan Slip.',
    },
    {
      target: 'slip-form.data',
      placement: 'bottom',
      title: 'Data slip',
      body: 'Pilih Karyawan dulu, karena daftar Rencana Gaji mengikuti jabatannya. Rencana Gaji, Bulan, dan Tahun juga wajib; Keterangan boleh dikosongkan. Satu karyawan hanya punya satu slip per periode.',
    },
    {
      target: 'slip-form.calculate',
      placement: 'top',
      title: 'Hitung Slip',
      body: 'Nilai slip dihitung oleh server dan ditampilkan di bawah tanpa disimpan. Bila karyawan, rencana, atau periode diubah, tekan Hitung Slip lagi.',
    },
    {
      target: 'slip-form.breakdown',
      placement: 'top',
      title: 'Periksa rincian',
      body: 'Rincian memuat komponen Pendapatan, Potongan, dan Gaji Bersih. Nilainya tidak bisa diubah di halaman ini.',
    },
    {
      title: 'Ajukan Slip',
      body: 'Tombol Ajukan Slip muncul di bawah rincian setelah slip dihitung. Slip masuk ke Otorisasi dan baru tercatat setelah disetujui SPVGA. Slip yang sudah tercatat tidak dapat diubah.',
    },
  ],
} satisfies GuideDef
