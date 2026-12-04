# MIGRATION_ANALYSIS — fund-otorisasi-parity

```
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/ (+ framework otorisasi di docs/legacy-apps/enterprise/)
PORTAL:  zakat
SCOPE:   Otorisasi FUND — List Data Belum Otorisasi, Otorisasi Data, Histori Otorisasi Data
         + entitas FUND yang melewati maker-checker
TANGGAL: 2026-12-04
```

> Fase analisis saja (tidak ada kode/DB yang diubah). Model default sonnet cukup; modul ini
> tidak >5 dialog saling-linked dan tidak ada jurnal akuntansi, tetapi framework otorisasi
> legacy bersifat generik (lihat kompleksitas) — opus opsional untuk implementasi dispatcher.

## 1. FITUR LIST (menu)

Sumber: `docs/legacy-apps/fund/menus/Penghimpunan.mnu` (+ handler `menus/Penghimpunan.py`).
Item ber-`AllowedGroups='HIDDEN'` diabaikan.

| # | Caption | Handler → form | AllowedGroups (legacy) | mnu:line | MENU_KEY kandidat |
|---|---|---|---|---|---|
| 1 | Otorisasi › List Data Belum Otorisasi | `mnuBelumOtorisasiClick` → `enterprise://monitoringAdministration/fListBelumOtorisasi` (`Penghimpunan.py:85-92`) | `ADM;PHP;SPVADM` (mnu:179-181) | .mnu:179 | `fundraising.authorization.pending-list` *(lihat D4: kemungkinan dilebur ke `finance.monitoring.authorization`)* |
| 2 | Otorisasi › Otorisasi Data | `mnuOtorisasiClick` → `.../fListOtorisasi` (`Penghimpunan.py:67-74`) | `ADM;SPVPHP;SPVADM` (mnu:183-185) | .mnu:183 | `finance.monitoring.authorization` (sudah ada) |
| 3 | Auditrail › Histori Otorisasi Data | `HistoriOtorisasiClick` → `.../fListOtorisasiHistori` (`Penghimpunan.py:76-83`) | `ADM;SPVPHP;SPVADM` (mnu:237-239) | .mnu:237 | `finance.monitoring.history` (sudah ada) |

Ketiganya memanggil `form.initParameters("core", "FUND")` → filter subsistem **FUND** (`fListOtorisasi_intr.py:10-15`).
Grup induk: `Otorisasi` = `ADM;SPVPHP;PHP;SPVADM` (.mnu:176,188), `Auditrail` = `ADM;SPVPHP;SPVADM` (.mnu:235,241).

**ROLES → isf-app**: ADM→`ADMIN`(tabel isf-app memakai kode `ADM` di `role_menu_permission`, lihat §6), SPVPHP, PHP, SPVADM.
`PHP`, `SPVPHP`, `SPVADM` **tidak ada** di tabel mapping role pada instruksi agen → **AMBIGU**, dilaporkan ke nuwis-architect
(namun kode ini SUDAH dipakai di `isf_auth_zakat.isf_auth.role_menu_permission`, mis. `fundraising.donor.*` = ADM,PHP,SPVPHP,DIST,SPVDIST).

## 2. ENTITAS FUND YANG LEWAT OTORISASI (legacy)

Mekanisme: dialog `*_data.py::save()` TIDAK menulis tabel utama. Ia mengisi `recOtor` lalu memanggil
`app.rexecscript("enterprise", "api/otorisasi.storeDataPacket", ph)` → `OtorEntri` (+`OtorData` blob payload).
Tabel utama baru ditulis oleh fungsi `authorize()` di modul `_data.py` yang sama saat supervisor menyetujui
(`script_modules/otorisasi.py:OtorEntri.__Process` baris 176-227). Katalog entri di `enterprise.otorparameter`
(diverifikasi di DB dev, read-only: 9 baris `FUND%`, `subsystem_code='FUND'`, `method_id_save='authorize'`, `method_id_reject='reject'`).

