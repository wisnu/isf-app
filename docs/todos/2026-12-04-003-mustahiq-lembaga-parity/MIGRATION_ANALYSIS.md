# MIGRATION_ANALYSIS — Mustahiq Lembaga (QMustahiq)

- **Portal:** zakat
- **Legacy module:** `docs/legacy-apps/program/dialogs/Kegiatan/QMustahiq*` (list) +
  context menu `menus/popupmenus/Kegiatan/MnuMustahiq2` →
  `fAddMustahiqLembaga`, `fEditMustahiqLembaga`, `fViewMustahiqLembaga`, `fDeleteMustahiqLembaga`
- **Workflow type:** CRUD master data (legacy: add/edit = auto-approval audit, delete = maker-checker)
- **Status in isf-app:** **ALREADY IMPLEMENTED** — `distribution.mustahiq.corporate`
  (`/distribution/mustahiq/corporate`, list/create/detail/edit/delete/toggle-status).
  This document is therefore a **parity gap analysis**, not a greenfield build.

## 1. Legacy behaviour

### 1.1 List (`QMustahiq`, header "List Mustahiq Lembaga")
- OQL: `MustahiqCorporate [LCustomer.BranchCode = :BranchCode]` — **always** filtered to the
  logged-in user's branch (`GetUserInfo()[4]`), for every user.
- Columns: Id Mustahiq, Nama Mustahiq, Alamat, Kota/Kab (`addresscity`), Nama Contact Person,
  No. HP Contact Person (`cpmobilenumber`).
- Search: dropdown `kriteria` + `keywords`, button "Cari":
  | kriteria | field | match |
  |---|---|---|
  | I | MustahiqId | exact (legacy: unquoted SQL interpolation — injectable) |
  | N | customername | `LIKE %UPPER%` |
  | A | addressstreet | `LIKE %UPPER%` |
  | K | addresscity | `LIKE %UPPER%` |
  | C | cpname | `LIKE %UPPER%` |
  | H | cpphonenumber | `LIKE %UPPER%` (note: column shown is cpmobilenumber) |
- Context menu permissions (`MnuMustahiq2.mnu`): Tambah/Ubah = `DIST`; Detail/Hapus = `DIST;SPVDIST`.
  (Also `UploadClick` → `Qurban/fUploadMustahiq` exists in .py but is **not** in the menu → dead.)

### 1.2 Tambah (`fAddMustahiqLembaga`)
- Fields: CustomerName, AddressStreet, AddressKelurahan, AddressKecamatan, AddressCity,
  CPName, CPMobileNumber (caption "No Telp CP"), CPPhoneNumber (caption "No Hp CP" — captions swapped
  in legacy), **Ashnaf** (F=Fakir, M=Miskin, G=Gharimin, H=Hamba Sahaya, I=Ibnu Sabil, U=Mualaf,
  S=Fisabilillah).
- Client validation (required): Nama, Alamat, Kelurahan, Kecamatan, Kota.
- Server: `CekMustahiqExists` → reject if an MC mustahiq exists with same
  `UPPER(TRIM(name, street, kelurahan, kecamatan, city))`.
- Inserts Customer(Corporate) + Mustahiq(Corporate) with `Ashnaf`, values `.strip()`-ed.
- Audit: `otorisasi.AutoApproval` kode_entri **DIST007**, id_peran SPVDIST (auto-approved, logged).

### 1.3 Ubah (`fEditMustahiqLembaga`)
- Same fields incl. Ashnaf (loaded from `mustahiq.ashnaf`), same required validation.
- No duplicate check on edit.
- Audit: AutoApproval **DIST008**.

### 1.4 Detail (`fViewMustahiqLembaga`) — read-only view of the same fields.

### 1.5 Hapus (`fDeleteMustahiqLembaga`)
- `MustahiqCorporate.CheckForDelete()` — framework referential check (blocks delete when referenced).
- **Not executed immediately**: `otorisasi.storeDataPacket` **DIST034**, id_peran **SPVDIST** →
  message "Data Berhasil Diproses. Silahkan diotorisasi". The actual delete (customercorporate,
  customer, mustahiq, mustahiqcorporate) runs in `authorize()` after supervisor approval.

## 2. DB schema (mziss_laz_dev)
- `program.customer` (customername, addressstreet, addresskelurahan, addresskecamatan,
  **addresscity**, branchcode, customerstatus, customertype='CC')
