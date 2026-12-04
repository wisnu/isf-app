# SUMMARY — fund-parameter-master

**Kompleksitas:** RENDAH · **Workflow:** CRUD (2 halaman list + modal), tanpa Approval/Report.
Dokumen: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Tidak ada perubahan kode/DB/infra.

## Temuan utama
- Menu: `Penghimpunan.mnu` › Parameter › "Kantor Wilayah Bank Mandiri" (`Parameter/qWorkArea`) & "Bidang Pekerjaan Donatur" (`Parameter/qFieldOfWork`); lihat: ADM, PHP, SPVPHP, SPVADM. **CRUD popup hanya ADM.**
- Tabel `fund.workarea` (id, code, name≤100) & `fund.fieldofwork` (id, code, name≤60, npwz≤3) — sama dgn lookup donor yang sudah ada (dibiarkan). Beda dari `program.worksector` (distribution).
- Legacy **tanpa otorisasi/maker-checker**, tanpa audit, tanpa validasi duplikat/panjang. Satu-satunya guard: hapus ditolak bila dipakai `IndividualDonor` (hanya `workareaid`/`fworkid`).
- Form hanya mengisi **nama**; `code`/`npwz_code` tidak disentuh legacy (dipertahankan).
- Tidak ada FK di DB; nilai 0 = "kosong" di data donor.
- PK tanpa default; **sequence/id_gen dev tidak sinkron** (`seq_workarea`=12 < MAX 13 → nextval bentrok).
- Propinsi (`fPropinsi/fTbhPropinsi/fEditPropinsi`) & `fFieldOfWork`: hanya dipanggil dari `menus/BCK/Transaksi.mnu` (backup) → **tidak dimigrasi**, cukup dicatat.

## Rekomendasi
Endpoint baru `/api/fundraising/parameter/{work-areas|field-of-work}` (api-python + BFF), key `fundraising.parameter.work-area` / `fundraising.parameter.field-of-work`, 2 view Vue di modul fundraising, seed per-aksi, 1 E2E. Tanpa migration DB.

## Keputusan yang butuh user
1. **Strategi ID:** advisory-lock + `MAX+1` (rekomendasi, tanpa migrasi) atau migration `setval` + `nextval`?
2. **Hak tulis:** ADM saja (parity, rekomendasi) atau tambah SPVADM/PHP/SPVPHP?
3. **`code`/`npwz_code`:** tampil read-only (rekomendasi) atau boleh diedit? (`fnpwzcode` 03/04 dipakai lookup BAZNAS.)
4. **Validasi tambahan di luar legacy:** tolak nama duplikat & cek `workareaidinitial` saat hapus (rekomendasi ya).

## Ketergantungan ke grup lain
- Form Donor Individu = konsumen lookup (tidak berubah).
- Grup sidebar "Parameter" fundraising bisa dibuat juga oleh todo grup 013 lain (target penghimpunan, parameter korporat) → satukan agar tidak ganda.
- Model rekomendasi `opus` tidak perlu (2 entity, tanpa jurnal/JOIN).
