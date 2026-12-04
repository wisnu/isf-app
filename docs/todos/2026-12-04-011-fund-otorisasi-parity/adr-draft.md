# ADR (DRAFT) — Otorisasi maker-checker untuk data master FUND (donatur, marketer)

- Status: **Proposed / draft keputusan** (2026-12-04) — menunggu user
- Konteks modul: `docs/legacy-apps/fund/`, framework `docs/legacy-apps/enterprise/script_modules/otorisasi.py`

## Konteks

**Legacy.** Di subsistem FUND, pembuatan dan perubahan data master melewati otorisasi (`storeDataPacket` → `OtorEntri`, tulis tabel utama baru di `authorize()`): Donatur Individu (FUND007/008, `fTIndividualDonor_data.py:138`, `fEIndividualDonor2_data.py:162`), Donatur Korporat (FUND005/006, `fTCorporateDonor_data.py:109`, `fECorporateDonor_data.py:103`), ZIS Account Manager internal/eksternal (FUND001-004, `fTInMarketer_data.py:55`, `fEInMarketer_data.py:77`, `fTExtMarketer_data.py:53`, `fEExtMarketer_data.py:70`), Target Penghimpunan (FUND011, bukan lingkup ini). Checker = `SPVPHP` (FUND011: `SPVADM`). **Tidak** diotorisasi: aktif/non-aktif donor korporat (`fCorporateDonor_data.py:9-31`), status/hapus marketer (`fMarketer_data.py`), import donor (`fImportDonor_data.py`), donor hasil HC. Legacy tidak melarang maker mengotorisasi sendiri (`fOtorisasi_data.py:8-32`), reject donor = `pass` (data hilang).

**Project baru.** `fundraising/donors` (api-python `donors/service.py`, BFF `fundraising/donors.py`) menulis langsung ke `fund.donor` tanpa otorisasi dan tanpa mengisi `input_user`. Sistem otorisasi baru (`finance/monitoring/authorization`) sudah matang: PENDING→PROCESSING→AUTHORIZED, maker≠checker, scope cabang, sweeper, hold guard, tetapi entity aktif hanya finance/master keuangan; approve digate oleh menu `finance.monitoring.authorization` saja (tanpa approver per-entity). Dev DB: 565 entri FUND legacy masih pending (FUND007=39, FUND008=526) dengan payload blob yang tidak termigrasi.

## Opsi

### (a) Pertahankan tulis langsung
- Plus: nol effort; donor langsung tersedia untuk konfirmasi donasi/penghimpunan; tidak mengubah UX.
- Minus: **regresi kontrol** vs legacy (tidak ada pemeriksaan supervisor atas data donor, padahal legacy mewajibkannya); tidak ada audit maker/checker; `input_user` kosong; tidak sejalan arah "data master sensitif wajib maker-checker" (CLAUDE.md).
- Dampak: UI/BFF/seed = tidak ada.

### (b) Semua lewat save-and-submit (donor_individual, donor_corporate, marketer) — termasuk status toggle & marketer
- Plus: konsisten penuh, satu mekanisme.
- Minus: marketer **belum ada modul** di project (tabel kosong) → tidak bisa diuji/dibangun sekarang; menempatkan status toggle di otorisasi **melebihi** legacy (menambah friksi operasional tanpa dasar parity).
- Dampak: dispatcher ×(2..4), entity_config ×(2..4), form marketer baru.

### (c) Hybrid (REKOMENDASI)
- Create + edit `donor_individual` & `donor_corporate` → save-and-submit (parity FUND005-008). Status aktif/non-aktif, lookup, GET, import/HC tetap langsung (parity legacy). Marketer **ditunda** sampai modul marketer dimigrasi (entity `marketer` didaftarkan saat itu, FUND001-004). FUND011 milik grup Target Penghimpunan.
- Plus: parity kontrol legacy untuk data paling sensitif (PII + rekening bank donor), effort sedang (2 dispatcher, 2 seed row, renderer drawer), memperbaiki gap legacy (maker≠checker, hold, validasi ulang).
- Minus: donor baru tidak langsung terpakai (menunggu SPVPHP) — sama dengan legacy; perlu penanganan UX redirect/badge; risiko jalur import/HC melewati otorisasi (sama dengan legacy; catat sebagai risiko diterima).
- Dampak: UI = form (Simpan & Ajukan), badge pending di list, renderer drawer; BFF = 4 route diubah ke `save-and-submit`, `_ENTITY_MENU`; api-python = 2 dispatcher + hold; seed = `seed-entity-config-donor.sql`.

## Keputusan yang dibutuhkan (user)

| ID | Pertanyaan | Default yang disarankan |
|---|---|---|
| D1 | Opsi a / b / c? | **c** |
| D2 | Create donor ikut otorisasi, atau hanya edit? (legacy: keduanya) | keduanya |
| D3 | Approver: cukup `finance.monitoring.authorization` edit (SPVACC/SPVKEU/SPVGA ikut bisa approve donor) atau batasi per entity (PHP-domain: SPVPHP/ADM)? Perlu kolom/sub-key baru | batasi per entity (security) |
| D4 | Menu list/histori: pakai halaman finance yang ada (A) atau menu Penghimpunan terpisah (B; bila perlu menu key `fundraising.authorization.*`)? | A (kurangi duplikasi); tambahkan entri sidebar Penghimpunan yang mengarah ke halaman yang sama dengan filter `module=penghimpunan` |
| D5 | Marketer: tunda sampai modul marketer, atau bangun bersama? | tunda |
| D6 | 565 entri FUND pending legacy: selesaikan di legacy sebelum cut-over (freeze), atau dibuang? | freeze lalu selesaikan/tolak |
| D7 | Feature flag transisi (jalur langsung vs otorisasi) dipakai? | ya, default off lalu on setelah UAT |

## Konsekuensi bila (c) diterima
- `entity_type` `donor_individual`/`donor_corporate` menjadi FROZEN (key `otorisasi.entity_config`, registry, literal FE).
- Respons POST/PUT donor berubah dari 201/200 menjadi 202 (breaking untuk klien internal: hanya web-vue).
- `input_user` terisi dengan maker (bukan approver).
- Wajib review `/nuwis-security` (authz approver, PII di payload/log, scope cabang update).
