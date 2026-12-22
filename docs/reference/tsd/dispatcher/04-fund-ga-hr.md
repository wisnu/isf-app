# Katalog SQL Dispatcher Otorisasi — Grup `fund-ga-hr`

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL dispatcher otorisasi (maker-checker) · grup **fund-ga-hr** · untuk review DB & alur proses |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz`). Wakaf tidak punya entity ini |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL **disalin dari kode** dan diberi rujukan `file:baris` |
| `entity_type` dalam dokumen ini | `donor_individual`, `donor_corporate`, `zisam_internal`, `zisam_external`, `collection_target`, `ga_asset_depreciation`, `ga_asset_mutation`, `hr_employee`, `hr_payroll_param`, `hr_salary_slip` |
| Registry dispatcher | `finance/monitoring/authorization/service.py:_register_defaults()` (entity grup ini: baris 170-193) |
| Format acuan | [`TSD_sample.md`](../../TSD_sample.md) + konvensi [`finance/README.md` §4](../finance/README.md#cara-membaca) |
| Mesin di sekeliling dispatcher | **Tidak diulang di sini** — lihat [`finance/00-authorization.md`](../finance/00-authorization.md) (Cell B3 save-and-submit & limit, B5 approve, B6 dispatch/finalize/revert, B8 sweeper) |

> Dokumen ini **tidak untuk dieksekusi**. Ia menjawab satu pertanyaan: *ketika submission entity ini di-AUTHORIZE,
> SQL apa saja, dalam urutan apa, yang dijalankan dispatcher ke DB bisnis (`mziss_laz`)?* Validasi sisi submit
> (guard) hanya dirujuk bila memengaruhi perilaku dispatcher.

**Konvensi rujukan.** Semua path `file.py:baris` relatif ke `apps_zakat/api-python/app/modules/` kecuali disebut lain
(`shared/…` = `apps_zakat/api-python/app/shared/…`; `bff/…` = `apps_zakat/bff-api/app/modules/…`).
Bind `$n` = argumen asyncpg. `⚠` = perlu verifikasi ke skema/data aktual atau temuan review.

---

<a id="daftar-isi"></a>
## Daftar isi

| `entity_type` | Anchor | Tabel target utama (ditulis dispatcher) | `result_entity_id` | Dokumen TSD terkait |
|---|---|---|---|---|
| `donor_individual` | [#donor_individual](#donor_individual) | `fund.donor`, `fund.individualdonor`, `fund.bankaccountlist`, `fund.donorbankaccount`, `fund.donorcommitment`, `fund.custom_idgen` | `donorid` | [fund/01-donor](../fund/01-donor.md) |
| `donor_corporate` | [#donor_corporate](#donor_corporate) | `fund.donor`, `fund.corporatedonor`, `fund.bankaccountlist`, `fund.donorbankaccount`, `fund.donorcommitment`, `fund.custom_idgen` | `donorid` | [fund/01-donor](../fund/01-donor.md) |
| `zisam_internal` | [#zisam_internal](#zisam_internal) | `fund.marketer`, `fund.marketertarget`, `fund.id_gen`, `fund.custom_idgen` | `marketerid` | [fund/02-account-manager](../fund/02-account-manager.md) |
| `zisam_external` | [#zisam_external](#zisam_external) | `fund.marketer`, `fund.marketertarget`, `fund.id_gen`, `fund.custom_idgen` | `marketerid` | [fund/02-account-manager](../fund/02-account-manager.md) |
| `collection_target` | [#collection_target](#collection_target) | `fund.colltarget`, `fund.colltargetperiod` | `periodid` | [fund/03-collection-target](../fund/03-collection-target.md) |
| `ga_asset_depreciation` | [#ga_asset_depreciation](#ga_asset_depreciation) | `personalia.depreciationprocesslog`, `personalia.transaction`/`assettransaction`/`transactionitem`/`assettransactionitem`, `personalia.depreciableasset`, `personalia.fixedasset`, **+ GL** `transaction.transaction`/`transactionitem`/`journalblock`/`journal`/`journalitem`/`transactionbatch`/`externaltransaction`/`transhistoryofchanges` | `processid` (`depreciationprocesslog`) | [generalaffair/01b](../generalaffair/01b-assets-depreciation-mutation.md) |
| `ga_asset_mutation` | [#ga_asset_mutation](#ga_asset_mutation) | `personalia.depreciableasset`, `personalia.fixedasset` | `deprassetid` | [generalaffair/01b](../generalaffair/01b-assets-depreciation-mutation.md), [01a](../generalaffair/01a-assets-master.md) |
| `hr_employee` | [#hr_employee](#hr_employee) | `personalia.individu`, `employee`, `careerhistory`, `rankhistory`, `family`, `education`(+`formaleducation`/`nonformaleducation`), `workexperience`, `organizationexperience`, `training`(+`trainingseminar`) | `individuid` (bukan NIP) | [hr/01-employees](../hr/01-employees.md) |
| `hr_payroll_param` | [#hr_payroll_param](#hr_payroll_param) | `personalia.salaryitemparametergroup`, `salaryitemparameter`, `salaryscheme`, `salaryitemscheme`, `parameterglobal` | `salaryitemparameterid` / `salaryschemeid`; **NULL** untuk `group` & `variable` | [hr/06-payroll](../hr/06-payroll.md) |
| `hr_salary_slip` | [#hr_salary_slip](#hr_salary_slip) | `personalia.salaryhistory`, `salaryitemhistory`, `employee` | `salaryhistoryid` | [hr/06-payroll](../hr/06-payroll.md) |

Bagian pendukung: [Karakteristik bersama](#karakteristik-bersama) · [Helper bersama](#helper-bersama) (HF = fund, HG = posting GL/periode, HP = ID payroll).

---

<a id="karakteristik-bersama"></a>
## Karakteristik bersama grup ini

Berlaku untuk **kesepuluh** entity; tidak diulang di tiap bagian kecuali ada pengecualian.

| Aspek | Fakta | Bukti |
|---|---|---|
| Cara dipanggil | `dispatcher(payload=…, user_id=submitted_by, branch_code=…)` oleh `execute_dispatch` (BackgroundTask setelah approve). `user_id` = **maker** (`submission.submitted_by`), bukan approver | `finance/monitoring/authorization/service.py:424-475` |
| `pass_authorizer` | **False** untuk semua (tidak ada argumen `pass_authorizer=True` pada registrasi grup ini) → `authorized_by` tidak diberikan. Approver hanya bisa diketahui dari `otorisasi.approval_log` (dipakai sendiri oleh `hr_salary_slip`, lihat [HS.5–HS.6](#hr_salary_slip)) | `…/service.py:170-193`, `:20-31` |
| Limit / `transactioncode` | **Tidak ada.** Tak satu pun ada di `ENTITY_TRANSACTION_CODE` → `get_user_limit_for_entity` = 0.0; semua juga di `HOLD_GUARDED_ENTITIES`, sehingga `bypassed` selalu `False` → **selalu PENDING** lalu menunggu approve manual | `…/service.py:573-583`, `:701-706`, `:719-722`, `:223-243` |
| Approve | `start_approve`: maker ≠ checker (403 bila sama), status `PENDING → PROCESSING`, lalu BackgroundTask `execute_dispatch` | `…/service.py:326-371` |
| Hold guard | Semua terdaftar di `_HOLD_GUARD_PROVIDERS` (satu submission PENDING/PROCESSING per objek, dipasang di semua jalur submit). Guard **bukan** bagian dispatcher; ringkasan per entity ada di tabel masing-masing | `…/service.py:223-241` |
| Batas transaksi | Satu `transaction()` (= `pool.acquire()` + `conn.transaction()`) per dispatch, **kecuali** catatan khusus (donor: cek NIP di luar transaksi; lihat bagian entity) | `shared/db.py:99-112` |
| Kegagalan | Exception apa pun dari dispatcher → `execute_dispatch` menangkap, `repo.revert_processing(id,'PENDING', safe_error(exc)[:500])` (status kembali `PENDING`, `dispatch_error` terisi, `dispatch_started_at` dikosongkan) → bisa di-approve ulang. Detail revert/sweeper: [00-authorization B6/B8](../finance/00-authorization.md) | `…/service.py:469-471`, `…/repo.py:435-450` |
| Selesai | Setelah dispatcher return → `_finalize_after_dispatch(id, result_entity_id)` → `finalize_authorized` (`status='AUTHORIZED'`, `result_entity_id=COALESCE($2,…)`, `dispatched_at`). `result_entity_id=None` (kasus `hr_payroll_param` group/variable) tetap AUTHORIZED | `…/service.py:397-420`, `…/repo.py:400-415` |
| Payload ekstra | `_attach_display` dapat menambah `payload._display` (label tampilan untuk approver); menurut komentar kode dispatcher mengabaikannya. Tidak diverifikasi per parser untuk `hr_employee` (⚠ `EmployeePayload` `extra` policy tidak dibaca) | `…/service.py:61-107` (komentar `:63`: "Dispatcher mengabaikan key ini") |

Menu & approver (gate BFF `_ENTITY_MENU` / `_ENTITY_APPROVER_MENU`, `bff/finance/monitoring.py:16-94`):

| `entity_type` | Menu maker (`_ENTITY_MENU`) | Menu approver (`_ENTITY_APPROVER_MENU`) |
|---|---|---|
| `donor_individual` / `donor_corporate` | `fundraising.donor.individual` / `fundraising.donor.corporate` | `fundraising.approval.master` |
| `zisam_internal` / `zisam_external` | `fundraising.account-manager.internal` / `.external` | `fundraising.approval.master` |
| `collection_target` | `fundraising.target.collection` | `fundraising.approval.target` |
| `ga_asset_depreciation` | `generalaffair.asset.depreciation` | `generalaffair.approval.asset` |
| `ga_asset_mutation` | `generalaffair.asset.list` | `generalaffair.approval.asset` |
| `hr_employee` | `hr.employees` | `hr.approval.employee` |
| `hr_payroll_param` | per `payload.kind`: `hr.payroll.parameter-groups` (group), `hr.payroll.parameters` (item), `hr.payroll.schemes` (scheme), `hr.payroll.variables` (variable) — `_PAYROLL_PARAM_KIND_MENU`, `bff/finance/monitoring.py:185-190` | `hr.approval.payroll_param` |
| `hr_salary_slip` | `hr.payroll.slips` | `hr.approval.salary_slip` |

Menu key terdaftar di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` (mis. baris 115-148, 175-207).
Pemegang `finance.monitoring.authorization:edit` dapat memutuskan semua entity **kecuali** yang menu approver-nya tidak
dimilikinya (`deny_entity_type`, `bff/finance/monitoring.py:236-243`).

---

<a id="donor_individual"></a>
## donor_individual — Tambah / ubah Donatur Individu

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `create_individual_from_payload` → `_dispatch(ENTITY_INDIVIDUAL, …)` — `fundraising/donors/authorization.py:131-132`, `:103-128`; menulis lewat `service.create_individual` (`fundraising/donors/service.py:847`) / `service.update_individual` (`:954`) |
| Menu / layar asal | `fundraising.donor.individual` — layar Donatur Individu (tambah/ubah) |
| Menu approver | `fundraising.approval.master` (SPVPHP) |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | Tidak |
| Hold guard | `individual_submit_guard` (`authorization.py:191-192`, `_submit_guard` `:156-188`): pre-validasi (422) + untuk `update`: `SELECT … FOR UPDATE` baris donor + cek submission lain `PENDING/PROCESSING` dengan `payload->>'donor_id'` sama (409). `create`: tidak ada objek untuk di-hold |
| `result_entity_id` | `donorid` (create: id baru; update: `payload.donor_id`) |
| Batas transaksi | **Dua tahap**: (1) `check_individual_rules` (SELECT NIP) berjalan di **koneksi lain, di luar transaksi**; (2) tulis donor di satu `get_pool().acquire()` + `conn.transaction()` (`service.py:868-869` create, `:977-978` update). Lock: `FOR UPDATE` pada baris `fund.custom_idgen (DONOR,'P')` (HF.2a) — melingkupi sampai commit. Tidak ada `FOR UPDATE` pada `fund.donor` di dispatcher |
| `payload` | `action` (`create`\|`update`, default `create`), `donor_id` (wajib bila `update`), `before` (diabaikan), lalu field form = `CreateUpdateIndividualBody` (`donors/schema.py:173-221`): `donor_name`*, `identity_number`, `gender`, `join_date`, `birth_place`, `birth_date`, `religion`, `marital_state`, `mobile_phone`, `phone_number`, `fax`, `email`, `npwp`, `npwz`, `status`, `status_rumah`, `is_internal_employee`, `work_identity_number`, `work_area_id`, `work_area_id_initial`, `work_unit`, `work_position`, `work_business_area`, `economic_sector`, `fwork_id`, `donor_group`, `id_negara`, `id_propinsi`, `address_*`, `id_propinsi_office`, `office_*`, `corporate_name`, `job_position`, `couple_name`, `child`, `marketer_id`, `bank_accounts[]`, `commitments[]`. `branch_code` payload **ditimpa** dengan `submission.branch_code` (`authorization.py:115,124`); `status` pada `update` ditimpa dengan status DB (`:114`) |

### Pseudo-code

```python
def create_individual_from_payload(payload, user_id, branch_code):          # authorization.py:131
    action = payload_action(payload)               # 'create' | 'update', selain itu ValueError
    if action == 'update':
        donor_id = payload_donor_id(payload)       # int > 0 atau ValueError
        _validate(INDIVIDUAL, payload, exclude_donor_id=donor_id)
            # build_body() ; if not donor_name.strip(): ValueError
            # check_individual_rules(body, exclude_donor_id)   -> sql("DI.1b")  (di luar transaksi)
        row = sql("DX.1", donor_id, 'P', branch_code)                       # TANPA FOR UPDATE
        if not row: raise ValueError('Donatur Individu {id} tidak ditemukan di cabang submission')
        body = build_body(payload); body.status = row.status; body.branch_code = branch_code
        update_individual(donor_id, body):                                  # service.py:954
            if not sql("DI.4", donor_id): raise ValueError('Donatur Individu tidak ditemukan')
            check_individual_rules(body, exclude_donor_id=donor_id)         # sql("DI.1b") lagi
            with tx():                                                      # service.py:977
                sql("DI.5")  # UPDATE fund.donor
                sql("DI.6")  # UPDATE fund.individualdonor   (0 baris bila baris anak tak ada, tanpa error)
                replace_bank_accounts(...)    # HF.3
                replace_commitments(...)      # HF.4
        return donor_id
    # create
    _validate(INDIVIDUAL, payload, exclude_donor_id=None)                   # sql("DI.1a") bila NIP internal
    body = build_body(payload); body.branch_code = branch_code
    create_individual(body, input_user=user_id):                            # service.py:847
        check_individual_rules(body)                                        # sql("DI.1a") lagi (di luar transaksi)
        donor_group = body.donor_group or ('R' if body.is_internal_employee == 'T' else 'N')
        with tx():                                                          # service.py:868
            donor_id = next_id_gen('DONOR')            # HF.1a  nextval('fund.seq_donor')
            donor_no = next_donor_no('P')              # HF.2   FOR UPDATE custom_idgen
            sql("DI.2")  # INSERT fund.donor (donortype='P', input_user=maker, input_date=NOW())
            sql("DI.3")  # INSERT fund.individualdonor (identitytype='K')
            replace_bank_accounts(...)                 # HF.3
            replace_commitments(...)                   # HF.4
            return donor_id
```

### SQL (berurutan)

