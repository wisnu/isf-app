# Analisis: Audit Pola & Desain Frontend `web-vue` (Portal Zakat)
**Dibuat**: 2026-12-04
**Cakupan**: `apps_zakat/web-vue/src` — 176 file `.vue` (±46.5k baris). Portal wakaf **belum** diaudit (kemungkinan pola serupa).
**Acuan**: skill `vue-primevue-zakat-ui` (aturan proyek, prioritas utama), `CLAUDE.md` §Non-Negotiable Rules,
dan prinsip *frontend-design* (tipografi, sistem warna/tema, komposisi, detail visual, aksesibilitas).
**Metode**: pemindaian statis (`grep`/`find`) + baca file terpilih + uji `tsc` untuk asersi `MenuKey`.
Belum ada verifikasi visual (screenshot) — temuan kontras/spasi perlu dikonfirmasi di browser.
**Status**: D1, D2, D3 (sebagian), D4 (judul), F3, F5-header selesai di branch `feat/fe-visual-consistency` — lihat §6. F1, F2, F4, D5–D7 belum.

## Ringkasan

Arsitektur dan aturan keras proyek **sudah dipatuhi dengan baik** (paginasi, HTTP layer, laporan tanpa auto-load,
TypeScript, async feedback). Utang terbesar ada di **lapisan desain visual**: sistem warna terpecah, skala tipografi
tidak terkendali, struktur halaman dan pemakaian primitif tidak seragam, dan aksesibilitas minim.
Satu temuan non-visual penting: **typo `menu_key` di routes tidak tertangkap TypeScript** (F1).

---

## 1. Yang sudah benar

