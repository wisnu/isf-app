# Plan: Fund Donor Extras

**Tanggal**: 2026-12-04 · **Portal**: zakat · **Spec**: [specs.md](./specs.md) · **Analisis**: [MIGRATION_ANALYSIS.md](./MIGRATION_ANALYSIS.md)
**Gerbang**: jangan mulai build sebelum keputusan D1–D9 (specs §9) dijawab. Urutan: **Paket B (perbaikan) → A → C → D**.
Aturan: nuwis-* builders; commit `[DONOR-EXTRAS] type(scope): subject`; tanpa migrasi DB/restart container tanpa persetujuan.

Kompleksitas: A RENDAH · B SEDANG · C SEDANG (laporan) · D SEDANG (aksi massal). Rekomendasi workflow: `/nuwis-build donor-extras --type=crud` per paket
(B juga `--type=approval` bila D3-B dipilih).

---

## Paket B — Perbaiki Konfirmasi Donasi (prioritas, ada bug)  *(satu worktree)*
### db-migration
- [ ] Tidak ada tabel baru. Verifikasi `fund.seq_donortotalfund`, `transaction.seq_transhistoryofchanges` (sudah dipakai kode lain).
### api-python (`fundraising/donation_confirm_*`)
- [ ] **C1** `schema.py`: `UpdateDonorBody{new_donor_id:int}`; `router.py`: rute `PUT /items/{transaction_item_id}/donor`; `service.update_donor` ditulis ulang (specs §3.3): satu transaksi, `FOR UPDATE`, validasi status `F`/belum posting, donor baru aktif & in-scope & ≠ lama & ≠ id 1 (bila D5), update item **dan** header (`donorid/donorno/donorname`), `donortotalfund` sesuai D6, `transhistoryofchanges 'E'`.
- [ ] **C4** `delete_transaction`: `authstatus='T'`/posted → 409 + arahan ke Histori Transaksi; buang cek role `SPVFUND`/nilai `'A'`.
- [ ] **C3** (hanya bila D6 = reverse) reverse `donortotalfund` pada delete.
- [ ] Endpoint detail `GET /{transaction_id}` (specs §3.2).
- [ ] **C2** `get_receipt` → JSON kwitansi (specs §3.5); helper `app/shared/terbilang.py` (jika D8 menyetujui) + sumber nama lembaga.
- [ ] pytest `tests/fundraising/test_donation_confirm_{update_donor,delete,receipt,detail}.py`: kasus F→sukses, T→409, posted→409, donor sama→422, donor id=1, cabang lain→404, donor baru cabang lain→404/422, tanpa `user_id`→400, balapan (2 request) tidak ganda; total donor konsisten.
### bff-api (`fundraising/donation_confirm.py`)
- [ ] Ubah path edit donor ke `/items/{transaction_item_id}/donor`; suntik `user_id` (session) → api-python; jangan teruskan identitas dari body.
- [ ] Route detail & receipt dengan `require_menu('fundraising.donation.confirm', action='detail')`; `edit` untuk ganti donor; `branch_scope(request)`.
### seed (`nuwis-seed-gen`)
- [ ] Tidak ada key baru. Pastikan role_menu `fundraising.donation.confirm`: view/hapus/edit/detail (+ `tambah` utk post jurnal) — sesuaikan D9 (`SPVFUND` dihapus dari kode).
### web-vue
- [ ] `DonationConfirmPage.vue`: kirim `new_donor_id` via `SearchSelect` donor (bukan input teks bebas `donor_id/donor_name`); path `items/{transaction_item_id}`; tombol Detail (drawer, `canDetail`); sembunyikan Hapus bila `auth_status='T'` atau `is_posted='T'` (selaras BE); tombol kwitansi → `router.push` ke halaman cetak.
- [ ] `views/DonationReceiptPage.vue` + route `fundraising-donation-receipt` (`meta.menu_key: 'fundraising.donation.confirm'`), `window.print()` (pola `BszPrintPage.vue`), tanggal via `dmy()`.
- [ ] Hapus pemanggilan `downloadBlob(...pdf)`. `vue-tsc --noEmit` hijau.
### e2e
- [ ] `testing/api-e2e/e2e-fund-donor-extras.sh` bagian donation-confirm: detail, ganti donor (F), blok (T), receipt JSON, delete.
- [ ] Bila **D3-B**: entity `donation_donor_change` (tahap 2) — registrasi dispatcher di `otorisasi/service.py:_register_defaults`, validator/guard, `seed-otorisasi-entity-config`, renderer `components/authorization/payload/`, `_ENTITY_MENU` BFF, dan test double-dispatch/idempotensi.

