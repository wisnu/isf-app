# ZIS Account Manager Internal & Independen (grup 008)

**Portal:** zakat · **Branch/worktree:** `feat/fund-zisam` · **Status:** BUILD SELESAI (belum di-apply/merge) · 2026-12-05
Pola: entity fund via otorisasi — lihat `../2026-12-04-011-fund-otorisasi-parity/README.md` + `docs/adr/0002-otorisasi-fund-master-data.md`.
Keputusan induk: K1 role legacy, K3 tambah/ubah via save-and-submit (`zisam_internal`/`zisam_external`, `payload.action` = `create|edit`, level 1, selalu PENDING, approver SPVPHP `fundraising.approval.master`), aktif/nonaktif langsung + audit, K5 rekomendasi, K6 gate approve dua arah.

## Status implementasi

| Layer | Status | File utama |
|---|---|---|
| DB migrasi | — (tanpa tabel/kolom baru) | `fund.marketer`, `fund.marketertarget` dipakai apa adanya |
| api-python | ✅ | `fundraising/account_manager/{router,service,schema,authorization}.py`; registrasi `[FUND-ZISAM]` di `finance/monitoring/authorization/service.py` (dispatcher + `_HOLD_GUARD_PROVIDERS`), `main.py` |
| BFF | ✅ | `fundraising/account_manager.py`, `finance/monitoring.py` (`_ENTITY_MENU`, `_ENTITY_APPROVER_MENU`), `main.py` |
| Seed | ✅ ditulis, **belum di-apply** | `seed-menu-zis-account-manager.sql`, `seed-entity-config-zisam.sql` |
| web-vue | ✅ | `views/account-manager/{AccountManagerListView,AccountManagerFormView}.vue`, `payload/AccountManagerPayload.vue`, routes (8), menu grup "ZIS Account Manager", `menu-keys.ts`, `types/authorization.ts` |
| Test | ✅ | pytest api-python `tests/test_zisam_account_manager.py` (33), pytest BFF `tests/test_account_manager_bff.py` (12, termasuk regresi gate SPVPHP boleh / SPVACC tidak), `testing/api-e2e/e2e-fund-zis-account-manager.sh` (hanya `bash -n`) |

## Keputusan builder (Q1–Q11 + lainnya)

| # | Pilihan |
|---|---|
| Q1 | Role legacy ADM/PHP (view,detail,tambah,edit), SPVPHP (view,detail); approve via menu `fundraising.approval.master` yang sudah ada |
| Q2 | Aktif/nonaktif langsung (`PATCH .../status`, RBAC `edit`, scope cabang, 409 bila ada submission aktif, idempoten, audit metadata di BFF) |
| Q3 | List/detail/status/pending ikut scope cabang; lookup supervisor global (id/kode/nama). `branchcode` create = cabang maker (submission) |
| Q4 | Edit target = replace-set; realisasi baris yang tetap dipertahankan, realisasi dari klien diabaikan |
| Q5/Q10 | Tanpa unik-nama; `employee_id` unik Internal (guard + dispatcher + advisory lock); ganti karyawan saat edit boleh |
| Q7 | `entity_config.module='penghimpunan'` |
| Q8 | Lookup supervisor hanya status `A`; lookup lama donor tidak diubah |
| Q9 | Filter `isactive` **tidak dipakai** (nilai valid belum terverifikasi) — TODO |
| Q11 | name ≤40, address ≤200, HP ≤14, cp_name ≤200, cp_phone ≤20; HP karyawan kosong/>14 → 422 |
| Lain | Nama/alamat/HP Internal selalu dari `personalia` di server (body diabaikan). Kode `I`/`E`+zfill(7) dari `fund.custom_idgen` hanya di dispatcher. Menu sidebar grup baru "ZIS Account Manager" (sort_order 430/431). Lookup karyawan hanya mengembalikan id/nama/`mobile_phone_valid` (PII minimal). |

## File SQL yang perlu di-apply user (urutan)

1. Deploy kode (api-python → BFF → web-vue; restart ketiganya).
2. `infra/db/migrations/seed/seed-entity-config-zisam.sql` → **`mziss_laz` / `mziss_laz_dev`** (SETELAH kode baru jalan — bila duluan, approve langsung AUTHORIZED tanpa menulis data).
3. `infra/db/migrations/seed/seed-menu-zis-account-manager.sql` → **`isf_auth_zakat`**; semua user logout + login.
4. (opsional) `testing/api-e2e/e2e-fund-zis-account-manager.sh` di dev (kredensial via env; menulis data dev "E2E ZISAM").
Tidak ada seed/migrasi untuk wakaf.

## Hasil review

- **Validator**: PASS — 0 CRITICAL, 0 MEDIUM, 5 LOW (lihat TODO).
- **Security**: 0 HIGH; 1 MEDIUM (M1 lookup karyawan membocorkan alamat/HP lintas cabang) **diperbaiki** (+ test). LOW tersisa di TODO.

## Sisa TODO

- Data produksi: marketer legacy dengan `branchcode` NULL/kosong tak terlihat user single-branch → pastikan terisi sebelum go-live; dev `fund.marketer` kosong (Q6), jangan tambah unique index `employeeid` sebelum cek duplikat.
- Q9: tetapkan filter `isactive` setelah cek data (`service.lookup_employees`, `authorization._employee_identity`); batas cabang lookup karyawan bila bisnis menginginkan.
- Edit dengan `targets=[]` menghapus semua target termasuk realisasi (semantik replace-set) — pertimbangkan tolak baris ber-realisasi.
- FE mewajibkan `cp_name` untuk Korporat (server tidak) — selaraskan bila perlu.
- Siklus supervisor dicek per transaksi (dua approve bersamaan A→B & B→A) — advisory lock kecil bila dianggap perlu.
- Aktif/nonaktif tanpa checker (parity legacy) — dokumentasikan di specs §10.
- E2E: self-approve murni & 404 lintas cabang butuh user tambahan; test BFF penuh di host gagal sebagian karena DNS DB (pre-existing).
- Vitest FE tidak dijalankan; panduan operator belum dibuat.
