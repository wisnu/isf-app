# Mockup: Layout Refresh (portal zakat)

**Dibuat**: 2026-12-10 · **Status**: usulan, belum diimplementasi
**Latar**: inspirasi dari capture aplikasi kasir (tampilan lega, satu aksen, panel samping). Analisis kecocokan dan estimasi effort ada di percakapan 2026-12-10, dan ringkasannya di §5.

Mockup ini HTML statis: tanpa build, tanpa CDN, dengan data fiktif. Buka `index.html` langsung di browser.

Sakelar di pojok kanan bawah:
- **Gelap**: dark mode.
- **Padat**: tabel 12/11px dan baris lebih rapat (kontrol 30px), untuk halaman data berat seperti jurnal atau buku besar.
- **Anotasi**: menampilkan label kuning yang menjelaskan keputusan desain.

Parameter URL untuk screenshot: `?theme=dark&density=compact&anno=on`.

## 1. Halaman

Semua halaman **interaktif** (JS biasa di `assets/page-*.js`, data fiktif di memori; muat ulang = reset). Helper bersama di `assets/shell.js`: toast, modal konfirmasi, modal "Lihat" + riwayat perubahan, dan pager atas.

| Halaman | File | Pola yang diuji | Simulasi yang bisa dicoba |
|---|---|---|---|
| Chart of Accounts | `coa.html` + `assets/page-coa.js` | Daftar panjang berjenjang (206 akun), **pager atas**, tabel scroll di dalam kartu, panel detail | Tab golongan, cari (sorot hasil, `/` untuk fokus), "Hanya detail", filter status, sort kolom; pager First/Prev/nomor/Next/Last, baris/halaman 10–100, lompat ke halaman (validasi rentang); Lihat/Edit/Nonaktifkan/Aktifkan; akun baru & sub-akun (validasi kode 6 digit, awalan induk, kode unik, nama) |
| Rekening Bank | `bank.html` + `assets/page-bank.js` | Header + ringkasan, KPI, tab status dengan jumlah, tabel lega + **kolom Aksi ikon**, panel detail kanan | 46 rekening / 5 cabang berpaginasi; tab, cari, filter cabang/bank/valuta, sort; Lihat (modal + riwayat), Edit & Rekening baru (validasi no. rekening 10–16 digit & duplikat), Nonaktifkan (saldo harus 0, alasan wajib) |
| Kas | `kas.html` + `assets/page-kas.js` | Daftar pendek sebagai **kartu** + sakelar tabel, riwayat keluar-masuk | Tab (termasuk "Perlu setor"), cari, cabang; Lihat/Edit/Nonaktifkan/Aktifkan; **Setor ke bank** (rekening & jumlah wajib, ≤ saldo; > Rp 5 jt → PENDING); riwayat ikut bertambah |
| Inquiry Mutasi Bank & Kas | `inquiry-mutasi.html` + `assets/page-inquiry.js` (menu Inquiry › Mutasi Bank / Mutasi Kas) | Pola inquiry/laporan: filter di atas, **tanpa auto-load**, ringkasan saldo, tabel mutasi dengan **saldo berjalan**, pager atas, detail jurnal di panel kanan | Jenis Bank/Kas, rekening/kas (datalist ≈ SearchSelect), periode + periode cepat; validasi (wajib, format DD-MM-YYYY, Dari ≤ Sampai, ≤ tgl sistem, maks. 3 bulan); tab Masuk/Keluar, cari, filter sumber, urut tanggal; klik baris → jurnal + pembuat/penyetuju; Export/Cetak aktif setelah data ada. Dari Bank/Kas: tombol **Lihat mutasi** membuka inquiry dengan akun terpilih |
| Upload Penghimpunan | `upload-penghimpunan.html` + `assets/page-upload.js` | Stepper 3 langkah, KPI validasi, komposisi dana, tab Error/Valid **berpaginasi**, bar kirim menempel | Pilih/tarik file sendiri (cek format .xlsx/.xls/.csv & ≤ 5 MB) atau 3 file contoh; progres baca & validasi; cari baris; kirim dengan centang konfirmasi wajib bila ada error → batch baru muncul di panel "Batch terakhir" |
| Input Penghimpunan | `input-penghimpunan.html` + `assets/page-input.js` | Form bernomor, field wajib menonjol, ringkasan menempel | Validasi saat submit (wajib, format & periode tanggal, jumlah > 0, produk dari daftar & tidak dobel, rekening dari daftar); tambah/hapus baris (`Alt+N`), total/terbilang/limit live, ganti donatur (cari), jenis penerimaan mengubah field, Simpan & submit (`Ctrl+Enter`; ≤ limit → terotorisasi, > limit → PENDING), Simpan draft, Batal |

