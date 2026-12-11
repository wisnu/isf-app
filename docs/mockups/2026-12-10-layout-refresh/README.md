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

| Halaman | File | Pola yang diuji |
|---|---|---|
| Rekening Bank | `bank.html` | Header + ringkasan, strip KPI, tab status dengan jumlah, **tabel tetap** (lebih lega), panel detail kanan menggantikan kolom Aksi + modal |
| Kas | `kas.html` | Daftar pendek sebagai **kartu** (sakelar ke tabel), riwayat keluar-masuk di panel kanan |
| Upload Penghimpunan | `upload-penghimpunan.html` | Stepper 3 langkah, KPI hasil validasi, komposisi per jenis dana, tab Error/Valid, pesan error di kolom depan, bar kirim menempel, daftar batch di panel kanan |
| Input Penghimpunan | `input-penghimpunan.html` | Form bernomor (pengganti pita judul gelap `bg-slate-800`), pilihan jenis pembayaran sebagai tombol besar, rincian dana per baris, **ringkasan menempel** (total, limit otorisasi, tombol simpan) |

Screenshot 1920×1080 tersedia di `screenshots/`: `*-light.png`, `*-dark.png`, `bank-compact-light.png`, dan `*-annotated-light.png`.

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
