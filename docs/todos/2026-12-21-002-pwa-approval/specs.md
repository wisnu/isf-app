# Specs — PWA Gelombang 1: Installable (#18) + App Shell HP (#32)

**Portal:** Zakat dulu (`apps_zakat/web-vue`), mirror Wakaf setelah stabil
**Layer:** web-vue + `nginx.conf` saja — tanpa bff-api, api-python, DB, menu/seed
**Analisis:** [README.md](README.md) · **Issue:** #18, #32 (induk #17)

## Tujuan

1. Portal bisa di-install (Android/desktop Chrome, iOS Add to Home Screen), membuka standalone,
   dan selalu menjalankan versi terbaru setelah deploy.
2. Di layar `< lg` (1024px) konten memakai lebar penuh; seluruh menu tetap terjangkau lewat drawer;
   navigasi bawah untuk menu yang dioptimalkan HP. Tampilan `≥ lg` **tidak berubah**.

## Non-goal

- Push notification (#20), approval mobile (#19), dashboard mobile (#33), passkey (#21)
- Redesign halaman input/upload/master/laporan
- Mode offline untuk data apa pun

## Invariant keamanan (wajib, diverifikasi di test)

- I1: Tidak ada response `/api/*` di Cache Storage. Workbox **tanpa** `runtimeCaching` untuk `/api`.
- I2: `navigateFallbackDenylist: [/^\/api\//]` — service worker tidak pernah melayani `/api` dari cache.
- I3: Tidak ada Background Sync / replay request.
- I4: RBAC tidak berubah: item navigasi bawah memakai `auth.hasMenu()` + `v-if`.

## A. Installable (#18)

### A1. Dependency
- `vite-plugin-pwa` (devDependency, kompatibel Vite 5) + `workbox-window` (peer).
- `@vite-pwa/assets-generator` (devDependency) untuk generate ikon sekali; hasil PNG di-commit.

### A2. `vite.config.ts`
- Baca `VITE_PORTAL_DOMAIN` via `loadEnv` (default `zakat`) → manifest per portal:

| Field | Zakat | Wakaf |
|---|---|---|
| `name` | Portal Zakat · isf-app | Portal Wakaf · isf-app |
| `short_name` | ISF Zakat | ISF Wakaf |
| `id` / `start_url` / `scope` | `/` | `/` |
| `display` | `standalone` | `standalone` |
| `theme_color` | `#1B4F72` | `#1B4F72` |
| `background_color` | `#FFFFFF` | `#FFFFFF` |
| `lang` | `id` | `id` |

- `registerType: 'prompt'`, `injectRegister: false` (registrasi manual dari komponen).
- `workbox`: `globPatterns: ['**/*.{js,css,html,svg,png,woff2}']`, `navigateFallback: 'index.html'`,
  `navigateFallbackDenylist: [/^\/api\//]`, `cleanupOutdatedCaches: true`,
  `maximumFileSizeToCacheInBytes` dinaikkan secukupnya bila ada chunk > 2 MiB (catat ukuran di plan).
- `devOptions.enabled: false` — dev server (`npm run dev`) tidak memasang SW. Verifikasi lewat build + preview.

### A3. Ikon & `index.html`
- Sumber: `public/pwa-icon-source.svg` — logo `favicon.svg` (512×373, tidak persegi) ditaruh di kanvas
  persegi dengan padding, latar putih.
- Output: `pwa-64x64.png`, `pwa-192x192.png`, `pwa-512x512.png`, `maskable-icon-512x512.png`,
  `apple-touch-icon-180x180.png`.
- `index.html`: `<link rel="apple-touch-icon">`, `<meta name="apple-mobile-web-app-capable" content="yes">`,
  `<meta name="apple-mobile-web-app-title">`, viewport + `viewport-fit=cover` (safe area iOS).

### A4. Prompt update — `shared/components/PwaUpdatePrompt.vue`
- `useRegisterSW` dari `virtual:pwa-register/vue`; tipe `vite-plugin-pwa/vue` di `src/env.d.ts` / tsconfig.
- `needRefresh` → kartu kecil tetap (kanan bawah desktop; di atas navigasi bawah di HP):
  "Versi baru tersedia" + tombol **Muat ulang** (`updateServiceWorker(true)`) + **Nanti**.
- Cek update berkala tiap 60 menit (`registration.update()`) agar tab yang lama terbuka ikut terdeteksi.
- Dipasang sekali di `App.vue`. Tanpa `console.log`.

### A5. Indikator offline — `shared/composables/useOnline.ts` + banner di `App.vue`
- `navigator.onLine` + event `online`/`offline`.
- Banner tipis di bawah header: "Tidak ada koneksi — data dan aksi memerlukan internet." (role="status").

### A6. `nginx.conf` (image produksi)
- `index.html`, `sw.js`, `registerSW.js`, `manifest.webmanifest`, `workbox-*.js`: `Cache-Control: no-cache`.
- `/assets/` (nama ber-hash): `Cache-Control: public, max-age=31536000, immutable`.
- `manifest.webmanifest` disajikan `application/manifest+json`.
- Header keamanan existing dipertahankan (perhatikan `add_header` di dalam `location` menimpa header level server → ulangi).

## B. App Shell HP (#32)

### B1. Breakpoint — `shared/composables/useBreakpoint.ts`
- `isDesktop = matchMedia('(min-width: 1024px)')` reaktif, listener dilepas di unmount/scope dispose.

### B2. `sidebar.store.ts`
- Tambah `mobileOpen` (tidak di-persist) + `openMobile()`, `closeMobile()`.
- `collapsed` (localStorage) **hanya** dipakai di desktop.

### B3. `App.vue`
- `isDesktop`: struktur sekarang persis (rail + sidebar berdampingan).
- `!isDesktop`: rail + sidebar dirender di dalam drawer kiri (reka-ui `DialogRoot` / `DialogPortal` /
  `DialogOverlay` / `DialogContent` — focus trap, Esc, klik backdrop menutup); `aria-label="Menu navigasi"`.
- Drawer tertutup otomatis saat route berubah.
- `<main>`: di HP tambah padding bawah setinggi navigasi bawah + `env(safe-area-inset-bottom)`.

### B4. `AppSidebar.vue` / `AppDomainRail.vue`
- Di dalam drawer sidebar selalu lebar penuh (abaikan `collapsed`) — prop `forceExpanded` atau dari store.
- `AppDomainRail.handleDomainClick`: di HP tidak toggle `collapsed`.

### B5. `AppHeader.vue`
- Tombol hamburger: desktop → `sidebar.toggle()` (seperti sekarang); HP → `sidebar.openMobile()`.
  `aria-expanded` sesuai state.

### B6. `layouts/AppBottomNav.vue` (hanya `!isDesktop`)

| Item | Ikon (Lucide) | Target | Syarat tampil |
|---|---|---|---|
| Beranda | `LayoutDashboard` | dashboard pertama yang dimiliki user: `dashboard.overview` → `dashboard.consolidated` → `dashboard.finance` → `dashboard.distribution` → `dashboard.collection` (named route) | ada salah satu menu dashboard |
| Otorisasi | `ShieldCheck` | route `finance-monitoring-authorization` | `hasMenu('finance.monitoring.authorization')` |
| Menu | `Menu` | `sidebar.openMobile()` | selalu |
| Profil | `UserRound` | halaman profil/password existing | selalu |

- Menu key diambil dari `MENU_KEYS` (tidak di-hardcode). Item aktif ditandai `aria-current="page"`.
- Tinggi ≥ 56px, target sentuh ≥ 44px, `pb-[env(safe-area-inset-bottom)]`.
- Notifikasi **tidak** dimasukkan dulu (store masih DUMMY) — ditambahkan di #20.

## Kriteria Selesai

- `vue-tsc --noEmit` dan `vite build` lulus (exit code asli).
- Lighthouse/Chrome DevTools: manifest valid, installable; SW aktif pada build preview.
- Cache Storage hanya berisi aset statis (I1); request `/api` tidak melewati cache (I2).
- Build baru → prompt "Versi baru tersedia" muncul, Muat ulang memuat versi baru.
- 375×812: konten selebar layar, drawer buka/tutup (hamburger, Menu, Esc, backdrop, ganti route),
  navigasi bawah sesuai role (HADI tanpa Otorisasi bila tidak punya menu; RAIS/ADM sesuai).
- 1280×800: tampilan identik dengan sebelum perubahan (screenshot pembanding).
- Skenario Playwright baru di `testing/ui-e2e/` (read-only, tag `pwa`, `mobile`).