Screenshot 1920×1080 tersedia di `screenshots/`: `*-light.png`, `*-dark.png`, `bank-compact-light.png`, `*-annotated-light.png`, dan contoh interaksi `*-modal-*.png`.

### Pager atas (standar usulan)

```
Menampilkan 1–25 dari 206 akun     Baris per halaman [25▾]  [«] [‹] 1 2 3 4 5 … [›] [»]  Hal [ 1 ] dari 9
```

- Selalu **di atas tabel** (rule #1), default 25 baris; tombol First/Last/Prev/Next nonaktif di ujung.
- Ganti baris/halaman mempertahankan posisi baris pertama yang sedang dilihat.
- Lompat halaman memvalidasi rentang (toast bila di luar 1–N).
- Tabel scroll di dalam kartu (`.fill-page`), jadi pager dan header kolom tetap terlihat dan halaman tidak ikut scroll.
- Di aplikasi: perluas `TablePagination.vue` dengan First/Last, pemilih baris/halaman, dan input lompat.

### Aksi master data

Setiap baris/kartu master data punya **Lihat · Edit · Nonaktifkan** (atau **Aktifkan** bila nonaktif):
- **Lihat**: modal hanya-baca, tab *Informasi* dan *Riwayat perubahan* (audit siapa mengajukan/menyetujui).
- **Edit / Nonaktifkan / Aktifkan**: masuk antrean Otorisasi (maker-checker), baris berstatus "Menunggu otorisasi" dan aksinya terkunci sampai diputuskan.
- Nonaktifkan butuh **alasan** dan ditolak bila saldo ≠ 0 (COA header: juga bila masih ada sub-akun aktif).

## 2. Keputusan desain

| Aspek | Sekarang (`styles.css`) | Mockup | Catatan |
|---|---|---|---|
| Shell | Domain rail + sidebar + header atas 56px | **Satu sidebar 240px** (item menu 32px), tanpa header atas | Pindah ke sidebar: pemilih domain (dropdown), kartu user + notifikasi, cabang + tanggal sistem |
| Latar | `#eef0f5` | `#f4f5f7` | Kartu putih tampak "mengambang" tanpa border tebal |
| Primary | Navy `#1B4F72` | **Tetap navy** + tint `#e9f1f7` untuk state aktif | Aturan brand skill tidak berubah; wakaf tetap memakai aksennya sendiri |
| Radius | 8px | Kartu 12px, kontrol 8px, tombol pill | |
| Tinggi kontrol | 36px (`h-9`) | 34px | Mode Padat: 30px |
| Teks body / tabel / header tabel | 14 / 12 / 11px | 13 / **12,5 / 11,5px** | Baris tabel satu baris ±31px, dua baris ±42px. Mode Padat: 12/11px |
| Padding baris tabel | ±8px | 6px | Mode Padat: 4px |
| Paginasi | Di atas tabel | **Tetap di atas** (rule #1) | |
| Target tinggi | — | Header + KPI + tab + daftar ±15 baris muat 1 layar 1080p tanpa scroll | Tab status dan pencarian/filter digabung satu baris; subjudul seksi form satu baris dengan judul |
| Aksi baris | Kolom Aksi + modal | Klik baris → panel detail kanan | Lebar panel 340–380px; di bawah 1280px panel turun ke bawah |
| Judul seksi form | Pita gelap `bg-slate-800` huruf kapital | Nomor + judul + subjudul, ringan | |
| Field wajib | Hanya tanda `*` di label | Label tebal + `*` merah, **garis kiri navy 3px** pada input; bila kosong latar & border **amber** + placeholder "Wajib diisi"; badge "N wajib belum diisi" per seksi; meter kelengkapan + daftar field kosong (klik → fokus) di ringkasan; tombol submit berlabel "Lengkapi N field wajib"; klik tetap menjalankan validasi dan menyorot field yang salah (merah + pesan) | Penanda kosong murni CSS (`:placeholder-shown`), jadi bisa dipakai di `Input.vue` tanpa logika tambahan. Merah dipakai hanya untuk error setelah validasi |

Semua nilai ditulis sebagai variabel CSS di `assets/theme.css`, dengan nama mengikuti token `styles.css`. Jadi yang disetujui bisa dipindahkan 1:1 ke `@theme` kedua portal.

## 3. Elemen usulan yang belum ada di sistem

Elemen-elemen ini muncul di mockup sebagai usulan. Untuk diimplementasikan, sebagian butuh dukungan backend.

| Elemen | Halaman | Kebutuhan |
|---|---|---|
| KPI masuk/keluar hari ini, mutasi terakhir, grafik saldo 6 bulan | Bank, Kas | Endpoint ringkasan mutasi per rekening/kas (data sudah ada di jurnal) |
| Limit saldo kas + status "Perlu setor" | Kas | **Kolom baru** di master kas, jadi perlu keputusan bisnis |
| Komposisi per jenis dana pada hasil validasi | Upload | Dihitung di FE dari hasil pratinjau |
| Deteksi "kemungkinan duplikat" | Upload | Validasi baru di api-python |
| Daftar batch di panel samping | Upload | Endpoint daftar batch sudah ada |
| Terbilang total | Input | Helper FE |
| "Input Anda hari ini" | Input | Filter `created_by` pada daftar submission |
| Info limit otorisasi sebelum submit | Input | Limit user sudah ada (appadmin), perlu diekspos ke FE |
| Kelengkapan field wajib + label tombol submit ("Lengkapi N field wajib") | Input | FE saja (props `required` di `Input`/`SearchSelect`/`DateField`/`AmountInput` + composable penghitung) |
| Riwayat perubahan di modal Lihat | Bank, Kas, COA | Endpoint riwayat dari `otorisasi.submission` per entitas (maker, approver, waktu) |
| Nonaktifkan dengan alasan + cek saldo 0 | Bank, Kas, COA | Validasi di api-python + kolom alasan di payload submission |
| Setor ke bank dari kartu kas | Kas | Memakai alur Transfer Antar Rekening yang ada (prefill sumber = kas) |
| Inquiry mutasi per rekening/kas + saldo berjalan | Inquiry | Endpoint baru di report-api (DWH `v_transaksi_kasbank_harian` sudah ada) dengan saldo awal + paginasi server |
| Entity `coa` / `kas` di otorisasi | COA, Kas | Dispatcher belum ada (lihat CLAUDE.md) |

## 4. Yang sengaja tidak diubah

- Halaman transaksi, jurnal, buku besar, dan laporan **tetap tabel**, tidak dijadikan kartu. Mode Padat tersedia untuk pengguna yang butuh baris lebih banyak per layar.
- Alur maker-checker, paginasi di atas, laporan tanpa auto-load, dan `DateField` (DD-MM-YYYY) tetap seperti sekarang.

## 5. Rencana dan estimasi (bila disetujui)

| Tahap | Isi | Estimasi |
|---|---|---|
| 1. Theme | Token di `styles.css` (zakat + wakaf), `Button` / `Input` / `Select` / `Card` / badge, density toggle | 2–3 hari |
| 2. Shell | `AppSidebar` + `AppDomainRail` + `AppHeader` digabung menjadi satu sidebar, drawer mobile | 3–5 hari |
| 3. Komponen pola | `PageHeader` (ringkasan), `StatStrip`, `FilterTabs`, `SplitLayout` + panel detail, `FormSection`, `StickyActionBar` | 3–4 hari |
| 4. Pilot | 4 halaman di mockup ini | 1–2 minggu |

Tahap 1–2 langsung berlaku di semua halaman, karena warna dan tipografi sudah lewat token (hasil audit 2026-12-04).

## 6. Pertanyaan untuk diputuskan

1. Tabel default 12,5px dengan opsi 12px (Padat) cukup, atau Padat dijadikan default untuk semua halaman tabel?
2. Shell tanpa header atas: apakah cabang + tanggal sistem di sidebar cukup terlihat oleh operator?
3. Panel detail kanan menggantikan modal detail di halaman master. Setuju?
4. Elemen usulan di §3 mana yang masuk cakupan pilot?