```sql
-- DI.1a (fundraising/donors/service.py:828-831) cek NIP unik — create (exclude_donor_id IS NULL); hanya bila is_internal_employee='T' DAN work_identity_number terisi
SELECT donorid FROM fund.individualdonor
WHERE isinternalemployee='T' AND workidentitynumber=$1;                       -- $1 = body.work_identity_number
-- ada baris => ValueError 'NIP … sudah terdaftar sebagai donatur'

-- DI.1b (service.py:836-839) idem — update (exclude_donor_id = donor_id)
SELECT donorid FROM fund.individualdonor
WHERE isinternalemployee='T' AND workidentitynumber=$1 AND donorid<>$2;       -- $2 = donor_id
-- ada baris => ValueError 'NIP … sudah terdaftar sebagai donatur lain'
-- (kedua varian dijalankan 2x per dispatch: di authorization._validate:83-87 dan di service.create/update_individual:850/961)

-- DX.1 (fundraising/donors/authorization.py:92-98) _load_donor, hanya jalur update, lock=False di dispatcher (authorization.py:109)
SELECT donorid, status FROM fund.donor
WHERE donorid = $1 AND donortype = $2 AND branchcode = $3;                    -- $2='P' ; $3 = branch_code submission (atau '')

-- DI.4 (service.py:957) hanya update, di luar transaksi
SELECT donorid FROM fund.donor WHERE donorid=$1;

-- HF.1a / HF.2 / (lihat Helper bersama) — create saja: id donor & nomor donor 'P'

-- DI.2 (service.py:873-903) INSERT fund.donor  — create
INSERT INTO fund.donor
    (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz,
     economicsector, phonenumber, fax, addressstreet, addresskelurahan,
     addresskecamatan, addresscity, addresspostalcode, addressstate,
     idpropinsi, idnegara, marketerid, donortype, input_user, input_date)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,'P',CAST($21 AS VARCHAR),
        CASE WHEN CAST($21 AS VARCHAR) IS NULL THEN NULL ELSE NOW() END);
-- $1 id (HF.1a)  $2 donor_no (HF.2)  $3 upper(donor_name)  $4 status or 'A'  $5 branch_code submission
-- $6 join_date (date.fromisoformat atau NULL)  $7 npwp or ''  $8 npwz or ''  $9 economic_sector or ''
-- $10 phone_number  $11 fax  $12 address_street  $13 address_kelurahan  $14 address_kecamatan  $15 address_city
-- $16 address_postal_code  $17 '' (addressstate)  $18 id_propinsi  $19 id_negara  $20 marketer_id  $21 input_user = maker

-- DI.3 (service.py:904-946) INSERT fund.individualdonor — create
INSERT INTO fund.individualdonor
    (donorid, gender, birthplace, birthdate, identitytype, identitynumber,
     religion, maritalstate, email, mobilephone, statusrumah,
     isinternalemployee, workidentitynumber, workareaid, workareaidinitial,
     workunit, workposition, workbusinessarea, fworkid,
     donorgroup, idpropinsioffice, officeaddress, officekelurahan, officekecamatan,
     officecity, officephonenumber, officepostalcode,
     corporatename, jobposition, couplename, child)
VALUES ($1,$2,$3,$4,'K',$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27,$28,$29,$30);
-- $1 donor_id  $2 gender or ''  $3 birth_place or ''  $4 birth_date  $5 identity_number or ''  $6 religion
-- $7 marital_state or ''  $8 email or '' (TIDAK di-lowercase)  $9 mobile_phone or ''  $10 status_rumah or ''
-- $11 is_internal_employee or 'F'  $12 work_identity_number or ''  $13 work_area_id  $14 work_area_id_initial
-- $15 work_unit or ''  $16 work_position or ''  $17 work_business_area or ''  $18 fwork_id  $19 donor_group (default R/N)
-- $20 id_propinsi_office  $21 office_address  $22 office_kelurahan  $23 office_kecamatan  $24 office_city
-- $25 office_phone_number  $26 office_postal_code  $27 corporate_name  $28 job_position  $29 couple_name  $30 child
-- (urutan persis service.py:916-945; 'K' = identitytype konstan)

-- HF.3  replace_bank_accounts(conn, donor_id, body.bank_accounts)   (lihat Helper bersama)
-- HF.4  replace_commitments(conn, donor_id, body.commitments)       (lihat Helper bersama)

-- DI.5 (service.py:979-1017) UPDATE fund.donor — update
UPDATE fund.donor SET
    donorname = $1, status = $2, joindate = $3, npwp = $4, npwz = $5, economicsector = $6,
    phonenumber = $7, fax = $8, addressstreet = $9, addresskelurahan = $10, addresskecamatan = $11,
    addresscity = $12, addresspostalcode = $13, idpropinsi = $14, idnegara = $15, marketerid = $16
WHERE donorid = $17;
-- $1 upper(donor_name)  $2 body.status (= status DB hasil DX.1) or 'A'  $3 join_date  $4 npwp or ''  $5 npwz or ''
-- $6 economic_sector or ''  $7 phone_number  $8 fax  $9-$13 alamat  $14 id_propinsi  $15 id_negara  $16 marketer_id  $17 donor_id
-- Tidak menyentuh: donorno, branchcode, donortype, input_user/input_date.

-- DI.6 (service.py:1018-1082) UPDATE fund.individualdonor — update
UPDATE fund.individualdonor SET
    gender = $1, birthplace = $2, birthdate = $3, identitynumber = $4, religion = $5, maritalstate = $6,
    email = $7, mobilephone = $8, statusrumah = $9, isinternalemployee = $10, workidentitynumber = $11,
    workareaid = $12, workareaidinitial = $13, workunit = $14, workposition = $15, workbusinessarea = $16,
    fworkid = $17, idpropinsioffice = $18, officeaddress = $19, officekelurahan = $20, officekecamatan = $21,
    officecity = $22, officephonenumber = $23, officepostalcode = $24, corporatename = $25, jobposition = $26,
    couplename = $27, child = $28, donorgroup = $29
WHERE donorid = $30;
-- $7 = lower(email) (hanya di update); $29 = donor_group or ('R' if is_internal_employee=='T' else 'N'); $30 = donor_id
-- Tidak menyentuh: identitytype.
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `fund.individualdonor` | DI.1a/1b | DI.3 (create) | DI.6 (update) | – |
| `fund.donor` | DX.1, DI.4 | DI.2 (create) | DI.5 (update) | – |
| `fund.custom_idgen` | HF.2a/c | HF.2d (bila baris belum ada) | HF.2b | – |
| `fund.bankaccountlist` / `fund.donorbankaccount` | HF.3a | HF.3d/e | – | HF.3b/c |
| `fund.donorcommitment` | – | HF.4b | – | HF.4a |
| sequence `fund.seq_donor`, `seq_bankaccountlist`, `seq_donorcommitment` | `nextval` HF.1a-c | | | |

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| `action` bukan create/update; `donor_id` tak valid | `ValueError` (`authorization.py:57-72`) | revert ke PENDING + `dispatch_error` |
| nama kosong; NIP internal kosong/duplikat | `ValueError` (`authorization.py:84-87`, `service.py:823-842`) | idem; **tidak ada tulisan** (gagal sebelum transaksi tulis) |
| donor tak ditemukan di cabang submission / tipe ≠ `'P'` | `ValueError` (`authorization.py:110-111`) | idem |
| kolom melebihi `varchar(n)` / constraint DB | `asyncpg` error → di-`safe_error` jadi pesan generik | transaksi tulis rollback seluruhnya; revert PENDING |
| Posting ganda/parsial | Tidak ada parsial: semua INSERT/UPDATE dalam satu transaksi. Risiko ganda hanya pada `create` yang di-approve ulang setelah sukses — dicegah `claim_dispatch`/`dispatched_at` (mesin, [00 B6](../finance/00-authorization.md)) | – |

### Rujukan & catatan review

Rujukan: [fund/01-donor.md](../fund/01-donor.md) — Cell B3 (validasi), B5 (dispatch), Catatan review #1–#12 (semua masih berlaku pada kode 2026-12-21).

1. ⚠ **Tidak ada penguncian NIP**: cek NIP (DI.1a) di luar transaksi tulis & tanpa lock; dua submission `create` dengan NIP sama yang di-approve bersamaan keduanya lolos DI.1a (hold guard tidak menahan `create`, `authorization.py:171-173`) dan menghasilkan dua donor ber-NIP sama. Tidak ada unique index yang diverifikasi (⚠ cek `pg_indexes` `fund.individualdonor`). Sesuai TSD 01 #6.
2. ⚠ **`donortype`**: `_load_donor` memfilter `donortype='P'` (DX.1). TSD 01 #1 mencatat 73.245 donor legacy bertipe `'I'` di DB dev → `update` selalu gagal "tidak ditemukan di cabang submission". Perlu keputusan/verifikasi prod. Insert baru memakai `'P'` (DI.2).
3. ⚠ **Lost-update status**: status dibaca (DX.1) tanpa lock di luar transaksi tulis, lalu dipaksakan ke `UPDATE fund.donor SET status` (DI.5). `toggle_status` langsung di antara dua langkah itu tertimpa (jendela kecil).
4. ⚠ **`UPDATE fund.individualdonor` (DI.6) tanpa pemeriksaan jumlah baris**: donor bertipe `'P'` tanpa baris `individualdonor` diperbarui di `fund.donor` saja, tanpa error. (Bandingkan korporat yang memakai upsert, DC.4.)
5. ⚠ **`donorgroup`/`email` tidak simetris** antara create (DI.3: email tak di-lowercase) dan update (DI.6: lowercase) — sesuai TSD 01 #3/#7.
6. ⚠ **`SELECT` NIP dijalankan dua kali** per dispatch (satu di `_validate`, satu di service) — efek samping nol, hanya redundan.
7. ⚠ Edit memakai **snapshot penuh** (`or ''`) sehingga menimpa `npwz`/`marketerid` hasil jalur langsung (TSD 01 #2).
8. Tidak ada kolom pelaku pada update (`fund.donor` hanya `input_user`/`input_date` saat create = maker; `submitted_by`, bukan approver).

---

<a id="donor_corporate"></a>
## donor_corporate — Tambah / ubah Donatur Korporat

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `create_corporate_from_payload` → `_dispatch(ENTITY_CORPORATE, …)` — `fundraising/donors/authorization.py:135-136`, `:103-128`; menulis lewat `service.create_corporate` (`donors/service.py:421`) / `update_corporate` (`:488`) |
| Menu / layar asal | `fundraising.donor.corporate` |
| Menu approver | `fundraising.approval.master` |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | Tidak |
| Hold guard | `corporate_submit_guard` (`authorization.py:195-196`) — pola sama dengan individu (pre-validasi: hanya nama non-kosong; tidak ada aturan NIP, `authorization.py:84-87`) |
| `result_entity_id` | `donorid` |
| Batas transaksi | Satu `pool.acquire()` + `conn.transaction()` (`service.py:431-432` create, `:502-503` update). Lock: `FOR UPDATE` `fund.custom_idgen (DONOR,'C')` (HF.2a). Tidak ada `FOR UPDATE` pada `fund.donor` |
| `payload` | `action`, `donor_id`, `before` (meta) + `CreateUpdateCorporateBody` (`donors/schema.py:145-170`): `donor_name`*, `corporation`, `economic_sector`, `siupp`, `join_date`, `npwp`, `npwz`, `status`, `marketer_id`, `id_negara`, `id_propinsi`, `address_*`, `phone_number`, `fax`, `cp_name`, `cp_phone`, `cp_mobile`, `cp_email`, `branch_code` (ditimpa), `bank_accounts[]`, `commitments[]` |

### Pseudo-code

```python
def create_corporate_from_payload(payload, user_id, branch_code):          # authorization.py:135
    action = payload_action(payload)
    if action == 'update':
        donor_id = payload_donor_id(payload)
        _validate(CORPORATE, payload, donor_id)             # hanya: donor_name non-kosong (tanpa SQL)
        row = sql("DX.1", donor_id, 'C', branch_code)       # sama dengan DX.1 donor_individual, tipe 'C', tanpa FOR UPDATE
        if not row: raise ValueError('Donatur Korporat {id} tidak ditemukan di cabang submission')
        body = build_body(payload); body.status = row.status; body.branch_code = branch_code
        update_corporate(donor_id, body):                   # service.py:488
            if not sql("DC.0", donor_id): raise ValueError('Donatur Korporat tidak ditemukan')
            with tx():                                      # service.py:502
                sql("DC.3")   # UPDATE fund.donor
                sql("DC.4")   # INSERT … ON CONFLICT (donorid) DO UPDATE fund.corporatedonor
                replace_bank_accounts(...)   # HF.3
                replace_commitments(...)     # HF.4
        return donor_id
    _validate(CORPORATE, payload, None)
    body = build_body(payload); body.branch_code = branch_code
    create_corporate(body, input_user=user_id):             # service.py:421
        with tx():                                          # service.py:431
            donor_id = next_id_gen('DONOR')                 # HF.1a
            donor_no = next_donor_no('C')                   # HF.2
            sql("DC.1")   # INSERT fund.donor (donortype='C', input_user=maker)
            sql("DC.2")   # INSERT fund.corporatedonor
            replace_bank_accounts(...); replace_commitments(...)   # HF.3, HF.4
            return donor_id
```

### SQL (berurutan)

```sql
-- DX.1 (authorization.py:92-98) — sama dengan donor_individual, bind $2='C'; hanya update; tanpa FOR UPDATE di dispatcher
SELECT donorid, status FROM fund.donor
WHERE donorid = $1 AND donortype = $2 AND branchcode = $3;

-- DC.0 (service.py:491) hanya update, di luar transaksi
SELECT donorid FROM fund.donor WHERE donorid=$1;

-- DC.1 (service.py:436-466) INSERT fund.donor — create (kolom & bind identik DI.2, 'C' sebagai donortype)
INSERT INTO fund.donor
    (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz,
     economicsector, phonenumber, fax, addressstreet, addresskelurahan,
     addresskecamatan, addresscity, addresspostalcode, addressstate,
     idpropinsi, idnegara, marketerid, donortype, input_user, input_date)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,'C',CAST($21 AS VARCHAR),
        CASE WHEN CAST($21 AS VARCHAR) IS NULL THEN NULL ELSE NOW() END);

-- DC.2 (service.py:467-480) INSERT fund.corporatedonor — create
INSERT INTO fund.corporatedonor
    (donorid, corporation, siupp, cpname, cpemail, cpphonenumber, cpmobilenumber)
VALUES ($1,$2,$3,$4,$5,$6,$7);
-- $2 corporation or ''  $3 siupp or ''  $4 cp_name or ''  $5 cp_email or ''  $6 cp_phone or ''  $7 cp_mobile or ''

-- DC.3 (service.py:504-542) UPDATE fund.donor — update (kolom & bind sama dengan DI.5; $2 = status DB)
UPDATE fund.donor SET
    donorname = $1, status = $2, joindate = $3, npwp = $4, npwz = $5, economicsector = $6,
    phonenumber = $7, fax = $8, addressstreet = $9, addresskelurahan = $10, addresskecamatan = $11,
    addresscity = $12, addresspostalcode = $13, idpropinsi = $14, idnegara = $15, marketerid = $16
WHERE donorid = $17;

-- DC.4 (service.py:543-563) upsert fund.corporatedonor — update
INSERT INTO fund.corporatedonor
    (donorid, corporation, siupp, cpname, cpemail, cpphonenumber, cpmobilenumber)
VALUES ($1,$2,$3,$4,$5,$6,$7)
ON CONFLICT (donorid) DO UPDATE SET
    corporation = EXCLUDED.corporation, siupp = EXCLUDED.siupp, cpname = EXCLUDED.cpname,
    cpemail = EXCLUDED.cpemail, cpphonenumber = EXCLUDED.cpphonenumber, cpmobilenumber = EXCLUDED.cpmobilenumber;
-- ⚠ butuh unique/PK pada fund.corporatedonor(donorid) — tidak diverifikasi ke DDL (lihat docs/reference/datadictionary/fund.md)

-- HF.1a, HF.2 (create); HF.3, HF.4 (create & update) — lihat Helper bersama
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `fund.donor` | DX.1, DC.0 | DC.1 | DC.3 | – |
| `fund.corporatedonor` | – | DC.2, DC.4 (upsert) | DC.4 | – |
| `fund.custom_idgen` | HF.2a/c | HF.2d | HF.2b | – |
| `fund.bankaccountlist`, `fund.donorbankaccount` | HF.3a | HF.3d/e | – | HF.3b/c |
| `fund.donorcommitment` | – | HF.4b | – | HF.4a |

### Kegagalan

