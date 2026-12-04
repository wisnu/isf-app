# SUMMARY — fund-otorisasi-parity (fase analisis, 2026-12-04)

Dokumen: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`, `adr-draft.md`. Tidak ada kode/DB/infra yang diubah (DB hanya SELECT).

- **Kompleksitas**: SEDANG (framework generik, 9 entri FUND, tanpa jurnal). TINGGI bila marketer + target ikut.
- **Workflow**: Approval (maker-checker) di atas sistem otorisasi baru yang sudah ada.
- **Temuan inti**: legacy mengotorisasi create+edit Donatur Individu/Korporat (FUND005-008) dan marketer (FUND001-004) + Target (FUND011); status toggle, hapus marketer, import, donor HC = langsung. Project baru menulis donor langsung (regresi kontrol), `input_user` tidak diisi. Legacy tidak punya maker≠checker; sistem baru sudah.
- **Rekomendasi**: opsi (c) hybrid — `donor_individual` & `donor_corporate` via save-and-submit (+hold guard, validasi ulang), status toggle tetap langsung, marketer ditunda.
- **Keputusan user (D1–D7)** — terutama D1 (opsi), D3 (approver per-entity: saat ini approve hanya digate `finance.monitoring.authorization` edit → SPVACC/SPVKEU bisa menyetujui donor), D6 (565 entri FUND pending legacy: FUND007=39, FUND008=526; payload blob tidak termigrasi).
- **AMBIGU → nuwis-architect**: kode role `PHP`, `SPVPHP`, `SPVADM` tidak ada di tabel mapping agen (tetapi sudah dipakai di `role_menu_permission`).
- **Ketergantungan grup lain**: modul marketer (FUND001-004), Target Penghimpunan (FUND011, role SPVADM), halaman otorisasi finance (core + `_ENTITY_MENU`), konfirmasi donasi/penghimpunan memakai `donor_id` (donor baru baru tersedia setelah AUTHORIZED).
- **Catatan data**: histori FUND di `enterprise.otorentrihistori` dev = 0 baris; `fund.marketer`/`transaction.marketer` kosong; `entity_config` dev belum memuat entity `budget*` (seed belum diterapkan).
- **Bug legacy tercatat**: `fEInMarketer_data.py:54` `edit.StatusEdit == 'F'` (perbandingan, bukan assignment).
