# SUMMARY — fund-zis-account-manager (analisis, 2026-12-04)

**Lingkup:** Penghimpunan › Kegiatan › ZIS Account Manager Internal (`fMarketer` + fTIn/fEIn/fVInMarketer) & Independen (`fZISAMIndependen` + fTExt/fEExt/fVExtMarketer); tabel `fund.marketer` + `fund.marketertarget`. Portal: zakat.

**Kompleksitas:** SEDANG (2 tabel, tanpa jurnal/JOIN berat; kerumitan di maker-checker, ID 2-tingkat, grid target). Model `sonnet` cukup.

**Workflow:** CRUD (list/lihat) + **Approval** (tambah/ubah via `otorisasi.submission`) + aktif/nonaktif langsung.

**Alur otorisasi legacy (ringkas):** `save()` tidak menulis tabel; ia enqueue OtorEntri (FUND001 tambah-Internal, FUND002 ubah-Internal, FUND003 tambah-Independen, FUND004 ubah-Independen; `id_peran=SPVPHP`, 1 level, `nama_tabel='Marketer'`). Guard antrian per `key_string` (nama untuk tambah, MarketerId untuk ubah). Saat SPVPHP mengotorisasi, `authorize()` meng-INSERT/UPDATE marketer + target; `MarketerCode='I'/'E'+zfill(7)` dibuat saat itu. Aktif/NonAktif = UPDATE langsung tanpa otorisasi/log.

**Rekomendasi:** integrasi `otorisasi.submission` — 2 `entity_type` (`zisam_internal`, `zisam_external`) × `payload.action create|edit`, `level_required=1`, selalu PENDING (tanpa mapping limit), dispatcher `create_from_payload`, hold-guard menggantikan flag `StatusEdit`. Aktif/Nonaktif: langsung + RBAC `edit` + scope cabang + audit.

**Bug legacy yang tidak direplikasi:** `StatusEdit == 'F'` (no-op → edit Internal terblokir permanen setelah otorisasi), JoinDate tak di-update di edit Internal, edit target hanya per TargetId (baris baru/hapus tak ditangani), BranchCode = cabang pengotorisasi, SQL string-format, tidak ada cek ulang duplikat saat authorize, Hapus tak terjangkau.

**Keputusan butuh user/arsitek:** (Q1) role `PHP/SPVPHP/ADM` AMBIGU di tabel mapping (preseden seed donatur memakainya); (Q2) aktif/nonaktif langsung vs otorisasi; (Q3) scope cabang (legacy list global); (Q4) semantik edit grid target; (Q6) data marketer produksi — dev `fund.marketer` kosong padahal 3.316 donor merujuk marketer; (Q7) `entity_config.module`; Q5/Q8–Q11 di `specs.md §9`.

**Ketergantungan ke grup lain:** Donatur (memakai `/lookup/marketers` & join marketer — kontrak lama jangan diubah); Laporan Target ZIS Account Manager & Histori Donasi per Marketer (baca `marketertarget`); Otorisasi/Keuangan (perubahan kecil core `_submit_guard`, `_ENTITY_MENU`, renderer drawer, hak SPVPHP ke menu otorisasi); Personalia (lookup karyawan/individu); Seed Auth DB.

**Sudah ada & dipakai ulang:** `/fundraising/donors/lookup/marketers`, `_next_id_gen`, pola `custom_idgen`, pola donors router/service/BFF, otorisasi generik + `_ENTITY_MENU`, `fundraising/menu.ts` & `routes.ts`, komponen `shared/*`, template seed donatur.

**File:** `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`, `SUMMARY.md` di `docs/todos/2026-12-04-008-fund-zis-account-manager/`. Tidak ada kode aplikasi/legacy/DB/`infra/.env` yang diubah; DB hanya dibaca (SELECT/`\d`).
