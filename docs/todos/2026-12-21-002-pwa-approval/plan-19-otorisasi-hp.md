# Plan — PWA Gelombang 2: Otorisasi di HP (#19), Portal Zakat

Specs: [specs-19-otorisasi-hp.md](specs-19-otorisasi-hp.md). Tag commit: `[PWA]`.

## Eksekusi

Dua worker **Codex** paralel via herdr (`hc`), worktree sendiri dari `dev`:

| Worker | Branch | Bagian | File utama |
|---|---|---|---|
| `pwa-authz-list` | `feat/pwa-authz-list` | C + E (list) | `views/monitoring/AuthorizationView.vue`, `scenarios/authorization-mobile-list.mjs` |
| `pwa-authz-detail` | `feat/pwa-authz-detail` | D + E (detail) | `components/authorization/SubmissionDetailDrawer.vue`, `components/authorization/payload/*.vue`, `scenarios/authorization-mobile-detail.mjs` |

Tidak ada file yang sama; kontrak antar-keduanya hanya props/emit drawer yang **tidak berubah**.

## Checklist

### C. Daftar (`pwa-authz-list`)
- [x] C1 filter tidak melebar di 375px
- [x] C2 kartu + pilih semua, ketuk kartu → detail
- [x] C3 bar aksi massal di atas navigasi bawah
- [x] C4 deep link `?id=` (buka, tutup, back/forward, gagal → toast)

### D. Detail (`pwa-authz-detail`)
- [x] D1 layar penuh `< lg`, desktop sama
- [x] D2 header/meta responsif
- [x] D3 aksi sticky + safe area + fokus textarea tolak
- [x] D4 audit semua payload renderer di 375px

### Test (orkestrator)
- [x] `vue-tsc --noEmit` + `vite build` per worktree dan setelah merge
- [x] UI E2E: `authorization-mobile-list`, `authorization-mobile-detail`, `authorization-detail-transactions`, `mobile-shell`
- [x] Cek manual desktop 1280 halaman Otorisasi + Riwayat Submission tidak berubah

### Integrasi
- [x] Merge kedua branch ke `dev`, uji di URL dev, update status issue #19

## Hasil (2026-12-22)

- Worker Codex `pwa-authz-list` (fe66f41d) + `pwa-authz-detail` (466b4bb4), merge tanpa konflik → `dev` (ab07356c).
- `vue-tsc` 0, `vite build` 0 (preview build produksi + SW).
- UI E2E PASS di preview build **dan** URL dev: `authorization-mobile-list`, `authorization-mobile-detail`,
  `authorization-detail-transactions`, `mobile-shell`. Screenshot 375×812 (kartu, bar massal, detail, form tolak) + 1280 dicek manual.
- Belum: uji di HP fisik dengan data PENDING nyata; mirror Wakaf; deploy prod.
