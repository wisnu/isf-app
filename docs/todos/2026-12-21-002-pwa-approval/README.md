# PWA untuk Approval (Otorisasi) & Dashboard — Analisis Kelayakan

**Status:** GELOMBANG 1 (#18 installable + #32 app shell HP) , GELOMBANG 2 (#19 Otorisasi di HP, [specs](specs-19-otorisasi-hp.md)) dan GELOMBANG 3 (#33 dashboard di HP, [specs](specs-33-dashboard-hp.md)) di `dev` portal Zakat; prod & Wakaf belum. Berikutnya #20 (Web Push) / #21 (passkey) / mirror Wakaf
**Issue:** induk #17 · fase #18 · #19 · #20 · #21 · app shell HP #32 · dashboard #33
**Tanggal:** 2026-12-21
**Portal:** Zakat dan Wakaf (`apps_{portal}/web-vue`)
**Terkait:** [ADR-0006 auth hardening](../../adr/0006-auth-hardening-fastapi.md), [2026-12-20-001-auth-hardening](../2026-12-20-001-auth-hardening/)

## Pertanyaan

1. Apakah web-vue bisa dijadikan Progressive Web App (PWA) agar approver (supervisor) lebih mudah
   melakukan otorisasi maker-checker dari HP?
2. Apakah PWA juga layak untuk kebutuhan dashboard?
3. Apakah di HP semua menu akan tampil seperti tampilan penuh di PC?

## Kesimpulan

**Bisa, dan secara teknis mudah.** Namun PWA (bisa di-install + app shell) saja tidak membuat approval
jauh lebih mudah. Nilai bisnisnya ada pada:

1. **Tampilan approval yang mobile-friendly** (antrean + detail + tombol Setujui/Tolak).
2. **Push notification** ke approver saat ada submission baru berstatus `PENDING`.
3. **Re-login yang ringan** di perangkat (passkey/MFA, sesi per perangkat) — selaras dengan ADR-0006.

Dashboard: **layak dan hampir gratis** setelah Fase 0 — layout sudah responsif; yang perlu dijaga adalah
kesegaran data dan larangan cache data di service worker (lihat bagian Dashboard).

Menu di HP: PWA **tidak mengubah tampilan** — ia membungkus aplikasi yang sama. Saat ini shell
(domain rail + sidebar) selalu tampil berdampingan sehingga di HP konten nyaris tidak terlihat.
Perlu app shell responsif (#32), dan hanya sebagian kecil menu yang dioptimalkan untuk HP
(lihat bagian Navigasi & Menu di HP).

## Kondisi Saat Ini

| Aspek | Temuan | Dampak ke PWA |
|---|---|---|
| Build | Vue 3.5 + Vite 5 SPA, build statis disajikan nginx (`Dockerfile`, `nginx.conf`) | ✅ Cukup tambah `vite-plugin-pwa` (Workbox) |
| Origin | Traefik: `/` → web-vue, `/api` → bff-api, satu domain HTTPS (`isf-zakat.ekyqmp.easypanel.host`) | ✅ Syarat HTTPS service worker terpenuhi; cookie session tetap same-origin |
| Manifest / ikon | Tidak ada; hanya `public/favicon.svg` + `<meta name="theme-color" content="#1B4F72">` | Perlu manifest + ikon PNG 192/512 + maskable, per portal (Zakat & Wakaf) |
| nginx | Tidak ada header cache untuk `sw.js` / `index.html` | Perlu `Cache-Control: no-cache` agar update rilis terdeteksi |
| Layout | `App.vue` sudah responsive padding (`px-4 sm:px-6 lg:px-8`), header sebagian `sm:` | Kerangka cukup |
| Halaman approval | `modules/finance/views/monitoring/AuthorizationView.vue`: tabel 11 kolom + `overflow-x-auto`; `SubmissionDetailDrawer.vue` modal `max-w-2xl`/`max-w-7xl` | ❌ Tidak nyaman di layar HP |
| Notifikasi | `app/stores/notification.store.ts` masih **data DUMMY**; tidak ada push/polling backend | ❌ Approver tidak tahu ada antrean tanpa membuka app |
| Session | Signed cookie, `same_site=lax`, idle 30 menit, absolut 8 jam (`bff-api/app/main.py`, `services/auth.py`) | ⚠️ Approver mobile akan sering login ulang |
| Deep link | Guard router menyimpan `redirect=to.fullPath`; `LoginView` memakai `safeRedirect()` | ✅ Notifikasi → login → kembali ke halaman tujuan sudah didukung |

## Risiko & Keputusan Desain

1. **Approval wajib online — tidak ada antrean offline.**
   Service worker hanya meng-cache app shell (JS/CSS/ikon). Semua `/api/*` **network-only**, jangan di-cache.
   Jangan memakai Background Sync / replay untuk approve: pada maker-checker, replay otomatis berisiko
   **posting ganda**. Saat offline tampilkan state "Tidak ada koneksi".
2. **Update rilis.** PWA bisa menjalankan bundle lama setelah deploy sementara kontrak BFF berubah.
   Gunakan `registerType: 'prompt'` + toast "Versi baru tersedia — muat ulang".
3. **iOS.** PWA standalone punya cookie jar terpisah dari Safari (login ulang setelah install).
   Web Push di iOS hanya untuk PWA ter-install (iOS 16.4+).
4. **Isi push minimal (PII).** Cukup "Ada N submission menunggu otorisasi" — tanpa nominal, nama
   muzakki/mustahik, atau nomor rekening; notifikasi tampil di lock screen.
5. **Session & keamanan.** Jangan melonggarkan idle 30 menit / absolut 8 jam. Kemudahan login
   diselesaikan via roadmap ADR-0006 (sesi per perangkat, MFA role approval, passkey/WebAuthn).
   Pertimbangkan step-up auth untuk approve dari perangkat baru.
6. **Logout.** Karena tidak ada response API di cache, tidak ada data bisnis tertinggal di perangkat.
   Pertahankan invariant ini (review setiap perubahan konfigurasi Workbox).
7. **Scope service worker** tidak boleh mengintersep `/api` (navigateFallback deny-list `/api/`).

## Dashboard

### Kondisi

| Aspek | Temuan | Penilaian |
|---|---|---|
| Halaman | Konsolidasi, Keuangan, Penyaluran, Penghimpunan (`modules/finance/views/dashboard/`) + dashboard modul | 4 dashboard utama |
| Layout | KPI `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`, grafik `lg:grid-cols-2` | ✅ Sudah tampil baik di HP |
| Widget lebar | Kanban memo (`MemoPipelineKanban.vue`) swipe horizontal di HP; Top Donatur tabel `overflow-x-auto` | ✅ / ⚠️ Cukup, bisa dirapikan |
| Load | Per widget via `useFetch` (latest-wins), gagal satu tidak menjatuhkan lainnya | ✅ Cocok untuk koneksi HP |
| Bundle | Semua route lazy (`() => import`, ±240 route) | ✅ App shell ringan untuk precache |
| Refresh | Hanya saat mount/ganti filter; tidak ada refresh saat app aktif kembali | ⚠️ PWA yang di-resume menampilkan angka lama |
| Sensitivitas | Nilai keuangan per cabang + **nama donatur** (Top Donatur) | ⚠️ Menentukan keputusan cache |

### Keputusan: response API dashboard TIDAK di-cache service worker

1. Cache SW di-key per URL, bukan per user — di perangkat bersama user lain bisa melihat data cabang
   user sebelumnya (menembus RBAC `branch_access`).
2. Data (termasuk PII donatur) tertinggal di perangkat setelah logout.
3. Angka basi tampil seolah terkini — untuk dashboard keuangan lebih berbahaya daripada "Tidak ada koneksi".

Pengganti yang aman: cache memori sesi (Pinia) → tampil instan lalu revalidate; label "Diperbarui HH:MM";
refresh otomatis saat `visibilitychange` bila data > 5 menit. Dashboard offline hanya jika terbukti
dibutuhkan, dengan IndexedDB ber-key user+tenant, dihapus saat logout, KPI agregat tanpa PII.
Keputusan ini dijadikan aturan di ADR PWA dan berlaku juga untuk approval.

### Nilai tambah

- Manifest `shortcuts` (tekan lama ikon → Dashboard / Otorisasi), `start_url` sesuai role
- Refresh saat aktif, label "Diperbarui", pull-to-refresh
- Rapikan Top Donatur jadi list di HP, filter ringkas/collapsible, cek grafik di 375px
- Opsional setelah Web Push: notifikasi ringkasan/alert (target tercapai, saldo di bawah ambang) tanpa
  nominal/nama — menggantikan DUMMY di `notification.store.ts`

Estimasi: 2–4 hari web-vue setelah Fase 0 dan #32 — issue #33.

## Navigasi & Menu di HP

### Apakah semua menu tampil seperti di PC?

**Ya, jika tidak diubah.** PWA hanya membungkus aplikasi yang sama (manifest + service worker); tata letak
tetap ditentukan CSS/komponen yang ada. Temuan di kode:

- `app/App.vue` selalu merender `AppDomainRail` (`w-[66px]`) + `AppSidebar` (`w-[278px]`) berdampingan
  ("always side by side"), tanpa breakpoint.
- Sidebar hanya bisa di-collapse manual ke `w-0` (`sidebar.store.ts`, disimpan di localStorage);
  domain rail tidak pernah tersembunyi.
- Akibatnya di HP 375px, saat sidebar terbuka konten tinggal ±31px; saat di-collapse masih kehilangan 66px.
- ±184 dari 216 view memakai tabel lebar yang dirancang untuk desktop (input transaksi, upload, laporan).

### Rekomendasi

1. **App shell responsif (#32)**: di `< lg` rail + sidebar menjadi drawer off-canvas (dibuka hamburger,
   tertutup setelah navigasi); desktop tidak berubah.
2. **Semua menu tetap bisa diakses** lewat drawer — tidak disembunyikan, RBAC tetap sama. Halaman yang
   belum dioptimalkan tetap berfungsi dengan scroll horizontal.
3. **Navigasi bawah** di HP hanya untuk menu yang memang dioptimalkan mobile: Dashboard, Otorisasi,
   Notifikasi, Profil (tampil sesuai `auth.menus`).
4. Tidak me-redesign semua halaman. Input transaksi, upload batch, master data, dan laporan tetap
   "desktop-first"; opsional banner "lebih nyaman di desktop" via `route.meta.mobile`.
5. Menu lain dioptimalkan HP hanya bila ada kebutuhan nyata (mis. cuti HR, inquiry saldo).

## Rencana Bertahap

| Fase | Isi | Layer | Estimasi | Issue |
|---|---|---|---|---|
| **0. Installable** | `vite-plugin-pwa`, manifest per portal, ikon, header nginx, prompt update, `/api` network-only | web-vue + nginx | 1–2 hari | #18 |
| **1. Approval mobile** | Antrean sebagai kartu di `< md` (jenis, cabang, total, status), detail fullscreen + tombol Setujui/Tolak sticky bawah, deep link `?id=` membuka detail | web-vue | 3–5 hari | #19 |
| **2. Web Push** | VAPID key, tabel `push_subscription` (auth DB), endpoint subscribe/unsubscribe di BFF, trigger saat submission → `PENDING`, fan-out ke approver sesuai menu/cabang/gate entity (`_ENTITY_MENU`), klik notifikasi → detail | db + api-python + bff + web-vue | 1–2 minggu | #20 |
| **3. Login mulus** | Sesi per perangkat + passkey/MFA untuk approve | auth | ikut ADR-0006 | #21 |
| **Shell HP** | Rail + sidebar jadi drawer off-canvas di `< lg`, navigasi bawah (Dashboard, Otorisasi, Notifikasi, Profil) | web-vue | 2–3 hari | #32 |
| **Dashboard HP** | Shortcut manifest, refresh saat aktif, label "Diperbarui", rapikan widget, tanpa cache data SW | web-vue | 2–4 hari | #33 |

Urutan: #18 → #32 → #19 / #33 → #20 → #21. Dependency sudah dipasang di GitHub
(#19 dan #33 diblokir #32; #33 diblokir #18; #20 diblokir #18 dan #19).

Fase 0 dan 1 tanpa backend dan sudah memberi manfaat. Fase 2 yang mengubah alur kerja approver
(notifikasi → tap → approve).

### Alternatif Fase 2 yang lebih murah

Notifikasi lewat WhatsApp/Telegram/email berisi deep link ke halaman otorisasi responsif.
Jalan di semua perangkat (termasuk iOS tanpa install), tetapi bergantung pihak ketiga dan tetap
wajib mematuhi aturan PII yang sama.

### Scope

Mulai dari antrean **Otorisasi** (`finance.monitoring.authorization`). Approval lain menyusul
dengan pola yang sama: cuti HR (`modules/hr/views/leave/LeaveReviewView.vue`), batch upload
(`upload/collection`), tutup buku (`closing`).

## Catatan Implementasi (sesuai CLAUDE.md)

- Fitur baru → `/nuwis-doc pwa-approval` (specs + plan + ADR) lalu `/nuwis-build`, bukan langsung kode.
- Tetap TypeScript + `<script setup>`, Lucide icons, Tailwind; HTTP hanya lewat `shared/api/client.ts`
  (push subscribe juga lewat BFF, bukan fetch langsung).
- Mirror ke portal Wakaf setelah Zakat stabil.
