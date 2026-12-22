# Program/Penyaluran — list kosong, filter tanggal & konsistensi layout

**Status:** SELESAI di `dev` (portal Zakat, pushed); prod belum. Issue #7–#16 ditutup 2026-12-21.
**Issue:** induk [#7](https://github.com/wisnu/isf-app/issues/7) · per menu #8–#15 · layout #16
**Tanggal:** 2026-12-21

## Masalah

List data menu Program/Penyaluran (grup Kegiatan, dari Program Rutin s.d. Pengembalian Realisasi Program)
tampak kosong di dev. Backend, permission (`role_menu_permission` DIST/SPVDIST) dan shape response ternyata OK;
penyebabnya di frontend.

| # | Menu | Penyebab | Fix |
|---|---|---|---|
| #8 | Program Rutin | — (tampil); tidak ada data 2 bln terakhir | default periode + empty state jelas |
| #9 | Program Non Rutin | — (tampil) | default periode |
| #10/#11 | Memo Rutin/Non Rutin | pagination listen `@goto` (tidak pernah di-emit) | `@prev`/`@next`/`@update:page-size` |
| #12/#13 | Realisasi Rutin/Non Rutin | **tidak auto-load** ("Klik Tampilkan") + pagination `@goto` | auto-load + pagination |
| #14 | Monitoring | tunggu "Tampilkan" + default hari ini; **data monitoring memang belum ada** (dikonfirmasi user) | auto-load + default periode |
| #15 | Pengembalian Realisasi | tunggu "Tampilkan" + default hari ini; pagination `@update:page` | auto-load + default periode + pagination |

## Keputusan user

1. Filter tanggal harus bisa diketik (DD-MM-YYYY) — `DateField.vue` menerima ketik/paste `DDMMYYYY`, `DD-MM-YYYY`, `DD/MM/YYYY`, `DD.MM.YYYY`.
2. Default awal filter = **2 bulan terakhir** via `defaultPeriod()` di `shared/utils/date.ts`.
3. Halaman list transaksi **auto-load** saat dibuka (aturan "No Auto-Load" tetap hanya untuk halaman Laporan).
4. `DateField` dikosongkan → emit `''` **di semua modul** (konsistensi). Halaman yang mewajibkan tanggal memvalidasi sendiri.
5. Satu issue per menu; worker paralel via herdr + Codex.

## Yang dikerjakan

- `defaultPeriod({ months })` — clamp akhir bulan, kalender lokal (`a7547f19`).
- `DateField.vue` — normalisasi input, clear → `''`, timer revert dibatalkan saat mengetik/unmount (`30a4b7de`).
- 8 list: auto-load periode default, pagination diperbaiki, request sequencing, validasi Dari ≤ Sampai, tanpa toast sukses pada load rutin.
- BFF distribution: user `single` tanpa `primary_branch` → 403 `BRANCH_DENIED` (sebelumnya fail-open ke semua cabang) (`9a6e67b1`).
- #16: penghitung & empty state tunggal, ekstraksi `components/program/ProgramPage.vue` + `composables/useProgramList.ts`/`useProgramForm.ts`,
  gate aksi via `usePermission(menuKey)` dengan tipe `MenuKey`, label aksi Detail/Ubah/Hapus.
- Merge ke `dev`: `7c4e0e03` (fix list) dan `c4efb1ab` (E2E + layout).

## Test

```bash
# API (BFF :7000), password dari env
E2E_PASS_HADI=… bash testing/api-e2e/e2e-distribution-list-period.sh     # 34 PASS, 0 FAIL, 5 SKIP
# Browser (dev eksternal), password dari .env.local / QA_PASS_HADI
cd testing/ui-e2e && node run.mjs --scenario distribution-list-period    # PASS
# Type check
sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit
```

## Sisa

- [x] #14 — data monitoring memang belum ada (dikonfirmasi user 2026-12-21); list kosong adalah kondisi benar.
- [ ] Halaman lain (Finance/Fundraising/HR/GA) yang mengirim tanggal kosong apa adanya bisa mendapat 422 setelah perubahan `DateField`; catat bila ditemukan.
- [ ] `usePagedList` generik lintas modul — ditunda.
- [ ] Mirror ke portal Wakaf bila modul distribution sudah ada di sana.
- [ ] Deploy prod.

## Catatan proses

`codex exec -o AGENT-REPORT.md` menimpa laporan yang ditulis worker ke file yang sama; pakai `-o AGENT-FINAL.md`.
Laporan analisa fase 1 dipulihkan dari `~/.codex/sessions/…/rollout-*.jsonl` dan diposting sebagai komentar di #8–#15.
