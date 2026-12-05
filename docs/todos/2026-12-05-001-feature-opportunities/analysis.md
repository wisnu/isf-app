# Analisis Peluang Fitur isf-app (Portal Zakat)

**Tanggal:** 2026-12-05 · **Portal:** zakat · **Status:** analisis (belum diverifikasi per modul)

## Ringkasan

Prioritas tertinggi: **kunci periode / Tutup Buku** (risiko integritas data) lalu **notifikasi nyata + Tugas Saya** (dampak harian terbesar, data sudah tersedia). Migrasi isf-app dari legacy DAF sudah luas, tetapi beberapa fungsi kontrol akuntansi legacy belum ada, dan beberapa fondasi UX modern (notifikasi, audit viewer, pencarian global) belum dimanfaatkan.

- **Cakupan saat ini (portal zakat):** 5 domain — Keuangan (±90 route, 23 laporan), Penyaluran (29 route), Penghimpunan (gap legacy `fund` fase A–B selesai), Pengaturan Akses, Administrasi Umum (dokumen).
- **Fondasi yang sudah matang:** maker-checker `otorisasi.submission` dengan dispatcher async + sweeper, laporan via report-api + DWH, RBAC menu dan cabang.
- **Cara analisis:** membandingkan caption menu legacy (`docs/legacy-apps/{core,fund,program,enterprise}/menus/*.mnu`) dengan route Vue, ditambah penelusuran kata kunci di `api-python` dan `web-vue`. Status "belum ada" perlu diverifikasi per modul (lewat `/nuwis-analyze`) karena penamaan bisa berbeda.

## Gap fungsi legacy yang belum dimigrasi

Sembilan kelompok fungsi legacy tidak ditemukan padanannya di isf-app; tiga di antaranya menyangkut kontrol akuntansi.

| Fungsi legacy | Menu sumber | Temuan di isf-app | Dampak bila tidak ada |
| --- | --- | --- | --- |
| Periode Akuntansi, Tutup Buku, BackDate | `Transaksi.mnu`, `Accounting.mnu` | Tidak ada endpoint/halaman | Transaksi bisa masuk ke periode yang laporannya sudah final |
| Import Saldo Awal, Generate Daily Balance, Generate Ulang Jurnal | `Transaksi.mnu`, `Accounting.mnu` | Tidak ada | Go-live dan perbaikan data bergantung pada SQL manual |
| Kontrol Transaksi Belum Otorisasi | `Transaksi.mnu` | Sebagian (halaman Otorisasi) | Tidak ada kontrol sebelum tutup buku |
| Transfer Dana Antar Cabang | `Transaksi.mnu` | Perlu dicek di `fund-transfer` | Selisih antar cabang tidak terkendali |
| Aset Tetap, Penyusutan Aktiva, Persediaan, Biaya Dibayar Dimuka, Investasi, Laporan Aset Kelolaan | `Transaksi.mnu`, `Accounting.mnu` | Tidak ada | Neraca bergantung pada jurnal manual |
| Parameter Transaksi Reconcile | `Transaksi.mnu` | Tidak ada | Rekonsiliasi bank dikerjakan di luar sistem |
| Import Donatur, Upload COA, Upload ZIS Non Rutin | `Transaksi.mnu` | Tidak ada | Input massal harus satu per satu |
| User Monitor, Lock/Unlock all user, Branch closing | `Enterprise.mnu` | Tidak ada | Admin tidak bisa mengunci sistem saat closing |
| Log viewer, User Audit Trail | `Enterprise.mnu` | `audit_log` ditulis BFF, tanpa UI | Jejak audit tidak bisa diperiksa user |

Verifikasi tiap baris dengan `/nuwis-analyze <modul>` sebelum masuk build.

## Fitur nilai tambah di luar legacy

Sepuluh fitur berikut tidak ada di legacy; empat pertama memanfaatkan data yang sudah tersedia sehingga usahanya rendah.

