# Laporan Tindak Lanjut: Audit Frontend `web-vue`
**Tanggal**: 2026-12-04 s.d. 2026-12-05 · **Disusun**: 2026-12-06
**Acuan**: [`analysis.md`](analysis.md) (temuan F1–F5, D1–D7; progres rinci di §6–§8)
**Cakupan**: `apps_zakat/web-vue` (utama) + port ke `apps_wakaf/web-vue`
**Status**: semua temuan audit (F1–F5, D1–D7) **selesai dan sudah di-merge ke `dev`**.

---

## 1. Ringkasan

Pekerjaan dilakukan dalam 3 putaran:

1. **Konsistensi visual.** Sistem warna disatukan ke token tema, skala tipografi dibakukan, font Inter dipasang, dan dark mode didukung penuh.
2. **Item terbuka.** Typing `menu_key`, layout mustahiq, komponen form, aksesibilitas, dan port ke wakaf.
3. **Pemecahan view besar (D7) + sisa.** Enam view 700–1.100 baris dipecah menjadi komponen.

Hasilnya, tiga bug fungsional ikut ditemukan dan diperbaiki (§4). Setiap refactor besar diverifikasi dengan uji paritas versi lama vs baru, dan tidak ada perubahan perilaku (§5).

**Keputusan user yang menjadi dasar:**
- Dark mode didukung penuh.
- Ukuran teks tabel 12px, header 11px.
- Font Inter self-host.
- Portal zakat dikerjakan lebih dulu.

---

## 2. Status per temuan

| ID | Temuan | Tindakan | Status |
|---|---|---|---|
| **F1** | `menu_key` di routes tidak tervalidasi (`as MenuKey`) | `src/types/router.d.ts` menambah `RouteMeta.menu_key?: MenuKey`. Semua asersi di routes dihapus, jadi typo key kini gagal saat `vue-tsc` | ✅ |
| **F2** | Halaman mustahiq dibatasi `max-w-*xl mx-auto` | 4 view form/detail diubah ke grid responsif dan batas lebarnya dilepas | ✅ |
| **F3** | 40 inline `style=` | Diganti `class="min-w-[…]"` dan utilitas Tailwind | ✅ |
| **F4** | `<script setup>` tanpa `lang="ts"` | False positive: `CrudLayout` hanya berisi template. `DonorDetailView.vue` (file kosong) dihapus | ✅ |
| **F5** | Format tanggal inline di header | Helper `dmyShort()` di `shared/utils/date.ts` | ✅ |
| **D1** | Warna terpecah (zinc/slate/gray mentah) | Token baru + codemod `scripts/codemod-visual-tokens.mjs`; 615 varian `dark:` ditambahkan pada warna tint | ✅ |
| **D2** | Identitas brand tidak konsisten | `theme-color` → `#1B4F72`, palet ganda di skill dihapus, chart memakai `useChartTheme()` (ikut tema) | ✅ |
| **D3** | Skala tipografi tak terkendali | `text-[Npx]` 328 → 0 (diganti `text-2xs`/`text-xs`); font Inter; gaya `h1` dari 7 → 1 | ✅ |
| **D4** | Struktur halaman tidak seragam | Judul halaman diseragamkan; `max-w-screen-xl` di `App.vue` dilepas (lebar konten di 1080p naik dari ±1280 → ±1510px) | ✅ |
| **D5** | Primitif form dilewati | `Select.vue` baru; `Input.vue` dibuat generik dan bertipe; semua kontrol setinggi `h-9` | ✅ |
| **D6** | Aksesibilitas minim | Di ±72 file: `aria-label` pada tombol ikon-saja, `role="dialog"` + `aria-labelledby` pada modal, live region pada toast, baris tabel bisa difokus keyboard | ✅ |
| **D7** | View terlalu besar | 6 view dipecah, dan 2 pasang view kembar digabung (§3) | ✅ |

---

## 3. Optimasi struktur kode (D7)

| View | Sebelum → sesudah (baris) | Hasil ekstraksi |
|---|---|---|
| `GeneralTransactionCreateView` | 1.121 → 336 | `finance/components/general-transaction/`: drawer item + panel GL / Kas-Bank / Penghimpunan / Penyaluran + `useAccountLookup` |
| `UsersView` | 794 → 228 | `appadmin/components/users/`: modal form, limit, status, password, force-logout, tabel |
| `BranchesView` | 701 → 270 | `appadmin/components/branches/`: modal form + status |
| Realisasi Rutin / Non Rutin | 788 + 788 → wrapper ±12 baris | Digabung ke `distribution/components/realization/RealizationPage` |
| Memo Realisasi Rutin / Non Rutin | → wrapper ±12 baris | Digabung ke `distribution/components/realization-memo/MemoPage` |
| `MonitoringVisitView` | 1.002 → 281 | `distribution/components/monitoring/` |
| `RealizationReturnView` | 963 → 216 | `distribution/components/realization-return/` |