- `program.customercorporate` (cpname, cpphonenumber, cpmobilenumber)
- `program.mustahiq` (mustahiqtype='MC', customerid, **ashnaf varchar(1)**, mustahiqreferenceby)
- `program.mustahiqcorporate` (cpname, cpphonenumber, cpmobilenumber) — no ashnaf column (inherited from mustahiq)
- **No FK constraints** to `mustahiq.mustahiqid`. Referencing tables include
  `transaction.accounttransactionitem`, `program.mustahiqproduct`, `program.proposal`,
  `program.financingaccount`, `program.visit`, `program.mustahiqqurban`, … (43 columns total).
- Current data: 4,446 MC rows.

## 3. DISCRIMINATORS
- `program.mustahiq.mustahiqtype = 'MC'`
- `program.customer.customertype = 'CC'`
- Branch: `program.customer.branchcode`

## 4. Parity gaps (legacy vs current isf-app)

| # | Gap | Severity | Current | Legacy |
|---|---|---|---|---|
| G1 | Delete has no referential check | **HIGH** (data integrity) | hard-deletes mustahiq + customer + bank accounts even if used in transactions/proposals/products → orphans in `accounttransactionitem` etc. | `CheckForDelete()` blocks |
| G2 | Delete bypasses maker-checker | **HIGH** (control) | immediate delete by anyone with the menu | DIST034 → SPVDIST approval |
| G3 | `addresscity` (Kota/Kab) missing | MEDIUM | not in create/update/detail/list; new rows get empty city | required field + list column + search |
| G4 | `ashnaf` missing | MEDIUM | not read or written | enum, stored in `mustahiq.ashnaf` |
| G5 | Duplicate check on create | MEDIUM | none | name+street+kel+kec+city (UPPER, TRIM) |
| G6 | Required fields | LOW | only name | name, street, kelurahan, kecamatan, city |
| G7 | List columns | LOW | No, Nama, Alamat, Telepon, Status | Id, Nama, Alamat, Kota, CP, HP CP |
| G8 | Search criteria | LOW | free text over name/no/address/phone | ID / name / address / city / CP name / CP phone |
| G9 | Role split Add/Edit (DIST) vs View/Delete (DIST;SPVDIST) | LOW | single menu key for all actions | per-action groups |
| G10 | Audit trail DIST007/DIST008 | LOW | none for create/update | AutoApproval log |
| G11 | Branch filter for `branch_access=all` users | INFO (intentional) | sees all branches | legacy: own branch only |
| — | Extras in isf-app not in legacy (keep): province, postal code, phone, reference_by, bank accounts, status toggle | — | | |

## 5. Handoff
- No new tables, no DWH view, **no new menu key** (reuse `distribution.mustahiq.corporate`) → no seed.
- api-python: `distribution/mustahiq/{schema,service,router}.py` — G1, G3, G4, G5, G6, G8
  (G2 depends on decision: new `otorisasi` entity type `mustahiq_corporate` + dispatcher).
- BFF: pass-through for new query params (`criteria`) if G8 accepted.
- Vue: `MustahiqCorporate{View,FormView,DetailView}.vue` — G3, G4, G6, G7, G8.
- Tests: pytest for delete-guard + duplicate check; `testing/api-e2e/e2e-mustahiq-corporate.sh`.

## 6. Resolution (2026-12-04)

Scope chosen by user: **G1 (guard, direct delete kept)** + **G7/G8**. Others (G2–G6, G9–G10) deferred.

| Gap | Change |
|---|---|
| G1 | `service._find_references()` checks 18 tables (`_MUSTAHIQ_REFERENCES`, missing tables skipped via `to_regclass`) inside the delete transaction after `SELECT … FOR UPDATE`; referenced → `ValueError` → 400 `VALIDATION_ERROR` "Mustahiq tidak dapat dihapus karena sudah digunakan pada: … Nonaktifkan mustahiq sebagai gantinya." Applies to Mustahiq Individu delete too (shared `delete_mustahiq`). ~0.5–1 s (seq scan on `transaction.accounttransactionitem`, 2.2M rows, no index on `mustahiqid`). |
| G7 | List adds ID, Kota/Kab (`addresscity`), Nama CP, No. HP CP (`COALESCE(cc, mc)`). |
| G8 | `criteria` = all/id/name/address/city/cp_name/cp_phone — allowlisted in BFF (regex), api-python (`Literal`), service (dict). `id` = exact int; non-numeric → no rows. `all` now also matches city + CP name. |

Verification: pytest `tests/test_mustahiq_corporate_parity.py` + related scoping suites (92 passed), BFF distribution tests (250 passed), `vue-tsc` clean, read-only live check on mziss_laz_dev (mustahiq 120 → blocked: proposal, program penyaluran).

Optional follow-up: `CREATE INDEX CONCURRENTLY ON transaction.accounttransactionitem (mustahiqid)` if delete latency matters.
