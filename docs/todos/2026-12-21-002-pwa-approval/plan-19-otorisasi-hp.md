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
- [ ] C1 filter tidak melebar di 375px
- [ ] C2 kartu + pilih semua, ketuk kartu → detail
- [ ] C3 bar aksi massal di atas navigasi bawah
- [ ] C4 deep link `?id=` (buka, tutup, back/forward, gagal → toast)

### D. Detail (`pwa-authz-detail`)
- [ ] D1 layar penuh `< lg`, desktop sama
- [ ] D2 header/meta responsif
- [ ] D3 aksi sticky + safe area + fokus textarea tolak
- [ ] D4 audit semua payload renderer di 375px

### Test (orkestrator)
- [ ] `vue-tsc --noEmit` + `vite build` per worktree dan setelah merge
- [ ] UI E2E: `authorization-mobile-list`, `authorization-mobile-detail`, `authorization-detail-transactions`, `mobile-shell`
- [ ] Cek manual desktop 1280 halaman Otorisasi + Riwayat Submission tidak berubah

### Integrasi
- [ ] Merge kedua branch ke `dev`, uji di URL dev, update status issue #19