| kode_entri | Aksi | Dialog | Bukti `kode_entri` | `id_peran` target | nama_tabel | Efek `authorize()` | Efek `reject()` |
|---|---|---|---|---|---|---|---|
| FUND007 | Registrasi Donatur Individu | `Donatur/fTIndividualDonor` | `fTIndividualDonor_data.py:138-143` | SPVPHP | `Donor` | `CreatePObject('IndividualDonor')` + set ±40 atribut + bank + komitmen (`:41-118`) | no-op `pass` (`:38-39`) |
| FUND008 | Edit Donatur Individu | `Donatur/fEIndividualDonor2` (juga dipanggil dari `fViewIndividualDonor2_data.py:181`) | `fEIndividualDonor2_data.py:162-167` | SPVPHP | `Donor` | `GetObject('IndividualDonor', key)` + update atribut, `Email.lower()` (`:46-75`) | no-op (`:43-44`) |
| FUND005 | Registrasi Donatur Korporat | `Donatur/fTCorporateDonor` | `fTCorporateDonor_data.py:109-114` | SPVPHP | `Donor` | create `CorporateDonor`; `Status` default `'N'` bila kosong (`:72-75`) | no-op (`:42-43`) |
| FUND006 | Edit Donatur Korporat | `Donatur/fECorporateDonor` | `fECorporateDonor_data.py:103-108` | SPVPHP | `Donor` | update `CorporateDonor` + `edit.Status=recParam.Status` + bank accounts (`:36-90`) | no-op (`:33-34`) |
| FUND001 | Registrasi ZIS Account Manager Internal | `Marketer/fTInMarketer` | `fTInMarketer_data.py:55-60` | SPVPHP | `Marketer` | create `MarketerInternal` (`:19`) | no-op (`:15`) |
| FUND002 | Edit ZIS Account Manager Internal | `Marketer/fEInMarketer` | `fEInMarketer_data.py:77-82` | SPVPHP | `Marketer` | update + target tahunan (`:40-62`); **bug**: `edit.StatusEdit == 'F'` (perbandingan, bukan assignment) di `:54` | `StatusEdit='F'` (`:33-38`); `save()` set `StatusEdit='T'` (`:73`) = "hold" edit tertunda |
| FUND003 | Registrasi ZIS Account Manager Eksternal | `Marketer/fTExtMarketer` | `fTExtMarketer_data.py:53-58` | SPVPHP | `Marketer` | create marketer eksternal (`:19`) | no-op (`:15`) |
| FUND004 | Edit ZIS Account Manager Eksternal | `Marketer/fEExtMarketer` | `fEExtMarketer_data.py:70-75` | SPVPHP | `Marketer` | update (`:33`) | no-op (`:30`) |
| FUND011 | Ubah Target Penghimpunan | `Parameter/fTargetPenghimpunan` | `fTargetPenghimpunan_data.py:96-102` | **SPVADM** | — | upsert `CollTarget` per produk + total `CollTargetPeriod.PeriodAmount` (`:54-85`) | no-op (`:51-52`) |

Catatan:
- Kode FUND009/FUND010 **tidak ditemukan** di kode (grep seluruh `docs/legacy-apps/`) dan tidak ada di `enterprise.otorparameter` dev → tidak ada entitas tersebut.
- `tipe_target = 0` (peran) untuk semua; hanya tipe 0 yang didukung list (`fListOtorisasi_data.py:55`).
- Keterangan/`info1` = nama donor/marketer → dipakai kolom "Keterangan/Info 1" di list otorisasi.

### Yang TIDAK lewat otorisasi (tulis langsung di legacy)

| Operasi | Bukti | Catatan |
|---|---|---|
| Aktif/Non-aktif donor korporat | `Donatur/fCorporateDonor_data.py:9-31` (`NonAktif`/`Aktif`, `Status='N'/'A'`) | langsung, `BeginTransaction` lokal; tanpa `recOtor` |
| Non-aktivasi muzakki autodebet | `fDonorInactivated_data.py` (hanya listing/Excel; menu .mnu:170-172 tanpa AllowedGroups) | tanpa otorisasi |
| Aktif/Non-aktif & **hapus** marketer | `Marketer/fMarketer_data.py:5-19` (`DeleteMarketer`), `:43,68` | langsung; hapus dijaga `CheckForDelete()` |
| Import donor massal | `Donatur/fImportDonor_data.py:51` (`SaveDonor.Status='A'`) | langsung |
| Donor otomatis dari HC batch | `enterprise/.../fInputStatus_data.py:174-175` ("Muzakki (Generate Oleh HC)") | langsung; hanya "Input Oleh User" (FUND007) yang diaudit via otorisasi |
| Konfirmasi Transaksi Donasi | `Donatur/fDonaturTransactionConfirm_data.py:180,226` (`AuthStatus` dibaca dari `Transaction`) | **bukan** `OtorEntri`: `AuthStatus` milik transaksi keuangan; otorisasinya lewat jalur transaksi (di project baru = `penghimpunan` pada otorisasi finance) |
| Hapus donor | tidak ada dialog hapus donor di fund/dialogs/Donatur | N/A |

## 3. UI FLOW LEGACY (framework otorisasi)

**Maker (mis. fTIndividualDonor)**: `bSimpanClick` (`fTIndividualDonor_intr.py:84`) → server `save` → validasi (NIP wajib & unik bila `IsInternalEmployee='T'`,
`fTIndividualDonor_data.py:122-136`) → `storeDataPacket` → pesan "Data Berhasil Disimpan. Silahkan diotorisasi".
Form edit marketer menolak buka bila `StatusEdit=='T'` ("Data pernah diubah dan belum diotorisasi…", `fEInMarketer_intr.py:27-30`) → **hold 1 edit tertunda per marketer**; donor TIDAK punya hold (526 FUND008 pending di DB dev).