| Aturan | Hasil |
|---|---|
| Tanpa `:paginator` DataTable; paginasi di atas | 0 pelanggaran; 66 view memakai `TablePagination` |
| HTTP hanya via `shared/api/client.ts` | 0 `fetch(` mentah, tanpa Axios |
| Tanpa `alert()` / `confirm()` / `console.log` di komponen | 0 |
| Tanpa Options API / `defineComponent` / PrimeIcons / `v-html` | 0 |
| Laporan tidak memuat data saat mount (rule #7) | Lulus — 20 `onMounted` di view laporan hanya memuat opsi filter (cabang, akun, program, mustahiq) |
| Input tanggal via `DateField.vue` | Lulus — satu-satunya `type="date"` ada di dalam `DateField.vue` |
| Async feedback (toast) | 83 view memakai `useToast` |
| State loading | 37 view punya skeleton/`animate-pulse`, 17 spinner |
| Angka rata kanan + `tabular-nums` | 313 pemakaian `tabular-nums` |
| Transaksi pakai `<table>` native, DataTable hanya laporan | 86 file `<table>`, 4 file `<DataTable>` — sesuai skill |

---

## 2. Temuan — pelanggaran aturan proyek

### F1 — `menu_key` di routes tidak tervalidasi TypeScript (PRIORITAS TINGGI)
- **133** `meta.menu_key` di `modules/*/routes.ts` ditulis sebagai `'...' as MenuKey`
  (finance 79, distribution 29, fundraising 12, generalaffair 9, appadmin 4).
- `as` adalah **asersi**, bukan pengecekan: uji `tsc --strict` membuktikan `'typo.key' as MenuKey` **lolos tanpa error**.
  Typo menu key → route tidak bisa diakses siapa pun (guard `app/router/guards.ts:26` membandingkan ke `auth.menus`)
  tanpa peringatan saat build.
- Rule #8 ("never hardcode menu key strings outside the registry") juga tidak terpenuhi secara harfiah.
- **Perbaikan**: ganti `as MenuKey` → `satisfies MenuKey`, atau augmentasi `RouteMeta` di `env.d.ts`:
  ```ts
  declare module 'vue-router' { interface RouteMeta { menu_key?: MenuKey } }
  ```
  lalu hapus semua `as MenuKey`. `vue-tsc --noEmit` akan menandai key yang tidak ada di `MENU_KEYS`.
- **Kriteria selesai**: 0 `as MenuKey` di `routes.ts`; `vue-tsc` lulus; menyisipkan typo sengaja → `vue-tsc` gagal.

### F2 — Halaman dibatasi `max-w-*xl mx-auto` (rule #12 skill)
- `modules/distribution/views/mustahiq/MustahiqPersonalFormView.vue:200`
- `modules/distribution/views/mustahiq/MustahiqCorporateFormView.vue:191,195`
- `modules/distribution/views/mustahiq/MustahiqPersonalDetailView.vue:109`
- `modules/distribution/views/mustahiq/MustahiqCorporateDetailView.vue:63`
- Tambahan: 2 wrapper `space-y-4 max-w-4xl`.
- **Perbaikan**: pakai wrapper penuh + grid `grid-cols-1 md:grid-cols-2 xl:grid-cols-3`.

### F3 — Inline `style="..."` (40 kemunculan)
- Terbanyak: `finance/views/inquiry/receivable/ReceivableInquiryView.vue` (10),
  `finance/views/inquiry/cash-advance/CashAdvanceInquiryView.vue` (10), `finance/views/reports/ReportCashDailyView.vue` (8),
  `distribution/views/realization-return/RealizationReturnView.vue` (8), `layouts/AppDomainRail.vue` (2), `layouts/AppLogo.vue`.
- Mayoritas `<Column style="width: …">` → ganti `class="min-w-[…px]"`; `object-fit: contain` → `object-contain`.

### F4 — `<script setup>` tanpa `lang="ts"`
- `modules/fundraising/views/DonorDetailView.vue`, `shared/components/CrudLayout.vue`.

### F5 — Format tanggal inline
- `layouts/AppHeader.vue:62` memakai `toLocaleDateString('id-ID', …)` (format `04 Des 2026`) — tidak lewat `shared/utils/date.ts`.
  Jika format panjang memang diinginkan untuk header, tambahkan helper di `date.ts` (mis. `dmyLong()`).

---

## 3. Temuan — desain visual (prinsip frontend-design)

### D1 — Sistem warna terpecah (dampak terbesar)
- Token tema (`text-muted`, `border-border`, `bg-surface`, `text-foreground`, …) dipakai **2.732×**, tetapi juga ada
  **755** kelas `zinc-*` mentah dan **1.021** kelas `slate-*`/`gray-*` mentah. **41 file** mencampur zinc dengan slate/gray.
- Akibat: abu-abu bergeser antar halaman; dark mode hanya bekerja bila developer ingat menambah `dark:` (504 varian).
- File dengan warna mentah terbanyak: `GeneralTransactionCreateView` (126), `FundCollectionCreateView` (87),
  `FundDistributionCreateView` (85), `RealizationReturnView` (77), `GeneralTransactionListView` (72), `AmilExpenseCreateView` (71).
- **20 file `bg-white` tanpa satu pun `dark:`** → kotak putih terang di dark mode, termasuk seluruh chrome navigasi:
  `layouts/{AppHeader,AppSidebar,AppDomainRail,UserMenu,UserAvatar,NotificationBell,SystemDate}.vue`,
  `shared/components/{Button,Toast}.vue`, `finance/components/authorization/SubmissionDetailDrawer.vue`,
  `finance/components/finance/TransactionDeleteDialog.vue`, `appadmin/views/{users/UsersView,roles/RolesView}.vue`,
  `distribution/views/realization/{Regular,NonRegular}RealizationView.vue`,
  `distribution/views/realization-memo/{Regular,NonRegular}MemoView.vue`, `fundraising/views/bsz/Bsz{Form,List,Print}Page.vue`.
  (Perlu dicek apakah dark mode memang didukung untuk layout; jika tidak, putuskan dan dokumentasikan.)
- **Perbaikan**: petakan zinc/slate/gray → token (`bg-white` → `bg-surface`, `text-zinc-500` → `text-muted`,
  `border-zinc-200` → `border-border`); tambah token jika kurang (mis. `--color-surface-muted`, `--color-subtle`).
  Token di `.dark` sudah ada, jadi dark mode ikut beres.

### D2 — Identitas brand tidak konsisten
- `index.html`: `<meta name="theme-color" content="#65a30d">` (hijau lime) ≠ primary navy `#1B4F72`.
- Skill `vue-primevue-zakat-ui` memuat **dua palet berbeda**: §Brand Color Tokens (`accent #0f766e`, `destructive #b91c1c`)
  vs §Brand Color Reference (`accent #1ABC9C`, `danger #E74C3C`, `warning #F39C12`). `styles.css` mengikuti yang pertama.
- Widget chart memakai hex hardcode: `finance/components/widgets/TrendChartWidget.vue:51,62` (`#1976d2` bukan warna brand),
  `AsnafDonutWidget.vue:29-36` (8 warna).
- **Perbaikan**: samakan `theme-color` ke primary; hapus §Brand Color Reference dari skill (atau selaraskan);
  buat `shared/utils/charts.ts` membaca palet dari CSS variable (`getComputedStyle`) agar chart ikut tema.

### D3 — Skala tipografi tidak terkendali
- **328** ukuran arbitrer: `text-[10px]` ×191, `text-[11px]` ×113, `text-[12px]` ×11, `text-[9px]` ×10, `text-[8px]` ×2, `text-[17px]` ×1.
- Terbanyak: `PettyCashListView` (24), `UsersView` (14), `TransactionHistoryListView` (11), `CoaListView` (10).
- Skill §13 sendiri menstandarkan tabel `text-[11px]` + header `text-[10px]` — terlalu kecil untuk layar kerja 1080p
  dengan data padat (angka nominal). 8–9px praktis tidak terbaca.
- `h1` punya **7 gaya** (`text-2xl font-bold tracking-tight` ×37, `text-lg font-semibold` ×6, …); varian menyimpang di
  `RoleMenuView.vue:308`, `MonitoringVisitView.vue:466`, `BszPrintPage.vue:98`, `GeneralTransactionListView.vue:185`.
- Font hanya `system-ui` → render berbeda antar OS (Windows Segoe vs Linux), angka tabel tidak seragam.
- **Perbaikan**: definisikan skala di `@theme` (mis. `--text-table: 12px`, `--text-table-head: 11px`, `--text-caption`),
  ganti `text-[Npx]`; pertimbangkan satu font dengan *tabular figures* yang baik (Inter / IBM Plex Sans, self-host via `@fontsource`);
  standarkan judul lewat `PageHeader.vue`. Revisi skill §13 setelah disepakati.

### D4 — Struktur halaman tidak seragam
- 8 varian wrapper halaman: `space-y-4` ×67, `p-3 sm:p-4 space-y-3` ×20, `space-y-0` ×6, `p-4 sm:p-6 space-y-4` ×6,
  `space-y-6` ×5, `p-6` ×3, … — padahal skill menetapkan `p-4 sm:p-6 space-y-4`.
- Hanya **51** view memakai `PageHeader`; sisanya header ad-hoc.
- `Card` dipakai 19 file vs 19 kemunculan kartu ad-hoc `rounded border bg-white`.
- **Perbaikan**: tentukan siapa yang memberi padding (layout vs view) lalu satukan; wajibkan `PageHeader`.

### D5 — Primitif sering dilewati
- `<input>` mentah **310** vs `<Input>` **20**; `<button>` mentah **281** vs `<Button>` **365**; `<select>` mentah **86**
  (terbanyak `IndividualDonorFormView` 7, `GeneralTransactionCreateView` 6).
- Akibat: focus ring, tinggi kontrol, state disabled, dan dark mode diulang manual dan berbeda-beda.
- **Perbaikan**: migrasi bertahap saat file disentuh; dropdown panjang → `SearchSelect.vue`, pendek → buat `Select.vue`
  di `shared/components/` (belum ada).

### D6 — Aksesibilitas minim
- Hanya **15** atribut `aria-*`/`role` di 176 file; `focus-visible` 21× (vs `focus:ring` 778× — ring juga muncul saat klik mouse).
- Tombol ikon-saja (Lucide) umumnya tanpa `aria-label`; tooltip `title=` tidak terbaca keyboard/screen reader.
- **Perbaikan**: `aria-label` wajib di tombol ikon-saja (tambahkan ke `Button.vue` sebagai prop / lint rule);
  ganti `focus:ring` → `focus-visible:ring` di primitif.

### D7 — View terlalu besar
- `GeneralTransactionCreateView.vue` 1.124 baris, `MonitoringVisitView.vue` 1.010, `RealizationReturnView.vue` 962,
  `UsersView.vue` 792, `{Regular,NonRegular}RealizationView.vue` 786, `BranchesView.vue` 712.
- **Perbaikan**: ekstrak form section, tabel detail, dan dialog ke komponen modul; memudahkan konsistensi D1–D5.

---

## 4. Rencana perbaikan (urutan disarankan)

### Tahap 1 — Cepat & berisiko rendah
- [ ] **F1** `RouteMeta.menu_key: MenuKey` + hapus `as MenuKey` (133). Commit `[FE-AUDIT] fix(router): ...`
- [ ] **F4** tambah `lang="ts"` (2 file)
- [ ] **F5** helper tanggal header di `date.ts`
- [ ] **D2** `theme-color` → `#1B4F72`; selaraskan palet di skill
- [ ] **F2** hapus `max-w-*xl mx-auto` di 5 view mustahiq
- [ ] **F3** inline style → kelas Tailwind (40)

### Tahap 2 — Fondasi desain (butuh keputusan)
- [ ] Putuskan: dark mode didukung penuh atau tidak (menentukan cakupan D1)
- [ ] Putuskan skala tipografi + font (D3), revisi skill §13
- [ ] Tambah token yang kurang di `styles.css` (D1)
- [ ] Palet chart dari CSS variable (D2)

### Tahap 3 — Migrasi bertahap (per modul, saat file disentuh)
- [ ] D1 warna mentah → token, mulai dari `layouts/` + `shared/components/` lalu 10 file terbanyak
- [ ] D3 `text-[Npx]` → token skala
- [ ] D4 wrapper + `PageHeader` seragam
- [ ] D5 `<input>/<select>` → primitif; buat `Select.vue`
- [ ] D6 `aria-label` + `focus-visible`
- [ ] D7 pecah view >700 baris

### Tahap 4 — Pencegahan
- [ ] Lint rule / script `testing/` yang menghitung metrik §5 dan gagal bila naik (warna mentah, `text-[Npx]`, `style=`, `as MenuKey`)
- [ ] Ulangi audit untuk `apps_wakaf/web-vue`

---

## 5. Metrik baseline (2026-12-04, portal zakat)

| Metrik | Nilai | Target |
|---|---|---|
| `menu_key: '…' as MenuKey` di routes | 133 | 0 |
| Inline `style=` | 40 | 0 |
| `max-w-*xl mx-auto` di view | 5 | 0 |
| `<script setup>` tanpa `lang="ts"` | 2 | 0 |
| Kelas `zinc-*` mentah | 755 | ↓ |
| Kelas `slate/gray-*` mentah | 1.021 | ↓ |
| File campur zinc + slate/gray | 41 | 0 |
| File `bg-white` tanpa `dark:` | 20 | 0 (jika dark mode didukung) |
| `text-[Npx]` arbitrer | 328 | ↓ |
| Gaya `h1` berbeda | 7 | 1 |
| `<input>` mentah / `<Input>` | 310 / 20 | ↓ / ↑ |
| `<select>` mentah | 86 | ↓ |
| `aria-*` / `role=` | 15 | ↑ |

Perintah pengukuran (jalankan dari `apps_zakat/web-vue/src`):

```bash
grep -rnE "as MenuKey" --include=routes.ts . | wc -l
grep -rnE '\sstyle="' --include=*.vue . | wc -l
grep -rnoE '(text|bg|border)-zinc-[0-9]+' --include=*.vue . | wc -l
grep -rnoE '(text|bg|border)-(slate|gray|neutral|stone)-[0-9]+' --include=*.vue . | wc -l
grep -rnoE 'text-\[[0-9]+px\]' --include=*.vue . | wc -l
grep -rnoE 'aria-[a-z]+|role="' --include=*.vue . | wc -l
```

Verifikasi setelah perubahan: `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit` + cek visual light/dark di
`https://isf-zakat.ekyqmp.easypanel.host/` (skill `run-isf-app`).

---

## 6. Progres — konsistensi visual (branch `feat/fe-visual-consistency`, 2026-12-04)

**Keputusan user**: dark mode didukung penuh · tabel 12px / header 11px · font Inter self-host · portal zakat dulu.

| Item | Hasil |
|---|---|
| Token tema baru (`styles.css`) | `text-secondary`, `text-subtle`, `bg-surface-muted`, `border-border-strong`, `text-2xs` (11px), `--color-chart-1..8`; `--color-background` = `#eef0f5` (warna latar yang memang tampil) |
| `border` tanpa warna | default `border-color: var(--color-border)` di `@layer base` — sebelumnya `currentColor` (hampir hitam / putih di dark) di ±150 tempat |
| **D1** warna netral mentah | codemod `scripts/codemod-visual-tokens.mjs` (idempoten, `--check` untuk CI/review): zinc 755 → 1, slate/gray 1.021 → 51 (sisa = elemen yang sengaja selalu gelap: pita judul form `bg-slate-800`, header RoleMenu, tooltip), file campur palet 41 → 0, `bg-white` → `bg-surface` |
| Tint warna tanpa dark | codemod langkah 2 menambah `dark:` untuk 615 kelas di 97 file (badge, alert, item sidebar aktif) |
| Chrome navigasi | header (inline style rgba + hex) → token + `backdrop-blur`; domain rail diberi scope `dark`; `App.vue` `bg-[#eef0f5]` → `bg-background` |
| Lebar konten | `max-w-screen-xl mx-auto` di `App.vue` dihapus (rule #12) — konten kini memakai ±1510px di 1080p, bukan 1280px |
| **D2** brand | `theme-color` `#65a30d` → `#1B4F72`; palet "Brand Color Reference" ganda dihapus dari skill; chart memakai `useChartTheme()` (ikut tema) |
| **D3** tipografi | `text-[Npx]` 328 → 0 (≤10.5px → `text-2xs`, 11–12.5px → `text-xs`); font Inter (woff2 latin 48 KB, OFL); `h1` 7 gaya → 1 (+ `BszPrintPage` dokumen cetak) |
| **F3** inline style | 40 → 0 (`<Column class="min-w-[…]">`; PrimeVue meneruskan `class` ke sel seperti `style`) |
| Skill | `vue-primevue-zakat-ui` rule #14 baru (token, dark mode, tipografi, cek codemod) + contoh §13 diperbarui; `nuwis-skill-vue-isf` contoh dimigrasi |

**Verifikasi**: `vue-tsc --noEmit` lulus; screenshot 1920×1080 light + dark sebelum/sesudah (dashboard keuangan, transaksi umum list/create,
penyaluran dana, jurnal harian, COA, kas kecil) — tanpa console error; codemod `--check` = 0; output codemod dibandingkan token-per-file
dengan run bersih dari `dev` — selisih hanya edit manual yang disengaja.

**Belum / tindak lanjut**:
- **F2** 4 view mustahiq masih `max-w-*xl mx-auto` — form-nya mayoritas satu kolom; ubah ke grid responsif dulu, baru lepas batasnya.
- Kartu form create kecil (`BankCreateView`, `CashAdvanceCreateView`, …) `max-w-2xl` — dibiarkan (form pendek).
- **D5** `<input>/<select>` mentah → primitif, **D6** aksesibilitas, **D7** pecah view besar, **F1** typing `menu_key`.
- Port ke `apps_wakaf/web-vue`: salin `styles.css` + fonts + `useChartTheme.ts` + script, jalankan codemod, review chrome layout wakaf.
- Branch lain yang menyentuh web-vue setelah merge ini: jalankan `node scripts/codemod-visual-tokens.mjs` (idempoten) sebelum/ sesudah merge.

## 7. Progres putaran 2 — item terbuka (merge ke `dev`, 2026-12-04)

| Item | Hasil | Merge |
|---|---|---|
| **F1** typing `menu_key` | `src/types/router.d.ts` menambah `RouteMeta.menu_key?: MenuKey` (+ `domain`, `title`, …); semua `as MenuKey` di routes/guards/layout dihapus. Typo key kini gagal `vue-tsc` | `5dc1d9f` |
| **F2** view mustahiq | 4 view personal/corporate (form + detail) → grid responsif, batas `max-w-*` dilepas | `1267ec7` |
| **F4** `lang="ts"` | false positive: `CrudLayout` hanya template; `DonorDetailView.vue` file 0 byte → dihapus | `5dc1d9f` |
| **F5** tanggal header | `dmyShort()` di `shared/utils/date.ts` (DD Mmm YYYY, bulan Indonesia) | `5dc1d9f` |
| **D5** primitif form | `Select.vue` baru; `Input.vue` generik (`T extends string \| number \| null \| undefined`, modifier `.number`/`.trim` bertipe); semua kontrol h-9. Finance 58 file; distribution/fundraising/appadmin/generalaffair: `<input` 193 → 33 (sisa checkbox), `<select` 35 → 2 | `feaf372`, `dc9aaa1` |
| **D6** aksesibilitas | ±72 file: `aria-label` tombol ikon-saja + ikon `aria-hidden`, modal `role="dialog"` + `aria-labelledby` (`useId`), live region toast, baris tabel klik-able bisa difokus (`tabindex` + Enter) | `40f6430` |
| `DateField` | input internal `grow` — `class="w-full"` kini benar-benar melebarkan field (sebelumnya ikon kalender mengambang) | `dc9aaa1` |
| Chart | palet `--color-chart-*` dipindah ke `:root` (variabel `@theme` yang tak dipakai utilitas ikut ter-tree-shake → seri 2–8 hitam di light) | `255a7d7` |
| **Port wakaf** | `styles.css` + Inter + `useChartTheme` + codemod + router typing + primitif + a11y; aksen wakaf `#65a30d` dipertahankan | `424b410`, `255a7d7` |

**Verifikasi**: `vue-tsc --noEmit` lulus di zakat dan wakaf; codemod `--check` = 0; screenshot light + dark (HADI) halaman
mustahiq, proposal, laporan daftar mustahiq, form donatur.

**Belum / tindak lanjut**:
- **D7** pecah view besar (`GeneralTransactionCreateView` ±1.124 baris, `MonitoringVisitView`, `RealizationReturnView`,
  `UsersView`, `Regular/NonRegularRealizationView`, `BranchesView`) — refactor berisiko perilaku, perlu dikerjakan per view dengan uji manual.
- Pemakaian `Input` bergaya `:model-value` + `@update:model-value` di 4 view mustahiq bisa disederhanakan ke `v-model`.
- Sisa kontrol mentah yang sengaja dilewati: `BszFormPage`/`BszListPage` (`donorSearch`), select ber-`@change` di
  `RealizationReturnView` dan `BszFormPage`.
- Backend (di luar cakupan FE): `GET /api/distribution/program/lookup` (dipanggil `LaporanMustahiqListView`) belum ada di BFF → 404;
  wakaf `/api/coa/accounts` 404 — keduanya sudah ada sebelum perubahan ini.

## 8. Progres putaran 3 — D7 & sisa (merge ke `dev`, 2026-12-05)

| Item | Hasil | Merge |
|---|---|---|
| **D7** `GeneralTransactionCreateView` | 1.121 → 336 baris; drawer + panel per tipe (GL, Kas/Bank, Penghimpunan, Penyaluran) di `finance/components/general-transaction/` | `96ba99d` |
| **D7** `UsersView` / `BranchesView` | 794 → 228 / 701 → 270; modal form/limit/status/password/force-logout di `appadmin/components/` | `44ff29c` |
| **D7** realisasi & memo distribusi | Rutin/Non Rutin digabung jadi `RealizationPage` / `MemoPage` (view tinggal wrapper ±12 baris); −1.100 baris bersih. Program Rutin/Non Rutin dibiarkan terpisah (validasi, payload `date_end`, kolom berbeda) | `cacc359` |
| **D7** `MonitoringVisitView` / `RealizationReturnView` | 1.002 → 281 / 963 → 216 | `d4169e7` |
| Sisa kontrol mentah | mustahiq `:model-value` → `v-model`; Bsz donor search + select objek zakat → primitif | `3276b46` |
| **Bug** `Modal` | 5 view distribusi memakai `v-model:open/title/size` yang tak dikenal → modal kosong selalu tampil & menutupi halaman. `Modal` kini mendukung pola itu (kompatibel dengan pola `v-if` lama) | `50ea4fa` |
| **Bug** token tak terdefinisi | `text-muted-foreground` (500×), `ring-ring`, `border-input` tak menghasilkan CSS; `bg-muted` memakai warna teks sebagai latar → alias di `@theme` | `50ea4fa` |
| **Bug** Pengembalian Realisasi mode lihat | form tidak diisi (kosong / data baris sebelumnya) → diisi dari detail | `d4169e7` |

**Verifikasi paritas perilaku** (Playwright, versi lama vs baru pada data/mock yang sama, request tulis dicegat — tidak ada yang sampai ke DB):
- Transaksi umum: payload `POST` identik (item GL + Kas/Bank, alur edit).
- Appadmin (mock API + menu): 18 skenario dialog — teks, nilai terisi, tombol, 18 request tulis identik.
- Realisasi/memo (data nyata HADI): 20 + 16 skenario identik; monitoring/pengembalian (fixture): 16 skenario identik.
- `vue-tsc` lulus (zakat + wakaf), codemod `--check` = 0.

**Catatan**: D7 tidak diport ke wakaf — view tersebut tidak ada di wakaf (Users/Branches wakaf sudah menyimpang jauh).
View 600–770 baris lain (`DonationConfirmPage`, `BankListView`, `ProposalListView`, …) tidak termasuk temuan audit; pecah saat disentuh.
