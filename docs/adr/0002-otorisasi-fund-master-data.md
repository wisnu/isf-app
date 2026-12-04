# ADR-0002: Otorisasi maker-checker data master FUND (Donatur) — hybrid + gate approver per-entity

**Status**: Diterima (user, 2026-12-04 — K1, K2; opsi (c) hybrid)
**Tanggal**: 2026-12-04
**Portal**: zakat (fund donor hanya zakat)
**Terkait**: `docs/todos/2026-12-04-011-fund-otorisasi-parity/` (analisis, specs, README pola) ·
`docs/todos/2026-12-04-013-fund-legacy-gap/README.md` (keputusan K1–K5) · ADR-0001 (core otorisasi generik)

## Konteks

Legacy FUND mengotorisasi tambah/ubah Donatur Individu (FUND007/008) dan Korporat (FUND005/006),
checker `SPVPHP`. Aktif/nonaktif donor, hapus marketer, import, donor hasil HC = langsung. Project baru
menulis donor langsung ke `fund.donor` (regresi kontrol, `input_user` kosong). Core otorisasi zakat
sudah punya maker≠checker, hold guard, sweeper, scope cabang, tetapi approve hanya digate menu
`finance.monitoring.authorization` — pemegang menu itu (SPVACC/SPVKEU/SPVGA) bisa menyetujui entity
apa pun, dan payload submission memuat PII donor.

## Keputusan

1. **Hybrid (K2)**: tambah/ubah donor lewat `save-and-submit`, `entity_type` `donor_individual` /
   `donor_corporate` (FROZEN), `payload.action` = `create|update`. Aktif/nonaktif tetap langsung
   (+ `nonactivedate/nonactiveuser` + audit_log `donor_status_changed`). Jalur POST/PUT langsung di
   api-python dihapus; satu-satunya penulis `fund.donor` untuk tambah/ubah = dispatcher.
2. **Dispatcher** (`fundraising/donors/authorization.py`): validasi ulang (NIP unik, nama), `input_user` =
   **maker** (`submitted_by`), cabang dari submission (bukan body), update menegakkan cabang donor
   (`COALESCE(branchcode,'') = cabang submission` dan `donortype`), status aktif/nonaktif tidak ditimpa edit.
3. **Hold** "satu perubahan tertunda per donor": guard submit mengunci baris `fund.donor` dan menolak 409
   bila ada submission PENDING/PROCESSING untuk `donor_id` itu; guard yang sama melakukan pre-validasi
   payload (422 sinkron). Registry guard generik `_HOLD_GUARD_PROVIDERS` (budget + donor).
4. **Gate approver per-entity**: BFF `_ENTITY_APPROVER_MENU` (entity → menu izin approver, aksi `edit`
   untuk memutuskan, `view` untuk melihat). BFF mengirim `deny_entity_type` ke api-python; api-python
   menegakkan di dalam transaksi `FOR UPDATE` (approve, reject, bulk) → tanpa celah check-then-act.
   Entity yang tidak terdaftar (semua entity finance) berperilaku persis seperti sebelumnya (diuji regresi).
   List/detail otorisasi menyembunyikan entity bergate dari user tanpa hak lihat (PII).
5. **Approver (K1)**: `SPVPHP` via menu izin `fundraising.approval.master` (seed). SPVACC/SPVKEU/SPVGA
   tidak diberi. Target Penghimpunan (legacy SPVADM) memakai menu terpisah saat grup 009.
6. **Tanpa feature flag** jalur langsung vs otorisasi (D7): jalur langsung dihapus agar tidak ada bypass;
   web-vue dan BFF dideploy bersamaan dengan api-python.

## Konsekuensi

- POST/PUT donor berubah dari 201/200 menjadi **202** `{submission_id, status}`; donor baru belum punya
  `donor_id` sampai AUTHORIZED. Hanya web-vue yang memanggil (sudah disesuaikan).
- Urutan deploy: kode (api-python → BFF → web-vue) → seed entity_config → seed menu approver → logout/login.
  Seed entity_config sebelum kode baru = approve donor langsung AUTHORIZED tanpa menulis (pelajaran budget).
- Entri legacy pending (565: FUND007=39, FUND008=526; payload blob tidak termigrasi) **tidak dimigrasi** (D6):
  selesaikan/tolak di legacy sebelum cut-over.
- Risiko diterima: import donor massal dan donor hasil HC tetap langsung (parity legacy).
- NIP unik dicek saat submit dan saat dispatch, tidak atomik terhadap submission PENDING lain dengan NIP yang
  sama (dua submission berbeda dengan NIP sama: yang kedua gagal saat dispatch → PENDING + `dispatch_error`).