| # | Fitur | Apa yang ditambahkan | Dasar di kode saat ini | Usaha |
| --- | --- | --- | --- | --- |
| 1 | Notifikasi nyata | Notifikasi untuk submission baru menunggu approval, submission ditolak, `PERLU_CEK_MANUAL`, batch upload `'F'`, transaksi di atas limit | `app/stores/notification.store.ts` masih berisi data DUMMY; sumber data di `otorisasi.submission` | Rendah |
| 2 | Tugas Saya + badge sidebar | Maker: draft, ditolak, menunggu. Approver: jumlah antrian per modul (finance, fund, target) | Endpoint pending sudah ada di BFF | Rendah |
| 3 | Audit trail viewer | Halaman audit admin (filter user/aksi/tanggal) + timeline riwayat per record di drawer detail | `bff-api/app/services/audit.py` sudah menulis `audit_log` | Rendah |
| 4 | Pencarian global (Ctrl+K) | Satu kotak untuk menu, donatur (nama/NPWZ/HP), mustahiq (NIK), no transaksi, no memo | Sidebar sudah punya pencarian menu + Favorit | Sedang |
| 5 | Profil 360° donatur & mustahiq | Total ZIS per tahun, riwayat, BSZ, ZIS AM dalam satu halaman; deteksi duplikat (NIK/HP/nama mirip); peringatan penerima ganda dalam satu periode | Histori donatur & laporan penyaluran per mustahiq sudah ada terpisah | Sedang |
| 6 | BSZ & kwitansi digital | Kirim PDF via email/WhatsApp, QR verifikasi keaslian, BSZ tahunan otomatis untuk pengurang pajak | Template SMS/Email (Opsi A) + halaman cetak BSZ sudah ada | Sedang |
| 7 | Rekonsiliasi bank | Upload mutasi rekening (CSV/MT940), auto-match ke transaksi penghimpunan, antrian yang tidak cocok | Pola upload multi-bank bisa dipakai ulang | Tinggi |
| 8 | Peringatan operasional di dashboard | Aging uang muka belum LPJ, realisasi anggaran di atas 90%, saldo kas kecil menipis, penghimpunan vs target, memo macet | Widget dashboard sudah load independen | Sedang |
| 9 | Lampiran pada transaksi | Bukti transfer, foto penyaluran, scan proposal menempel ke submission agar terlihat approver | Lampiran hanya ada di sebagian modul backend, belum di UI transaksi | Sedang |
| 10 | Produktivitas kecil | Filter laporan tersimpan, laporan terjadwal via email, template transaksi berulang, autosave draft form panjang, duplikasi transaksi | — | Rendah–Sedang |

## Prioritas dan urutan eksekusi

Kerjakan kuadran "Kerjakan dulu" lebih dulu: dampaknya tinggi dan sebagian besar datanya sudah ada.

Matriks dampak × usaha (13 kandidat; posisi adalah penilaian awal dari analisis kode, bukan estimasi terukur):

| | Usaha rendah | Usaha tinggi |
| --- | --- | --- |
| **Dampak tinggi** | **Kerjakan dulu:** Kunci periode / Tutup Buku, Notifikasi nyata, Tugas Saya + badge sidebar, Audit trail viewer | **Proyek strategis:** Rekonsiliasi bank, Aset tetap + penyusutan, Profil 360° + cek duplikat, BSZ digital + QR |
| **Dampak rendah–sedang** | **Pelengkap:** Peringatan dashboard, Pencarian global Ctrl+K, Filter tersimpan + autosave, Import donatur dan COA | **Jadwalkan kemudian:** Lampiran pada transaksi |

Urutan yang disarankan:

1. **Kunci periode / Tutup Buku** — menutup risiko integritas laporan
2. **Notifikasi nyata + Tugas Saya** — dampak harian terbesar, sumber data di `otorisasi.submission`
3. **Audit trail viewer** — `audit_log` sudah terisi, tinggal UI
4. **Pencarian global + Profil 360° donatur/mustahiq**
5. **Rekonsiliasi bank** dan **BSZ digital dengan QR** — proyek besar dengan ROI tinggi

## Catatan dan langkah berikutnya

Branch `dev` masih punya konflik merge yang belum diselesaikan (per 2026-12-05); selesaikan sebelum fitur baru dimulai.

- [ ] Selesaikan konflik (`UU`) di `authorization/service.py`, `bff-api/.../monitoring.py`, `test_donor_authorization.py`, `payload/index.ts`, `AuthorizationView.vue`, `fundraising/routes.ts`
- [ ] Verifikasi gap legacy dengan `/nuwis-analyze` untuk Tutup Buku/Periode Akuntansi, Aset Tetap, Rekonsiliasi
- [ ] Putuskan cakupan notifikasi: in-app saja, atau juga email/WhatsApp
- [ ] Jalankan `/nuwis-build` per fitur sesuai urutan prioritas
- [ ] Apply seed/migrasi grup 008/009 yang masih menunggu persetujuan (lihat `docs/todos/2026-12-04-013-fund-legacy-gap/README.md`)

Cakupan analisis: portal zakat saja. Portal wakaf belum diperiksa dan kemungkinan punya gap yang lebih besar.
