import type { GuideDef } from '@/shared/guide/types'

/** HR — Bobot Bidang Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-unit-weights',
  version: 1,
  title: 'Bobot Bidang Kerja',
  menu_key: 'hr.performance.unit-weights',
  steps: [
    {
      title: 'Bobot per bidang kerja',
      body: 'Halaman ini menentukan bobot (dalam persen) tiap parameter kinerja pada masing-masing bidang kerja.',
    },
    {
      target: 'unit-weight.filters',
      placement: 'bottom',
      title: 'Pilih bidang kerja',
      body: 'Saring daftar menurut bidang kerja. Pilih "Semua bidang kerja" untuk menampilkan seluruhnya.',
    },
    {
      target: 'unit-weight.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total, beserta pengatur halaman.',
    },
    {
      target: 'unit-weight.table',
      placement: 'bottom',
      title: 'Isi tabel',
      body: 'Tiap baris adalah satu parameter pada satu bidang kerja, lengkap dengan induk dan Bobot (%).',
    },
    {
      target: 'unit-weight.add',
      placement: 'left',
      title: 'Tambah Bobot',
      body: 'Pilih Bidang Kerja dan Parameter, lalu isi Bobot (%) antara 1 sampai 100. Parameter yang diberi bobot adalah kelompok, bukan Indikator, dan total bobot per induk dalam satu bidang kerja maksimal 100%. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'unit-weight.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Gunakan pensil untuk mengubah bobot dan tempat sampah untuk menghapusnya.',
      audience: { actions: ['edit', 'hapus'] },
    },
  ],
} satisfies GuideDef
