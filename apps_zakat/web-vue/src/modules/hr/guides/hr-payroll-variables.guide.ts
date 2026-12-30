import type { GuideDef } from '@/shared/guide/types'

/** Variabel Penggajian. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-variables',
  version: 1,
  title: 'Variabel Penggajian',
  menu_key: 'hr.payroll.variables',
  steps: [
    {
      title: 'Variabel perhitungan gaji',
      body: 'Halaman ini berisi variabel global (Kode, Nilai, Keterangan) yang dipakai dalam perhitungan gaji.',
    },
    {
      target: 'variable.search',
      placement: 'bottom',
      title: 'Cari variabel',
      body: 'Ketik kode atau keterangan untuk menyaring daftar.',
    },
    {
      target: 'variable.table',
      placement: 'top',
      title: 'Daftar variabel',
      body: 'Ikon pensil mengedit Nilai atau Keterangan, ikon tempat sampah mengajukan penghapusan. Tombolnya muncul sesuai hak akses Anda. Kode tidak bisa diubah saat edit.',
    },
    {
      target: 'variable.add',
      placement: 'left',
      title: 'Tambah Variabel',
      body: 'Isi Kode dan Nilai (wajib), serta Keterangan, lalu tekan Ajukan. Pengajuan masuk ke Otorisasi dan baru berlaku setelah disetujui SPVGA.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