## Paket A — Generate NPWZ  *(RENDAH; dapat paralel dgn B bila file berbeda)*
### db-migration
- [ ] Tidak ada. Cek `fund.custom_idgen` & semantik `GetLastID` (specs §10).
### api-python (`fundraising/donors/`)
- [ ] `schema.py`: `GenerateNpwzBody{force:bool=False}`, `GenerateNpwzResponse`.
- [ ] `service.py`: `generate_npwz_individual(donor_id, force, scope_branch, actor)` & `…_corporate(…)` — satu transaksi; validasi (specs §2.2); counter `custom_idgen` atomik; `UPDATE fund.donor SET npwz`; helper murni `build_npwz(code, seq, sector, npwp)` yang mudah dites.
- [ ] `router.py`: 2 route POST (in_scope DONOR; 404/409/422 dgn kode `NPWZ_EXISTS`/`VALIDATION_ERROR`).
- [ ] pytest `tests/fundraising/test_generate_npwz.py`: unit `build_npwz` (contoh di specs, fnpwzcode '03'→'B3', korporat C/F→B2 lainnya B1, NPWP dgn titik/strip), 422 untuk fworkid/npwp/sektor/fnpwzcode kosong & NULL, 409 bila sudah ada, `force`, cabang lain→404, counter naik 1 per sukses & **tidak naik saat gagal**, paralel 2 request → nomor unik.
### bff-api (`fundraising/donors.py`)
- [ ] 2 route proxy, `require_menu('fundraising.donor.individual'|'…corporate', action='edit')`, `branch_scope`, suntik `user_id`; `force` hanya diteruskan bila role SPV/ADM (cek di BFF dari session, bukan dari client).
### seed
- [ ] Tanpa key baru (action `edit` sudah di-seed untuk ADM/PHP/SPVPHP). `force`-gating via role.
### web-vue
- [ ] Aksi baris + `Modal.vue` konfirmasi di `IndividualDonorView.vue` & `CorporateDonorView.vue` (`v-if` `canEdit`); toast; refresh baris. Tampilkan pesan 422 dari server apa adanya.
### e2e
- [ ] Bagian NPWZ di `testing/api-e2e/e2e-fund-donor-extras.sh` (donor dev eligible: 25 individu; siapkan 1 korporat uji — transaksi data uji harus dibersihkan).

## Paket C — Histori Transaksi per Donatur  *(laporan; tergantung D2)*
### db-migration
- [ ] Tidak ada (query langsung `transaction.*`). DWH view **tidak** diperlukan.
### api-python (`fundraising/donors/` atau submodul `history/`)
- [ ] `GET /{donor_id}/transactions` + `/export.xlsx` (specs §4.2); validasi `begin ≤ end` (422, pesan legacy); `in_scope(DONOR)` + filter `scope_branch` pada transaksi; summary total.
- [ ] pytest: rentang inklusif (`end+1` eksklusif), urutan, mutasi, total periode vs grand total, exclude `fund_entity 4,5` pada period_total, cabang lain tersaring, donor tak ada→404.
### bff-api
- [ ] Route GET + export (stream xlsx via helper yang ada; `Content-Disposition` diset BFF), `require_menu('fundraising.donor.history')`.
### seed
- [ ] `seed-menu-fundraising-donor-extras.sql`: menu `fundraising.donor.history` (group_label "Penghimpunan / Kegiatan", route `/fundraising/donors/history`) + role_menu (ADM/PHP/SPVPHP: view, detail). 3-way: `menu-keys.ts` ↔ `routes.ts meta.menu_key` ↔ seed.
### web-vue
- [ ] `menu-keys.ts` tambah `fundraising.donor.history`; `routes.ts` route; `menu.ts` item di grup Kegiatan.
- [ ] `views/donor/DonorTransactionHistoryView.vue` (specs §4.3) — no auto-load, Paginator di atas, 25/halaman, `DateField`, `SearchSelect`, `dmy()`; tombol Ekspor & Cetak (halaman cetak). Deeplink dari baris donor (ikon "Histori").
- [ ] **Hapus** `views/DonorDetailView.vue` (0 byte, tak di-route) — setelah user setuju (D2).
### e2e
- [ ] Bagian histori: donor dev dgn transaksi, periode, export xlsx tidak kosong.