**List (`fListBelumOtorisasi`)**: filter `kode_cabang` (default cabang utama user, `FormOnSetDataEx` `:169-181`), `kode_entri`, rentang `tgl_input` (default hari ini), subsistem=FUND. WHERE: `e.kode_entri=p.kode_entri`, `a.subsystem_code=p.subsystem_code`, `tipe_target=0`, `kode_cabang` (`fListBelumOtorisasi_data.py:55-72`). **Tidak** memfilter peran (siapa pun yang punya menu ini melihat semua entri cabang itu → read-only monitor).

**Otorisasi (`fListOtorisasi`)**: sama + `e.id_peran = lp.id_peran AND lp.id_user = <user login (InitUser)>` (`fListOtorisasi_data.py:56-65`) → hanya entri yang `id_peran`-nya dipegang user (SPVPHP untuk FUND001-008; SPVADM untuk FUND011).
`bViewDataOnClick` (`fListOtorisasi_intr.py:50-98`) iterasi baris: buka form entri asli `defineAuthorizeOperation` (mode `view_authorize`, read-only) → dialog `fOtorisasi` dengan tombol **Authorize/Reject** + checkbox "Buka data berikutnya" (`fOtorisasi_intr.py:38-77`); hasil `ok|oknext|skip|cancel`.

**Histori (`fListOtorisasiHistori`)**: tabel `OtorEntriHistori`; filter cabang, kode_entri, subsistem, tanggal, **user_input** (`id_user` kosong = semua; `fListOtorisasiHistori_data.py:78-88`), kolom status via enum `eStatusOtorEntri` (T=disetujui, F=ditolak, `otorisasi.py:182,186`). Tidak memfilter peran.

## 4. SAVE / AUTHORIZE LOGIC (ENTRY)

`fOtorisasi_data.py::processData` (`:8-32`):
1. `BeginTransaction`; `GetObject("OtorEntri", id)` → bila null: "Data sudah diproses oleh session yang lain" (anti double-process, `:14-16`).
2. `cmd=='authorize'` → `OtorEntri.Authorize()`; `'reject'` → `OtorEntri.Reject()`.
3. `__Process` (`otorisasi.py:176-227`): ambil `OtorParameter`; muat payload dari `OtorData` (blob file, `OTORDATADIR`); tambah dataset `__inputInfo` (user_input/time_input);
   panggil `dialogs#{remote_form_id}_data.{method_id}` (`authorize`/`reject`) in-process (is_local='T') atau `rexecscript`;
   `INSERT OtorEntriHistori` (status T/F, `tgl_otorisasi=#now`, `user_otorisasi=#userid`, `terminal_otorisasi`) lalu `self.Delete()` entri (pindah ke histori).
4. `Commit`; exception → `Rollback` + `isErr/errMsg`.

## 5. SCHEMA DB (diverifikasi read-only di `mziss_laz_dev`)

| Tabel legacy | Kolom kunci |
|---|---|
| `enterprise.otorentri` (pending; 574 baris dev) | id_otorisasi, tgl_input, user_input, terminal_input, tipe_target, keterangan, info1, info2, nama_tabel, tipe_key, key_int, key_string, id_user, id_peran, kode_cabang, kode_entri, id_data, id_data1 |
| `enterprise.otorentrihistori` (386.566 baris dev; **0 baris FUND%**) | + status_otorisasi, tgl_otorisasi, user_otorisasi, terminal_otorisasi, nama_entri |
| `enterprise.otordata` | blob payload (file di `OTORDATADIR`, **tidak** ada di DB) |
| `enterprise.otorparameter` | kode_entri, nama_entri, subsystem_code, remote_form_id, method_id_save, method_id_reject, classic_form_call |
| `fund.donor` | donorid, donorno, donorname, status, donortype, branchcode, joindate, npwp, npwz, marketerid, idpropinsi, idnegara, economicsector, input_user, input_date, nonactivedate, nonactiveuser, … |
| `fund.marketer` (**0 baris** dev) / `transaction.marketer` (0 baris) | marketerid, marketername, marketertype, supervisiorid, status, **statusedit**, branchcode, … |

**Data pending FUND di DB dev (hasil migrasi legacy, belum diproses)**:

| kode_entri | id_peran | cabang | jumlah | rentang tgl_input | #inputer |
|---|---|---|---|---|---|
| FUND007 | SPVPHP | 001 | 39 | 2022-12-09 … 2024-03-08 | 2 |
| FUND008 | SPVPHP | 001 | 526 | 2023-10-26 … 2024-03-08 | 1 |

