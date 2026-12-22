# Plan — PWA Gelombang 3: Dashboard di HP (#33), Portal Zakat

Specs: [specs-33-dashboard-hp.md](specs-33-dashboard-hp.md). Tag commit: `[PWA]`.

## Eksekusi

Dua worker **Codex** paralel via herdr (`hc`), worktree sendiri dari `dev`:

| Worker | Branch | Bagian | File utama |
|---|---|---|---|
| `pwa-dash-data` | `feat/pwa-dash-data` | F + E2E freshness | `useFetch.ts`, `dashboard-cache.store.ts`, `auth.store.ts`, `useDashboardFreshness.ts`, `DashboardUpdatedLabel.vue`, script + label di 5 dashboard, `useCollectionDashboard.ts`, `vite.config.ts` |
| `pwa-dash-mobile` | `feat/pwa-dash-mobile` | G + E2E mobile | wadah filter di 5 dashboard + `CollectionDashboard.vue`, `CollectionTopDonors.vue`, widget chart/KPI/tabel, `MemoPipelineKanban.vue` |

Titik konflik: template header dashboard (label F4 vs filter G1) — orkestrator menyelesaikan saat merge.

## Checklist

- [x] F1 `useFetch` cache memori opsional + `updatedAt`/`refreshing`
- [x] F2 store cache, dikosongkan saat logout/sesi habis/ganti tenant
- [x] F3 `useDashboardFreshness` (visibilitychange/online, > 5 menit)
- [x] F4 label "Diperbarui HH:MM"
- [x] F5 wiring 5 dashboard + collection
- [x] F6 manifest shortcuts Dashboard + Otorisasi
- [x] G1–G6 tata letak 375px
- [x] E2E `dashboard-mobile`, `dashboard-freshness` + regresi `dashboard-penghimpunan`, `mobile-shell`
- [x] `vue-tsc` + `vite build`, preview build (cek manifest shortcuts, Cache Storage tanpa `/api`)
- [x] Merge ke `dev`, uji URL dev, tutup #33

## Hasil (2026-12-22)

- Worker Codex `pwa-dash-data` (6e3f149a) + `pwa-dash-mobile` (106c44ac), merge tanpa konflik → `dev` (ab696945).
- Orkestrator: perbaiki locator label di `dashboard-freshness.mjs` (regex `^` gagal karena spasi awal teks).
- `vue-tsc` 0, `vite build` 0; manifest memuat shortcuts Dashboard + Otorisasi.
- UI E2E PASS di preview build **dan** URL dev: `dashboard-mobile`, `dashboard-freshness`, `dashboard-penghimpunan`,
  `mobile-shell`, `authorization-mobile-list`, `authorization-mobile-detail`; `pwa-installable` PASS di preview (Cache Storage tanpa `/api`).
- Belum: Top Donatur versi list belum teruji dengan data (periode Desember kosong, HADI tanpa menu collection);
  pull-to-refresh ditunda; uji HP fisik; mirror Wakaf; deploy prod.
