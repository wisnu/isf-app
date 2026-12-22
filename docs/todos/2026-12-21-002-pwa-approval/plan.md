# Plan — PWA Gelombang 1 (#18 + #32), Portal Zakat

Specs: [specs.md](specs.md). Tag commit: `[PWA]`.

## Eksekusi

Dua worker paralel via herdr (`hc`), masing-masing di worktree sendiri dari `dev`:

| Worker | Branch / worktree | Issue | File utama |
|---|---|---|---|
| `pwa-installable` | `feat/pwa-installable` | #18 | `package.json`, `vite.config.ts`, `index.html`, `public/pwa-*`, `nginx.conf`, `PwaUpdatePrompt.vue`, `useOnline.ts` |
| `pwa-mobile-shell` | `feat/pwa-mobile-shell` | #32 | `App.vue`, `sidebar.store.ts`, `AppSidebar.vue`, `AppDomainRail.vue`, `AppHeader.vue`, `AppBottomNav.vue`, `useBreakpoint.ts` |

Titik konflik: `App.vue` (A4/A5 vs B3). Worker #18 hanya menambah 2 baris (komponen prompt + banner);
orkestrator menyelesaikan konflik saat merge.

## Checklist

### #18 Installable
- [x] Tambah `vite-plugin-pwa`, `workbox-window`, `@vite-pwa/assets-generator`; update `package-lock.json`
- [x] `vite.config.ts` manifest per portal + workbox (I1–I3)
- [x] Ikon dari `pwa-icon-source.svg`; meta iOS + `viewport-fit=cover` di `index.html`
- [x] `PwaUpdatePrompt.vue` + cek update 60 menit; tipe `vite-plugin-pwa/vue`
- [x] `useOnline.ts` + banner offline
- [x] `nginx.conf` cache header
- [x] Catat ukuran precache (jumlah file + total KiB) dari output build

### #32 App shell HP
- [x] `useBreakpoint.ts`
- [x] `sidebar.store.ts` `mobileOpen`
- [x] `App.vue` drawer reka-ui di `< lg`
- [x] Sidebar/rail mode drawer; hamburger per breakpoint
- [x] `AppBottomNav.vue` berbasis `MENU_KEYS` + `hasMenu`
- [x] Padding bawah `<main>` + safe area

### Test (orkestrator)
- [x] vue-tsc di worktree: `sudo -n docker run --rm -v <wt>/apps_zakat/web-vue:/app -v <nm-volume>:/app/node_modules:ro -w /app isf-zakat-web-vue:dev npx vue-tsc --noEmit`
      (#18 menambah dependency → node_modules worktree perlu `npm ci` di container sekali pakai, bukan volume dev)
- [x] `npx vite build` + `npx vite preview` di container sekali pakai → cek manifest, SW, Cache Storage
- [x] Playwright `testing/ui-e2e/` skenario `pwa-installable`, `mobile-shell` (viewport 375×812 dan 1280×800)
- [x] Review diff + `/nuwis-security` ringan (I1–I4) — PASS 2026-12-21: 0 HIGH/MEDIUM; catatan LOW: interval PwaUpdatePrompt tanpa cleanup (sudah dirapikan), CSP belum ada (isu lama)

### Integrasi
- [x] Merge kedua branch ke `dev` (perhatikan `App.vue`)
- [x] **Dependency baru di dev container** (`node_modules` = anonymous volume): perlu
      `sudo -n docker exec isf-zakat-web-vue npm install` atau rebuild image `isf-zakat-web-vue:dev` —
      **minta izin user dulu** (mengubah container dev yang sedang dipakai)
- [x] Uji di URL dev eksternal; catatan: dev server Vite tidak memasang SW (`devOptions` off) →
      uji install hanya lewat build/preview atau setelah deploy image nginx
- [x] Update README folder + komentar di #18/#32

### Setelah stabil
- [ ] Mirror ke `apps_wakaf/web-vue` (wakaf tidak punya `nginx.conf` — cek Dockerfile wakaf)
- [ ] Deploy prod mengikuti prosedur manual EasyPanel (terpisah, butuh persetujuan)

## Larangan untuk worker
Jangan sentuh `infra/.env`, jangan push/merge, jangan migrasi DB, jangan restart/exec ke container dev,
jangan ubah backend. Commit format `[PWA] feat(pwa): ...` / `[PWA] feat(mobile-shell): ...`.

## Hasil (2026-12-21)
- Merge ke `dev`; `npm install` di container dev (vite-plugin-pwa 2.0.0). vue-tsc + build lulus (Node 20).
- Precache 348 entri (~3,6 MiB). Lockfile diregenerasi npm 10; `@vite-pwa/assets-generator` tidak jadi dependency (PNG di-commit).
- Playwright di build preview: `mobile-shell`, `pwa-installable`, `login-logout`, `sidebar-navigation` PASS.
  Di dev URL eksternal: `pwa-installable` SKIP (dev server tanpa SW, sesuai desain), lainnya PASS.
- Perbaikan saat integrasi: ketuk menu halaman aktif di drawer kini menutup drawer; `aria-describedby` drawer.
- Belum diverifikasi: prompt "Versi baru tersedia" (butuh dua build berbeda di server nginx), instalasi nyata di Android/iOS.