→ 565 entri FUND menggantung; keputusan cut-over wajib (D6). Payload-nya blob di file `OTORDATADIR` yang **tidak** ikut migrasi DB → praktis tidak bisa diotorisasi di sistem baru.

## 6. DISCRIMINATORS (KRITIS)

- `otorentri.tipe_target = 0` → target = peran (hanya ini yang didukung list).
- `otorparameter.subsystem_code = 'FUND'` → filter menu Penghimpunan.
- `kode_entri` FUND001–008, FUND011 (tabel §2).
- `otorentrihistori.status_otorisasi`: `T` = authorize, `F` = reject.
- `donor.status`: `A` aktif / `N` non-aktif (default `'N'` untuk donor korporat baru bila kosong, `fTCorporateDonor_data.py:72-75`).
- `donor.donortype` membedakan individu vs korporat (class `IndividualDonor`/`CorporateDonor`).
- `marketer.statusedit`: `'T'` = ada edit tertunda (hold), `'F'` = bebas.
- `IsInternalEmployee='T'` + `WorkIdentityNumber` unik (pengecekan di `save()` saja, **tidak** diulang di `authorize()` → race antar-pending).

## 7. KONTROL KEAMANAN LEGACY (catatan wajib)

| Kontrol | Ada di legacy? | Bukti |
|---|---|---|
| Filter cabang | **Ya** pada list (`e.kode_cabang`), default cabang utama user; user bisa mengganti cabang di filter (lookup `ent_cabang`) | `fListOtorisasi_data.py:65`, `:172-184`, intr `:17-22` |
| Otorisasi per peran | **Ya** untuk "Otorisasi Data" (`id_peran`↔`listperanuser`); **Tidak** untuk "Belum Otorisasi" & Histori | `fListOtorisasi_data.py:61-62` vs `fListBelumOtorisasi_data.py:55-62` |
| Maker ≠ Checker | **TIDAK ADA** di `processData`/`__Process` (tidak membandingkan `user_input` vs user login). Satu user ber-peran SPVPHP yang juga menginput bisa mengotorisasi sendiri | `fOtorisasi_data.py:8-32`, `otorisasi.py:176-227` |
| Limit nominal | Tidak relevan untuk master data (hanya `Corporate.py:365 CheckLimitOtorisasi` untuk transaksi) | `script_modules/Corporate.py:365` |
| Kolom pelaku | `user_input`/`terminal_input` (maker), `user_otorisasi`/`terminal_otorisasi` (checker) | `otorisasi.py:147-160`, `:246-253` |
| Hold edit ganda | Hanya marketer internal (`StatusEdit`); donor **tidak** | `fEInMarketer_data.py:73`, `_intr.py:27-30` |
| Validasi ulang saat authorize | Tidak ada (NIP unik hanya di save) | `fTIndividualDonor_data.py:122-136` vs `:41` |
| Hapus/batal oleh siapa | Reject oleh peran target; tidak ada "cancel by maker" | `fOtorisasi_intr.py:69-77` |
| Alur reject | `reject()` donor = `pass` → data hilang ke histori, maker harus input ulang (tidak ada status REJECTED→DRAFT) | `fTIndividualDonor_data.py:38-39` dll. |

Implementasi baru **wajib menambahkan** (tidak ada di legacy): maker≠checker, scope cabang approve, per-entity approver role, validasi ulang di dispatcher, `input_user` terisi (lihat `docs` checklist A3/A11, B6, B12–B14).

## 8. KOMPLEKSITAS

LEVEL: **SEDANG** (analisis) — TINGGI bila marketer + target penghimpunan ikut dimigrasi.
ALASAN: framework generik (4 tabel), 9 entri, tiap `authorize()` menulis banyak atribut + anak (bank, komitmen, target); tanpa jurnal akuntansi; query list ≤3 JOIN.
WORKFLOW: **Approval** (maker-checker), memakai framework `otorisasi.*` yang sudah ada.

==== HANDOFF (ringkas; detail di specs.md) ====
→ nuwis-seed-gen: entity_config `donor_individual`, `donor_corporate` (+opsional `marketer*`), menu key sub-aksi; ROLES: PHP (maker), SPVPHP (checker) — kode role AMBIGU
→ nuwis-db-migrator: tidak ada tabel baru (opsional: kolom `donor.input_user` sudah ada; opsional indeks `submission(entity_type,status)` bila perlu hold)
→ nuwis-python-builder: dispatcher `donor_individual`/`donor_corporate` (create/update by `payload.action`), hold-guard, extractor, kolom input_user
→ nuwis-ui-builder: form donor → "Simpan & Ajukan" (toast PENDING), renderer payload donor di drawer
==== END MIGRATION_ANALYSIS ====
