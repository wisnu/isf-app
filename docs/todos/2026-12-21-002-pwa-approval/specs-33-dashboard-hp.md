# Specs — PWA Gelombang 3: Dashboard di HP (#33)

**Portal:** Zakat dulu (`apps_zakat/web-vue`), mirror Wakaf bersama gelombang 1–2
**Layer:** web-vue + `vite.config.ts` (manifest) — tanpa bff-api, api-python, DB, menu/seed
**Analisis:** [README.md](README.md) bagian "Dashboard" · **Issue:** #33 (induk #17)

## Dashboard dalam lingkup

| Route (name) | View | Data |
|---|---|---|
| `dashboard` `/` | `modules/finance/views/dashboard/DashboardView.vue` | `useFetch` ×5 |
| `dashboard-consolidated` | `DashboardConsolidatedView.vue` | `useFetch` ×5 |
| `dashboard-finance` | `DashboardFinanceView.vue` | `useFetch` ×5 |
| `dashboard-distribution` | `DashboardDistributionView.vue` (+ `MemoPipelineKanban`) | `useFetch` ×3 |
| `dashboard-collection` | `DashboardCollectionView.vue` → `shared/components/collection-dashboard/*` | `useCollectionDashboard` (`useFetch` ×6) |

Dashboard modul (`modules/*/views/DashboardView.vue` → `ModuleDashboard`/`CountKpiCard`) hanya dicek tampil di 375px.

## Invariant (wajib)

- I1: **Tidak ada** response `/api` di Cache Storage / localStorage / sessionStorage / IndexedDB. Tidak menambah
  `runtimeCaching` Workbox. Cache data hanya **di memori** (Pinia, tidak di-persist).
- Cache memori dikosongkan saat `auth.clearSession()` (logout / sesi habis) dan `auth.switchTenant()`.
  Cache tidak pernah dipakai lintas user/tenant.
- I4 RBAC tidak berubah; widget yang dulu disembunyikan tetap disembunyikan (mis. `topDonorsDenied`).
- Independent widget load tetap: gagal satu widget tidak memengaruhi lainnya.
- Desktop `≥ lg` secara visual tidak berubah selain label "Diperbarui HH:MM".

## F. Data segar & instan (worker `pwa-dash-data`)

### F1. `shared/composables/useFetch.ts` — cache memori opsional
- Signature kompatibel: `useFetch(fetcher, opts?: { cacheKey?: () => string })`. Tanpa `cacheKey` perilaku **persis** sama.
- Tambah `updatedAt: ShallowRef<Date | null>` (waktu data diterima server-side sukses; dari cache = waktu entri cache).
- Dengan `cacheKey`: saat `load()`, bila ada entri untuk key → `data` & `updatedAt` diisi langsung, `loading` tetap `false`,
  `refreshing = true`, lalu fetch ulang (stale-while-revalidate). Sukses → perbarui data, `updatedAt`, dan entri cache.
  Gagal → perilaku error sama seperti sekarang (error tampil, data dikosongkan). Latest-wins (`seq`) tetap.
- Tambah `refreshing: ShallowRef<boolean>` (true selama revalidasi di belakang data cache).
- Key memuat semua parameter request (path + query), contoh `fin:kpis?month=12&year=2026&branch=001`.

### F2. `app/stores/dashboard-cache.store.ts` (Pinia, **tanpa** persist)
`get(key)`, `set(key, data)`, `clear()`; menyimpan `{ data, at: Date }`; batas 50 entri (hapus yang paling lama).
`auth.store.ts`: `clearSession()` dan `switchTenant()` memanggil `clear()` (hindari import sirkular; boleh lewat
`useDashboardCacheStore()` di dalam fungsi).

### F3. `shared/composables/useDashboardFreshness.ts`
`useDashboardFreshness(queries: { updatedAt, loading, refreshing }[], reload: () => void, opts?: { staleMs?: number })`:
- `updatedAt` = waktu **terlama** dari query yang punya data (data dashboard setua widget tertua).
- `document.visibilitychange` → `visible` dan `Date.now() - updatedAt > staleMs` (default 5 menit) → `reload()`.
  Juga saat event `online`. Listener dilepas `onScopeDispose`. Tidak ada `setInterval`.
- Return `{ updatedAt, busy }` (`busy` = ada query loading/refreshing).