## Paket D — Non Aktivasi Donatur  *(aksi massal; tergantung D4)*
### db-migration
- [ ] Tidak ada: `migration.seq_uploadbatch` sudah terverifikasi ada di DB dev (cek ulang di prod sebelum deploy).
### api-python (`fundraising/donors/inactivation/` — `router.py`, `service.py`, `schema.py`)
- [ ] `candidates` (+export) & `process` (specs §5.2): `cutoff_date ≤ today` server-side; satu transaksi; `expected_count` guard (409); `INSERT migration.uploadbatch` + `tmp_donorinactivated` + `UPDATE fund.donor SET status='N', nonactivedate, nonactiveuser`; scope cabang; role di BFF.
- [ ] pytest: kandidat sesuai diskriminator (korporat ✗, internal employee ✗, donor id=1 ✗, status N ✗, hanya mutasi 'C', batas ≤), `expected_count` mismatch→409 & **tidak ada tulis**, rollback saat gagal, `nonactiveuser` terisi, batch tercatat, cutoff masa depan→422, user tanpa role→403.
### bff-api
- [ ] Route GET/GET export/POST; `require_menu('fundraising.donor.inactivation', action='view'|'edit')`.
### seed
- [ ] Menu `fundraising.donor.inactivation` (+ role_menu ADM/SPVPHP: view, edit; PHP: tidak/ view saja per D4).
### web-vue
- [ ] `menu-keys.ts`, `routes.ts`, `menu.ts`; `views/donor/DonorInactivationView.vue` (specs §5.3) dgn modal konfirmasi bertuliskan jumlah.
### e2e
- [ ] Bagian inactivation: preview, mismatch 409, process pada data uji kecil (cutoff yang hanya mengenai donor uji) — **jangan jalankan pada cutoff default di DB dev** (10.572 donor).

## Penutup (semua paket)
- [ ] `docker exec isf-zakat-api-python python -m pytest tests/fundraising -v`; `docker exec isf-zakat-web-vue npx vue-tsc --noEmit`.
- [ ] `/nuwis-verify fund-donor-extras` (parity + security) & `/nuwis-security` — fokus: IDOR lintas cabang (donor baru, transaksi), maker-checker bypass, double posting/double nomor NPWZ, SQL berparameter, tidak ada secret/PII di log.
- [ ] Panduan operator: `/nuwis-userguide` (NPWZ, histori donatur, non aktivasi, kwitansi).
- [ ] Update `docs/todos/2026-12-04-013-fund-legacy-gap/README.md` (progres grup 3b).

## Risiko
| Risiko | Mitigasi |
|---|---|
| Semantik counter `customidgenAPI` salah → nomor NPWZ duplikat/loncat | verifikasi dgn user sebelum Paket A; unique check `npwz` sebelum UPDATE |
| Non-aktivasi massal tidak sengaja | preview + `expected_count` + role SPV + data uji; jangan test pada cutoff default |
| Perbaikan edit-donor mengubah total donatur ganda | tes konsistensi `donortotalfund`; keputusan D6 |
| Duplikasi dgn laporan grup 009 | koordinasi nama/menu sebelum Paket C |