Sama dengan [donor_individual](#donor_individual) minus aturan NIP. `ValueError` (nama kosong, donor tak ditemukan, `action` tak valid) dan error DB
(`varchar` overflow, dsb.) → revert PENDING + `dispatch_error`. Satu transaksi → tidak ada tulisan parsial.

### Rujukan & catatan review

Rujukan: [fund/01-donor.md](../fund/01-donor.md) (Cell B3/B5, Catatan review #1–#12).

1. ⚠ Catatan donor_individual #2 (lost-update status), #3 (snapshot penuh menimpa `npwz`), dan #2 `donortype` (di DB dev ada 1 donor `'C'`) berlaku sama.
2. ⚠ `donor_name.upper()` selalu dipaksa kapital pada INSERT/UPDATE (DC.1/DC.3), sehingga perubahan huruf kecil dari form hilang diam-diam.
3. ⚠ `update_corporate` mengisi `status = body.status or 'A'` (DC.3): bila status DB `NULL`/kosong, `update` mengaktifkan donor (`'A'`) tanpa sengaja.
4. ⚠ `joindate` invalid/kosong → `NULL` tanpa error (kedua jalur), sesuai TSD 01 #7.

---

<a id="zisam_internal"></a>
<a id="zisam_external"></a>
## zisam_internal & zisam_external — ZIS Account Manager (marketer) Internal / Independen

Kedua entity memakai **satu** fungsi `_dispatch(entity_type, …)` (`fundraising/account_manager/authorization.py:231-280`); perbedaan hanya
pada tipe (`'I'`/`'E'`), sumber identitas, dan kolom `UPDATE`/`INSERT`. Dokumen ini membahasnya bersama dan menandai varian.

| Item | `zisam_internal` | `zisam_external` |
|---|---|---|
| Fungsi dispatcher | `create_internal_from_payload` (`authorization.py:283-284`) | `create_external_from_payload` (`:287-288`) |
| Menu / layar asal | `fundraising.account-manager.internal` | `fundraising.account-manager.external` |
| Menu approver | `fundraising.approval.master` | `fundraising.approval.master` |
| Limit / `transactioncode` | Tidak ada (selalu PENDING) | idem |
| `pass_authorizer` | Tidak | Tidak |
| Hold guard | `internal_submit_guard` (`:354-355`; `_submit_guard` `:309-351`): 422 bila payload tak valid; `FOR UPDATE` marketer (edit) + 409 bila ada submission PENDING/PROCESSING dengan `account_manager_id` sama; **plus** advisory lock `zisam_internal:<employee_id>` + 409 bila ada submission lain dengan `employee_id` sama; lalu `_prepare` (validasi DB) | `external_submit_guard` (`:358-359`): sama tanpa bagian `employee_id` |
| `result_entity_id` | `marketerid` | `marketerid` |
| Batas transaksi | **Satu** `transaction()` (`authorization.py:234`) mencakup validasi + seluruh tulis. Lock: `FOR UPDATE` marketer (edit); advisory xact lock `hashtext('zisam_internal:<employee_id>')` (internal); `FOR UPDATE` baris `fund.id_gen` (`MARKETER`, `MARKETERTARGET`) dan `fund.custom_idgen` (`MARKETER`,`I`/`E`) | idem tanpa advisory lock karyawan |
| `payload` | `action` (`create`\|`edit`), `account_manager_id` (wajib bila `edit`), `employee_id`*, `supervisor_id`, `join_date`, `targets[]` = `{target_id?, year, target_amount}` (`account_manager/schema.py:38-106`). **Nama/alamat/HP dari klien diabaikan** — selalu dari `personalia` | `action`, `account_manager_id`, `name`*, `address`, `mobile_phone`, `marketer_kind` (`C`\|`P`), `cp_name`, `cp_phone`, `supervisor_id`, `join_date`, `targets[]` (`schema.py:109-155`). Bila `marketer_kind='P'`, `cp_name`/`cp_phone` dipaksa `''` |

### Pseudo-code

```python
def _dispatch(entity_type, payload, user_id, branch_code):                   # authorization.py:231
    model = parse_payload(entity_type, payload)       # pydantic; ValidationError -> ValueError
        # create: wajib >=1 target; tahun target unik; target_id unik     (schema.py:79-92)
        # edit  : wajib account_manager_id > 0
    mtype = 'I' if internal else 'E'
    with tx():                                                               # authorization.py:234
        if model.action == 'edit':
            mid = model.account_manager_id
            row = sql("ZM.1", mid, mtype, branch_code)           # FOR UPDATE
            if not row: raise ValueError('… {mid} tidak ditemukan di cabang submission')
            cols = _prepare(entity_type, model, conn, self_id=mid)
            existing_ids = _check_target_ids(conn, mid, model)   # sql("ZM.7") — kedua kali
            if internal: sql("ZM.8a")   # UPDATE marketer (termasuk employeeid)
            else:        sql("ZM.8b")   # UPDATE marketer (jenismarketer, cp*)
            _replace_targets(conn, mid, model, existing_ids)     # ZM.9 / ZM.10 / ZM.11
            return mid
        cols = _prepare(entity_type, model, conn, self_id=None)
        mid  = next_id_gen('MARKETER')                          # HF.1d–g  (fund.id_gen, BUKAN sequence)
        code = _next_marketer_code(conn, mtype)                 # ZM.12a–d
        sql("ZM.13")                                            # INSERT fund.marketer (status 'A', branchcode = submission)
        _replace_targets(conn, mid, model, set())               # hanya cabang INSERT (ZM.10)
        return mid

def _prepare(entity_type, model, conn, self_id):                             # authorization.py:133
    cols = {supervisiorid: model.supervisor_id, joindate: datetime(model.join_date) or None}
    if model.supervisor_id is not None:
        _check_supervisor(conn, model.supervisor_id, self_id):
            row = sql("ZM.2", supervisor_id)
            if not row:               raise ValueError('Supervisor tidak ditemukan')
            if row.status != 'A':     raise ValueError('Supervisor harus berstatus aktif')
            if self_id is None: return
            if supervisor_id == self_id: raise ValueError('Supervisor tidak boleh diri sendiri')
            walk rantai: cur = row.supervisiorid; while cur and len(seen) <= 1000:
                if cur == self_id: raise ValueError('… membentuk siklus …')
                if cur in seen: break
                seen.add(cur); cur = sql("ZM.3", cur).supervisiorid
    if internal:
        sql("ZM.4", f'zisam_internal:{employee_id}')            # advisory xact lock
        ident = _employee_identity(...)                          # sql("ZM.5"); tolak bila karyawan tak ada /
                                                                 #   nama kosong / > 40 / HP kosong / > 14
        if sql("ZM.6", employee_id, self_id?): raise ConflictError('Karyawan ini sudah terdaftar sebagai … Internal')
        cols += {employeeid, marketername, marketeraddress[:200], marketermobilephone}   # dari personalia
    else:
        cols += {marketername, marketeraddress, marketermobilephone, jenismarketer, cpname, cpphonenumber}  # dari payload
    if self_id is not None:
        _check_target_ids(conn, self_id, model)                  # sql("ZM.7"); target_id harus milik marketer ini
    return cols
```

### SQL (berurutan)

```sql
-- ZM.1 (authorization.py:164-170) _load_marketer(lock=True) — edit saja
SELECT marketerid, status FROM fund.marketer
WHERE marketerid = $1 AND marketertype = $2 AND branchcode = $3 FOR UPDATE;   -- $2 'I'|'E' ; $3 branch_code submission

-- ZM.2 (authorization.py:98-101) cek supervisor — bila supervisor_id diisi
SELECT marketerid, status, supervisiorid FROM fund.marketer WHERE marketerid = $1;

-- ZM.3 (authorization.py:118) telusur rantai supervisor — edit saja, berulang (maks 1000 iterasi)
SELECT supervisiorid FROM fund.marketer WHERE marketerid = $1;

-- ZM.4 (authorization.py:70) HANYA internal — serialisasi per karyawan sampai akhir transaksi
SELECT pg_advisory_xact_lock(hashtext($1)) AS locked;                          -- $1 = 'zisam_internal:<employee_id>'

-- ZM.5 (authorization.py:75-80) HANYA internal — identitas dari personalia (body klien tak dipercaya)
SELECT i.individuname AS name, i.addressstreet AS address, i.mobilenumberpersonal AS mobile_phone
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE e.employeeid = $1;

-- ZM.6 (authorization.py:141-146) HANYA internal — satu marketer internal per karyawan (create: tanpa kondisi diri; edit: tambah `AND marketerid <> $2`)
SELECT marketerid FROM fund.marketer WHERE marketertype = 'I' AND employeeid = $1 [AND marketerid <> $2] LIMIT 1;

-- ZM.7 (authorization.py:123-125) _check_target_ids — edit (dipanggil di _prepare lalu sekali lagi di _dispatch:241)
SELECT targetid FROM fund.marketertarget WHERE marketerid = $1;

-- ZM.8a (authorization.py:244-251) UPDATE marketer INTERNAL — edit
UPDATE fund.marketer SET marketername = $1, marketeraddress = $2, marketermobilephone = $3,
       employeeid = $4, supervisiorid = $5, joindate = $6
WHERE marketerid = $7 AND marketertype = $8 AND branchcode = $9;
-- $1-$3 snapshot personalia (ZM.5)  $4 employee_id payload  $5 supervisor_id  $6 join_date  $7 mid  $8 'I'  $9 branch_code

-- ZM.8b (authorization.py:253-261) UPDATE marketer EXTERNAL — edit
UPDATE fund.marketer SET marketername = $1, marketeraddress = $2, marketermobilephone = $3,
       supervisiorid = $4, jenismarketer = $5, cpname = $6, cpphonenumber = $7, joindate = $8
WHERE marketerid = $9 AND marketertype = $10 AND branchcode = $11;
-- status / marketertype / marketercode TIDAK disentuh (komentar :242)

-- HF.1d–g  next_id_gen('MARKETER', 'fund.marketer', 'marketerid')  — create (lihat Helper bersama; lewat fund.id_gen)

-- ZM.12 (authorization.py:175-199) _next_marketer_code(conn, 'I'|'E')
-- ZM.12a
SELECT last_id FROM fund.custom_idgen WHERE idname = 'MARKETER' AND idcode = $1 FOR UPDATE;     -- $1 'I'|'E'
-- ZM.12b (bila baris ada)
UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'MARKETER' AND idcode = $2;            -- $1 = last_id+1
-- ZM.12c (bila belum ada)
SELECT COALESCE(MAX(CASE WHEN SUBSTRING(marketercode, 2) ~ '^[0-9]+$'
       THEN CAST(SUBSTRING(marketercode, 2) AS INTEGER) ELSE 0 END), 0) AS mx
FROM fund.marketer WHERE marketercode LIKE $1;                                                  -- $1 = prefix || '%'
-- ZM.12d
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('MARKETER', $1, $2, 'F');
-- kode = prefix || zfill(7), mis. I0000012

-- ZM.13 (authorization.py:268-278) INSERT fund.marketer — create
INSERT INTO fund.marketer(marketerid, marketertype, marketercode, marketername,
  marketeraddress, marketermobilephone, employeeid, supervisiorid, jenismarketer,
  cpname, cpphonenumber, joindate, status, branchcode)
VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, 'A', $13);
-- $2 'I'|'E'  $3 code (ZM.12)  $4-$6 nama/alamat/HP  $7 employeeid (NULL untuk external)  $8 supervisor  $9 jenismarketer (NULL untuk internal)
-- $10-$11 cp (NULL untuk internal)  $12 joindate  $13 branch_code submission (maker), bukan approver

-- ZM.9 (authorization.py:210-214) _replace_targets: baris target dengan target_id (update)
UPDATE fund.marketertarget SET year = $1, targetamount = $2 WHERE targetid = $3 AND marketerid = $4;
-- ZM.10 (authorization.py:217-222) target baru (tanpa target_id): id via HF.1d–g (id_gen 'MARKETERTARGET'), realisasi 0
INSERT INTO fund.marketertarget(targetid, marketerid, year, targetamount, realizationamount)
VALUES($1, $2, $3, $4, 0);
-- ZM.11 (authorization.py:225-228) hapus target yang ada di DB tetapi tidak di payload (existing_ids − keep)
DELETE FROM fund.marketertarget WHERE targetid = $1 AND marketerid = $2;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `fund.marketer` | ZM.1, ZM.2, ZM.3, ZM.6, ZM.12c | ZM.13 (create) | ZM.8a/8b (edit) | – |
| `fund.marketertarget` | ZM.7 | ZM.10 | ZM.9 | ZM.11 |
| `personalia.employee`, `personalia.individu` | ZM.5 (internal) | – | – | – |
| `fund.id_gen` | HF.1d/f | HF.1g | HF.1e | – |
| `fund.custom_idgen` | ZM.12a | ZM.12d | ZM.12b | – |

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| payload tak lolos pydantic (tahun duplikat, tanpa target saat create, nama kosong, dst.) | `ValueError` via `parse_payload` (`authorization.py:55-59`) | revert PENDING (sebelum transaksi dibuka → nol tulisan) |
| marketer tak ada di cabang submission; supervisor tak ada/nonaktif/siklus; karyawan tak ada, nama/HP kosong atau kelebihan panjang; karyawan sudah terdaftar; `target_id` bukan milik marketer | `ValueError` / `ConflictError(ValueError)` (di dispatcher keduanya hanyalah `ValueError`; pemetaan 409 hanya di guard) | transaksi rollback; revert PENDING |
| error DB (PK bentrok id_gen, overflow kolom) | `asyncpg` error | rollback; revert PENDING |
| parsial / ganda | Tidak ada parsial (satu transaksi). `create` ganda dicegah klaim dispatch (mesin) dan, untuk internal, ZM.6 + advisory lock | – |

### Rujukan & catatan review

Rujukan: [fund/02-account-manager.md](../fund/02-account-manager.md) (Cell B3 validasi, B5 dispatch, Catatan review #1–#13).

1. ⚠ **ID dari `fund.id_gen`, bukan sequence** (HF.1d–g): counter terpisah dari `MAX(PK)`; jika baris `id_gen` untuk `MARKETER`/`MARKETERTARGET` sudah ada, `MAX(marketerid)` tidak dicek. Data yang disisipkan di luar jalur ini (migrasi/seed) berpotensi memicu PK bentrok → dispatch gagal PENDING berulang (TSD 02 #11). Verifikasi nilai `last_id` vs `MAX(marketerid)`/`MAX(targetid)` di prod.
2. ⚠ **`_check_target_ids` dijalankan dua kali** pada `edit` (`_prepare` :157-158 dan `_dispatch` :241) — redundan; hasil sama karena `FOR UPDATE` marketer.
3. ⚠ **Edit internal menimpa snapshot nama/alamat/HP dari `personalia`** dan dapat mengganti `employeeid` (ZM.8a) — TSD 02 #5 tetap berlaku.
4. ⚠ **`UPDATE` mengosongkan `supervisiorid`/`joindate`** bila tak dikirim (ZM.8a/8b `$5`/`$6`) — TSD 02 #6.
5. ⚠ **Replace-set target**: target di DB yang tidak ada di payload **dihapus** (ZM.11), termasuk `realizationamount`-nya. Maker dengan form usang dapat menghapus target hasil edit lain.
6. ⚠ **Tidak ada kolom pelaku** di `fund.marketer`; `user_id` diterima dispatcher tetapi tidak ditulis (docstring `authorization.py:13-15`).
7. ⚠ **Pemeriksaan siklus supervisor** hanya pada `edit` (`self_id` tak-None); pada `create` tak perlu (objek belum ada). Rantai dibatasi 1000 langkah (`_MAX_CHAIN`).
8. ⚠ `ConflictError` pada dispatcher tidak menjadi 409 (hanya di guard) — approver melihat `dispatch_error` biasa.

---

<a id="collection_target"></a>
## collection_target — Target Penghimpunan (per periode × produk)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `create_collection_target_from_payload` — `fundraising/collection_target/authorization.py:121-146` |
| Menu / layar asal | `fundraising.target.collection` (maker = ADM, aksi `edit`) |
| Menu approver | `fundraising.approval.target` (menu izin tanpa halaman; komentar kode: SPVADM) |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | Tidak |
| Hold guard | `collection_target_submit_guard` (`authorization.py:164-186`): 422 bila payload/periode/produk tak valid; `SELECT … FOR UPDATE` baris periode + 409 bila submission lain PENDING/PROCESSING dengan `payload->>'period_id'` sama |
| `result_entity_id` | `period_id` |
| Batas transaksi | Satu `transaction()` (`authorization.py:130`). Lock: `FOR UPDATE` baris `fund.colltargetperiod` (CT.1) — **sama dengan yang diambil guard** (komentar TSD 03 #5: sengaja agar entity ber-hold tak bypass limit) |
| `payload` | `{action:'edit' (default), period_id, period_year?, items:[{product_id, target_amount}]}` (`authorization.py:71-92`). `period_year` **tidak dibaca**. `target_amount` dikuantisasi 2 desimal, 0 ≤ x ≤ 9999999999999999.99 |

### Pseudo-code

```python
def create_collection_target_from_payload(payload, user_id, branch_code):    # authorization.py:121
    period_id, items = parse_payload(payload)       # ValueError: action != 'edit', period_id/product_id tak valid,
                                                    #   items kosong/duplikat, target negatif/kosong/NaN/terlalu besar
    with tx():                                                             # authorization.py:130
        _validate_db(conn, period_id, items, lock=True):
            if not sql("CT.1", period_id): raise ValueError('Periode target {id} tidak ditemukan')
            valid = sql("CT.2", ids, PRODUCT_TYPES, PRODUCT_DETAIL)
            if ada produk tak valid: raise ValueError('Produk bukan produk target penghimpunan (tipe C/Z detail): …')
        for product_id, amount in items:
            sql("CT.3", product_id, period_id, amount)       # upsert per item
        sql("CT.4", period_id)                               # periodamount = SUM(target periode)
    return period_id
```

### SQL (berurutan)

```sql
-- CT.1 (authorization.py:99-102) lock=True di dispatcher
SELECT periodid FROM fund.colltargetperiod WHERE periodid = $1 FOR UPDATE;

-- CT.2 (authorization.py:105-110)
SELECT productid FROM transaction.product
WHERE productid = ANY(CAST($1 AS INTEGER[]))
AND producttype = ANY(CAST($2 AS TEXT[])) AND isdetail = $3;
-- $1 = daftar product_id payload ; $2 = list(PRODUCT_TYPES) ; $3 = PRODUCT_DETAIL
-- (konstanta di fundraising/collection_target/service.py — nilainya tidak dibaca di dokumen ini; TSD 03: tipe 'C'/'Z', isdetail 'T')

-- CT.3 (authorization.py:133-138) per item, berurutan sesuai payload
INSERT INTO fund.colltarget (productid, periodid, targetamount)
VALUES ($1, $2, $3)
ON CONFLICT (periodid, productid) DO UPDATE SET targetamount = EXCLUDED.targetamount;
-- targetid terisi default sequence fund.colltarget_targetid_seq; UNIQUE(periodid, productid) —
-- keduanya dari infra/db/migrations/fund/V002__colltarget_sequence_unique.sql (data dictionary fund.md masih menampilkan PK targetid tanpa default → ⚠ dictionary usang)
-- branchcode TIDAK diisi

-- CT.4 (authorization.py:140-145)
UPDATE fund.colltargetperiod SET periodamount = (
  SELECT COALESCE(SUM(targetamount), 0) FROM fund.colltarget WHERE periodid = $1
) WHERE periodid = $1;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `fund.colltargetperiod` | CT.1 | – | CT.4 | – |
| `transaction.product` | CT.2 | – | – | – |
| `fund.colltarget` | CT.4 (subselect) | CT.3 | CT.3 (`ON CONFLICT`) | – |

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| payload tak valid | `ValueError` (`authorization.py:41-92`) | revert PENDING; nol tulisan |
| periode hilang / produk bukan C/Z detail | `ValueError` (`:103`, `:114-116`) | rollback; revert PENDING |
| `ON CONFLICT` tanpa unique constraint (bila V002 belum diapply) | `asyncpg.InvalidColumnReferenceError` | rollback; revert PENDING — ⚠ pastikan V002 diapply di tiap lingkungan |
| ganda/parsial | Tidak ada parsial; dispatcher idempoten (upsert) bila dijalankan ulang | – |

### Rujukan & catatan review

Rujukan: [fund/03-collection-target.md](../fund/03-collection-target.md) (Catatan review #1–#8 tetap berlaku).

1. ⚠ **Tidak ada DELETE target**: produk tidak bisa dihapus dari periode; set 0 menulis baris 0 (TSD 03 #2).
2. ⚠ **`periodamount` menjumlah seluruh baris periode** (CT.4), termasuk produk di luar filter C/Z-detail (data legacy) → bisa ≠ jumlah baris yang tampil di UI (TSD 03 #3).
3. ⚠ **`branchcode` kolom ada tetapi tidak diisi** CT.3 (TSD 03 #1). Data dictionary `fund.md` memuat 5 kolom termasuk `branchcode varchar(5)`.
4. ⚠ Dependensi migrasi: dispatcher **memerlukan** `fund/V002__colltarget_sequence_unique.sql` (seed `seed-entity-config-collection-target.sql:5` memperingatkan urutan apply). Verifikasi bahwa prod sudah menerapkannya.
5. Jejak pelaku hanya di `otorisasi.submission`/`approval_log`; `fund.colltarget` tanpa kolom pelaku.

---

<a id="ga_asset_depreciation"></a>
## ga_asset_depreciation — Proses Depresiasi Aset Tetap (+ jurnal GL `GT`)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `dispatch_depreciation` — `generalaffair/assets/authorization.py:198-206` → `service.execute_depreciation_tx` (`generalaffair/assets/service.py:658-749`) |
| Menu / layar asal | `generalaffair.asset.depreciation` (maker GA/ADM) |
| Menu approver | `generalaffair.approval.asset` (seed: SPVGA — lihat catatan review #8 TSD 01b) |
| Limit / `transactioncode` | Tidak ada (selalu PENDING). Jurnal yang diposting memakai `transactioncode='GT'` (INSERT GD.10d), **bukan** untuk limit |
| `pass_authorizer` | Tidak. Approver yang ditulis ke tabel = konstanta `'OTORISASI'` (`authorization.py:206`) |
| Hold guard | `depreciation_submit_guard` (`authorization.py:118-155`): advisory lock `ga_depr:<cabang>:<tahun>`, 409 bila submission lain (cabang+tahun sama) PENDING/PROCESSING, hitung ulang jadwal `strict=True` + `FOR UPDATE` aset, lalu menulis `summary`/`preview_rows` ke payload. **Tidak ada advisory lock di dispatcher** (hanya `FOR UPDATE` aset) |
| `result_entity_id` | `processid` (`personalia.depreciationprocesslog`) |
| Batas transaksi | **Satu** `transaction()` (`service.py:668`) mencakup: kalkulasi (SELECT `FOR UPDATE OF d, f` pada `depreciableasset`/`fixedasset` seluruh aset jatuh tempo cabang), tulis personalia, **dan** posting GL (`transaction.*`). Lock jurnal: `pg_advisory_xact_lock_shared(hashtext('isf:accounting_close'))` (HG.1) — bentrok dengan Tutup Buku (lock exclusive) |
| `payload` | Dibaca **hanya** `year` (2000–2100) dan `branch_code` (dari submission, di-UPPER) via `canonical_depr_key` (`authorization.py:49-69`). `summary`, `preview_rows`, `rows`, `total_amount`, `before` dibuang/diabaikan — **angka dihitung ulang** server saat dispatch |

### Pseudo-code

```python
def dispatch_depreciation(payload, user_id, branch_code):                    # authorization.py:198
    branch, year = canonical_depr_key(dict(payload), branch_code)   # ValueError: year/branch tak valid
    return execute_depreciation_tx(branch, year, maker_user_id=user_id, approver_user_id='OTORISASI')

def execute_depreciation_tx(branch, year, maker_user_id, approver_user_id, today=None):   # service.py:658
    process_date = today or date.today()                            # tanggal server lokal (bukan UTC)
    with tx():                                                      # service.py:668
        calc = calculate_depreciation_schedule(branch, year, today=process_date, conn=conn,
                                               for_update=True, strict=True):              # service.py:491
            cutoff = min(date(year,12,31), process_date)
            day  = sql("GD.1");  yr = sql("GD.2", str(year))
            assets = sql("GD.3", branch, cutoff)                     # FOR UPDATE OF d, f
            gli    = sql("GD.4", container_ids)      if ada
            exist  = sql("GD.5", asset_ids)          if ada
            for asset in assets:
                skip bila bukan depreciable / masa manfaat <= 0 / next_depr > min(cutoff, retire_date)
                resolve_asset_gl_accounts(category, fund_entity, gli_map)   # ValueError (strict) bila DEPR_*/COST_* kosong/'NA'
                cur = next_depr
                while cur <= max_asset_date and seq < lifetime and book_val > 0:
                    if (asset_id, cur) in exist: cur = tgl15(cur+1 bulan); continue
                    amt = compute_depreciation_amount(...); if amt <= 0: break; amt = min(amt, book_val)
                    err = validate_accounting_period(cur, day, yr)   # pratinjau; strict => ValueError
                    append row; cur = tgl15(cur + 1 bulan)
            coa = sql("GD.6", needed_accounts); inst = sql("GD.7", branch, needed_accounts)
            for acct in needed: if acct not in coa or acct not in inst: ValueError (strict)
            if not rows: ValueError('Tidak ada aset yang jatuh tempo depresiasi …')    # strict
        process_id = sql("GD.8")                                      # nextval + INSERT depreciationprocesslog
        for r in rows:                                                # satu iterasi = 1 aset × 1 bulan
            personalia_tx_id, personalia_tx_no = sql("GD.9")          # 2 nextval + 4 INSERT personalia
            core_tx_id = post_depreciation_gl(...)                    # GD.10 (+HG.1, HG.2)  -> INSERT jurnal GT D/K
            sql("GD.11", personalia_tx_id, core_tx_id)                # UPDATE personalia.transaction.core_transactionid
            final_state[asset_id] = {seq, accum, book, 'N' if seq>=lifetime or book<=0 else 'A', last, next=tgl15(+1 bln)}
        for asset_id, st in final_state: sql("GD.12a"); sql("GD.12b")
    return process_id

def post_depreciation_gl(...):                                      # gl_posting.py:48
    if amount NaN/inf/<=0: raise ValueError('Nominal posting jurnal depresiasi harus > 0')
    period = assert_posting_date_open(conn, tx_date)                 # HG.1 -> PeriodClosedError bila hari ditutup/tak ada
    batch  = sql("GD.10a")  or (sql("GD.10b"))                       # reuse batch EXT cabang+tanggal proses yang belum ditutup
    ids = 4 nextval (GD.10c);  sql("GD.10d"); sql("GD.10e"); sql("GD.10f"); sql("GD.10g")
    for (D biaya, K akumulasi): nextval + sql("GD.10h")
    write_journal(...)                                               # HG.2 : resolve akun/instance, assert_balanced, INSERT journal + 2 journalitem
```

### SQL (berurutan)

```sql
-- GD.1 (generalaffair/assets/repo.py:752-767)
SELECT periode_code, fl_accountingperiode, fl_accountingyear, datevalue, periode_status
FROM transaction.accountingday WHERE periode_status = 'A' ORDER BY datevalue DESC LIMIT 1;

-- GD.2 (repo.py:770-779)
SELECT periode_code, description, periode_status FROM transaction.accountingyear
WHERE periode_code = $1 LIMIT 1;                                            -- $1 = str(year)

-- GD.3 (repo.py:783-831) — mengunci semua aset aktif jatuh tempo di cabang
SELECT d.deprassetid AS asset_id, d.deprassetregnumber AS register_number, d.deprassetname AS asset_name,
       d.branchcode AS branch_code, COALESCE(d.depreciationsequence, 0) AS depreciation_sequence,
       COALESCE(d.depreciationaccumvalue, 0) AS depreciation_accum_value, d.deprassetstate AS depreciation_state,
       f.fatypeid AS asset_type_id, f.fixedassetcategory AS category, f.fundentity AS fund_entity, f.model,
       f.initvalue AS init_value, f.bookvalue AS book_value, f.depreciationvalue AS depreciation_value,
       CAST(f.nextdeprdate AS DATE) AS next_depr_date, CAST(f.lastdeprdate AS DATE) AS last_depr_date,
       f.fixedassetstatus AS status, CAST(f.retiredate AS DATE) AS retire_date, ft.fatypename AS asset_type_name,
       COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
       COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
       ft.glicontainerid AS gli_container_id
FROM personalia.depreciableasset d
INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
WHERE d.deprassettype = 'F' AND d.deprassetstate = 'A' AND f.fixedassetstatus = '1'
  AND d.branchcode = $1 AND f.nextdeprdate IS NOT NULL AND CAST(f.nextdeprdate AS DATE) <= $2
ORDER BY d.deprassetid ASC
FOR UPDATE OF d, f;                                                          -- $1 branch ; $2 cutoff = min(31-Des tahun, hari ini)

-- GD.4 (repo.py:838-850) hanya bila ada gli_container_id
SELECT glicontainerid, glimembercode, description, accountcode, accountname
FROM personalia.glinterfacemember WHERE glicontainerid = ANY(CAST($1 AS INT[]));

-- GD.5 (repo.py:888-897) hanya bila ada aset — anti-ganda per (aset, periode)
SELECT deprassetid, CAST(deprperiode AS DATE) AS depr_periode
FROM personalia.assettransactionitem
WHERE assettransitemtype = 'D' AND deprassetid = ANY(CAST($1 AS INT[]));

-- GD.6 (repo.py:204-211) hanya bila ada akun terpakai
SELECT account_code, account_name FROM transaction.account
WHERE is_detail = 'T' AND account_code = ANY(CAST($1 AS TEXT[]));

-- GD.7 (repo.py:868-880)
SELECT account_code, accountinstance_id FROM transaction.accountinstance
WHERE branch_code = $1 AND currency_code = 'IDR' AND account_code = ANY(CAST($2 AS TEXT[]))
ORDER BY accountinstance_id ASC;

-- GD.8 (repo.py:909-921) log proses
SELECT nextval('personalia.seq_depreciationprocesslog');
INSERT INTO personalia.depreciationprocesslog (processid, processdate, userid, processtime)
VALUES ($1, $2, $3, $4);                           -- $2 process_date (hari ini) ; $3 maker ; $4 utcnow()

-- GD.9 (repo.py:966-1044) per baris (aset × bulan) — personalia
SELECT nextval('personalia.seq_transaction');       -- GD.9a
SELECT nextval('personalia.seq_transactionitem');   -- GD.9b
-- tx_no = f"{depr_date.year}{depr_date.month}.{branch}.{tx_id:07d}"   (bulan TANPA zero-pad)
INSERT INTO personalia.transaction (
    transactionid, transactiondate, inputdate, editdate, inputuser, edituser,
    transactiontype, transactionno, description, referencenumber, branchcode,
    core_transactionid, authuser, authdate)
VALUES ($1, $2, $3, $3, $4, $4, 'A', $5, $6, $5, $7, NULL, $8, $3);                         -- GD.9c
-- $2 depr_date  $3 utcnow()  $4 maker[:30]  $5 tx_no[:30]  $6 description[:200]  $7 branch  $8 'OTORISASI'
INSERT INTO personalia.assettransaction (transactionid, assettranstype, processid)
VALUES ($1, 'D', $2);                                                                        -- GD.9d
INSERT INTO personalia.transactionitem (
    transactionitemid, transactionitemtype, branchcode, description, transactionid, amount)
VALUES ($1, 'A', $2, $3, $4, $5);                                                            -- GD.9e
INSERT INTO personalia.assettransactionitem (
    transactionitemid, deprassetid, assettransitemtype,
    deprcostaccount, depraccount, deprperiode, deprsequence)
VALUES ($1, $2, 'D', $3, $4, $5, $6);                                                        -- GD.9f
-- $3 cost account (biaya) ; $4 depr account (akumulasi) ; $5 depr_date ; $6 sequence

-- GD.10 (generalaffair/assets/gl_posting.py:48-250) post_depreciation_gl — per baris
-- HG.1 assert_posting_date_open(conn, tx_date)  → lihat Helper bersama (advisory shared lock + 2 SELECT accountingday)
-- GD.10a (gl_posting.py:88-101) batch EXT terbuka cabang+tanggal proses
SELECT batchid FROM transaction.transactionbatch
WHERE branchcode = $1 AND batchtag = 'EXT' AND CAST(batchdate AS DATE) = $2 AND COALESCE(isclosed, 'F') = 'F'
ORDER BY batchid DESC LIMIT 1;
-- GD.10b (gl_posting.py:105-121) bila belum ada
SELECT nextval('transaction.seq_transactionbatch');
INSERT INTO transaction.transactionbatch (
    batchid, batchno, batchdate, description, branchcode, inputer, isclosed, isposted, batchtag)
VALUES ($1, $2, $3, $4, $5, $6, 'F', 'F', 'EXT');     -- batchno = EXT-YYYYMMDD-<cabang>-<id>[:30]; deskripsi 'Batch Depresiasi Aset Tetap'
-- GD.10c (gl_posting.py:124-127)
SELECT nextval('transaction.seq_transaction');        -- core_tx_id
SELECT nextval('transaction.seq_transactionnumber');  -- seq   → transaction_no = GT-<thn>-<cabang>-<seq:07d>
SELECT nextval('transaction.seq_transactionnumber');  -- jseq  → journal_no = GT.<thn>.<bln:02d>.<jseq:07d>
SELECT nextval('transaction.seq_journalblock');       -- block_id
-- GD.10d (gl_posting.py:133-162)
INSERT INTO transaction.transaction (
    transactionid, transactiondate, transactiontime, actualdate,
    referenceno, description, inputer, transactioncode, channelcode,
    branchcode, authstatus, authuser, authdate, isposted, batchid,
    journalblockid, journalno, amount, currencycode, rate, transactionno)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'GT', '10', $8, 'T', $9, $3, 'T', $10, $11, $12, $13, 'IDR', 1.0, $14);
-- $2 process_date  $3 utcnow()  $4 tx_date (tgl 15 periode)  $5 reference_no = tx_no personalia[:30]  $7 maker  $9 'OTORISASI'
-- GD.10e (gl_posting.py:165-173)
SELECT nextval('transaction.seq_externaltransaction');
INSERT INTO transaction.externaltransaction (exttransactionid, subsystemcode, transactionid) VALUES ($1, 'ADM', $2);
-- GD.10f (gl_posting.py:176-189)
SELECT nextval('transaction.seq_transhistoryofchanges');
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');
-- GD.10g (gl_posting.py:192-202)
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'GT');
-- GD.10h (gl_posting.py:205-235) 2x: ('D', akun biaya) lalu ('C', akun akumulasi)
SELECT nextval('transaction.seq_transactionitem');
INSERT INTO transaction.transactionitem (
    transactionitemid, transactionid, branchcode, currencycode,
    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
    description, refaccountno, refaccountname, accountcode,
    glnumber, glname, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'G', $6, $7, $8, $7, $7, $8, '10');
-- $4 'D'|'C'  $5 amount  $6 description[:200]  $7 kode akun  $8 nama akun[:100]
-- HG.2 write_journal(...)  → INSERT transaction.journal + 2x transaction.journalitem (lihat Helper bersama)

-- GD.11 (repo.py:1047-1057)
UPDATE personalia.transaction SET core_transactionid = $2 WHERE transactionid = $1;

-- GD.12 (repo.py:925-963) sekali per aset setelah semua baris diproses
UPDATE personalia.depreciableasset
SET depreciationsequence = $2, depreciationaccumvalue = $3, deprassetstate = $4
WHERE deprassetid = $1 AND deprassettype = 'F';                                  -- GD.12a
UPDATE personalia.fixedasset SET bookvalue = $2, lastdeprdate = $3, nextdeprdate = $4
WHERE deprassetid = $1;                                                          -- GD.12b
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `personalia.depreciableasset` | GD.3 (`FOR UPDATE`) | – | GD.12a | – |
| `personalia.fixedasset` | GD.3 (`FOR UPDATE`) | – | GD.12b | – |
| `personalia.fixedassettype`, `glinterfacemember` | GD.3, GD.4 | – | – | – |
| `personalia.assettransactionitem` | GD.5 | GD.9f | – | – |
| `personalia.depreciationprocesslog` | – | GD.8 | – | – |
| `personalia.transaction` | – | GD.9c | GD.11 | – |
| `personalia.assettransaction`, `personalia.transactionitem` | – | GD.9d, GD.9e | – | – |
| `transaction.accountingday`, `accountingyear` | GD.1, GD.2, HG.1 | – | – | – |
| `transaction.account`, `accountinstance` | GD.6, GD.7, HG.2 | – | – | – |
| `transaction.transactionbatch` | GD.10a | GD.10b | – | – |
| `transaction.transaction` | – | GD.10d | – | – |
| `transaction.transactionitem` | – | GD.10h (2/baris) | – | – |
| `transaction.externaltransaction`, `transhistoryofchanges`, `journalblock` | – | GD.10e, 10f, 10g | – | – |
| `transaction.journal`, `journalitem` | – | HG.2 (1 journal + 2 item per baris) | – | – |

**Tidak ada** UPDATE `transaction.financialaccount`/saldo akun pada jalur ini (⚠ lihat catatan #6).

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| tahun/cabang tak valid | `ValueError` (`authorization.py:49-69`) | revert PENDING (nol tulisan) |
| mapping GL aset kosong/`'NA'`, kategori/dana tak valid | `ValueError` (strict, `service.py:545-547`) | seluruh dispatch gagal (satu aset bermasalah menggagalkan semua aset cabang) |
| periode `tx_date` ≤ hari aktif−1 / tahun akuntansi tak ada/ditutup (pratinjau `validate_accounting_period`) | `ValueError` (strict, `service.py:575-577`) | gagal sebelum tulis |
| akun tak ada di COA detail / `accountinstance` tak ada | `ValueError` (strict, `:615-623`) | idem |
| tak ada aset jatuh tempo | `ValueError` (`:625-626`) | idem |
| tanggal posting tak ada di kalender / status ∉ {A,O} / < hari aktif | `PeriodClosedError` (turunan `ValueError`) dari HG.1, **di tengah loop** | `transaction()` rollback total (log proses, jurnal baris sebelumnya ikut batal) |
| jurnal tak seimbang / akun instance hilang | `PostingConfigError` (HG.2) | rollback total |
| deadlock/lock timeout `FOR UPDATE` | `asyncpg` error | rollback; revert PENDING |
| Posting ganda | Dicegah berlapis: klaim dispatch (mesin), `FOR UPDATE` aset + GD.5 (`existing_periods`), dan unique index `uq_asset_tx_item_depr_period` (`infra/db/migrations/personalia/001_asset_depreciation_guards.sql:6`) | – |

### Rujukan & catatan review

Rujukan: [generalaffair/01b-assets-depreciation-mutation.md](../generalaffair/01b-assets-depreciation-mutation.md) — Catatan review #1–#13 **seluruhnya masih sesuai kode**. Tambahan/penegasan:

1. ⚠ **Satu jurnal GL per (aset × bulan)** — bukan satu jurnal per proses. Proses cabang dengan 100 aset × 3 bulan menghasilkan 300 `transaction.transaction` + 300 `journal`. Bukan bug, tetapi ukuran transaksi DB bisa besar dan lock `FOR UPDATE` aset bertahan lama.
2. ⚠ **Approver ditulis `'OTORISASI'`** (GD.9c `$8`, GD.10d `$9`, `journal.userid_posting`), bukan pengguna sebenarnya (TSD 01b #4). `pass_authorizer` tidak dipakai padahal tersedia di mesin.
3. ⚠ **Tidak ada advisory lock `ga_depr:*` di dispatcher**; perlindungan hanya `FOR UPDATE` aset + GD.5 + unique index. Aman, tetapi dua dispatch cabang sama akan saling menunggu lalu yang kedua gagal "Tidak ada aset yang jatuh tempo" (revert PENDING + `dispatch_error`).
4. ⚠ **`date.today()` vs `utcnow()`** dicampur (`transactiondate`/`processdate` lokal vs `inputdate`/`transactiontime` UTC) — TSD 01b #12.
5. ⚠ **Jurnal depresiasi tidak men-`UPDATE` saldo** (`financialaccount`/saldo akun) — hanya INSERT `journalitem` dengan `accountinstance_id` terisi (TSD 01b #6). Verifikasi apakah laporan buku besar membaca langsung `journalitem`.
6. ⚠ **`transactionno` personalia** memakai bulan tanpa zero-pad (`2026` + `1` = `20261`, Januari; Nov = `202611`) — kolom `[:30]`; unik karena memuat `tx_id`, tetapi format ambigu bila diurai.
7. Dispatcher mengabaikan `payload.summary` (dibekukan saat submit): hasil dispatch bisa mencakup periode tambahan bila hari berganti antara submit dan approve (TSD 01b #3).

---

<a id="ga_asset_mutation"></a>
## ga_asset_mutation — Mutasi nilai perolehan & Penghapusan Aset Tetap

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `dispatch_mutation` — `generalaffair/assets/authorization.py:209-215` → `service.apply_asset_mutation_tx` (`generalaffair/assets/service.py:412-482`) |
| Menu / layar asal | `generalaffair.asset.list` (ubah aset: ganti `init_value` atau penghapusan `status='2'`) |
| Menu approver | `generalaffair.approval.asset` |
| Limit / `transactioncode` | Tidak ada |
| `pass_authorizer` | Tidak (`user_id` sengaja dibuang: `del user_id`, `authorization.py:211`) |
| Hold guard | `mutation_submit_guard` (`authorization.py:158-193`): validasi body, `FOR UPDATE` aset (scope cabang), tolak mutasi tanpa perubahan `init_value`/penghapusan (422), cek nomor register unik (422), hold 409 per `asset_id`, set `payload.action` = `retire`\|`update` |
| `result_entity_id` | `asset_id` (`deprassetid`) |
| Batas transaksi | Satu `transaction()` (`service.py:419`); `FOR UPDATE OF d, f` pada baris aset (GM.1) |
| `payload` | `asset_id`* + **seluruh** field `FixedAssetUpdate` (`assets/schema.py:114-219`): `register_number`, `asset_type_id`, `name`, `model`, `category`, `fund_entity`, `description`, `register_date`, `init_value`, `is_insured`, `insurance_due_date`, `stnk_due_date`, `status` (`1`\|`2`), `retire_date`, `retire_reason`, `retire_description`. Kunci meta `action/asset_id/before/summary/preview_rows/rows/total_amount` dibuang; `branch_code` ditimpa submission; `user_id` diabaikan |

### Pseudo-code

```python
def dispatch_mutation(payload, user_id, branch_code):                        # authorization.py:209
    work = dict(payload); asset_id = canonical_asset_id(work)                # ValueError bila asset_id bukan int > 0
    body = FixedAssetUpdate.model_validate({k: v for k, v in work.items() if k not in META} | {'branch_code': branch_code})
    return apply_asset_mutation_tx(asset_id, body, branch_code=branch_code)

def apply_asset_mutation_tx(asset_id, body, branch_code):                    # service.py:412
    with tx():
        existing = sql("GM.1", asset_id, branch_code)                        # FOR UPDATE OF d, f
        if not existing: raise ValueError("Aset {id} tidak ditemukan di cabang '{branch}'")
        if sql("GM.2", upper(register_number), asset_id): raise ValueError("Nomor register '…' sudah digunakan")
        atype = sql("GM.3", body.asset_type_id)                              # + GM.3b bila punya glicontainerid
        if not atype: raise ValueError('Jenis aset tidak ditemukan')
        accum, seq = existing.depreciation_accum_value, existing.depreciation_sequence
        months, is_depr = atype.depreciation_months, atype.is_depreciable
        new_init = body.init_value; new_book = max(0, new_init - accum)
        if body.status == '2':                                               # penghapusan
            depr_state = 'N'; depr_val, last, next = existing.depreciation_value, existing.last_depr_date, existing.next_depr_date
        else:
            depr_state, depr_val, calc_next = compute_initial_schedule(body.register_date, new_init, months, is_depr)
                # ValueError bila depreciable tapi masa manfaat <= 0 ; depr_val = new_init / months (ROUND_HALF_UP 2 desimal)
            if seq > 0:
                last, next = existing.last_depr_date, existing.next_depr_date
                if new_book <= 0 or (months > 0 and seq >= months): depr_state = 'N'
            else:
                last, next = None, calc_next
        sql("GM.4"); sql("GM.5")
    return asset_id
```

### SQL (berurutan)

```sql
-- GM.1 (repo.py:476-535) get_asset_by_id(asset_id, scope_branch=branch_code, for_update=True)
SELECT d.deprassetid AS asset_id, d.deprassetregnumber AS register_number, d.deprassetname AS name,
       d.branchcode AS branch_code, b.branchname AS branch_name, d.inputuser AS input_user,
       CAST(CAST(d.inputdate AS DATE) AS VARCHAR) AS input_date, CAST(CAST(d.registerdate AS DATE) AS VARCHAR) AS register_date,
       COALESCE(d.depreciationsequence, 0) AS depreciation_sequence, d.deprassetstate AS depreciation_state,
       CAST(COALESCE(d.depreciationaccumvalue, 0) AS FLOAT8) AS depreciation_accum_value,
       f.fatypeid AS asset_type_id, ft.fatypename AS asset_type_name,
       COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
       COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
       pt.fatypecode AS parent_type_code, pt.fatypename AS parent_type_name, f.model, f.description,
       f.fixedassetcategory AS category, f.fundentity AS fund_entity,
       CAST(COALESCE(f.initvalue, 0) AS FLOAT8) AS init_value, CAST(COALESCE(f.bookvalue, 0) AS FLOAT8) AS book_value,
       CAST(COALESCE(f.depreciationvalue, 0) AS FLOAT8) AS depreciation_value,
       CAST(CAST(f.lastdeprdate AS DATE) AS VARCHAR) AS last_depr_date, CAST(CAST(f.nextdeprdate AS DATE) AS VARCHAR) AS next_depr_date,
       COALESCE(f.isinsured, 'F') AS is_insured, CAST(CAST(f.insuranceduedate AS DATE) AS VARCHAR) AS insurance_due_date,
       CAST(CAST(f.stnkduedate AS DATE) AS VARCHAR) AS stnk_due_date, f.fixedassetstatus AS status,
       CAST(CAST(f.retiredate AS DATE) AS VARCHAR) AS retire_date, f.retirereason AS retire_reason,
       f.retiredescription AS retire_description
FROM personalia.depreciableasset d
INNER JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
LEFT JOIN transaction.branchlocation b ON b.branch_code = d.branchcode
WHERE d.deprassetid = $1 AND d.deprassettype = 'F' AND d.branchcode = $2
FOR UPDATE OF d, f;

-- GM.2 (repo.py:562-577)
SELECT 1 FROM personalia.depreciableasset
WHERE UPPER(deprassetregnumber) = $1 AND deprassettype = 'F' AND deprassetid <> $2 LIMIT 1;

-- GM.3 (repo.py:111-131) get_asset_type
SELECT ft.fatypeid AS asset_type_id, ft.fatypecode AS code, ft.fatypename AS name, ft.fatypedescription AS description,
       ft.parenttypeid AS parent_type_id, pt.fatypecode AS parent_type_code, pt.fatypename AS parent_type_name,
       COALESCE(ft.fatypedepreciationtime, 0) AS depreciation_months,
       COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime, 0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
       ft.glicontainerid AS gli_container_id
FROM personalia.fixedassettype ft LEFT JOIN personalia.fixedassettype pt ON pt.fatypeid = ft.parenttypeid
WHERE ft.fatypeid = $1 AND ft.isdetail = 'T';
-- GM.3b (repo.py:136-149) hanya bila gli_container_id terisi (hasil tidak dipakai mutasi; efek samping nol)
SELECT glimemberid AS gli_member_id, glimembercode AS code, description, accountcode AS account_code, accountname AS account_name
FROM personalia.glinterfacemember WHERE glicontainerid = $1 ORDER BY glimemberid;

-- GM.4 (repo.py:677-692)
UPDATE personalia.depreciableasset
SET deprassetregnumber = $2, registerdate = $3, deprassetname = $4, deprassetstate = $5
WHERE deprassetid = $1 AND deprassettype = 'F';

-- GM.5 (repo.py:693-734)
UPDATE personalia.fixedasset
SET fatypeid = $2, bookvalue = $3, initvalue = $4, depreciationvalue = $5, model = $6, description = $7,
    lastdeprdate = $8, nextdeprdate = $9, isinsured = $10, insuranceduedate = $11, stnkduedate = $12,
    fixedassetcategory = $13, fundentity = $14, fixedassetstatus = $15, retiredate = $16,
    retirereason = $17, retiredescription = $18
WHERE deprassetid = $1;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `personalia.depreciableasset` | GM.1 (`FOR UPDATE`), GM.2 | – | GM.4 | – |
| `personalia.fixedasset` | GM.1 (`FOR UPDATE`) | – | GM.5 | – |
| `personalia.fixedassettype` | GM.1, GM.3 | – | – | – |
| `personalia.glinterfacemember` | GM.3b | – | – | – |
| `transaction.branchlocation` | GM.1 | – | – | – |

Tanpa jurnal GL, tanpa histori mutasi.

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| `asset_id` tak valid / body tak lolos pydantic | `ValueError` / `ValidationError` (turunan `ValueError`) | revert PENDING; nol tulisan |
| aset tak ada di cabang; nomor register dipakai; jenis aset tak ada | `ValueError` (`service.py:424,426,429`) | rollback; revert PENDING |
| jenis aset depreciable tetapi masa manfaat ≤ 0 | `ValueError` dari `compute_initial_schedule` (`service.py:57`) | idem |
| ganda/parsial | Tidak ada (dua `UPDATE` dalam satu transaksi, idempoten bila diulang dengan payload sama) | – |

### Rujukan & catatan review

Rujukan: [generalaffair/01b](../generalaffair/01b-assets-depreciation-mutation.md) (Catatan #5, #7, #8, #10) dan [01a](../generalaffair/01a-assets-master.md).

1. ⚠ **Dispatcher tidak memeriksa ulang `requires_authorization_for_update`** (hanya guard, `authorization.py:180`). Mutasi yang lolos guard tetapi sudah usang saat dispatch (mis. `init_value` kembali sama) tetap dieksekusi.
2. ⚠ **Snapshot penuh menimpa semua kolom** (GM.4/GM.5): nama, jenis, kategori, tanggal asuransi/STNK, model, deskripsi ikut ditimpa dari payload; perubahan langsung (jalur non-otorisasi) antara submit dan approve hilang (TSD 01b #10 / 01a #7).
3. ⚠ **`depreciationvalue` dihitung ulang `new_init/months`** walau `seq > 0` — tidak memperhitungkan akumulasi yang sudah berjalan (TSD 01b #5); **tidak ada jurnal koreksi** dan penghapusan (`status='2'`) tidak membuat jurnal pelepasan (TSD 01b #7).
4. ⚠ **Reaktivasi**: `existing.status='2'` → `body.status='1'` juga lewat jalur ini (guard `requires_authorization_for_update` true bila `existing.status=='2'`); `retire_*` di-NULL-kan oleh pydantic (`schema.py:215-218`) dan `depr_state` dihitung ulang (`'A'` bila depreciable). Perilaku reaktivasi terhadap sisa jadwal (`seq > 0`) belum diverifikasi.
5. ⚠ `UPDATE personalia.fixedasset` (GM.5) tanpa filter cabang/tipe (`WHERE deprassetid = $1`) — aman karena baris sudah dikunci GM.1 dengan `d.branchcode = $2`, tetapi bergantung pada 1:1 `depreciableasset`↔`fixedasset`.
6. Jejak pelaku: tidak ada kolom aktor yang ditulis (`user_id` dibuang); `inputuser` tidak berubah.

---

<a id="hr_employee"></a>
## hr_employee — Tambah / ubah Karyawan (profil + riwayat awal + data keluarga/pendidikan/pengalaman)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `dispatch_employee` — `hr/employees/authorization.py:266-276` → `_create` (`:284-325`) / `_edit` (`:328-356`) + penulis child (`:361-510`) |
| Menu / layar asal | `hr.employees` (aksi menu dari `payload.action`: `create`→tambah, `edit`→edit) |
| Menu approver | `hr.approval.employee` (SPVGA) |
| Limit / `transactioncode` | Tidak ada (selalu PENDING) |
| `pass_authorizer` | Tidak (`del user_id`, `authorization.py:268`) |
| Hold guard | `employee_submit_guard` (`authorization.py:236-261`): `canonicalize` + advisory lock `hr_employee:<NIP>` + 409 bila submission lain PENDING/PROCESSING untuk NIP sama + `_validate_db`; lalu **mengganti isi `payload`** dengan payload kanonik. Juga dipakai `assert_no_pending_submission` oleh aktivasi/nonaktivasi |
| `result_entity_id` | `individuid` (**bukan** NIP; telusur ke karyawan lewat `payload.employee_id`) |
| Batas transaksi | Satu `transaction()` (`authorization.py:271`). Lock: advisory xact `hashtext('hr_employee:<NIP>')`; `FOR UPDATE OF e` baris `employee` (edit); advisory xact per tabel (`8_005_000 + indeks`) di `hr.ids.next_id` yang **bertahan sampai commit** |
| `payload` | Dikanonikalkan ulang oleh `canonicalize` (`authorization.py:104-147`) dari `EmployeePayload` (`hr/employees/schema.py`): `action`, `employee_id` (NIP), kunci skalar `SCALAR_KEYS` (`schema.py:36-43`: `full_name`, `initial_name`, `gender`, `birth_place`, `birth_date`, `identity_type`, `identity_number`, `dependent`, `supervisor_id`, `employment_status`, `entry_date`, `rank`, `rank_effective_date`, `work_unit_id`, `position_id`, `placement_date`, `personal_phone`, `mobile_personal`, `mobile_corporate`, `personal_email`, `corporate_email`, `formal_education`, `marital`, `religion`, `address_*`, `account_no`, `basic_salary`, `attendance_id`) + 6 daftar child (`CHILD_KEYS`: `families`≤20, `formal_educations`≤20, `nonformal_educations`≤30, `work_experiences`≤30, `organization_experiences`≤30, `training_seminars`≤50). **Edit bersifat sparse**: hanya kunci yang dikirim yang di-UPDATE; `LOCKED_ON_EDIT` (`rank`, `rank_effective_date`, `work_unit_id`, `position_id`, `placement_date`) dibuang pada edit. Daftar child pada edit = replace-set (baris tak dikirim → dihapus) |

### Pseudo-code

```python
def dispatch_employee(payload, user_id, branch_code):                         # authorization.py:266
    canon = canonicalize(dict(payload), branch_code)      # ValueError (pesan aman) bila tak valid / wajib create belum lengkap
    branch = branch_code.strip().upper()
    with tx():                                                                # :271
        sql("HE.0", f'hr_employee:{NIP}')                                     # advisory xact lock
        ctx = _validate_db(conn, canon, branch_code):                         # :152
            if create:
                if sql("HE.1", emp_id): raise 409 DUPLICATE 'NIP sudah digunakan karyawan lain.'
                if not sql("HE.2", work_unit_id, position_id): raise 422 'Kombinasi bidang kerja & jabatan tidak valid atau tidak aktif.'
            else:
                row = sql("HE.3", emp_id, branch)                             # FOR UPDATE OF e, scope cabang individu
                if not row: raise 404 'Karyawan tidak ditemukan.'
                if row.is_active != 'T': raise 409 EMPLOYEE_INACTIVE
            if attendance_id and sql("HE.4"): raise 409 'Kode absensi sudah digunakan karyawan lain.'
            if supervisor_id: sup = sql("HE.5"); if not sup or sup == diri: raise 422 'Atasan langsung tidak valid …'
            if edit: for kind in CHILD_KEYS if kind in canon:
                         owned[kind] = sql("HE.6[kind]", individu_id)
                         if item.id not in owned: raise 422 '{kind}: baris tidak ditemukan pada karyawan ini.'
        if create: return _create(conn, canon, branch)
        return _edit(conn, canon, ctx)

def _create(conn, canon, branch):                                            # :284
    individu_id = next_id('individu')                  # HH.1
    sql("HE.7", individu_id, branch, 'A', *22 kolom)   # INSERT personalia.individu (dinamis)
    sql("HE.8")                                        # INSERT personalia.employee (isactive='T', careerhistoryid/rankhistoryid belum)
    career_id = next_id('careerhistory'); sql("HE.9")  # INSERT careerhistory (effectivedate = placement_date or entry_date)
    rank_id = None
    if canon.rank is not None: rank_id = next_id('rankhistory'); sql("HE.10")
    sql("HE.11", career_id, rank_id, emp_id)           # UPDATE employee SET careerhistoryid, rankhistoryid
    for kind in CHILD_KEYS: for item in canon.get(kind, []): CHILD[kind].insert(conn, individu_id, item)   # HE.13
    return individu_id

def _edit(conn, canon, ctx):                                                  # :328
    for (cols, table) in ((_INDIVIDU_COLS, individu), (_EMPLOYEE_COLS, employee)):
        keys = [k for k in cols if k in canon]         # sparse
        if keys: sql("HE.12a|b", dinamis)              # UPDATE … SET kolom=$1,… WHERE key = $n
    for kind in CHILD_KEYS if kind in canon:
        for item in items: update bila ada id, else insert         # HE.13 (update/insert)
        gone = owned[kind] − {id yang dikirim}; if gone: CHILD[kind].delete(conn, individu_id, gone)   # HE.13 (delete)
    return individu_id
```

### SQL (berurutan)

```sql
-- HE.0 (authorization.py:272)
SELECT pg_advisory_xact_lock(hashtext($1));                                  -- $1 = 'hr_employee:<NIP upper>'

-- HE.1 (authorization.py:158-160) create
SELECT 1 AS x FROM personalia.employee WHERE upper(employeeid) = $1 LIMIT 1;
-- HE.2 (authorization.py:162-168) create
SELECT 1 AS x FROM personalia.workunitposition wup
JOIN personalia.workunit w ON w.workunitid = wup.workunitid
JOIN personalia.position p ON p.positionid = wup.positionid
WHERE wup.workunitid = $1 AND wup.positionid = $2 AND w.status = 'A' AND p.status = 'A';
-- HE.3 (authorization.py:171-176) edit
SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE upper(e.employeeid) = $1 AND i.branchcode = $2 FOR UPDATE OF e;
-- HE.4 (authorization.py:183-187) bila attendance_id
SELECT 1 AS x FROM personalia.employee WHERE upper(attendanceid) = $1 AND upper(employeeid) <> $2 LIMIT 1;
-- HE.5 (authorization.py:190-195) bila supervisor_id
SELECT s.employeeid AS employee_id FROM personalia.employee s
JOIN personalia.individu si ON si.individuid = s.individuid
WHERE upper(s.employeeid) = $1 AND s.isactive = 'T' AND si.branchcode = $2;

-- HE.6 (authorization.py:57-72, dijalankan 204) kepemilikan child — edit, hanya untuk kind yang ada di payload; $1 = individu_id
SELECT familyid AS id FROM personalia.family WHERE individuid = $1;                                               -- families
SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'F';                 -- formal_educations
SELECT educationid AS id FROM personalia.education WHERE individuid = $1 AND educationtype = 'N';                 -- nonformal_educations
SELECT workexperienceid AS id FROM personalia.workexperience WHERE individuid = $1;                               -- work_experiences
SELECT organizationexperienceid AS id FROM personalia.organizationexperience WHERE individuid = $1;               -- organization_experiences
SELECT trainingid AS id FROM personalia.training WHERE individuid = $1 AND trainingtype = 'S';                    -- training_seminars

-- HH.1 next_id(conn, alias) — lihat Helper bersama (HR). Dipanggil untuk individu, careerhistory, rankhistory, dan tiap baris child baru.

-- HE.7 (authorization.py:287-294) INSERT individu — create; hasil f-string dari _INDIVIDU_COLS (22 kolom, urutan tetap)
INSERT INTO personalia.individu (individuid, branchcode, individustatus,
    individuname, initialname, gender, birthplace, birthdate, identitytype, identitynumber, dependent,
    phonenumber, mobilenumberpersonal, mobilenumbercorporate, emailpersonal, emailcorporate,
    formaleducation, marital, religion, addressstreet, addresskelurahan, addresskecamatan, addresscity,
    addresspostalcode, accountno)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20, $21, $22, $23, $24, $25);
-- $1 individu_id (HH.1)  $2 branch submission  $3 'A'  $4-$25 = nilai canon (kunci tak ada → NULL; birth_date → datetime 00:00)

-- HE.8 (authorization.py:295-302) INSERT employee — create
INSERT INTO personalia.employee (employeeid, individuid, workunitid, positionid, rank, isactive,
    supervisorid, employeestatus, employeeentrydate, basicsalary, attendanceid)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11);
-- $1 NIP  $2 individu_id  $3 work_unit_id  $4 position_id  $5 rank (NULL bila kosong)  $6 'T'  $7 supervisor_id
-- $8 employment_status  $9 entry_date  $10 basic_salary  $11 attendance_id

-- HE.9 (authorization.py:303-309) INSERT careerhistory — create
INSERT INTO personalia.careerhistory (careerhistoryid, employeeid, workunitid, positionid, effectivedate)
VALUES ($1, $2, $3, $4, $5);                                   -- $1 next_id('careerhistory'); $5 placement_date or entry_date

-- HE.10 (authorization.py:310-317) INSERT rankhistory — create, hanya bila canon.rank terisi
INSERT INTO personalia.rankhistory (rankhistoryid, employeeid, rank, rankeffectivedate)
VALUES ($1, $2, $3, $4);                                       -- $1 next_id('rankhistory'); $4 rank_effective_date or entry_date

-- HE.11 (authorization.py:318-321) — create
UPDATE personalia.employee SET careerhistoryid = $1, rankhistoryid = $2 WHERE employeeid = $3;

-- HE.12 (authorization.py:330-341) — edit, sparse; keys = kunci skalar yang ada di canon
-- HE.12a  UPDATE personalia.individu SET <kolom_i> = $i, … WHERE individuid = $n        (kolom dari _INDIVIDU_COLS)
-- HE.12b  UPDATE personalia.employee SET <kolom_i> = $i, … WHERE employeeid = $n        (kolom dari _EMPLOYEE_COLS: supervisorid, employeestatus, employeeentrydate, basicsalary, attendanceid)
-- Contoh bentuk (kunci dikirim: full_name, mobile_personal): UPDATE personalia.individu SET individuname = $1, mobilenumberpersonal = $2 WHERE individuid = $3
-- Tidak ada UPDATE bila tidak ada kunci. Tidak menyentuh rank/penempatan (LOCKED_ON_EDIT).
```

**HE.13 — penulis child** (`authorization.py:361-510`; semua dibatasi `individuid`; ID baru dari `next_id` (HH.1) — dijalankan di dalam loop item):

| Kind | INSERT (create/edit tanpa `id`) | UPDATE (edit dengan `id`) | DELETE (edit, `gone = owned − dikirim`) |
|---|---|---|---|
| `families` | `INSERT INTO personalia.family (familyid, individuid, gender, familyname, birthdate, birthplace, relationships, education, worksector) VALUES ($1..$9)` (`:361-367`) | `UPDATE personalia.family SET gender=$1, familyname=$2, birthdate=$3, birthplace=$4, relationships=$5, education=$6, worksector=$7 WHERE familyid=$8 AND individuid=$9` (`:370-376`) | `DELETE FROM personalia.family WHERE familyid = ANY(CAST($1 AS INTEGER[])) AND individuid = $2` (`:379-383`) |
| `formal_educations` (`etype='F'`) | `INSERT INTO personalia.education (educationid, individuid, eduyear, eduinstitution, educationtype) VALUES ($1..$5)` lalu upsert `INSERT INTO personalia.formaleducation (educationid, educationname) VALUES ($1,$2) ON CONFLICT (educationid) DO UPDATE SET educationname = EXCLUDED.educationname` (`:386-403`) | `UPDATE personalia.education SET eduyear=$1, eduinstitution=$2 WHERE educationid=$3 AND individuid=$4 AND educationtype=$5` + upsert child (`:405-411`) | `DELETE FROM personalia.formaleducation WHERE educationid IN (SELECT educationid FROM personalia.education WHERE individuid=$2 AND educationtype=$3 AND educationid = ANY(CAST($1 AS INTEGER[])))` lalu `DELETE FROM personalia.education WHERE individuid=$2 AND educationtype=$3 AND educationid = ANY(CAST($1 AS INTEGER[]))` (`:413-424`) |
| `nonformal_educations` (`etype='N'`) | idem, anak = `personalia.nonformaleducation (educationid, educationname)` (nilai dari `name`) | idem | idem (tabel anak `nonformaleducation`) |
| `work_experiences` | `INSERT INTO personalia.workexperience (workexperienceid, individuid, workyear, workinstitution, workposition, workjobdesk) VALUES ($1..$6)` (`:433-438`) | `UPDATE personalia.workexperience SET workyear=$1, workinstitution=$2, workposition=$3, workjobdesk=$4 WHERE workexperienceid=$5 AND individuid=$6` (`:440-446`) | `DELETE FROM personalia.workexperience WHERE workexperienceid = ANY(CAST($1 AS INTEGER[])) AND individuid = $2` (`:448-452`) |
| `organization_experiences` | `INSERT INTO personalia.organizationexperience (organizationexperienceid, individuid, orgyear, orginstitution, orgposition, orgjobdesk) VALUES ($1..$6)` | `UPDATE … SET orgyear=$1, orginstitution=$2, orgposition=$3, orgjobdesk=$4 WHERE organizationexperienceid=$5 AND individuid=$6` | `DELETE FROM personalia.organizationexperience WHERE organizationexperienceid = ANY(CAST($1 AS INTEGER[])) AND individuid = $2` |
| `training_seminars` | `INSERT INTO personalia.training (trainingid, individuid, materi, institution, trainingtype) VALUES ($1,$2,$3,$4,'S')` lalu `INSERT INTO personalia.trainingseminar (trainingid, status, year) VALUES ($1,$2,$3) ON CONFLICT (trainingid) DO UPDATE SET status = EXCLUDED.status, year = EXCLUDED.year` (`:457-471`) | `UPDATE personalia.training SET materi=$1, institution=$2 WHERE trainingid=$3 AND individuid=$4 AND trainingtype='S'` + upsert `trainingseminar` (`:474-480`) | `DELETE FROM personalia.trainingseminar WHERE trainingid IN (SELECT trainingid FROM personalia.training WHERE individuid=$2 AND trainingtype='S' AND trainingid = ANY(CAST($1 AS INTEGER[])))` lalu `DELETE FROM personalia.training WHERE individuid=$2 AND trainingtype='S' AND trainingid = ANY(CAST($1 AS INTEGER[]))` (`:483-492`) |

Urutan pada `_edit`: untuk tiap `kind` ∈ `CHILD_KEYS` yang ada di payload → semua item (UPDATE bila `id`, INSERT bila tidak) **lalu** DELETE `gone` (`authorization.py:342-355`).

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `personalia.employee` | HE.1, HE.3 (`FOR UPDATE`), HE.4, HE.5 | HE.8 (create) | HE.11 (create), HE.12b (edit) | – |
| `personalia.individu` | HE.3, HE.5 | HE.7 (create) | HE.12a (edit) | – |
| `personalia.workunitposition`, `workunit`, `position` | HE.2 | – | – | – |
| `personalia.careerhistory`, `rankhistory` | – | HE.9, HE.10 (create) | – | – |
| `personalia.family` | HE.6 | HE.13 | HE.13 | HE.13 |
| `personalia.education` + `formaleducation` / `nonformaleducation` | HE.6 | HE.13 | HE.13 | HE.13 |
| `personalia.workexperience`, `organizationexperience` | HE.6 | HE.13 | HE.13 | HE.13 |
| `personalia.training` + `trainingseminar` | HE.6 | HE.13 | HE.13 | HE.13 |
| `personalia.seq_*` / `MAX(pk)` | HH.1 | – | `setval` (HH.1, bila tertinggal) | – |

Tidak menulis `employeeactivehistory`, `contracthistory`, `individu.individuno/individutype`, foto.

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| payload tak valid / wajib create belum lengkap / atasan = diri sendiri | `ValueError` dari `canonicalize` | revert PENDING; nol tulisan |
| NIP/kode absensi duplikat | `EmployeeValidationError(409 DUPLICATE)` (turunan `ValueError`) | rollback; revert PENDING |
| unit-jabatan tak valid/nonaktif; atasan tak valid; child bukan milik karyawan | `EmployeeValidationError(422)` | idem |
| karyawan tak ada / nonaktif (edit) | `EmployeeValidationError(404/409)` | idem |
| deadlock / lock wait pada advisory `next_id` | `asyncpg` error | rollback; revert PENDING |
| parsial/ganda | Tidak ada parsial. Create ganda dicegah HE.1 (dalam lock NIP) + klaim dispatch | – |

### Rujukan & catatan review

Rujukan: [hr/01-employees.md](../hr/01-employees.md) — Catatan review #1–#12; yang relevan dispatcher: #3, #5, #6, #7, #9, #11, #12 (semua masih sesuai kode).

1. ⚠ **Serialisasi per tabel selama transaksi**: `next_id` mengambil `pg_advisory_xact_lock(8_005_000+idx)` dan menahannya sampai commit; dua dispatch karyawan baru (NIP berbeda) saling menunggu pada lock `individu` untuk seluruh durasi transaksi. Urutan lock konsisten (individu → careerhistory → rankhistory → child sesuai `CHILD_KEYS`), jadi tidak terlihat deadlock; kapasitas paralel = 1 per tabel.
2. ⚠ **Edit = replace-set child** (HE.13 delete): baris yang tak ada di payload dihapus; form usang menimpa perubahan lain (TSD 01 #5).
3. ⚠ **Tidak ada `employeeactivehistory` untuk karyawan baru** dan `employee.salaryhistoryid` tidak diisi (TSD 01 #9, #12).
4. ⚠ **PII penuh di payload submission** (`identity_number`, `account_no`, `basic_salary`, keluarga) — bukan di log; tampil bagi pemegang menu approver (TSD 01 #6). Dispatcher tidak mencetak log berisi data karyawan.
5. ⚠ `EmployeePayload` dibaca lewat pydantic (`schema.py:306-311`); kebijakan `extra` model tidak diverifikasi di dokumen ini (apakah `_display`/`before` dibuang otomatis). `canonicalize` hanya meneruskan kunci whitelist `SCALAR_KEYS`+`CHILD_KEYS`, sehingga kunci asing **tidak** sampai ke SQL.
6. ⚠ `HE.12` menyusun SET dari nama kolom whitelist (`_INDIVIDU_COLS`/`_EMPLOYEE_COLS`), bukan input user — aman dari injeksi; nilai tetap lewat bind.
7. Hasil: `result_entity_id = individuid` (TSD 01 #9).

---

<a id="hr_payroll_param"></a>
## hr_payroll_param — Parameter penggajian: grup, komponen (item), rencana gaji (scheme), variabel global

Satu entity, empat `kind` × aksi (`create`/`edit`/`delete`/`set_status` — `set_status` hanya `item` & `scheme`).

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `dispatch_param` — `hr/payroll/authorization.py:475-485`; penulis per kind `_write_group` (`:488`), `_write_item` (`:504`), `_write_scheme` (`:538`), `_write_variable` (`:593`); `_WRITERS` (`:610`) |
| Menu / layar asal | Per `kind` (`_PAYROLL_PARAM_KIND_MENU`, `bff/finance/monitoring.py:185-190`): `hr.payroll.parameter-groups` (group), `hr.payroll.parameters` (item), `hr.payroll.schemes` (scheme), `hr.payroll.variables` (variable); aksi dari `payload.action` |
| Menu approver | `hr.approval.payroll_param` (SPVGA) |
| Limit / `transactioncode` | Tidak ada; **tanpa posting GL** (docstring `authorization.py:10`) |
| `pass_authorizer` | Tidak (`del user_id, branch_code`, `:477`) — master penggajian global |
| Hold guard | `param_submit_guard` (`authorization.py:430-453`): `canonicalize_param` + advisory lock `hr_payroll_param:<kind>:<c/e>:<ident>` + 409 bila submission lain PENDING/PROCESSING untuk objek sama (`_pending_param`, `:309-324`) + `_validate_param_db`; mengganti `payload` dengan kanonik |
| `result_entity_id` | `salaryitemparameterid` (item), `salaryschemeid` (scheme); **`None`** untuk `group` & `variable` (`_write_group`/`_write_variable` return `None`) |
| Batas transaksi | Satu `transaction()` (`authorization.py:479`). Lock: advisory xact `hashtext(param_lock_key)`; `FOR UPDATE` baris target (PV.2/5/8/12); advisory xact per alias ID (`8_007_000+idx`, HP.1) |
| `payload` kanonik | `{kind, action, target_id, data}` (`canonicalize_param`, `:192-219`). `data` per kind: **group** `{parameter_group_id, description}`; **item** `{parameter_group_id, parameter_name*, description (arah M/P/M;P)*, item_type (default F), default_value, period (default B), default_formula, is_active}`; **scheme** `{scheme_name*, position_id*, is_active, items:[{item_id?, item_name*, description*, item_type, item_value, formula, is_active}]}` (1..`MAX_SCHEME_ITEMS`); **variable** `{code, value*, description}`. `delete` → `data={}`; `set_status` → `{is_active}`. Rumus divalidasi `fx.validate` |

### Pseudo-code

```python
def dispatch_param(payload, user_id, branch_code):                           # authorization.py:475
    canon = canonicalize_param(dict(payload))           # PayrollValidationError / HrError bila tak valid
    with tx():                                                                # :479
        sql("HP.0", param_lock_key(canon))              # advisory xact lock
        canon = _validate_param_db(conn, canon)         # SELECT validasi (PV.*) — HrError dipetakan ke PayrollValidationError
        return _WRITERS[canon.kind](conn, canon)        # penulis (PW.*)

def _validate_param_db(conn, canon):                                         # :327
    group:    create → PV.1 (dup → 409 DUPLICATE)
              edit/delete → PV.2 FOR UPDATE (404 bila tak ada); target_id dinormalkan ke kapitalisasi DB
                                      delete → PV.3 (dipakai komponen → 409 IN_USE)
    item:     create/edit → PV.4 (grup harus ada, 422)
              edit/delete/set_status → PV.5 FOR UPDATE (404); delete → PV.6 (dipakai rencana gaji berdasar NAMA → 409 IN_USE)
    scheme:   create → PV.7 (jabatan aktif ada, 422)
              edit/delete/set_status → PV.8 FOR UPDATE (404)
                  delete → PV.9 (sudah dipakai salaryhistory → 409 IN_USE)
                  edit   → jabatan tak boleh berubah (422); PV.10 → setiap item_id harus milik skema ini (422)
    variable: create → PV.11 (dup → 409) ; edit/delete → PV.12 FOR UPDATE (tipe 'G'; 404)

def _write_scheme(conn, c):                                                  # :538
    create: sid = next_ids('salaryscheme'); sql("PW.3a"); ids = next_ids('salaryitemscheme', n); for item: sql("PW.3b")
    set_status: sql("PW.3c")
    delete:     sql("PW.3d")  # DELETE itemscheme ; sql("PW.3e")  # DELETE scheme
    edit:       sql("PW.3f")  # UPDATE scheme(name,isactive)
                existing = sql("PW.3g")
                for row in existing not in kept:
                    if sql("PW.3h", row.id): sql("PW.3i")   # dipakai riwayat slip → nonaktifkan (isactive='F')
                    else:                    sql("PW.3j")   # hapus
                fresh = items tanpa item_id; ids = next_ids('salaryitemscheme', len(fresh)); for each: sql("PW.3b")
                for item with item_id: sql("PW.3k")         # UPDATE item
```

### SQL (berurutan)

```sql
-- HP.0 (authorization.py:480)
SELECT pg_advisory_xact_lock(hashtext($1));          -- $1 = 'hr_payroll_param:<kind>:<c|e>:<IDENT UPPER>'

-- PV.1 (authorization.py:332-335) group create
SELECT 1 AS x FROM personalia.salaryitemparametergroup WHERE upper(parametergroupid) = $1;
-- PV.2 (338-342) group non-create
SELECT parametergroupid AS gid FROM personalia.salaryitemparametergroup WHERE upper(parametergroupid) = $1 FOR UPDATE;
-- PV.3 (348-351) group delete
SELECT 1 AS x FROM personalia.salaryitemparameter WHERE upper(parametergroupid) = $1 LIMIT 1;
-- PV.4 (356-360) item create/edit
SELECT parametergroupid AS gid FROM personalia.salaryitemparametergroup WHERE upper(parametergroupid) = $1;
-- PV.5 (366-370) item edit/delete/set_status
SELECT salaryitemparameterid AS pid, parametername AS pname FROM personalia.salaryitemparameter
WHERE salaryitemparameterid = $1 FOR UPDATE;
-- PV.6 (373-376) item delete — berdasar kecocokan NAMA (bukan FK)
SELECT 1 AS x FROM personalia.salaryitemscheme WHERE upper(salaryitemschemename) = $1 LIMIT 1;
-- PV.7 (381-384) scheme create
SELECT positionid AS pid FROM personalia.position WHERE upper(positionid) = $1 AND status = 'A';
-- PV.8 (389-393) scheme edit/delete/set_status
SELECT salaryschemeid AS sid, positionid AS position_id FROM personalia.salaryscheme WHERE salaryschemeid = $1 FOR UPDATE;
-- PV.9 (396-399) scheme delete
SELECT 1 AS x FROM personalia.salaryhistory WHERE salaryschemeid = $1 LIMIT 1;
-- PV.10 (405-407) scheme edit
SELECT salaryitemschemeid AS item_id FROM personalia.salaryitemscheme WHERE salaryschemeid = $1;
-- PV.11 (414-417) variable create
SELECT 1 AS x FROM personalia.parameterglobal WHERE upper(kode_parameter) = $1;
-- PV.12 (420-424) variable edit/delete
SELECT kode_parameter AS code FROM personalia.parameterglobal WHERE kode_parameter = $1 AND tipe_parameter = 'G' FOR UPDATE;

-- PW.1 group (authorization.py:488-501)
INSERT INTO personalia.salaryitemparametergroup (parametergroupid, description) VALUES ($1, $2);               -- create
UPDATE personalia.salaryitemparametergroup SET description = $2 WHERE parametergroupid = $1;                  -- edit
DELETE FROM personalia.salaryitemparametergroup WHERE parametergroupid = $1;                                  -- delete

-- PW.2 item (authorization.py:504-529); pid create = next_ids('salaryitemparameter') (HP.1)
INSERT INTO personalia.salaryitemparameter (salaryitemparameterid, parametername, isactive,
    description, itemvaluedefault, formuladefault, salaryitemperiod, salaryitemtypedefault, parametergroupid)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9);                                                                  -- create
UPDATE personalia.salaryitemparameter SET parametername = $2, isactive = $3, description = $4,
    itemvaluedefault = $5, formuladefault = $6, salaryitemperiod = $7, salaryitemtypedefault = $8,
    parametergroupid = $9 WHERE salaryitemparameterid = $1;                                                   -- edit
UPDATE personalia.salaryitemparameter SET isactive = $2 WHERE salaryitemparameterid = $1;                     -- set_status
DELETE FROM personalia.salaryitemparameter WHERE salaryitemparameterid = $1;                                  -- delete

-- PW.3 scheme (authorization.py:532-590)
INSERT INTO personalia.salaryscheme (salaryschemeid, salaryschemename, isactive, positionid) VALUES ($1, $2, $3, $4);   -- PW.3a create; id = next_ids('salaryscheme')
INSERT INTO personalia.salaryitemscheme (salaryitemschemeid, salaryitemschemename, description, isactive,
    itemvalue, formula, salaryitemtype, salaryschemeid) VALUES ($1, $2, $3, $4, $5, $6, $7, $8);                       -- PW.3b (create & item baru saat edit); id = next_ids('salaryitemscheme', n)
UPDATE personalia.salaryscheme SET isactive = $2 WHERE salaryschemeid = $1;                                             -- PW.3c set_status
DELETE FROM personalia.salaryitemscheme WHERE salaryschemeid = $1;                                                      -- PW.3d delete
DELETE FROM personalia.salaryscheme WHERE salaryschemeid = $1;                                                          -- PW.3e delete
UPDATE personalia.salaryscheme SET salaryschemename = $2, isactive = $3 WHERE salaryschemeid = $1;                      -- PW.3f edit
SELECT salaryitemschemeid AS item_id FROM personalia.salaryitemscheme WHERE salaryschemeid = $1;                        -- PW.3g edit
SELECT 1 AS x FROM personalia.salaryitemhistory ih
JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = ih.salaryhistoryid
WHERE ih.salaryitemschemeid = $1 LIMIT 1;                                                                               -- PW.3h edit, per item yang dibuang
UPDATE personalia.salaryitemscheme SET isactive = 'F' WHERE salaryitemschemeid = $1;                                    -- PW.3i
DELETE FROM personalia.salaryitemscheme WHERE salaryitemschemeid = $1;                                                  -- PW.3j
UPDATE personalia.salaryitemscheme SET salaryitemschemename = $2, description = $3,
    isactive = $4, itemvalue = $5, formula = $6, salaryitemtype = $7
WHERE salaryitemschemeid = $1 AND salaryschemeid = $8;                                                                  -- PW.3k edit, per item ber-id

-- PW.4 variable (authorization.py:593-607); server memaksa tipe_parameter='G'
INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, nilai_parameter, deskripsi) VALUES ($1, 'G', $2, $3);   -- create
UPDATE personalia.parameterglobal SET nilai_parameter = $2, deskripsi = $3 WHERE kode_parameter = $1 AND tipe_parameter = 'G';   -- edit
DELETE FROM personalia.parameterglobal WHERE kode_parameter = $1 AND tipe_parameter = 'G';                                      -- delete
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `personalia.salaryitemparametergroup` | PV.1, PV.2, PV.4 | PW.1 | PW.1 | PW.1 |
| `personalia.salaryitemparameter` | PV.3, PV.5 | PW.2 | PW.2 | PW.2 |
| `personalia.salaryscheme` | PV.8 | PW.3a | PW.3c, PW.3f | PW.3e |
| `personalia.salaryitemscheme` | PV.6, PV.10, PW.3g | PW.3b | PW.3i, PW.3k | PW.3d, PW.3j |
| `personalia.salaryitemhistory` / `salaryhistory` | PV.9, PW.3h | – | – | – |
| `personalia.position` | PV.7 | – | – | – |
| `personalia.parameterglobal` | PV.11, PV.12 | PW.4 | PW.4 | PW.4 |
| `personalia.seq_salary*` / `MAX(pk)` | HP.1 | – | `setval` (HP.1) | – |

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| payload tak valid (jenis/aksi/enum/angka/rumus) | `PayrollValidationError(422)` dari `canonicalize_param` | revert PENDING; nol tulisan |
| objek tak ada | `PayrollValidationError(404)` | rollback; revert PENDING |
| duplikat / masih dipakai | `PayrollValidationError(409 DUPLICATE/IN_USE)` | idem |
| jabatan skema diubah; item bukan milik skema | `PayrollValidationError(422)` | idem |
| parsial/ganda | Tidak ada parsial; `create` ganda dicegah advisory lock + PV.1/PV.11 (nama item/skema tidak dicek duplikat — ⚠ lihat #2) | – |

### Rujukan & catatan review

Rujukan: [hr/06-payroll.md](../hr/06-payroll.md) — Catatan review #1, #8, #9, #10 relevan; tabel ID/sequence di Helper HP.

1. ⚠ **Cek `IN_USE` komponen berdasarkan NAMA** (PV.6: `upper(salaryitemschemename) = upper(parametername)`), bukan FK — komponen yang diganti nama bisa lolos hapus atau salah blok (TSD 06 #8).
2. ⚠ **Tidak ada pengecekan duplikat nama** untuk `item` dan `scheme` pada create (hanya `group` PV.1 dan `variable` PV.11). Hold guard memakai nama sebagai identitas hold (`_CREATE_IDENT_FIELD`), sehingga dua submission create nama sama ditahan, tetapi dua submission berurutan (A di-approve dulu, lalu B) tidak ditolak oleh dispatcher.
3. ⚠ **Edit item tidak mengubah `salaryitemscheme`** yang sudah merujuk komponen lewat nama (PW.2 update `parametername` saja) — nama di rencana gaji tetap lama; PV.6 (cek nama) lalu tak lagi cocok.
4. ⚠ **`group` edit dari UI selalu 422** (TSD 06 #1) — bukan masalah dispatcher.
5. ⚠ **`delete` skema** menghapus `salaryitemscheme` lalu `salaryscheme` (PW.3d/3e) tanpa memeriksa `salaryitemhistory` per item — dilindungi hanya PV.9 (`salaryhistory.salaryschemeid`). `salaryitemhistory` yatim (tanpa `salaryhistory` induk) tak dihitung (INNER JOIN di PW.3h) — sesuai komentar kode `:567`.
6. `result_entity_id=NULL` untuk `group`/`variable`: `finalize_authorized` memakai `COALESCE($2, result_entity_id)` sehingga kolom tetap `NULL`; Otorisasi tetap AUTHORIZED, `dispatched_at` terisi.

---

<a id="hr_salary_slip"></a>
## hr_salary_slip — Slip Gaji (pembuatan; terkunci setelah tercatat)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `dispatch_slip` — `hr/payroll/authorization.py:790-822`; validasi `_resolve_slip(fill_missing=False)` (`:678-744`) |
| Menu / layar asal | `hr.payroll.slips` |
| Menu approver | `hr.approval.salary_slip` (SPVGA) |
| Limit / `transactioncode` | Tidak ada; **tanpa posting GL** |
| `pass_authorizer` | Tidak — tetapi approver diambil sendiri dari `otorisasi.approval_log` (HS.5–HS.6) dan ditulis ke `salaryhistory.approved_by` |
| Hold guard | `slip_submit_guard` (`authorization.py:747-771`): `parse_slip_input` + advisory lock `hr_salary_slip:<NIP>:<tahun>-<bulan>` + 409 bila submission lain (karyawan+periode sama) + `_resolve_slip(fill_missing=True)` (hitung formula server); mengganti `payload` dengan kanonik (item & `totals` server) |
| `result_entity_id` | `salaryhistoryid` |
| Batas transaksi | Satu `transaction()` (`authorization.py:793`). Lock: advisory xact slip (karyawan+periode); `FOR UPDATE OF e` baris `employee` (HS.1); advisory xact ID (`HP.1`, `8_007_000+idx`). Guard DB: unique `uq_personalia_salaryhistory_emp_period` + `uq_salaryhistory_submission_id` (`infra/db/migrations/personalia/006_hr_payroll_guards.sql:52,74`) |
| `payload` | Dibaca lewat `parse_slip_input` (`:615-656`): `action` (hanya `create`), `employee_id`, `salary_scheme_id`, `month_period` (1–12), `year_period` (`MIN_YEAR`..tahun depan), `description` (≤200), `items:[{salary_item_scheme_id, item_value, is_active}]`; ditambah `totals` `{gross_total, deduction_total, net_salary}` yang dibandingkan dengan hitung ulang. Nama/arah item di payload **diabaikan** (diambil dari DB saat dispatch) |

### Pseudo-code

```python
def dispatch_slip(payload, user_id, branch_code):                            # authorization.py:790
    inp = parse_slip_input(dict(payload))               # ValueError/PayrollValidationError; baris dummy ringkasan dibuang
    with tx():                                                                # :793
        sql("HP.0s", slip_lock_key(NIP, bulan, tahun))                       # advisory xact lock
        canon, emp = _resolve_slip(conn, inp, branch_code, fill_missing=False, expected_totals=payload.totals):
            branch invalid (kosong / > 5) → 422
            emp = require_payroll_employee(conn, NIP, branch, for_update=True)     # HS.1; 404 'Karyawan tidak ditemukan.' / 422 'Karyawan tidak aktif.'
            require_scheme_for(conn, scheme_id, emp)                               # HS.2; skema aktif & jabatan sama dgn karyawan
            if sql("HS.3"): raise 409 DUPLICATE 'Slip gaji untuk karyawan dan periode ini sudah ada.'
            scheme_items = sql("HS.4")                                             # SEMUA item skema (aktif & nonaktif)
            for it in inp.items:
                row = scheme_items.get(id); if not row: raise 409 STALE_PAYLOAD
                if it.item_value is None: raise 422
                items += {name/direction dari DB, value dari payload, is_active dari payload}
            if tak ada item aktif: 422 ; split_items → totals ; if net_salary < 0: 422
            for key in (gross_total, deduction_total, net_salary): if money(expected) != money(totals): 409 STALE_PAYLOAD
        sub_id, approver = _approval_meta(conn, canon)                       # HS.5, HS.6
        hist_id = next_ids('salaryhistory')                                  # HP.1
        sql("HS.7")                                                          # INSERT salaryhistory
        for item in aktif: id = next_ids('salaryitemhistory', n); sql("HS.8") # hanya item is_active='T'
        latest = sql("HS.9")
        if latest.hid == hist_id: sql("HS.10")                               # UPDATE employee.salaryhistoryid hanya bila periode ini terbaru
        return hist_id
```

### SQL (berurutan)

```sql
-- HP.0s (authorization.py:794-796)
SELECT pg_advisory_xact_lock(hashtext($1));          -- $1 = 'hr_salary_slip:<NIP>:<YYYY>-<MM>'

-- HS.1 (payroll/repo.py:87-94 EMPLOYEE_PAYROLL_SQL + :114-124) scope cabang = branch submission
SELECT e.employeeid AS employee_id, i.individuname AS employee_name, e.positionid AS position_id,
       e.workunitid AS work_unit_id, e.isactive AS is_active, e.basicsalary AS basic_salary, e.rank AS rank,
       e.employeestatus AS employment_status, e.employeeentrydate AS entry_date, i.marital AS marital,
       i.branchcode AS branch_code
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid
WHERE upper(e.employeeid) = $1 AND i.branchcode = $2 FOR UPDATE OF e;

-- HS.2 (payroll/repo.py:132-137)
SELECT salaryschemeid AS scheme_id, salaryschemename AS scheme_name, positionid AS position_id, isactive AS is_active
FROM personalia.salaryscheme WHERE salaryschemeid = $1;

-- HS.3 (authorization.py:695-699)
SELECT 1 AS x FROM personalia.salaryhistory WHERE employeeid = $1 AND monthperiod = $2 AND yearperiod = $3 LIMIT 1;
-- $3 = str(year_period)

-- HS.4 (payroll/repo.py:144-149)
SELECT salaryitemschemeid AS item_id, salaryitemschemename AS item_name, description AS direction, isactive AS is_active
FROM personalia.salaryitemscheme WHERE salaryschemeid = $1;

-- HS.5 (authorization.py:776-780) submission PROCESSING untuk slip ini
SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 AND s.status = 'PROCESSING'
AND upper(s.payload->>'employee_id') = $2 AND s.payload->>'month_period' = $3 AND s.payload->>'year_period' = $4
ORDER BY s.id DESC LIMIT 1;                              -- $1 'hr_salary_slip'
-- HS.6 (authorization.py:783-785) approver terakhir
SELECT a.authorizer_id AS approver FROM otorisasi.approval_log a
WHERE a.submission_id = $1 AND a.status = 'APPROVED' ORDER BY a.logged_at DESC, a.id DESC LIMIT 1;

-- HP.1 next_ids('salaryhistory') / next_ids('salaryitemhistory', n) — lihat Helper bersama

-- HS.7 (authorization.py:801-807)
INSERT INTO personalia.salaryhistory (salaryhistoryid, salaryreceiveddate, workunit, position,
    description, salaryvalue, employeeid, salaryschemeid, monthperiod, yearperiod, created_by,
    approved_by, submission_id)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13);
-- $2 datetime.now() (waktu server saat dispatch)  $3 emp.work_unit_id  $4 emp.position_id  $5 description
-- $6 net_salary  $7 emp.employee_id  $8 salary_scheme_id  $9 month_period  $10 str(year_period)
-- $11 created_by = user_id (maker, tidak di-UPPER)  $12 approved_by = approver dari HS.6 (NULL bila tak ada)  $13 submission_id (HS.5)

-- HS.8 (authorization.py:810-813) per item aktif (is_active='T') — parity legacy: item nonaktif tidak disimpan
INSERT INTO personalia.salaryitemhistory (salaryitemid, salaryitemvalue, salaryhistoryid,
    salaryitemschemeid, description)
VALUES ($1, $2, $3, $4, $5);                             -- $5 = arah (M | P | M;P) dari DB

-- HS.9 (authorization.py:814-817)
SELECT salaryhistoryid AS hid FROM personalia.salaryhistory WHERE employeeid = $1
ORDER BY CAST(yearperiod AS INTEGER) DESC, monthperiod DESC, salaryhistoryid DESC LIMIT 1;

-- HS.10 (authorization.py:818-821) hanya bila slip ini periode terbaru karyawan
UPDATE personalia.employee SET salaryhistoryid = $1 WHERE employeeid = $2;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `personalia.employee` | HS.1 (`FOR UPDATE`) | – | HS.10 | – |
| `personalia.individu` | HS.1 | – | – | – |
| `personalia.salaryscheme`, `salaryitemscheme` | HS.2, HS.4 | – | – | – |
| `personalia.salaryhistory` | HS.3, HS.9 | HS.7 | – | – |
| `personalia.salaryitemhistory` | – | HS.8 | – | – |
| `otorisasi.submission`, `otorisasi.approval_log` | HS.5, HS.6 | – | – | – |

### Kegagalan

| Situasi | Exception | Akibat |
|---|---|---|
| payload tak valid / `action != 'create'` | `PayrollValidationError(422)` | revert PENDING; nol tulisan |
| karyawan tak ada / nonaktif / beda cabang; skema tak cocok | `PayrollValidationError(404/422)` (HrError dipetakan) | rollback; revert PENDING |
| slip periode itu sudah ada | `409 DUPLICATE` | rollback; revert PENDING (submission akan terus gagal sampai ditolak) |
| item skema hilang / total payload ≠ hitung ulang | `409 STALE_PAYLOAD` | idem — maker harus mengajukan ulang |
| `net_salary < 0`, tak ada item aktif | `422` | idem |
| parsial/ganda | Tidak ada parsial. Ganda diblok unique index `(employeeid, monthperiod, yearperiod)` dan `submission_id` | – |

### Rujukan & catatan review

Rujukan: [hr/06-payroll.md](../hr/06-payroll.md) — Catatan #4, #5, #10, #11, #12 relevan.

1. ⚠ **TSD 06 #4 benar**: dispatcher **tidak** menjalankan ulang formula (`fill_missing=False`); ia memvalidasi keanggotaan item + konsistensi total payload. Variabel/rumus yang berubah antara submit dan approve tidak tercermin (kecuali memengaruhi arah/keanggotaan item). Docstring modul (`authorization.py:5-8`) dan docstring `dispatch_slip` (`:791`) masih menulis "menghitung ulang".
2. ⚠ **Maker dapat menimpa nilai item** (batas hanya `0 ≤ nilai ≤ MAX_MONEY`); approver satu-satunya kontrol nilai (TSD 06 #5).
3. ⚠ **HS.4 membaca semua item skema (termasuk nonaktif)**: item yang sudah dinonaktifkan di skema setelah submit tetap diterima dispatcher selama `is_active` payload `'T'`.
4. ⚠ **`approved_by` bisa `NULL`** bila `approval_log` tak punya baris `APPROVED` (mis. perubahan nama status) dan `submission_id` `NULL` bila submission `PROCESSING` tidak ditemukan (HS.5) — kolom guard `uq_salaryhistory_submission_id` (partial unique `WHERE submission_id IS NOT NULL`) tidak melindungi pada kasus itu; perlindungan tersisa: unique periode.
5. ⚠ **`created_by`** = `user_id` apa adanya (tanpa UPPER); bandingkan GL GA yang meng-UPPER.
6. ⚠ **`salaryreceiveddate = datetime.now()`** = waktu dispatch, bukan tanggal periode/pengajuan (TSD 06 #12). `salaryvalue` disimpan `net_salary` float; `salaryitemvalue` float → selisih pembulatan (TSD 06 #11).
7. ⚠ **`employee.salaryhistoryid`** hanya diperbarui bila slip ini periode terbaru (HS.9 membandingkan `yearperiod`/`monthperiod`); slip periode lampau tak mengubahnya — sengaja.

---

<a id="helper-bersama"></a>
## Helper bersama

Helper yang dipakai lebih dari satu dispatcher dalam grup (atau oleh `hr_*`/`ga_*` secara internal) didokumentasikan **sekali** di sini.

<a id="helper-fund"></a>
### HF — Generator ID & kolaborator donor (dipakai `donor_individual`, `donor_corporate`, `zisam_internal`, `zisam_external`)

**HF.1 `_next_id_gen(conn, id_code, table, pk_col)`** — `fundraising/donors/service.py:41-57` (diimpor juga oleh `account_manager/authorization.py:34`).
Peta sequence `_SEQ_MAP` (`service.py:34-38`):

| `id_code` | Jalur | SQL |
|---|---|---|
| `DONOR` | sequence | `SELECT nextval('fund.seq_donor')` — **HF.1a** |
| `BANKACCOUNTLIST` | sequence | `SELECT nextval('fund.seq_bankaccountlist')` — **HF.1b** |
| `DONORCOMMITMENT` | sequence | `SELECT nextval('fund.seq_donorcommitment')` — **HF.1c** |
| lainnya (`MARKETER`, `MARKETERTARGET`) | tabel `fund.id_gen` | HF.1d–g di bawah |

```sql
-- HF.1d (service.py:44-46)
SELECT last_id FROM fund.id_gen WHERE id_code=$1 FOR UPDATE;
-- HF.1e (service.py:49) bila baris ada: new_id = last_id + 1
UPDATE fund.id_gen SET last_id=$1 WHERE id_code=$2;
-- HF.1f (service.py:51) bila belum ada (table/pk_col = konstanta kode, bukan input): MAX(pk)+1
SELECT COALESCE(MAX({pk_col}), 0) FROM {table};                  -- mis. MAX(marketerid) FROM fund.marketer
-- HF.1g (service.py:53-56)
INSERT INTO fund.id_gen(id_code, last_id, locked) VALUES($1,$2,$3);      -- $3 = 'F'
```

⚠ Jalur `id_gen`: bila baris `id_gen` **sudah ada**, `MAX(pk)` tidak diperiksa — nilai bisa tertinggal dari data nyata (TSD 02 #11). Sequence `fund.seq_*` jalur donor memiliki risiko serupa (TSD 01 #11: `fund.id_gen` baris `DONOR` basi, sequence otoritatif).

**HF.2 `_next_donor_no(conn, prefix)`** — `service.py:60-82` — `prefix` `'P'` (individu) / `'C'` (korporat); hasil `prefix + zfill(7)`.

```sql
-- HF.2a (service.py:61-64)
SELECT last_id FROM fund.custom_idgen WHERE idname='DONOR' AND idcode=$1 FOR UPDATE;
-- HF.2b (:66-70) bila ada
UPDATE fund.custom_idgen SET last_id=$1 WHERE idname='DONOR' AND idcode=$2;
-- HF.2c (:72-76) bila belum ada
SELECT COALESCE(MAX(CAST(SUBSTRING(donorno, 2) AS INTEGER)), 0) FROM fund.donor WHERE donorno LIKE $1;   -- $1 = prefix || '%'
-- HF.2d (:78-81)
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('DONOR',$1,$2,'F');
```

⚠ HF.2c: `SUBSTRING(donorno, 2)` di-`CAST` ke `INTEGER` tanpa filter numerik; `donorno` legacy non-numerik membuat jalur ini error (jalur hanya aktif bila baris counter belum ada). Tanpa lock pada jalur `else` (SELECT lalu INSERT) — dua dispatch pertama bersamaan dapat bentrok (TSD 01 #6).

**HF.3 `_replace_bank_accounts(conn, donor_id, bank_accounts)`** — `service.py:131-159` — dijalankan oleh create & update kedua jenis donor.

```sql
-- HF.3a (:132-134)
SELECT bankaccountid FROM fund.donorbankaccount WHERE donorid = $1;
-- HF.3b (:137-139) bila ada baris lama
DELETE FROM fund.donorbankaccount WHERE donorid = $1;
-- HF.3c (:140-142)
DELETE FROM fund.bankaccountlist WHERE bankaccountid = ANY($1);                       -- $1 = id lama
-- per rekening baru: id = HF.1b
-- HF.3d (:145-155)
INSERT INTO fund.bankaccountlist
    (bankaccountid, bankaccountno, bankaccountname, bankcode, isdefault, bankaccountlisttype)
VALUES ($1, $2, $3, $4, 'F', 'D');                       -- $2 no or ''  $3 nama or ''  $4 bank_code or ''
-- HF.3e (:156-159)
INSERT INTO fund.donorbankaccount (bankaccountid, donorid) VALUES ($1, $2);
```

**HF.4 `_replace_commitments(conn, donor_id, commitments)`** — `service.py:162-174`.

```sql
-- HF.4a (:163) selalu dijalankan (juga saat create)
DELETE FROM fund.donorcommitment WHERE donorid = $1;
-- per komitmen baru: id = HF.1c
-- HF.4b (:166-174)
INSERT INTO fund.donorcommitment (commitmentid, donorid, accountno, commitmentamount) VALUES ($1, $2, $3, $4);
-- $3 account_no or ''  $4 commitment_amount or 0
```

⚠ HF.3/HF.4 adalah **replace-all** (hapus lalu isi ulang): ID rekening/komitmen berubah pada setiap edit; baris kosong dari FE ikut tersimpan (TSD 01 #7). Tidak ada validasi panjang `bankaccountno` (varchar(20), TSD 01 #4).

---

<a id="helper-gl"></a>
### HG — Cek periode & penulisan jurnal (dipakai `ga_asset_depreciation`; modul bersama `shared/accounting`)

**HG.1 `assert_posting_date_open(conn, tx_date)`** — `shared/accounting/period_guard.py:57-106`; kunci `shared/accounting/close_lock.py:21-23`.

```sql
-- HG.1a (close_lock.py:23) lock SHARED sampai commit — bentrok dengan Tutup Buku/BackDate (exclusive)
SELECT pg_advisory_xact_lock_shared(hashtext($1));                  -- $1 = 'isf:accounting_close'
-- HG.1b (period_guard.py:68-77)
SELECT periode_status, isworkday, periode_code, fl_accountingperiode, fl_accountingyear
FROM transaction.accountingday WHERE datevalue = $1
ORDER BY fl_accountingyear, fl_accountingperiode, periode_code LIMIT 1;          -- $1 = tx_date 00:00
-- HG.1c (period_guard.py:93-101) hanya bila `settings.accounting_period_check_enabled` dan baris ada berstatus A/O
SELECT CAST(datevalue AS DATE) FROM transaction.accountingday WHERE periode_status = 'A' ORDER BY datevalue LIMIT 1;
```
Menolak (`PeriodClosedError`) bila: tanggal tak ada di kalender; `periode_status` ∉ {`A`,`O`}; atau `tx_date` < hari aktif. Saklar darurat `ACCOUNTING_PERIOD_CHECK_ENABLED` (default true) mematikan penolakan (info periode tetap dikembalikan). Mengembalikan `{fl_accountingyear, fl_accountingperiode, periode_code}`.

⚠ Pratinjau GD.1 memakai `ORDER BY datevalue DESC LIMIT 1` (hari aktif **terbaru**), sedangkan HG.1c memakai `ORDER BY datevalue` (**terlama**). Bila ada >1 baris `periode_status='A'`, kedua cek bisa berbeda.

**HG.2 `write_journal(...)`** — `shared/accounting/journal_writer.py:76-119`, `resolve_lines` `account_instance.py:406-474`, `assert_balanced` `:481-496`.

```sql
-- HG.2a (account_instance.py:422-428) validasi akun detail
SELECT account_code FROM transaction.account WHERE account_code = ANY(CAST($1 AS TEXT[])) AND is_detail = 'T';
-- HG.2b (account_instance.py:435-447) cari accountinstance (tidak membuat baru)
SELECT ai.account_code, ai.branch_code, ai.currency_code, ai.accountinstance_id
FROM transaction.accountinstance ai
JOIN unnest(CAST($1 AS TEXT[]), CAST($2 AS TEXT[]), CAST($3 AS TEXT[])) AS k(account_code, branch_code, currency_code)
  ON ai.account_code = k.account_code AND ai.branch_code = k.branch_code AND ai.currency_code = k.currency_code
ORDER BY ai.accountinstance_id;
-- assert_balanced: |Σdebit − Σkredit| < 0.05 (nominal & ekuivalen) atau PostingConfigError — tanpa SQL
-- HG.2c (journal_writer.py:102-115)
INSERT INTO transaction.journal
   (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
    userid_create, userid_posting, is_posted, status, journal_state, branch_code,
    source_app, source_app_class, source_app_ref, lastitemno, periode_code, fl_accountingperiode, fl_accountingyear)
VALUES ($1,$2,$3,$3,$3,$4,$5,$6,'T','C',$7,$8,$9,$10,$11,$12,$13,$14,$15);
-- journal_type 'GT'; source_app 'CORE', source_app_class 'Transaction'; source_app_ref = core_tx_id; journal_state 'C' (seimbang) / 'I'
-- HG.2d (journal_writer.py:55-72) per baris (2 baris pada depresiasi)
INSERT INTO transaction.journalitem
   (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
    journalitemtype, journalitemstatus, kode_kurs, nilai_kurs, accountinstance_id, subaccountcode, subaccountname,
    additionaldescription, userid_create, userid_posting, datecreate, dateposting, id_journalblock,
    source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,'P',$10,$11,$12,$13,$14,$15,$16,$16,$17,$17,$18,$19,$20);
-- source_class_id 'GLTransactionItem', source_key_id = transactionitemid GD.10h
```

⚠ `journalitem.userid_create`/`userid_posting` dipotong `[:20]`, sedangkan `transaction.transaction.authuser` `[:50]`, `inputer` `[:30]`.

---

<a id="helper-hr"></a>
### HH — Generator ID HR (`hr/ids.py`; dipakai `hr_employee`)

**HH.1 `next_id(conn, alias)`** — `hr/ids.py:50-62`. Alias → (tabel, PK, sequence) dari whitelist konstan `_ID_SOURCES` (`ids.py:14-36`); `lock = 8_005_000 + indeks alias` (individu=0, careerhistory=1, rankhistory=2, employeeactivehistory=3, family=4, education=5, workexperience=6, organizationexperience=7, training=8, achievement=9).

```sql
-- HH.1a (ids.py:56)  lock xact — dipegang sampai commit
SELECT pg_advisory_xact_lock($1);
-- HH.1b (ids.py:57)  {pk}/{table} = konstan whitelist
SELECT COALESCE(MAX({pk}), 0) FROM {table};
-- HH.1c (ids.py:58)
SELECT nextval($1);                                      -- $1 = 'personalia.seq_<alias>'
-- HH.1d (ids.py:61) hanya bila nextval <= MAX(pk): val = MAX+1 dan sequence disinkronkan
SELECT setval($1, $2, true);
```

⚠ `MAX(pk)` dibaca penuh-tabel per pemanggilan (satu per baris child baru). Untuk karyawan dengan puluhan child, puluhan `MAX()` pada tabel yang sama dalam satu transaksi.

---

<a id="helper-payroll"></a>
### HP — Generator ID Payroll (`hr/payroll/authorization.py:456-470`; dipakai `hr_payroll_param` dan `hr_salary_slip`)

**HP.1 `_next_ids(conn, alias, count=1)`** — alias ∈ {`salaryhistory`, `salaryitemhistory`, `salaryitemparameter`, `salaryscheme`, `salaryitemscheme`} (`_ID_SOURCES`, `:47-54`); `lock = 8_007_000 + indeks alias` (salaryhistory=0, salaryitemhistory=1, salaryitemparameter=2, salaryscheme=3, salaryitemscheme=4).

```sql
-- HP.1a (authorization.py:460)
SELECT pg_advisory_xact_lock($1);
-- HP.1b (:461)
SELECT COALESCE(MAX({pk}), 0) FROM {table};              -- {pk}/{table} konstan whitelist
-- HP.1c (:464) per ID (count kali)
SELECT nextval($1);                                      -- 'personalia.seq_<alias>'
-- HP.1d (:467) bila val <= current
SELECT setval($1, $2, true);
```

Satu `MAX()` per panggilan (bukan per ID) — lebih efisien daripada HH.1 untuk insert massal.

---

<a id="ringkasan-temuan"></a>
## Ringkasan temuan lintas-entity (⚠)

| # | Temuan | Entity | Bukti |
|---|---|---|---|
| 1 | **Approver tidak tercatat di tabel target** untuk entity yang tak memakai `pass_authorizer` (`ga_asset_depreciation` menulis konstanta `'OTORISASI'`; `hr_salary_slip` memakai `approval_log`; sisanya tak menyimpan approver) | `ga_*`, `donor_*`, `zisam_*`, `hr_*` | `authorization.py:206` (GA), `payroll/authorization.py:783-787` |
| 2 | **Snapshot penuh menimpa perubahan langsung** pada edit donor, aset (mutasi), dan karyawan (child replace-set) | `donor_*`, `ga_asset_mutation`, `hr_employee`, `zisam_*` (targets) | DI.5/DI.6, GM.4/GM.5, HE.13, ZM.11 |
| 3 | **Race create tanpa unique index terverifikasi**: NIP donor internal (DI.1a di luar tx tanpa lock) | `donor_individual` | `service.py:828-831` |
| 4 | **ID dari `fund.id_gen` bisa tertinggal** dari `MAX(pk)` | `zisam_*`, (`donor_*` bila jalur id_gen) | `service.py:44-57` |
| 5 | **`donortype='P'` vs data legacy `'I'`** → update donor legacy selalu gagal | `donor_individual` | TSD 01 #1; DX.1 |
| 6 | **Tanggal aktif akuntansi DESC vs ASC** pada pratinjau vs posting | `ga_asset_depreciation` | `repo.py:752-767` vs `period_guard.py:93-101` |
| 7 | **Dependensi migrasi** (`fund/V002…`, `personalia/001`, `personalia/006`) harus ada di tiap lingkungan | `collection_target`, `ga_asset_depreciation`, `hr_salary_slip` | file migrasi terkait |
| 8 | **Docstring usang**: `hr_salary_slip` menyatakan "menghitung ulang" padahal dispatcher hanya validasi konsistensi | `hr_salary_slip` | `payroll/authorization.py:5-8,791` |

### Perbedaan kode sekarang vs TSD yang ada (dibuat 2026-12-07)

| TSD | Perbedaan |
|---|---|
| `fund/01-donor.md` | Rujukan baris `authorization.py:119` (status DB) kini `:114`; pemetaan perilaku sama. Selain itu isi cell B5 konsisten dengan HF/DI/DC di dokumen ini |
| `fund/02`, `fund/03`, `generalaffair/01b`, `hr/01`, `hr/06` | Tidak ditemukan perbedaan perilaku SQL dispatcher; rujukan baris TSD dapat bergeser ±5 baris (tidak diverifikasi satu per satu) |
| Semua | TSD tidak merinci **urutan lock** (advisory/`FOR UPDATE`) per dispatcher — dilengkapi di dokumen ini pada baris "Batas transaksi" |

> Verifikasi dilakukan hanya dengan membaca kode (tidak ada query DB, tidak ada eksekusi). Item bertanda ⚠ yang menyangkut skema/data
> (unique index `fund.corporatedonor(donorid)`, `fund.individualdonor` NIP, nilai `id_gen`, nilai `accountingday`) perlu dicek ke DB dev/prod.