### F4. `shared/components/DashboardUpdatedLabel.vue`
Teks kecil `text-xs text-muted`: "Diperbarui HH:MM" (format 24 jam lokal; bila beda hari: `dmy()` + HH:MM), ikon
`RefreshCw` berputar saat `busy`, `aria-live="polite"`. Tanpa data → tidak tampil. Ditempatkan di header tiap dashboard
(di bawah judul/periode — **jangan** mengubah wadah filter, itu wilayah worker `pwa-dash-mobile`).

### F5. Wiring
Kelima dashboard + `useCollectionDashboard`: beri `cacheKey` ke setiap `useFetch`, pakai `useDashboardFreshness` dengan
`reload` = fungsi muat semua widget yang sudah ada (`loadAll` / `d.loadAll`), tampilkan `DashboardUpdatedLabel`.
Untuk `topDonors` di `useCollectionDashboard` (fetch manual dengan penanganan 403) cukup ikut reload; cache opsional.

### F6. Manifest `shortcuts` (`vite.config.ts`)
`shortcuts`: **Dashboard** (`/`) dan **Otorisasi** (`/finance/monitoring/authorization`), ikon `pwa-192x192.png`.
Nama/deskripsi Bahasa Indonesia. RBAC tetap ditegakkan router guard + BFF (user tanpa akses → halaman ditolak seperti biasa).

## G. Tata letak 375px (worker `pwa-dash-mobile`)

- G1 Filter (`PeriodFilter`, `DashboardBranchFilter`, `SearchSelect` cabang `w-48`, tombol Refresh): di `< lg` ringkas
  — satu baris bulan+tahun, cabang lebar penuh di bawahnya; tidak melebar > viewport. Boleh collapsible ("Filter")
  bila tetap lebih dari 2 baris. Desktop tidak berubah.
- G2 `CollectionTopDonors.vue`: tabel → daftar (nama, jumlah, transaksi/peringkat) di `< sm`/`< lg`; desktop tabel tetap.
  Tetap tunduk pada aturan PII yang sudah ada (jangan menampilkan field baru).
- G3 Chart.js (`TrendChartWidget`, `CollectionTrendChart`, donut): tinggi wadah tetap & `maintainAspectRatio: false`
  sesuai pola yang ada; legenda tidak terpotong di 375px; label sumbu tidak tumpang tindih (boleh `maxTicksLimit`).
- G4 Kartu KPI, `CollectionQueueCards`, `CollectionHcStatus` (tabel bulan), `BudgetProgress`, rekening (`DashboardFinanceView`),
  ringkasan per cabang (`DashboardConsolidatedView`): tidak ada scroll horizontal halaman; tabel lebar boleh scroll di wadahnya.
- G5 `MemoPipelineKanban`: boleh swipe horizontal **di dalam wadahnya** (pengecualian kanban), halaman tidak.
- G6 Dashboard modul (`ModuleDashboard`): cek saja, perbaiki bila melebar.
Hanya kelas layout/markup tampilan; jangan ubah fetch, perhitungan, atau RBAC.

## H. E2E (`testing/ui-e2e/scenarios/`, read-only)

- `dashboard-mobile.mjs` (worker mobile), tag `dashboard`, `mobile`, `pwa`, user `hadi`: 375×812 buka kelima route dashboard
  (lewati yang ditolak), tunggu widget selesai, `scrollWidth ≤ clientWidth` dokumen & `main`; Top Donatur berupa list.
- `dashboard-freshness.mjs` (worker data), tag `dashboard`, `pwa`, user `hadi`: label "Diperbarui" tampil; pindah ke
  halaman lain lalu kembali → data tampil tanpa skeleton (dari cache) dan request revalidasi terkirim; simulasi stale
  (`page.clock` atau override `Date.now`) + `visibilitychange` → request dashboard terkirim ulang; logout → login →
  cache kosong (skeleton/loader tampil lagi). Tidak ada entri `/api` di `caches` (bila SW aktif).

## Non-goal

Pull-to-refresh (opsional di issue — ditunda), notifikasi ringkasan (setelah #20), offline data, perubahan endpoint.

## Kriteria Selesai

- Tidak ada response `/api` di Cache Storage/penyimpanan persisten; cache memori kosong setelah logout/ganti tenant
- Kembali ke app setelah > 5 menit → data dimuat ulang; label "Diperbarui HH:MM" tampil
- Kelima dashboard terbaca di 375px tanpa scroll horizontal halaman (kecuali kanban di wadahnya)
- `vue-tsc` + `vite build` lulus; `dashboard-mobile`, `dashboard-freshness`, `dashboard-penghimpunan`, `mobile-shell` PASS