Penggabungan realisasi/memo saja menghapus ±1.100 baris duplikat bersih. View Program Rutin/Non Rutin **sengaja tidak digabung**, karena logikanya memang berbeda: validasi, field payload `date_end`, dan kolom tabel.

---

## 4. Bug yang ditemukan dan diperbaiki

| Bug | Dampak | Perbaikan |
|---|---|---|
| `Modal` tidak mendukung `v-model:open` / `title` / `size` | **5 halaman distribusi tidak bisa dipakai**: Realisasi Rutin/Non Rutin, Memo Rutin/Non Rutin, dan Pengembalian Realisasi. Di kelimanya, modal kosong selalu tampil dan menutupi halaman | `Modal.vue` (zakat + wakaf) kini mendukung pola tersebut dan tetap kompatibel dengan pola `v-if` lama |
| Kelas token tak terdefinisi | `text-muted-foreground` (±500 pemakaian), `ring-ring`, dan `border-input` tidak menghasilkan CSS. `bg-muted` memakai warna teks sebagai latar, sehingga hover tombol ikon menjadi abu tua | Alias ditambahkan di `@theme` (`styles.css` kedua portal) |
| Pengembalian Realisasi, mode **Lihat** | Form tampil kosong atau berisi data baris sebelumnya | Form kini diisi dari detail untuk mode `view` |
| Border tanpa warna | Border default memakai `currentColor` (hampir hitam di light, putih di dark) di ±150 tempat | `border-color: var(--color-border)` di `@layer base` |
| Palet chart | Variabel `@theme` yang tidak dipakai ikut terbuang saat build, sehingga seri chart 2–8 tampil hitam | Palet `--color-chart-*` dipindah ke `:root` |
| `DateField` + `class="w-full"` | Field tidak melebar dan ikon kalender mengambang | Input internal diberi `grow` |

---

## 5. Metode verifikasi

- **Type check**: `vue-tsc --noEmit` lulus di zakat dan wakaf setelah setiap merge.
- **Codemod guard**: `node scripts/codemod-visual-tokens.mjs --check` menghasilkan `0 file`.
- **Visual**: screenshot 1920×1080 light + dark, sebelum dan sesudah, untuk dashboard, transaksi umum, penyaluran, jurnal harian, COA, kas kecil, mustahiq, dan proposal. Tidak ada console error.
- **Paritas perilaku D7**: Playwright dijalankan pada versi lama (`dev` sebelum refactor) dan versi baru dengan data/mock yang sama. Teks dialog, nilai field, tombol, dan request tulis dibandingkan. Semua request tulis dicegat, jadi **tidak ada data yang sampai ke DB**.

| Area | Skenario | Hasil |
|---|---|---|
| Transaksi umum | Create GL + Kas/Bank, alur edit | Payload `POST` identik |
| Appadmin (mock API + menu) | 18 dialog | Identik, termasuk 18 request tulis |
| Realisasi / memo (data nyata, user HADI) | 20 + 16 | Identik |
| Monitoring / pengembalian (fixture) | 16 | Identik |

---

## 6. Metrik sebelum dan sesudah (portal zakat)

| Metrik | Baseline 2026-12-04 | Sekarang | Catatan |
|---|---|---|---|
| `as MenuKey` di `routes.ts` | 133 | **0** | Masih ada 9 di view untuk cek `hasMenu(...)` (di luar cakupan F1, lihat §8) |
| Inline `style=` | 40 | **0** | |
| Kelas `zinc-*` mentah | 755 | **1** | |
| Kelas `slate/gray-*` mentah | 1.021 | **51** | Sisanya sengaja: elemen yang selalu gelap (pita judul form, tooltip) |
| File campur palet | 41 | **0** | |
| `text-[Npx]` arbitrer | 328 | **0** | |
| Gaya `h1` | 7 | **1** | |
| `<input>` mentah / `<Input>` | 310 / 20 | **39 / 189** | Sisa `<input>` = checkbox / file |
| `<select>` mentah | 86 | **8** | 5 di dalam komponen shared; 3 di view (§8) |
| `aria-*` / `role=` | 15 | **388** | |
| `focus-visible` | 21 | **101** | |

Jumlah file `.vue` naik dari 176 → 237, karena ekstraksi komponen D7 dan fitur penghimpunan baru dari sesi lain.

---

## 7. Aset yang ditambahkan untuk menjaga konsistensi

