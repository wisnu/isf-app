# plan — fund-otorisasi-parity (berlaku setelah keputusan D1–D6 di SUMMARY.md)

Asumsi: opsi (c) hybrid. Tanpa keputusan user, **jangan** mulai implementasi.

## Layer checklist

### db-migration (nuwis-db-migrator)
- [x] Tidak ada tabel baru. Verifikasi `fund.donor.input_user/input_date` ada (sudah ada, dev).
- [ ] (opsional, tidak dikerjakan) indeks `otorisasi.submission (entity_type, status)` + ekspresi `(payload->>'donor_id')` untuk lookup pending per donor. Ikuti `infra/db/migrations/otorisasi/` (nomor berikut setelah 008; periksa README).
- [x] Portal wakaf: **tidak berlaku** (fund donor hanya zakat).

### api-python (nuwis-python-builder)
- [x] `donors/service.py`: `create_from_payload` ×2 entity (action create/update), validasi ulang, cek cabang pada update, set `input_user/input_date`.
- [x] `authorization/service.py:_register_defaults()` register `donor_individual`, `donor_corporate`.
- [x] `HOLD_GUARDED_ENTITIES` + `hold_guard` donor (kunci baris `fund.donor`, 409 bila ada PENDING/PROCESSING).
- [x] Hapus jalur tulis langsung `POST/PUT` donor di router (hanya internal).
- [x] Endpoint pending-per-donor.
- [x] pytest: create via dispatcher, update lintas cabang ditolak, hold 409, NIP duplikat saat dispatch, maker=checker ditolak, double-approve (409), PII tidak muncul di log.

### bff (nuwis-bff-builder)
- [x] `fundraising/donors.py`: POST/PUT individual+corporate → `save-and-submit` (202), inputer & branch dari session, RBAC `tambah/edit`.
- [x] `finance/monitoring.py:_ENTITY_MENU` + entity donor; putuskan approver (D3).
- [x] Endpoint pending-per-donor.

### seed (nuwis-seed-gen)
- [x] `seed-entity-config-donor.sql` (2 baris) → apply `mziss_laz_dev` **setelah** deploy kode api-python.
- [x] (D3 opsional) role_menu/sub-key approver; verifikasi 3-way konsistensi registry↔route↔seed.
- [x] Tidak ada menu key baru (D4-A).

### web-vue (nuwis-ui-builder)
- [x] Form donor: "Simpan & Ajukan", handle 202/409/422, redirect ke list.
- [x] List donor: badge "Menunggu otorisasi".
- [x] `SubmissionDetailDrawer` renderer payload donor + diff.
- [x] `vue-tsc --noEmit` bersih; tidak ada `alert()`/`console.log`.

### e2e (nuwis-test-gen)
- [x] `testing/api-e2e/e2e-fund-otorisasi.sh`: PHP submit create → PENDING; PHP approve sendiri → 403; SPVPHP (cabang lain) → 404/403; SPVPHP approve → PROCESSING→AUTHORIZED, donor muncul, `input_user`=maker; edit ganda → 409; reject → REJECTED → revisi; toggle status tetap langsung.

### docs / verifikasi
- [x] ADR final → `docs/adr/0002-otorisasi-fund-master-data.md`.
- [ ] `/nuwis-verify` penuh (butuh stack berjalan) — security-reviewer & validator in-process sudah dijalankan; lihat README.
- [ ] Panduan operator (`/nuwis-userguide`) — belum.

## Urutan & dependensi
1. Keputusan D1–D6 → 2. api-python (+test) → 3. BFF → 4. seed (setelah 2 deploy) → 5. web-vue → 6. e2e/verify/security.
Rollout aman: feature flag env `FUND_DONOR_REQUIRE_AUTH` (default off) pada BFF memilih jalur langsung vs save-and-submit selama transisi.