| Aset | Fungsi |
|---|---|
| `scripts/codemod-visual-tokens.mjs` | Codemod idempoten untuk mengubah warna mentah → token. `--check` dipakai untuk review/CI |
| `src/types/router.d.ts` | Typing `RouteMeta` (`menu_key`, `domain`, `title`) |
| `shared/components/Select.vue` | Primitif select (baru) |
| `shared/components/Input.vue` | Generik, dengan modifier `.number` / `.trim` bertipe |
| `shared/components/Modal.vue` | Mendukung `v-model:open`, prop `title` dan `size` (`sm`–`3xl`), body scroll, a11y |
| `shared/composables/useChartTheme.ts` | Palet chart yang mengikuti tema light/dark |
| `shared/utils/date.ts` → `dmyShort()` | Format tanggal header |
| Token `styles.css` | `text-secondary/subtle`, `bg-surface-muted`, `border-border-strong`, `text-2xs`, `--color-chart-1..8`, alias `muted-foreground` / `ring` / `input` / `bg-muted` |
| Font Inter (woff2 latin, 48 KB, OFL) | Self-host, tanpa CDN |
| Skill `vue-primevue-zakat-ui` | Rule #14 (token, dark mode, tipografi, cek codemod), contoh §13 diperbarui, dokumentasi 2 pola `Modal` + alias token |

Semua aset di atas, kecuali komponen D7, juga diport ke **portal wakaf**. Warna aksen wakaf `#65a30d` dipertahankan.

---

## 8. Sisa dan rekomendasi tindak lanjut

**Sisa kecil (bukan temuan audit asli):**
- **9 `as MenuKey` di view.** Ada di `AppSidebar`, `BranchesView`, `FundTransferListView`, `CashAdvanceListView`, `CashAdvanceLPJListView`, dan `UploadZisRoutineListView`. Asersi ini membuat typo key di pengecekan `hasMenu()` tidak tertangkap. **Rekomendasi**: ubah parameter `hasMenu` agar bertipe `MenuKey`, lalu hapus asersinya.
- **3 `<select>` mentah di view.** Ada di `fundraising/views/reports/DonorDataReportPage.vue`, `MarketerDataReportPage.vue` (keduanya file baru dari sesi lain), dan `GlPanel.vue`. Ganti ke `Select.vue` saat file tersebut disentuh.
- **View 600–770 baris lain** (`DonationConfirmPage`, `BankListView`, `ProposalListView`, …) tidak termasuk temuan audit. Sebaiknya dipecah saat file tersebut dikerjakan.
- **D7 tidak diport ke wakaf.** View tersebut tidak ada di wakaf, dan `Users`/`Branches` wakaf sudah menyimpang jauh dari zakat.
- **Bsz** belum diuji di browser, karena user dev tidak punya akses menunya. Lulus `vue-tsc`.

**Backend (di luar cakupan FE, sudah ada sebelum audit):**
- `GET /api/distribution/program/lookup` belum ada di BFF, sehingga `LaporanMustahiqListView` mendapat 404.
- `GET /api/coa/accounts` di wakaf 404.

**Pencegahan (disarankan):**
- Jalankan `node scripts/codemod-visual-tokens.mjs --check` di CI atau pre-merge. Branch yang dibuat sebelum codemod perlu menjalankan codemod (idempoten) sebelum merge. Contohnya sudah terjadi: tiga file fundraising baru perlu diperbaiki.
- Tambahkan skrip metrik §6 ke `testing/` agar gagal bila angkanya naik lagi.

---

## 9. Riwayat merge ke `dev`

| Putaran | Merge | Isi |
|---|---|---|
| 1 | `4262115` | Konsistensi visual: token, codemod, tipografi, Inter, dark mode, F3, D2 |
| 2 | `5dc1d9f` | F1 typing router, F4, F5 |
| 2 | `1267ec7` | F2 grid mustahiq |
| 2 | `40f6430` | D6 aksesibilitas |
| 2 | `424b410`, `255a7d7` | Port wakaf + integrasi (palet chart di `:root`) |
| 2 | `feaf372`, `dc9aaa1` | D5 primitif (finance, modul lain) + `DateField` |
| 3 | `3276b46` | Sisa kontrol mentah (mustahiq `v-model`, Bsz) |
| 3 | `96ba99d` | D7 transaksi umum |
| 3 | `44ff29c` | D7 appadmin |
| 3 | `50ea4fa` | Bug `Modal` + alias token |
| 3 | `cacc359` | D7 realisasi/memo (gabung) |
| 3 | `d4169e7` | D7 monitoring/pengembalian + bug mode Lihat |
| 3 | `1767943` | Dokumentasi audit §8 + skill |
