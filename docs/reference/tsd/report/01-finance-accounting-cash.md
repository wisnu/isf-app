# Katalog SQL Laporan — Grup 01: Finance · Akuntansi & Kas/Bank (report-api)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL laporan (report-api, **read-only**) · portal **Zakat** · grup `finance-accounting-cash` |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode dan diberi rujukan `file:baris` |
| Portal | Zakat (`apps_zakat/*`, DB bisnis `mziss_laz`). Wakaf **tidak** tercakup (lihat [Perbedaan zakat vs wakaf](#catatan-zakat-wakaf)) |
| Laporan dalam grup (11) | Jurnal Harian, List Transaksi Umum, Transaksi Kas/Bank Harian, Rekapitulasi Kas/Bank, Monitoring Saldo Bulanan, Trial Balance, Neraca, Arus Kas, Buku Besar, Perubahan Dana, Perubahan Dana Detail (+ lookup bersama `/branches`, `/cash-accounts`, `/general-ledger/accounts`) |
| Di luar grup ini | Penghimpunan, Penyaluran, Penerimaan/Pengeluaran Amil, Piutang, Uang Muka, Realisasi Memo, UPZ (router yang sama, grup lain) |

> Dokumen ini **tidak untuk dieksekusi**. SQL adalah salinan dari kode (bind `$n` asyncpg). Notasi mengikuti
> [`TSD_sample.md`](../../TSD_sample.md) dan [`finance/README.md` §4 "Cara membaca"](../finance/README.md#cara-membaca);
> format katalog mengikuti [`dispatcher/03-finance-master-budget-period.md`](../dispatcher/03-finance-master-budget-period.md).
> ⚠ = perlu verifikasi ke skema/data aktual. **Tidak ada query DB** yang dijalankan saat menyusun dokumen ini.

## Singkatan path (berlaku seluruh dokumen)

| Singkatan | Path |
|---|---|
| `R/` | `apps_zakat/report-api/app/modules/finance/reports/` (`router.py`, `service.py`, `export.py`) |
| `B/` | `apps_zakat/bff-api/app/modules/finance/reports.py` |
| `W/` | `apps_zakat/web-vue/src/modules/finance/` (`routes.ts`, `menu.ts`, `views/reports/*.vue`) |
| `MK` | `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` |
| `DWH/` | `infra/db/migrations/dwh/` |
| `SEED/` | `infra/db/migrations/seed/balancesum-config-zakat.sql` |

## Fakta umum yang berlaku untuk seluruh laporan

| Fakta | Nilai | Sumber |
|---|---|---|
| Rantai panggilan | web-vue (`api.get` / `api.downloadBlob`) → bff-api `/api/finance/report/<slug>` → report-api `/api/finance/report/<slug>` (HTTP internal + token) → asyncpg pool **dwh** | `B/:10` (prefix), `R/router.py:73` (prefix `/finance/report`), `report-api/app/main.py:65` (`prefix="/api"`) |
| Pool & mode | Pool `dwh` dibuka `default_transaction_read_only=on`, `command_timeout=30` dtk. Semua query lewat `fetch_all_dwh` / `fetch_one_dwh`; **semua nilai user di-bind** (`$n`); f-string hanya merakit fragmen tetap (nama kolom, nomor placeholder, konstanta `CAP`) | `report-api/app/shared/db.py:20, 109-116, 132-141` |
| Health gate | Setiap fungsi service mengawali `ping_dwh()` (`SELECT 1`); gagal ⇒ `None` ⇒ router `503 DB_UNAVAILABLE` | `report-api/app/shared/db.py:144-151`; `R/router.py:75` |
| Batas baris | `CAP = 50_000`. Preview **tidak** memotong baris (hanya flag `capped`); export diblok `422 REPORT_TOO_LARGE` bila hitungan > CAP (jurnal, transaksi umum, kas harian). Laporan lain (rekap/hierarkis) tak punya cap kecuali Buku Besar (`LIMIT CAP+1`) | `R/service.py:17`; `R/router.py:121-129, 180-188, 233-241` |
| Validasi tanggal | `date.fromisoformat(begin/end)` — string non-ISO ⇒ `ValueError` ⇒ **500** (tidak ada `try` untuk `ValueError` biasa; `except ReportValidationError` hanya menangkap `begin > end` / `tanggal > hari ini`). ⚠ | `R/service.py:35, 679-682`; `R/router.py:335-338` |
| Scope cabang | **Hanya di BFF** (`_resolve_branch`). report-api **mempercayai** param `branch` apa adanya (hanya dilindungi token internal). Lihat matriks di [Lookup bersama](#lookup-bersama) | `B/:52-77` |
| Auto-load | **Tidak ada** laporan yang memuat data saat mount: `onMounted` hanya `loadBranches()` (+ `loadAccounts()` untuk Kas Harian & Buku Besar). Data diambil saat klik **Tampilkan**; tombol export `disabled` bila belum ada data | `W/views/reports/*View.vue` (baris `onMounted` per laporan di tiap entri) |
| Export | Endpoint `…/export.xlsx` memakai **data/SQL yang sama** dengan endpoint data (kecuali dicatat), lalu `openpyxl` (`R/export.py`) di `asyncio.to_thread`. BFF meneruskan stream via `stream_report_export` | `bff-api/app/services/proxy.py:66-84` |
| Pembulatan | Semua angka ditarik `::float8` di SQL; sum dilakukan di Python (float). Tidak ada `ROUND` — selisih floating-point mungkin; `status_balance` Neraca memakai toleransi `0.01` ⚠ | `R/service.py:880` |

## Daftar isi

| Laporan (label menu FE) | Anchor | Menu key | Endpoint report-api (data) | View DWH / tabel utama |
|---|---|---|---|---|
| (lookup) Cabang · Rekening kas · Akun detail | [#lookup-bersama](#lookup-bersama) | menu laporan terkait (`/{slug}/branches`) | `/branches`, `/cash-accounts`, `/general-ledger/accounts` | `enterprise.cabang`, `transaction.cashaccountall`, `transaction.account` |
| (helper) Saldo sadar-penutupan | [#helper-saldo](#helper-saldo) | – | – | `transaction.accountingday`, `dailybalance`, `journal*`, `accountinstance` |
| (konfigurasi) `balancesum*` | [#konfigurasi-balancesum](#konfigurasi-balancesum) | – | – | `transaction.balancesum{group,item,itemmember}`, `dwh.v_aruskas_item_account` |
| Jurnal Harian | [#journal-daily](#journal-daily) | `finance.reports.daily_journal` | `GET /journal-daily` | `dwh.v_journal_daily` |
| List Transaksi Umum | [#general-transaction](#general-transaction) | `finance.reports.general_transaction` | `GET /general-transaction` | `dwh.v_general_transaction` |
| Transaksi Kas/Bank Harian | [#cash-mutation](#cash-mutation) | `finance.reports.daily_cash` | `GET /cash-mutation` | `dwh.v_cash_mutation`, `transaction.cashaccountall` |
| Rekapitulasi Kas/Bank | [#cash-summary](#cash-summary) | `finance.reports.cash_summary` | `GET /cash-summary` | `dwh.v_cash_summary_src` |
| Monitoring Saldo Bulanan | [#cash-monthly](#cash-monthly) | `finance.reports.monthly_balance` | `GET /cash-monthly` | `dwh.v_cash_summary_src` |
| Trial Balance | [#trial-balance](#trial-balance) | `finance.reports.trial_balance` | `GET /trial-balance` | `transaction.dailybalance`, `journal`, `journalitem`, `accountinstance`, `account` |
| Neraca | [#balance-sheet](#balance-sheet) | `finance.reports.balance_sheet` | `GET /balance-sheet` | idem + `transaction.accounthierarchy` |
| Arus Kas | [#cash-flow](#cash-flow) | `finance.reports.cash_flow` | `GET /cash-flow` | `dwh.v_aruskas_item_account` + `journalitem`/`dailybalance` |
| Buku Besar | [#general-ledger](#general-ledger) | `finance.reports.general_ledger` | `GET /general-ledger` | `dwh.v_general_ledger` + `dailybalance` (saldo awal) |
| Perubahan Dana | [#fund-changes](#fund-changes) | `finance.reports.fund_changes` | `GET /fund-changes` | `dwh.v_aruskas_item_account` (group `PD_*`) |
| Perubahan Dana Detail | [#fund-changes-detail](#fund-changes-detail) | `finance.reports.fund_changes_detail` | `GET /fund-changes-detail` | idem |
| View DWH (definisi) | [#view-dwh](#view-dwh) | – | – | 6 view + `transaction.cashaccountall` |
| Ringkasan temuan ⚠ | [#temuan](#temuan) | – | – | – |

---

<a id="lookup-bersama"></a>
## Lookup bersama — Cabang · Rekening kas · Akun detail

Dipakai oleh semua laporan grup ini. Setiap laporan punya endpoint BFF `/{slug}/branches` sendiri (dengan `require_menu` laporan itu) yang meneruskan ke satu endpoint report-api `/branches`.

| Item | Nilai |
|---|---|
| `/branches` | BFF `GET /api/finance/report/{journal-daily,general-transaction,cash-mutation,cash-summary,cash-monthly,trial-balance,balance-sheet,cash-flow,general-ledger,fund-changes,fund-changes-detail}/branches` (`B/:120, 131, 181, 260, 309, 365, 419, 475, 528, 591, 637`) → `_branches_for_session` (`B/:45-49`): `branch_access='all'` ⇒ `scope=all`; selain itu `scope=<primary_branch>` → report-api `GET /branches?scope=` (`R/router.py:84-89`) → `list_branches` (`R/service.py:98-111`) |
| `/cash-accounts` | BFF `GET /api/finance/report/cash-accounts` — `require_menu("finance.reports.daily_cash")`, `_resolve_branch`, cabang **wajib konkret** (`400 BRANCH_REQUIRED`) (`B/:190-205`) → report-api `GET /cash-accounts?branch=` (`R/router.py:203-208`) → `list_cash_accounts` (`R/service.py:229-237`) |
| `/general-ledger/accounts` | BFF `GET /api/finance/report/general-ledger/accounts` — `require_menu("finance.reports.general_ledger")`, `_resolve_branch` (None = semua) (`B/:537-548`) → report-api `GET /general-ledger/accounts?branch=` (`R/router.py:466-471`) → `list_detail_accounts` (`R/service.py:1055-1070`). `ALL`/kosong ⇒ `_tb_branch` → None (`R/router.py:325-326`) |
| Cara cabang di-scope | `_resolve_branch(request, branch)` (`B/:52-77`): `access='all'` → `''`/`ALL` ⇒ `None` (semua/konsolidasi), selain itu string apa adanya (⚠ tidak divalidasi terhadap `enterprise.cabang`; kode ngawur ⇒ hasil kosong). `access='single'` → hanya `primary_branch` atau kosong ⇒ `primary`; selainnya (termasuk `ALL`) ⇒ **403 `BRANCH_DENIED`**; tanpa `primary_branch` ⇒ 403 |

### Matriks scope cabang per laporan

| Laporan | `_resolve_branch` | Wajib cabang konkret | Kolom cabang di SQL |
|---|---|---|---|
| Jurnal Harian | ✔ (`B/:90`) | tidak (None = semua) | `branch_code` = `j.branch_code` (header jurnal) |
| List Transaksi Umum | ✔ (`B/:149`) | tidak | `branch_code` = `t.branchcode` |
| Transaksi Kas/Bank Harian | ✔ (`B/:219`) | **ya** (`B/:222-226`) | rekening ∈ `cashaccountall.branchcode` |
| Rekapitulasi Kas/Bank | ✔ (`B/:277`) | **ya** (`B/:280-281`) | `i.branchcode` (item transaksi) |
| Monitoring Saldo Bulanan | ✔ (`B/:325`) | **ya** (`B/:328-329`) | `i.branchcode` |
| Trial Balance | ✔ (`B/:382`) | tidak | `ai.branch_code` (accountinstance) |
| Neraca | ✔ (`B/:437`) | tidak | `ai.branch_code` |
| Arus Kas | ✔ (`B/:492`) | tidak | `ai.branch_code` |
| Buku Besar | ✔ (`B/:560`) | tidak | `branch_code` = `ji.branch_code` (saldo awal: `ai.branch_code`) |
| Perubahan Dana / Detail | ✔ (BFF `fund-changes` & `-detail`) | tidak | `ai.branch_code` / `ac.branch_code` |

### SQL lookup

```sql
-- LK.1 (finance/reports/service.py:103) daftar semua cabang aktif   [scope = 'all']
SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang
WHERE status_aktif = 'T' ORDER BY kode_cabang

-- LK.2 (finance/reports/service.py:107) satu cabang   [$1 = scope = primary_branch / kode cabang]
SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang
WHERE kode_cabang = $1

-- LK.3 (finance/reports/service.py:232) rekening kas/bank per cabang   [$1 = branch]
SELECT accountno AS account_no, accountname AS account_name,
       cashaccounttype AS account_type FROM transaction.cashaccountall
WHERE branchcode = $1 AND status = 'A' ORDER BY accountname

-- LK.4 (finance/reports/service.py:1066) akun detail untuk dropdown Buku Besar
--      WHERE dirakit: where = "a.is_detail = 'T'"; bila branch ada:
--      where += " AND EXISTS (SELECT 1 FROM transaction.accountinstance ai
--                             WHERE ai.account_code = a.account_code AND ai.branch_code = $1)"
SELECT a.account_code AS code, a.account_name AS name
FROM transaction.account a WHERE <where> ORDER BY a.account_code
```

`list_branches` juga dipanggil router saat **export** hanya untuk label header file (LK.2 dengan `scope = branch`) — `R/router.py:137, 152-157, 278, 310, 358, 405, 450, 505, 550, 595`.

Tabel sumber: `enterprise.cabang` (kolom `kode_cabang`, `nama_cabang`, `status_aktif`), `transaction.cashaccountall` (view: `financialaccount` ⋈ `cashaccount`, definisi [di bawah](#view-dwh)), `transaction.account`, `transaction.accountinstance`.

**Catatan review**
- ⚠ LK.2 **tidak** memfilter `status_aktif` (hanya LK.1 yang memfilter) — cabang non-aktif tetap muncul untuk user `single`.
- ⚠ LK.3 memfilter `status = 'A'`, tetapi query laporan Kas Harian ([DC.*](#cash-mutation)) tidak — rekening non-aktif tetap bisa dilaporkan bila kodenya dikirim langsung.
- ⚠ LK.4 dengan `branch=None` mengembalikan **semua** akun detail (tidak dibatasi `account_type`); untuk user `all` yang memilih cabang, daftar mengikuti keberadaan `accountinstance` di cabang tsb.

---

<a id="helper-saldo"></a>
## Helper bersama — Saldo sadar-penutupan (Tutup Buku)

Dipakai oleh [Trial Balance](#trial-balance), [Neraca](#balance-sheet), [Arus Kas](#cash-flow), [Buku Besar](#general-ledger) (saldo awal), [Perubahan Dana](#fund-changes) (saldo awal `PD_BAL`).

Konsep (`R/service.py:492-499`): `L = last_closed_date` = hari akuntansi aktif − 1. `transaction.dailybalance` hanya valid sampai `L` (diisi saat Tutup Buku); transaksi `> L` hanya ada di jurnal.

```
saldo(X) = balancecumulative dailybalance terakhir <= min(X, L)   +   Δjurnal(L+1 .. X)
```

`dailybalance` tidak pernah dibaca untuk tanggal `> L`; jurnal tidak pernah dibaca untuk tanggal `<= L` ⇒ tidak ada hitung ganda.

```python
# R/service.py:516-530  _split_range(begin, end, last_closed)  — fungsi murni
lc = last_closed or date(1900, 1, 1)           # sentinel bila belum ada hari tertutup (:501)
open_at = begin - 1 hari
open_db_at    = min(open_at, lc)               # tanggal cum dailybalance untuk saldo awal
open_journal  = (lc+1 .. open_at)  bila open_at > lc  else None
db_mut        = (begin .. min(end, lc)) bila begin <= lc else None
journal_mut   = (max(begin, lc+1) .. end) bila end > lc else None
close_db_at   = min(end, lc)
close_journal = (lc+1 .. end) bila end > lc else None      # with_journal = close_journal is not None
```

```sql
-- H.1 (finance/reports/service.py:536) hari akuntansi aktif — L = hasil − 1 hari
SELECT CAST(MIN(datevalue) AS DATE) AS active_day
FROM transaction.accountingday WHERE periode_status = 'A'

-- H.2 (finance/reports/service.py:542) fallback bila tidak ada hari aktif
SELECT CAST(MAX(datevalue) AS DATE) AS last_day FROM transaction.dailybalance
```

`_last_closed_date()` (`R/service.py:533-545`): H.1 ada ⇒ `L = active_day − 1`; kalau tidak H.2; kalau `dailybalance` kosong ⇒ `None` ⇒ seluruh saldo dari jurnal. ⚠ **Tidak di-scope cabang** (global); `periode_status='A'` diasumsikan satu hari aktif global.

```sql
-- H.3 (finance/reports/service.py:548-574) _journal_delta_sql(lo, hi, ekuiv) — fragmen subquery "Δjurnal"
-- lo / hi = nomor placeholder ('4' → $4). {k} = " * ji.nilai_kurs" bila ekuiv=True, kosong bila False.
-- {rng} = j.journal_date >= ($lo::date + INTERVAL '1 day') AND j.journal_date < ($hi::date + INTERVAL '1 day')
SELECT ji.accountinstance_id AS accountinstance_id, j.journal_date AS journal_date,
       ji.amount_debit{k} AS amount_debit, ji.amount_credit{k} AS amount_credit,
       (ji.amount_credit - ji.amount_debit){k} * COALESCE(ai.balance_sign, 1) AS bal
FROM transaction.journal j
JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal
JOIN transaction.accountinstance ai ON ai.accountinstance_id = ji.accountinstance_id
WHERE {rng}
UNION ALL
SELECT ai2.accountinstance_id, j.journal_date,
       ji.amount_debit{k}, ji.amount_credit{k},
       (ji.amount_credit - ji.amount_debit){k} AS bal
FROM transaction.journal j
JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal
JOIN transaction.accountinstance ai1 ON ai1.accountinstance_id = ji.accountinstance_id
JOIN transaction.accountinstance ai2 ON ai2.accountinstance_id = ai1.fl_cpa_accountinstance
WHERE {rng}
```

Pemakaian H.3 (placeholder → nilai):

| Pemanggil | `lo` | `hi` | `ekuiv` (`{k}`) | Baris kode |
|---|---|---|---|---|
| Trial Balance (TB.1) | `$4` (=L) | `$5` (=end) | tidak | `R/service.py:615` |
| Neraca `now` (BS.1) | `$4` (=L) | `$5` (=tanggal) | tidak | `R/service.py:799`, panggil `:832` |
| Neraca `prev` (BS.1) | `$4` (=L) | `$6` (=prev) | tidak | `R/service.py:799`, panggil `:833` |
| Arus Kas saldo (CF.2) | `$3` (=L) | `$4` (=at) | **ya** | `R/service.py:948` |
| Buku Besar (GL.1) | — (tidak memakai H.3; fragmen sendiri `_gl_lines_sql` setara H.3, ekuiv, langsung + cermin CPA) | | **ya** | `R/service.py:1112` |

**Catatan review**
- Semantik tanda: cabang pertama (langsung) memakai `balance_sign` (`COALESCE(…,1)`); cabang kedua (**cermin CPA** via `ai1.fl_cpa_accountinstance`) **tanpa** `balance_sign` dan `amount_debit/credit` ikut disalin apa adanya ke `ai2` (tidak ditukar D↔K). Setara legacy (`GetTrialBalancePerCabang.py`) menurut komentar `R/service.py:578-581`; ⚠ verifikasi ke DB bahwa total Σdebit = Σkredit tetap terjaga pada Trial Balance bila ada akun ber-CPA.
- ⚠ H.1 mengasumsikan **tepat satu** hari berstatus `'A'` ; bila ada beberapa/terlompat, `MIN` yang dipakai.
- Rentang tanggal H.3 memakai `journal_date` (tipe timestamp/date ⚠) dengan batas `< hi + 1 day`; jurnal pada hari `L` tidak pernah ikut (benar bila Tutup Buku mengisi `dailybalance` hari `L` lengkap).

---

<a id="konfigurasi-balancesum"></a>
## Konfigurasi `transaction.balancesum*` — dasar Arus Kas & Perubahan Dana

Laporan [Arus Kas](#cash-flow), [Perubahan Dana](#fund-changes), dan [Perubahan Dana Detail](#fund-changes-detail) **digerakkan oleh konfigurasi**, bukan akun yang di-hardcode di SQL. Konfigurasi diisi seed `SEED` (`balancesum-config-zakat.sql`, portal-specific — jangan diterapkan lintas portal).

```
transaction.balancesumgroup (groupcode)                     ← AK_BAL, AK_MUT, PD_BAL, PD_MUT           (SEED:11-16)
   └─ transaction.balancesumitem (itemid, itemcode, groupcode)        75 item                               (SEED:18-94)
        └─ transaction.balancesumitemmember (memberid, itemid, account_code)   176 baris — akun "parent"  (SEED:96-273)
              │  account_code = akun PARENT (mis. 410000) atau akun detail
              ▼  dwh.v_aruskas_item_account: member → accounthierarchy (parent→semua child) → account
   (group_code, lower(itemcode) AS item_code, account_code detail, account_type)
```

| Group | Dipakai oleh | Fungsi | Isi (seed zakat) |
|---|---|---|---|
| `AK_MUT` | Arus Kas | Mutasi periode per item (net/debit/kredit) | 31 item (`SEED` itemid 44-74) |
| `AK_BAL` | Arus Kas | Saldo kas awal (`begin−1`) | 1 item `KasBalance` → akun `110100` |
| `PD_MUT` | Perubahan Dana (+Detail) | Mutasi periode per item | itemid 1-26, 33-42, 75 |
| `PD_BAL` | Perubahan Dana | Saldo awal per dana (`begin−1`) | 6 item (itemid 27-32) |

**Cara config dipakai di SQL** (rangkuman, rincian di entri masing-masing):

1. **Peta item→akun**: `dwh.v_aruskas_item_account` (lihat [View DWH](#v-aruskas-item-account)) — `balancesumitem ⋈ balancesumitemmember ⋈ accounthierarchy ⋈ account`. Satu baris per (item, akun detail anak).
2. **Mutasi** (`_balancesum_mutations`, [CF.1](#cash-flow)): `v ⋈ accountinstance(account_code) ⋈ journalitem ⋈ journal`, filter `v.group_code = $3`, tanggal jurnal, cabang (`ai.branch_code`); `GROUP BY v.item_code`. Net bertanda menurut **`v.account_type`**: `A`/`X` ⇒ debit−kredit; selain itu kredit−debit (dikali `nilai_kurs`).
3. **Saldo awal** (`_balancesum_balance`, [CF.2](#cash-flow)): akumulasi `dailybalance.balancecumulative_ekuiv` ≤ `min(at, L)` + Δjurnal ekuivalen (`L+1..at`) — [helper](#helper-saldo) — di-`GROUP BY v.item_code`.
4. **Python** memetakan `item_code` (huruf kecil) → baris laporan: `mb("<item>")` (net), `td("<item>")`/`tc("<item>")` (debit/kredit), `bb("<item>")` (saldo awal). Item yang tidak ada di hasil query ⇒ **0** (tanpa error).

### Daftar item `AK_*` (zakat) — dari `SEED`

| itemid | `itemcode` (seed) | Akun member (parent) |
|---|---|---|
| 43 (`AK_BAL`) | `KasBalance` | 110100 |
| 44 | `OpsPenerimaanZakat` | 410000 |
| 45 | `OpsPenerimaanInfaq` | 420000 |
| 46 | `OpsPenerimaanAmil` | 430000 |
| 47 | `OpsPenyaluranZakat` | 510000 |
| 48 | `OpsPenyaluranInfaq` | 520000 |
| 49 | `OpsDepresiasiKelolaanInfaq` | 520106, 520206 |
| 50 | `OpsPenyaluranAmil` | 530000 |
| 51 | `OpsDepresiasiAssetAmil` | 530701 |
| 52 / 53 | `InvAssetTetap` / `InvAssetKelolaan` | 120100 / 120300 |
| 54 / 55 | `PendanaanPiutangBergulir` / `PiutangBergulir` | 110200 / 110200 |
| 56 | `PiutangPenyaluran` | 110300 |
| 57-60 | `Persediaan` / `BarangBerharga` / `UangMuka` / `BiayaDibayarDimuka` | 110400 / 110500 / 110600 / 110700 |
| 61-63 | `PiutangTalanganDana{Zakat,Infaq,Amil}` | 120500 / 120600 / 120700 |
| 64-69 | `HutangPihakKetiga` / `BiayaYangMasihHarusDibayar` / `TitipanDana` / `DanaNonHalal` / `HutangPajak` / `LiabilitasJangkaPendekLainnya` | 210100 / 210200 / 210300 / 210400 / 210500 / 210600 |
| 70-74 | `HutangTalanganDana{Zakat,Infaq,Amil}` / `KewajibanImbalanPascaKerja` / `LiabilitasJangkaPanjangLainnya` | 220100 / 220200 / 220300 / 220400 / 220500 |

### Daftar item `PD_*` (zakat) — ringkas

| Item (`itemid`) | Jumlah akun member | Keterangan |
|---|---|---|
| `ZakatColl` (1) | 6 | 410101-410103, 410201-410203 — dipakai langsung sebagai **filter akun** pemisah Badan/Perorangan (FC.2 / FD.2) |
| `ZakatAmil` (3) | 1 | 430100 |
| `ZakatDist{Fakir,Riqob,Ghorimin,Mualaf,Fisabilillah,IbnuSabil}` (33-38) | 15 masing-masing | 5101xx / 5102xx / 5103xx |
| `ZakatDistAmil` (39) | 18 | 510107, 510114, … |
| `AmilPorsiZakat` (40) | 3 | 430101-430103 |
| `AmilPorsiInfaqTerikat` / `…TakTerikat` (41/42) | 1 / 1 | 430201 / 430202 |
| `AmilPenerimaanLangsung` (75) | 1 | 430300 |
| `InfaqTerikatColl` (5), `InfaqTakTerikatColl` (9) | 2, 3 | 420101/420201; 420102/420202/420203 |
| `InfaqTerikatDist` (7), `InfaqTakTerikatDist` (13) | 1, 1 | 520100; 520200 |
| `AmilBalanceTerikat` (6), `AmilBalanceTTerikat` (12) | 1, 1 | 520107; 520207 |
| `PendLain2Coll` (23) | 1 | 420305 |
| `AmilCost` (25) / `AmilOtherCost` (26) | 7 / 1 | 530100-530700 / 530800 |
| `PD_BAL`: `ZakatBeginBalance` (27), `InfaqTerikatBeginBalance` (28), `InfaqUmumBeginBalance` (29), `AmilBeginBalance` (32) | 1 masing-masing | 310100 / 310201 / 310202 / 310301 |
| **Tanpa member di seed (selalu 0)**: `BagiHasilZakat` (2), `InfaqTerikatKelolaan` (8), `BagiHasilTTerikat` (10), `InfaqTTerikatKelolaan` (11), `FasumColl` (18), `FasumDist` (19), `BHSyariahColl` (20), `BHDepositoColl` (21), `BHInvestColl` (22), `DanaKelolaanColl` (24), `FasumBeginBalance` (31), `WakafBeginBalance` (30), `ZakatDist` (4), `Wakaf*` (14-17) | 0 | ⚠ baris laporan terkait tampil **0** bila DB sama dengan seed |

### ⚠ Ketidakcocokan kode item: kode report-api ≠ seed

Kode mencari item berdasarkan `lower(itemcode)` (`v_aruskas_item_account`). Hasil pencocokan literal `mb/bb/td/tc/mem("…")` di `R/service.py` terhadap `itemcode` di `SEED` (dihitung dari kedua file):

| Literal di kode (`R/service.py`) | Dipakai di | `itemcode` seed terdekat (lower) | Ada di seed? |
|---|---|---|---|
| `opscollectionzakat` (`:990`) | Arus Kas "Penerimaan Zakat" | `opspenerimaanzakat` (itemid 44) | ✘ |
| `opscollectioninfaq` (`:991`) | Arus Kas "Penerimaan Infaq/Shadaqah" | `opspenerimaaninfaq` (45) | ✘ |
| `opscollectionamil` (`:992`) | Arus Kas "Penerimaan Bagian Amil" | `opspenerimaanamil` (46) | ✘ |
| `opsdistributionzakat` (`:993`) | Arus Kas "Penyaluran Zakat" | `opspenyaluranzakat` (47) | ✘ |
| `opsdistributioninfaq` (`:995`) | Arus Kas "Penyaluran Infaq/Shadaqah" | `opspenyaluraninfaq` (48) | ✘ |
| `opsdistributionamil` (`:997`) | Arus Kas "Penggunaan Dana Amil" | `opspenyaluranamil` (50) | ✘ |
| `piutangdistribution` (`:1007`) | Arus Kas "Piutang Penyaluran" | `piutangpenyaluran` (56) | ✘ |
| `amilcollectionlangsung` (`:1320`, `:1485`) | Perubahan Dana & Detail "Penerimaan Langsung Amil" | `amilpenerimaanlangsung` (75) | ✘ |

Semua literal lain (mis. `invassettetap`, `zakatdistfakir`, `zakatbeginbalance`, `amilcost`, …) cocok dengan seed. `git log -S"opscollectionzakat"` menunjukkan literal bernama Inggris itu masuk lewat commit `7d47cdb4` ([REFACTOR-NAMING], saat file masih `app/modules/report/service.py`), sedangkan seed tidak ikut diubah. **Akibat bila DB = seed**: 6 baris Operasi + "Piutang Penyaluran" pada Arus Kas dan "Penerimaan Langsung Amil" pada Perubahan Dana tampil **0** tanpa error. ⚠ **Harus diverifikasi ke DB** (mis. apakah `itemcode` di `mziss_laz` sudah di-rename manual):

```sql
-- QUERY VERIFIKASI untuk reviewer (BUKAN bagian kode; tidak dijalankan saat penyusunan dokumen)
SELECT groupcode, lower(itemcode) FROM transaction.balancesumitem
WHERE lower(itemcode) IN ('opscollectionzakat','opspenerimaanzakat','piutangdistribution','piutangpenyaluran',
                          'amilcollectionlangsung','amilpenerimaanlangsung')
ORDER BY 1, 2;
```

**Catatan review lain pada konfigurasi**
- ⚠ `v_aruskas_item_account` tidak ber-`DISTINCT`: jika dua member satu item saling tumpang-tindih (parent dan child sama-sama member) atau satu akun menjadi member dua item, baris mutasi dihitung **ganda** (per item). Seed saat ini: `PendanaanPiutangBergulir` (54) dan `PiutangBergulir` (55) sama-sama `110200`; hanya `PiutangBergulir` dipakai kode.
- ⚠ View bergantung pada `accounthierarchy` yang memuat pasangan (akun → dirinya sendiri) untuk member yang sudah akun detail (mis. `510212`); bila tidak ada baris self, member detail tidak menghasilkan akun. Verifikasi ke data.
- `Item PD_BAL` tanpa member (`FasumBeginBalance`, `WakafBeginBalance`) ⇒ saldo awal Dana Non Halal selalu 0 (`bb("fasumbeginbalance")`, `R/service.py:1312`).

---

<a id="journal-daily"></a>
## Jurnal Harian

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.daily_journal` (`MK:14`) |
| Route FE / view | `/finance/reports/daily-journal` (`W/routes.ts:404-408`, nama `finance-reports-daily-journal`) · `W/views/reports/ReportDailyJournalView.vue` — `onMounted` hanya `loadBranches()` (`:136-138`); `pageSize` 25 (`:56`); data dimuat saat klik **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/journal-daily` (`B/:80-97`) · `GET …/journal-daily/export.xlsx` (`B/:100-117`) · `GET …/journal-daily/branches` (`B/:120-126`) — `require_menu("finance.reports.daily_journal")` (`B/:12`) |
| Scope cabang | `_resolve_branch` (`B/:90, 108`); `None` (semua) hanya untuk `branch_access='all'`; `single` terkunci `primary_branch` |
| Endpoint report-api | `GET /journal-daily` (`R/router.py:101-112`) · `GET /journal-daily/export.xlsx` (`R/router.py:115-149`) |
| Parameter → bind | `begin`, `end` (ISO, default hari ini) → `$1`, `$2` (`date.fromisoformat`, `R/service.py:35`); `branch` (opsional) → `$3`; `page` ≥1, `page_size` (default 50, 1..200; FE kirim 25) → `LIMIT/OFFSET` |
| Paginasi / urutan | Server-side `LIMIT/OFFSET`; `ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC` (`R/service.py:60`). Respons `{rows, total, capped, page, page_size}` |
| Export | JD.1 (hitung) → bila `> CAP` ⇒ 422 `REPORT_TOO_LARGE` → JD.3 (baris, `LIMIT CAP`) → label cabang LK.2 → xlsx `build_journal_daily_xlsx` (`R/export.py:35`), file `journaldaily-<ts>.xlsx` |

WHERE dinamis (`_journal_where`, `R/service.py:32-40`), bentuk akhir:

```
journal_date >= $1::date AND journal_date < ($2::date + INTERVAL '1 day')      -- selalu
[ AND branch_code = $3 ]                                                        -- hanya bila branch diisi
```

```sql
-- JD.1 (finance/reports/service.py:45) jumlah baris (juga dipakai preview & guard export)
SELECT count(*) AS n FROM dwh.v_journal_daily WHERE <where>

-- JD.2 (finance/reports/service.py:72) halaman preview
-- <cols> = _SELECT_COLS (service.py:51-58), <order> = _ORDER (service.py:60)
-- LIMIT/OFFSET = $3,$4 (tanpa branch) atau $4,$5 (dengan branch)
SELECT
    to_char(journal_date, 'YYYY-MM-DD') AS journal_date,
    journal_no, transactionno, account_branch_code,
    account_code, account_name, subaccountcode, subaccountname, description,
    COALESCE(debit_ekuiv, 0)::float8  AS debit_ekuiv,
    COALESCE(credit_ekuiv, 0)::float8 AS credit_ekuiv,
    inputer
FROM dwh.v_journal_daily WHERE <where>
ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC
LIMIT $n OFFSET $n+1

-- JD.3 (finance/reports/service.py:91) baris export — kolom & ORDER sama dengan JD.2, tanpa OFFSET
SELECT <cols> FROM dwh.v_journal_daily WHERE <where>
ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC LIMIT 50000     -- f"LIMIT {CAP}"
```

**View DWH**: [`dwh.v_journal_daily`](#v-journal-daily). **Tabel sumber**: `transaction.account`, `transaction.journal`, `transaction.journalitem`, `transaction.transaction` (LEFT JOIN via `journalblockid`).

**Catatan review**
- Filter cabang memakai `j.branch_code` (cabang **header jurnal**); kolom `account_branch_code` (=`ji.branch_code`) hanya ditampilkan. Jurnal lintas-cabang (item cabang A pada header cabang B) muncul di laporan cabang B. ⚠ konfirmasi apakah ini yang diharapkan auditor.
- ⚠ `LEFT JOIN transaction.transaction t ON t.journalblockid = ji.id_journalblock`: bila >1 transaksi berbagi `journalblockid` (mis. repost) baris jurnal **terduplikasi**; jurnal manual tanpa transaksi ⇒ `transactionno` NULL.
- ⚠ `ORDER BY` tidak unik (kunci terakhir `debit_ekuiv`, yaitu alias output `COALESCE(debit_ekuiv,0)`): dua baris dengan `journal_date, journal_no, transactionno, debit` sama berurutan tak tentu ⇒ pada `OFFSET` paging bisa ada baris dobel/terlewat antar halaman.
- `ORDER BY journal_date` mengacu **alias output** `to_char(...)` (teks ISO) bukan kolom tanggal; urutan tetap benar karena format ISO (selaras aturan "kolom backend tetap ISO").
- Preview tidak dibatasi CAP (`capped = total > CAP` hanya banner); `OFFSET` besar pada rentang panjang = full scan view (tak ada indeks yang dijamin pada `journal_date`/`branch_code` ⚠ cek `EXPLAIN`). Tidak ada filter `authstatus` (jurnal hanya ada setelah posting).
- Tidak ada SQL injection: semua nilai ter-bind; hanya `LIMIT {CAP}` (konstanta int) yang di-interpolasi.
- ⚠ Berbeda dengan laporan akuntansi, handler report-api Jurnal Harian/Transaksi Umum/Kas **tidak** memakai `_tb_branch`; bila `branch=ALL` dikirim langsung ke report-api, ia diperlakukan sebagai kode cabang `'ALL'` (hasil kosong). Aman selama lewat BFF (BFF tidak pernah meneruskan `ALL`).
- Tidak ada perbedaan zakat vs wakaf pada query (view portal-neutral). Selaras desain `docs/reference/history/2026-06-01-laporan-jurnal-harian-design.md` (cap 50.000, scope `S`/`T`); desain menyebut `branch=ALL`, kode kini memakai kosong/`ALL` ⇒ `None`.

---

<a id="general-transaction"></a>
## List Transaksi Umum

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.general_transaction` (`MK:15`) |
| Route FE / view | `/finance/reports/general-transaction` (`W/routes.ts:410-414`) · `W/views/reports/ReportGeneralTransactionView.vue` — `onMounted` = `loadBranches()` (`:140-142`); `pageSize` 25 (`:62`); load saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/general-transaction` (`B/:139-156`) · `…/export.xlsx` (`B/:159-176`) · `…/branches` (`B/:131-137`) — `require_menu("finance.reports.general_transaction")` (`B/:13`) |
| Scope cabang | `_resolve_branch` (`B/:149, 167`); `None` = semua cabang (user `all`) |
| Endpoint report-api | `GET /general-transaction` (`R/router.py:160-171`) · `…/export.xlsx` (`R/router.py:174-198`) |
| Parameter → bind | `begin`,`end` → `$1`,`$2`; `branch` → `$3`; `page`; `page_size` (default **25**, 1..100) |
| Paginasi / urutan | Paginasi **per transaksi (header)**, bukan per item: `GROUP BY transactionid, transactionno ORDER BY min(actualdate), transactionid LIMIT/OFFSET`; item diambil terpisah untuk id header halaman tsb. Respons `{transactions[{…, items[]}], total (transaksi), item_total, capped, page, page_size}` |
| Export | `general_transaction_item_count` (GT.2 bentuk count) → guard CAP → GT.5 → label (`_branch_label` → LK.2) → `build_general_transaction_xlsx` (`R/export.py:101`), file `generaltransaction-<ts>.xlsx` |

WHERE dinamis (`_gt_where`, `R/service.py:116-122`):

```
actualdate >= $1::date AND actualdate < ($2::date + INTERVAL '1 day')
[ AND branch_code = $3 ]
```

```sql
-- GT.1 (finance/reports/service.py:133) jumlah transaksi (header)
SELECT count(DISTINCT transactionid) AS n FROM dwh.v_general_transaction WHERE <where>

-- GT.2 (finance/reports/service.py:137) jumlah item (baris) — juga guard export (service.py:221)
SELECT count(*) AS n FROM dwh.v_general_transaction WHERE <where>

-- GT.3 (finance/reports/service.py:144) header transaksi untuk halaman ini
-- LIMIT/OFFSET = $3,$4 (tanpa branch) atau $4,$5 (dengan branch)
SELECT transactionid, transactionno,
       to_char(min(transactiondate), 'YYYY-MM-DD') AS transactiondate,
       to_char(min(actualdate), 'YYYY-MM-DD')      AS actualdate,
       min(header_description)                     AS description,
       min(inputer)                                AS inputer
FROM dwh.v_general_transaction WHERE <where>
GROUP BY transactionid, transactionno
ORDER BY min(actualdate), transactionid
LIMIT $n OFFSET $n+1

-- GT.4 (finance/reports/service.py:161) item untuk header GT.3   [$1 = array transactionid halaman ini]
SELECT transactionid, refaccountno, refaccountname, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, item_description,
       budget_code, budget_item_description
FROM dwh.v_general_transaction
WHERE transactionid = ANY($1::int[])
ORDER BY transactionid

-- GT.5 (finance/reports/service.py:203) baris export (satu baris per item)
SELECT transactionid, transactionno,
       to_char(transactiondate, 'YYYY-MM-DD') AS transactiondate,
       to_char(actualdate, 'YYYY-MM-DD')      AS actualdate,
       header_description, inputer,
       refaccountno, refaccountname, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, item_description,
       budget_code, budget_item_description
FROM dwh.v_general_transaction WHERE <where>
ORDER BY actualdate, transactionid
LIMIT 50000
```

GT.4 dilewati bila halaman kosong (`if ids:`, `R/service.py:159`). **View DWH**: [`dwh.v_general_transaction`](#v-general-transaction). **Tabel sumber**: `transaction.transaction`, `transactionitem`, `budget`, `budgettransaction`, `budgetitem` (dua alias: item & induk).

**Catatan review**
- View menyaring `t.transactioncode = 'GT'` (hardcoded di view, bukan param user). **Tidak ada filter `authstatus`/`isposted`**: transaksi GT yang masih `'P'` (pending) ikut tampil — terkait temuan README finance #3 (dispatcher menulis `authstatus='P'`). ⚠
- ⚠ `LEFT JOIN` anggaran: item dengan >1 baris `budgettransaction` terduplikasi (diakui di komentar view); `GT.4` mengambil **tanpa** filter tanggal/cabang (aman karena `transactionid` dari GT.3), tetapi ikut menarik duplikat tsb. `item_total` (GT.2) pun menghitung duplikat.
- ⚠ GT.4 `ORDER BY transactionid` saja ⇒ urutan item dalam satu transaksi tidak deterministik.
- Filter tanggal memakai `actualdate` (tanggal efektif), bukan `transactiondate`; filter cabang `t.branchcode`.
- GT.1 + GT.2 + GT.3 = tiga scan view per halaman; `GROUP BY` seluruh rentang sebelum `LIMIT` ⇒ mahal pada rentang panjang ⚠.
- Beda dengan desain `docs/reference/history/2026-06-01-laporan-transaksi-umum-design.md`: desain menyebut default periode **bulan berjalan**; default parameter API di kode = **hari ini** (`R/router.py:162-163`) ⚠ (default FE belum diperiksa). Selebihnya selaras (grouped master-detail, cap 50.000 item, grain `transactionitem`).

---

<a id="cash-mutation"></a>
## Transaksi Kas/Bank Harian

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.daily_cash` (`MK:16`) |
| Route FE / view | `/finance/reports/daily-cash` (`W/routes.ts:416-420`) · `W/views/reports/ReportCashDailyView.vue` — `onMounted` = `loadBranches()` + `loadAccounts()` (`:151-154`); `pageSize` 25 (`:61`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/cash-mutation` (`B/:208-232`) · `…/export.xlsx` (`B/:235-255`) · `…/cash-mutation/branches` (`B/:181-187`) · lookup `…/cash-accounts` (`B/:190-205`) — `require_menu("finance.reports.daily_cash")` (`B/:14`) |
| Scope cabang | `_resolve_branch` lalu **wajib cabang konkret**: hasil `None` ⇒ `400 BRANCH_REQUIRED` (`B/:222-226, 247-250`) |
| Endpoint report-api | `GET /cash-mutation` (`R/router.py:211-223`) · `GET /cash-mutation/export.xlsx` (`R/router.py:226-252`) |
| Parameter → bind | `account` (wajib) → `$1`; `branch` (wajib, min 1) → `$2`; `begin` → `$3`; `end` → `$4`; `page`; `page_size` (default 50, 1..200; FE 25) |
| Paginasi / urutan | `ORDER BY actualdate, transactionitemid` (`R/service.py:272`); `LIMIT/OFFSET`; **running balance** dihitung di Python per halaman dari saldo awal + jumlah net baris sebelum offset (DC.3) |
| Export | DC.6 (hitung, guard CAP) → `cash_mutation_export`: DC.1 + DC.2 + DC.5 → label rekening DC.7 → `build_cash_mutation_xlsx` (`R/export.py:176`), file `cashdaily-<ts>.xlsx`. Running balance dihitung penuh dari saldo awal |

Klausa dinamis (`_cash_where`, `R/service.py:243-254`), bentuk akhir, `args = [account, branch, begin, end]`:

```
account_no = $1
AND account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)   -- _ACCOUNT_IN_BRANCH (:243-245)
AND actualdate >= $3::date AND actualdate < ($4::date + INTERVAL '1 day')
```

Ekspresi bersama: `_NET` = `CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END` (`R/service.py:256`).

```sql
-- DC.1 (finance/reports/service.py:260) saldo awal   [$1 = account, $2 = branch, $3 = begin]
SELECT COALESCE(SUM(CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END), 0)::float8 AS bal
FROM dwh.v_cash_mutation
WHERE account_no = $1
  AND account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)
  AND actualdate < $3::date

-- DC.2 (finance/reports/service.py:277) total debit/kredit & jumlah baris periode   [<clause> = klausa dinamis di atas; args $1..$4]
SELECT
  COALESCE(SUM(CASE WHEN mutationtype='D' THEN amount ELSE 0 END), 0)::float8 AS d,
  COALESCE(SUM(CASE WHEN mutationtype='C' THEN amount ELSE 0 END), 0)::float8 AS c,
  count(*) AS n
FROM dwh.v_cash_mutation WHERE <clause>

-- DC.3 (finance/reports/service.py:306) jumlah net baris SEBELUM offset (saldo awal halaman)   [$5 = offset]
SELECT COALESCE(SUM(net), 0)::float8 AS s FROM (
  SELECT CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END AS net
  FROM dwh.v_cash_mutation WHERE <clause>
  ORDER BY actualdate, transactionitemid LIMIT $5
) q

-- DC.4 (finance/reports/service.py:315) baris halaman   [$5 = page_size, $6 = offset]
SELECT to_char(actualdate, 'YYYY-MM-DD') AS actualdate, transactionno, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, reference_no, description, auth_status, inputer
FROM dwh.v_cash_mutation WHERE <clause>
ORDER BY actualdate, transactionitemid LIMIT $5 OFFSET $6

-- DC.5 (finance/reports/service.py:343) baris export (kolom & ORDER = DC.4, tanpa OFFSET)
SELECT to_char(actualdate, 'YYYY-MM-DD') AS actualdate, transactionno, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, reference_no, description, auth_status, inputer
FROM dwh.v_cash_mutation WHERE <clause>
ORDER BY actualdate, transactionitemid LIMIT 50000

-- DC.6 (finance/reports/service.py:360) hitung item (guard export)
SELECT count(*) AS n FROM dwh.v_cash_mutation WHERE <clause>

-- DC.7 (finance/reports/service.py:367) label rekening untuk header xlsx   [$1 = account, $2 = branch]
SELECT accountname FROM transaction.cashaccountall
WHERE accountno = $1 AND branchcode = $2
```

Pseudo-code python (`R/service.py:294-332`): `end_balance = begin_balance + total_debit − total_credit`; `start_balance = begin_balance + prefix(DC.3)`; per baris `balance += amount` bila `D`, `−= amount` bila `C`.

Lookup rekening: LK.3. **View DWH**: [`dwh.v_cash_mutation`](#v-cash-mutation); `transaction.cashaccountall` ([definisi](#v-cashaccountall)). **Tabel sumber**: `accounttransactionitem`, `transactionitem`, `transaction`, `financialaccount`, `cashaccount`.

**Catatan review**
- Scope cabang di report-api: rekening harus milik cabang yang diminta (`cashaccountall.branchcode`) — rekening cabang lain ⇒ saldo awal/total/baris kosong (komentar "H5", `R/service.py:240-242`). Baik; tetapi ⚠ bergantung pada BFF memaksa `branch` konkret (report-api sendiri menerima string bebas).
- Konvensi saldo: **D = +, C = −** untuk semua rekening (diasumsikan semua aset kas). Tanda tak bergantung `account_type`. Desain `…laporan-kas-harian-design.md`: mode satu rekening dulu, saldo awal = Σ(D−C) sebelum `begin` (asumsi inception 0; `dailybalancecash` kosong). ⚠
- ⚠ Tidak ada filter `authstatus`/`isposted`: kolom `auth_status` hanya ditampilkan; transaksi `'P'`/`'F'` ikut membentuk saldo awal & running balance (terkait temuan README #3 & #10 — transaksi yang "dihapus" hanya ditandai `authstatus='F'`).
- ⚠ DC.1 menjumlah **seluruh riwayat** sebelum `begin` (tanpa batas bawah) — bergantung indeks `accounttransactionitem(accountno)`; tidak ada `dailybalancecash` (komentar view).
- DC.3 mengulang scan `OFFSET` baris tiap halaman (O(offset)); paginasi dalam rentang besar makin lambat.
- ⚠ Filter cabang di sini memakai **cabang rekening** (`cashaccountall.branchcode`), sedangkan [Rekapitulasi](#cash-summary) & [Saldo Bulanan](#cash-monthly) memakai **cabang item transaksi** (`i.branchcode`): angka saldo rekening yang sama bisa berbeda antar laporan bila item posting lintas cabang.
- Rekening non-aktif tetap bisa dilaporkan (hanya dropdown LK.3 yang memfilter `status='A'`).
- `end_balance` = awal + D − C dihitung dari DC.1/DC.2 (bukan dari running balance baris terakhir); konsisten secara aritmetika.

---

<a id="cash-summary"></a>
## Rekapitulasi Kas/Bank

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.cash_summary` (`MK:17`) |
| Route FE / view | `/finance/reports/cash-summary` (`W/routes.ts:422-426`; judul rute "Rekapitulasi Transaksi Kas/Bank") · `W/views/reports/ReportCashSummaryView.vue` — `onMounted` = `loadBranches()` (`:121-123`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/cash-summary` (`B/:269-285`) · `…/export.xlsx` (`B/:288-304`) · `…/branches` (`B/:260-266`) — `require_menu("finance.reports.cash_summary")` (`B/:15`) |
| Scope cabang | `_resolve_branch` + wajib konkret (`B/:277-281, 296-300`) ⇒ `400 BRANCH_REQUIRED` |
| Endpoint report-api | `GET /cash-summary` (`R/router.py:257-266`) · `…/export.xlsx` (`R/router.py:269-286`) |
| Parameter → bind | `branch` (wajib) → `$1`; `begin` → `$2`; `end` → `$3` |
| Paginasi / urutan | Tanpa paginasi; `ORDER BY currency_code, account_no`; dikelompokkan per mata uang di Python + subtotal + grand total |
| Export | Memanggil `cash_summary` lagi (CS.1 yang sama) + LK.2 untuk label → `build_cash_summary_xlsx` (`R/export.py:240`), file `cashsummary-<ts>.xlsx` |

```sql
-- CS.1 (finance/reports/service.py:381) rekap per rekening   [$1 = branch, $2 = begin, $3 = end]
SELECT account_no, account_name, currency_code,
  SUM(CASE WHEN mutationtype='D' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS debit,
  SUM(CASE WHEN mutationtype='C' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS credit,
  SUM(CASE WHEN actualdate < $2::date
           THEN (CASE WHEN mutationtype='D' THEN amount ELSE -amount END)
           ELSE 0 END)::float8 AS begin_balance
FROM dwh.v_cash_summary_src
WHERE branch_code = $1 AND actualdate < ($3::date + INTERVAL '1 day')
GROUP BY account_no, account_name, currency_code
ORDER BY currency_code, account_no
```

Python (`R/service.py:397-435`): `total = debit − credit`; `end_balance = begin_balance + total`; subtotal per `currency_code`, grand total = jumlah semua (komentar: "semua IDR (rate=1); konversi multi-valuta menyusul").

**View DWH**: [`dwh.v_cash_summary_src`](#v-cash-summary-src). **Tabel sumber**: `accounttransactionitem`, `transactionitem`, `transaction`, `cashaccountall`.

**Catatan review**
- ⚠ Filter cabang `i.branchcode` (item transaksi), berbeda dengan [Kas Harian](#cash-mutation) (cabang rekening) — lihat catatan di sana.
- ⚠ Multi-valuta: `amount` dipakai mentah (bukan ekuivalen); grand total menjumlah semua mata uang seolah IDR.
- Rekening tanpa mutasi sama sekali (≤ `end`) tidak muncul; rekening dengan hanya mutasi sebelum `begin` muncul dengan debit/kredit 0.
- Tidak ada filter status rekening maupun `authstatus` (lihat catatan Kas Harian).
- Sama sekali tidak ada `LIMIT`; jumlah baris = jumlah rekening kas cabang (kecil), tetapi scan seluruh riwayat mutasi per cabang tiap panggilan ⚠.
- Selaras desain `…laporan-rekap-kas-design.md` (saldo awal = akumulasi mutasi sebelum `begin`; filter `i.branchcode` mengikuti legacy `fSummaryCash`; semua rekening IDR, 45 akun menurut desain ⚠ tidak diverifikasi).

---

<a id="cash-monthly"></a>
## Monitoring Saldo Bulanan

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.monthly_balance` (`MK:18`) |
| Route FE / view | `/finance/reports/monthly-balance` (`W/routes.ts:428-432`; judul "Monitoring Saldo Kas/Bank Bulanan") · `W/views/reports/ReportCashMonthlyView.vue` — `onMounted` = `loadBranches()` (`:77-79`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/cash-monthly` (`B/:318-333`) · `…/export.xlsx` (`B/:336-351`) · `…/branches` (`B/:309-315`) — `require_menu("finance.reports.monthly_balance")` (`B/:16`) |
| Scope cabang | `_resolve_branch` + wajib konkret (`B/:325-329, 343-347`) |
| Endpoint report-api | `GET /cash-monthly` (`R/router.py:291-299`) · `…/export.xlsx` (`R/router.py:302-318`) |
| Parameter → bind | `branch` (wajib) → `$1`; `year` (int, 2000..2100, default tahun ini) → 12 tanggal akhir bulan kalender `$2…$13` |
| Paginasi / urutan | Tanpa paginasi; `ORDER BY account_type, account_no`; dikelompokkan per `account_type` (`A`=BANK, `R`=KAS CABANG, `P`=PETTY CASH, lainnya "LAINNYA", `R/service.py:444`) dengan total per bulan |
| Export | Memanggil `cash_monthly` lagi (MB.1) + LK.2 → `build_cash_monthly_xlsx` (`R/export.py:302`), file `cashmonthly-<ts>.xlsx` |

SQL dirakit f-string (`R/service.py:452-466`) dari 12 kolom `balance_1..12`; bentuk akhir:

```sql
-- MB.1 (finance/reports/service.py:458)
-- $1 = branch; $2..$13 = akhir bulan Jan..Des tahun `year` (date); month_ends dari calendar.monthrange (service.py:452)
SELECT account_no, account_name, account_type,
  SUM(CASE WHEN actualdate <= $2::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_1,
  SUM(CASE WHEN actualdate <= $3::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_2,
  SUM(CASE WHEN actualdate <= $4::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_3,
  SUM(CASE WHEN actualdate <= $5::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_4,
  SUM(CASE WHEN actualdate <= $6::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_5,
  SUM(CASE WHEN actualdate <= $7::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_6,
  SUM(CASE WHEN actualdate <= $8::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_7,
  SUM(CASE WHEN actualdate <= $9::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_8,
  SUM(CASE WHEN actualdate <= $10::date THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_9,
  SUM(CASE WHEN actualdate <= $11::date THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_10,
  SUM(CASE WHEN actualdate <= $12::date THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_11,
  SUM(CASE WHEN actualdate <= $13::date THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_12
FROM dwh.v_cash_summary_src
WHERE branch_code = $1 AND actualdate <= $13::date
GROUP BY account_no, account_name, account_type
ORDER BY account_type, account_no
```

(Pada kode, satu kolom ditulis `SUM(CASE WHEN actualdate <= ${i+2}::date THEN {net} ELSE 0 END)::float8 AS balance_{i+1}` dengan `{net} = CASE WHEN mutationtype='D' THEN amount ELSE -amount END` — bentuk di atas adalah ekspansi 12 kolomnya.)

**View DWH**: [`dwh.v_cash_summary_src`](#v-cash-summary-src). **Tabel sumber**: sama dengan Rekapitulasi.

**Catatan review**
- Saldo tiap bulan = kumulatif dari awal waktu s.d. akhir bulan (bukan hanya bulan itu); tahun masa depan menampilkan saldo terakhir yang terbawa.
- ⚠ Mengikuti cabang item (`i.branchcode`) seperti Rekapitulasi, bukan cabang rekening.
- ⚠ Kolom bulan disimpan sebagai `balance_1..12`; `year` di BFF tanpa batas (`B/:322`), validasi `2000..2100` hanya di report-api — di luar rentang ⇒ 422 bentuk FastAPI (bukan envelope `error`).
- Satu scan view per panggilan, 12 agregat paralel dalam satu pass — efisien; tak ada `LIMIT`.
- Tidak ada filter status rekening/`authstatus`.
- Akhir bulan = tanggal kalender terakhir; desain `…laporan-saldo-kas-bulanan-design.md` mengakui legacy memakai `accountingday` fiskal (disederhanakan — caveat yang sama berlaku di kode).

---

<a id="trial-balance"></a>
## Trial Balance

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.trial_balance` (`MK:19`) |
| Route FE / view | `/finance/reports/trial-balance` (`W/routes.ts:434-438`) · `W/views/reports/ReportTrialBalanceView.vue` — `onMounted` = `loadBranches()` (`:103-105`); opsi "Konsolidasi (Semua Cabang)" hanya bila `auth.user.branch_access==='all'` (`:34, 119`); export `disabled` bila belum ada data (`:134`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/trial-balance` (`B/:374-388`) · `…/export.xlsx` (`B/:391-405`) · `…/branches` (`B/:365-371`) — `require_menu("finance.reports.trial_balance")` (`B/:17`) |
| Scope cabang | `_resolve_branch` (`B/:382, 399`); `None` ⇒ **konsolidasi** (hanya user `all`) |
| Endpoint report-api | `GET /trial-balance` (`R/router.py:329-341`) · `…/export.xlsx` (`R/router.py:344-368`); `branch` kosong / `ALL` ⇒ `None` (`_tb_branch`, `R/router.py:325-326`) |
| Parameter → bind | `begin`, `end` (wajib). Bind: `$1 = open_db_at`, `$2 = close_db_at`, `$3 = begin`, [`$4 = L`, `$5 = end` bila `end > L`], `branch` = `$6` (dengan jurnal) atau `$4` (tanpa jurnal) (`R/service.py:690-694`) |
| Validasi | `begin > end` ⇒ `ReportValidationError` ⇒ 422 `INVALID_PARAM` (`R/service.py:681-682`) |
| Paginasi / urutan | Tanpa paginasi; SQL `ORDER BY i.branch_code, a.account_code`; Python mengelompokkan per `account_type` (urut A, L, E, I, X — `R/service.py:592, 747`) + subtotal + grand total |
| Export | Memanggil `trial_balance` lagi (alur & SQL identik) + LK.2 → `build_trial_balance_xlsx` (`R/export.py:364`), file `trialbalance-<ts>.xlsx`; label `KONSOLIDASI` bila `None` |

Alur (`R/service.py:674-756`):

```python
def trial_balance(branch, begin, end):
    tolak(422) bila begin > end
    L  = sql("H.1/H.2")                       # last_closed_date — lihat #helper-saldo
    sp = split_range(begin, end, L)
    with_journal = sp.close_journal is not None          # end > L
    args = [sp.open_db_at, sp.close_db_at, begin] + ([sp.last_closed, end] if with_journal else []) + ([branch] if branch else [])
    rows = sql("TB.1" if with_journal else "TB.1b", *args)
    for r in rows:                                       # tambah porsi jurnal ke porsi dailybalance
        debit   = r.debit   + (r.j_debit   if with_journal else 0)
        credit  = r.credit  + (r.j_credit  if with_journal else 0)
        closing = r.closing_balance + (r.j_balance if with_journal else 0)
        opening = r.opening_balance + (r.j_open    if with_journal else 0)
        # konsolidasi (branch None): kunci = account_code (cabang digabung); else (account_code, branch_code)
    group by account_type → subtotal + grand
```

```sql
-- TB.1 (finance/reports/service.py:632) per (akun, cabang) — varian DENGAN jurnal (end > L)
-- $1 = min(begin-1, L), $2 = min(end, L), $3 = begin, $4 = L, $5 = end, [$6 = branch]
-- ‹H.3› = _journal_delta_sql('4','5', ekuiv=False) → lihat #helper-saldo (lo=$4, hi=$5, tanpa nilai_kurs)
WITH inst AS (
    SELECT ai.accountinstance_id, ai.account_code, ai.branch_code
    FROM transaction.accountinstance ai
    WHERE 1=1 [AND ai.branch_code = $6]
),
bal_begin AS (
    SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative
    FROM transaction.dailybalance d
    WHERE d.datevalue <= $1::date
    ORDER BY d.accountinstance_id, d.datevalue DESC
),
bal_end AS (
    SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative
    FROM transaction.dailybalance d
    WHERE d.datevalue <= $2::date
    ORDER BY d.accountinstance_id, d.datevalue DESC
),
mut AS (
    SELECT accountinstance_id, SUM(debit) AS debit, SUM(credit) AS credit
    FROM transaction.dailybalance
    WHERE datevalue >= $3::date AND datevalue <= $2::date
    GROUP BY accountinstance_id
),
journ AS (
    SELECT accountinstance_id,
           SUM(CASE WHEN journal_date >= $3::date THEN amount_debit  ELSE 0 END) AS debit,
           SUM(CASE WHEN journal_date >= $3::date THEN amount_credit ELSE 0 END) AS credit,
           SUM(CASE WHEN journal_date < $3::date THEN bal ELSE 0 END) AS open_balance,
           SUM(bal) AS balance
    FROM ( ‹H.3 lo=$4 hi=$5› ) u
    GROUP BY accountinstance_id
)
SELECT a.account_code, a.account_name, a.account_type, i.branch_code,
       SUM(COALESCE(bb.balancecumulative, 0))::float8 AS opening_balance,
       SUM(COALESCE(be.balancecumulative, 0))::float8 AS closing_balance,
       SUM(COALESCE(m.debit, 0))::float8  AS debit,
       SUM(COALESCE(m.credit, 0))::float8 AS credit,
       SUM(COALESCE(jn.debit, 0))::float8   AS j_debit,
       SUM(COALESCE(jn.credit, 0))::float8  AS j_credit,
       SUM(COALESCE(jn.open_balance, 0))::float8 AS j_open,
       SUM(COALESCE(jn.balance, 0))::float8 AS j_balance
FROM inst i
JOIN transaction.account a ON a.account_code = i.account_code
LEFT JOIN bal_begin bb ON bb.accountinstance_id = i.accountinstance_id
LEFT JOIN bal_end be   ON be.accountinstance_id = i.accountinstance_id
LEFT JOIN mut m        ON m.accountinstance_id = i.accountinstance_id
LEFT JOIN journ jn ON jn.accountinstance_id = i.accountinstance_id
WHERE a.is_detail = 'T' AND a.account_type IN ('A','L','E','I','X')
GROUP BY a.account_code, a.account_name, a.account_type, i.branch_code
ORDER BY i.branch_code, a.account_code
```

```sql
-- TB.1b (finance/reports/service.py:632, with_journal = False) — varian TANPA jurnal (end <= L)
-- $1 = min(begin-1, L), $2 = end, $3 = begin, [$4 = branch]. CTE bal_begin / bal_end / mut / inst SAMA dengan TB.1;
-- CTE `journ` dan `LEFT JOIN journ` DIHILANGKAN; kolom jurnal diganti konstanta:
SELECT a.account_code, a.account_name, a.account_type, i.branch_code,
       SUM(COALESCE(bb.balancecumulative, 0))::float8 AS opening_balance,
       SUM(COALESCE(be.balancecumulative, 0))::float8 AS closing_balance,
       SUM(COALESCE(m.debit, 0))::float8  AS debit,
       SUM(COALESCE(m.credit, 0))::float8 AS credit,
       0::float8 AS j_debit, 0::float8 AS j_credit, 0::float8 AS j_open, 0::float8 AS j_balance
FROM inst i
JOIN transaction.account a ON a.account_code = i.account_code
LEFT JOIN bal_begin bb ON bb.accountinstance_id = i.accountinstance_id
LEFT JOIN bal_end be   ON be.accountinstance_id = i.accountinstance_id
LEFT JOIN mut m        ON m.accountinstance_id = i.accountinstance_id
WHERE a.is_detail = 'T' AND a.account_type IN ('A','L','E','I','X')
GROUP BY a.account_code, a.account_name, a.account_type, i.branch_code
ORDER BY i.branch_code, a.account_code
```

Bagian cabang: `{branch_clause}` = `AND ai.branch_code = $<n>` dengan `n = 6` (dengan jurnal) / `4` (tanpa) (`R/service.py:604-605`), disisipkan hanya bila `branch` ada.

**Helper**: H.1/H.2 + H.3 ([#helper-saldo](#helper-saldo)). **Tabel sumber**: `transaction.accountinstance`, `account`, `dailybalance`, `journal`, `journalitem`.

**Catatan review**
- **Pembulatan/tanda saldo**: `balancecumulative` (dailybalance) dan `bal` jurnal sudah **bertanda** (`balance_sign`, H.3); `debit`/`credit` adalah jumlah mentah. Maka `closing ≠ opening + debit − credit` untuk akun bernormal kredit (L/E/I) — bukan bug, konvensi legacy, tetapi pembaca laporan perlu tahu. ⚠ verifikasi tanda terhadap output legacy `GetTrialBalancePerCabang.py` (acuan, `R/service.py:578`).
- ⚠ **Query berat**: `bal_begin` / `bal_end` memakai `DISTINCT ON` atas **seluruh** `dailybalance` (`datevalue <= …`) tanpa filter instance/cabang di dalam CTE; filter cabang baru dipakai saat join `inst` ⇒ sort/scan penuh `dailybalance` per panggilan (dua kali). Perlu `EXPLAIN`; indeks `(accountinstance_id, datevalue DESC)` diasumsikan ⚠.
- Filter cabang hanya pada `accountinstance.branch_code` (bind, aman); jurnal masuk lewat `inst`, sehingga konsisten.
- Konsolidasi (`branch=None`): baris per `(akun, cabang)` digabung di Python berdasarkan `account_code` (`R/service.py:701`). Tidak ada eliminasi antar-cabang.
- Hanya akun detail (`is_detail='T'`) bertipe A/L/E/I/X; akun tanpa `accountinstance` tidak muncul.
- ⚠ Cermin CPA di H.3 menyalin `amount_debit/credit` ke akun lawan tanpa menukar sisi ⇒ `debit`/`credit` kolom jurnal pada TB bisa tidak seimbang secara global (lihat catatan helper).
- Berbeda dengan desain `docs/reference/history/2026-06-01-trial-balance-neraca-design.md`: desain menambah jurnal bila `end ≥ today` dan memakai view `dwh.v_daily_balance`; kode kini memakai batas **Tutup Buku `L`** (H.1/H.2) dan membaca `transaction.dailybalance` langsung (view `v_daily_balance` **tidak** dipakai grup ini). Catatan desain "dailybalance terisi s/d 2025-12-31" sudah tidak berlaku sebagai pemisah.
- Tidak ada risiko injeksi: fragmen f-string hanya nomor placeholder.

---

<a id="balance-sheet"></a>
## Neraca

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.balance_sheet` (`MK:20`) |
| Route FE / view | `/finance/reports/balance-sheet` (`W/routes.ts:440-444`) · `W/views/reports/ReportBalanceSheetView.vue` — `onMounted` = `loadBranches()` (`:137-139`); `watch([tanggal, jenisperiode, level, branch])` mengosongkan data (`:134`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/balance-sheet` (`B/:428-443`) · `…/export.xlsx` (`B/:446-462`) · `…/branches` (`B/:419-425`) — `require_menu("finance.reports.balance_sheet")` (`B/:18`) |
| Scope cabang | `_resolve_branch` (`B/:437, 455`); `None` = konsolidasi |
| Endpoint report-api | `GET /balance-sheet` (`R/router.py:374-387`) · `…/export.xlsx` (`R/router.py:390-415`) |
| Parameter → bind | `date` (wajib; di kode Python `tanggal`) → `t`; `period_type` (`T`=Tahunan default, selain itu Bulanan) → `prev`; `level` (0 = semua → `99`) → `$3`; `branch` → `$7`. Bind: `$1 = min(t, L)`, `$2 = min(prev, L)`, `$3 = maxlevel`, `$4 = L`, `$5 = t`, `$6 = prev`, [`$7 = branch`] (`R/service.py:829, 843-846`) |
| Validasi | `t > hari ini` ⇒ 422 `INVALID_PARAM` (`R/service.py:819-820`) |
| Paginasi / urutan | Tanpa paginasi; `ORDER BY ac.account_code`; Python memisah `aktiva` (tipe `A`) dan `pasiva` (`L`,`E`); total hanya dari akun `account_level = 0` |
| Export | Memanggil `balance_sheet` lagi (BS.1 identik) + LK.2 → `build_balance_sheet_xlsx` (`R/export.py:428`), file `balance_sheet-<ts>.xlsx`; label `KONSOLIDASI` bila `None` |

`prev` = akhir periode sebelumnya: `T` ⇒ 31 Des tahun lalu; `B` ⇒ akhir bulan lalu (`_prev_period_end`, `R/service.py:768-774`).

```sql
-- BS.1 (finance/reports/service.py:831) — dua CTE gaya sama: 'now' (tanggal) & 'prev' (pembanding)
-- $1 = min(t,L), $2 = min(prev,L), $3 = maxlevel, $4 = L, $5 = t, $6 = prev, [$7 = branch]
-- CTE dibangkitkan _neraca_balance_cte(label, db_param, last_param, hi_param, branch_param) (service.py:777-812):
--   now : label='now',  db_param=1, last_param=4, hi_param=5
--   prev: label='prev', db_param=2, last_param=4, hi_param=6
-- ‹H.3 lo=$4 hi=$5› untuk now ; ‹H.3 lo=$4 hi=$6› untuk prev (tanpa nilai_kurs)
WITH
maxd_now AS (
    SELECT accountinstance_id, MAX(datevalue) AS maxdate
    FROM transaction.dailybalance
    WHERE datevalue <= $1::date
    GROUP BY accountinstance_id
),
cum_now AS (
    SELECT d1.accountinstance_id, d1.balancecumulative AS balance
    FROM transaction.dailybalance d1
    JOIN maxd_now d2 ON d2.accountinstance_id = d1.accountinstance_id
                    AND d1.datevalue = d2.maxdate
),
jd_now AS (
    SELECT accountinstance_id, SUM(bal) AS balance
    FROM ( ‹H.3 lo=$4 hi=$5› ) u
    GROUP BY accountinstance_id
),
bal_now AS (
    SELECT h.fl_parentaccountcode AS account_code,
           SUM(COALESCE(c.balance, 0) + COALESCE(jd.balance, 0)) AS balance
    FROM transaction.accounthierarchy h
    JOIN transaction.accountinstance ai ON h.fl_childaccountcode = ai.account_code
    LEFT JOIN cum_now c ON c.accountinstance_id = ai.accountinstance_id
    LEFT JOIN jd_now jd ON jd.accountinstance_id = ai.accountinstance_id
    WHERE 1=1 [AND ai.branch_code = $7]
    GROUP BY h.fl_parentaccountcode
),
maxd_prev AS ( … sama dengan maxd_now, `datevalue <= $2::date` … ),
cum_prev  AS ( … sama dengan cum_now, join maxd_prev … ),
jd_prev   AS ( … ‹H.3 lo=$4 hi=$6› … ),
bal_prev  AS ( … sama dengan bal_now, join cum_prev/jd_prev … )
SELECT ac.account_code, ac.account_name, ac.account_level, ac.account_type,
       COALESCE(b.balance, 0)::float8  AS balance,
       COALESCE(bp.balance, 0)::float8 AS balance_prev
FROM transaction.account ac
LEFT JOIN bal_now b   ON b.account_code = ac.account_code
LEFT JOIN bal_prev bp ON bp.account_code = ac.account_code
WHERE ac.account_type IN ('A','L','E') AND ac.account_level < $3
ORDER BY ac.account_code
```

Pseudo-code hasil (`R/service.py:848-885`): akun `A` ⇒ `aktiva`; `L`/`E` ⇒ `pasiva`; `total_*` dijumlah hanya bila `account_level == 0`; `selisih = total_aktiva − total_pasiva`; `status_balance = "BALANCE"` bila `|selisih| < 0.01` else `"TIDAK BALANCE"`.

**Helper**: [#helper-saldo](#helper-saldo). **Tabel sumber**: `transaction.account`, `accountinstance`, `accounthierarchy`, `dailybalance`, `journal`, `journalitem`.

**Catatan review**
- Saldo tiap akun induk = roll-up `accounthierarchy` (parent → semua child) atas saldo `accountinstance`; akun detail ikut dihitung sebagai parent dirinya sendiri **bila** `accounthierarchy` memuat baris self ⚠ verifikasi data.
- ⚠ Hanya akun A/L/E: laba/rugi berjalan (tipe `I`/`X`) **tidak** ikut. Bila `dailybalance` mengakumulasi surplus ke akun ekuitas saat Tutup Buku, selisih bisa muncul pada tanggal di tengah tahun (`TIDAK BALANCE`). Tidak diverifikasi.
- ⚠ `cum_*` menggabung `dailybalance` pada `datevalue = maxdate`; jika ada >1 baris per (instance, tanggal) ⇒ ganda (Trial Balance memakai `DISTINCT ON`, Neraca tidak).
- ⚠ `bal_now`/`bal_prev` men-scan **seluruh** `dailybalance` & `accounthierarchy` tanpa filter cabang di CTE (filter cabang di `bal_*`); dua kali per panggilan.
- Perbandingan `prev` memakai `min(prev, L)` + jurnal `(L, prev]` — bila `prev ≤ L` bagian jurnal kosong (benar).
- `tanggal > hari ini` ditolak, tetapi `tanggal` di masa depan dekat `today` yang belum ditutup membaca jurnal langsung (belum final).
- Tanda saldo: sama dengan Trial Balance (sudah bertanda `balance_sign`); pembulatan float di Python, ambang 0,01.

---

<a id="cash-flow"></a>
## Arus Kas

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.cash_flow` (`MK:21`) |
| Route FE / view | `/finance/reports/cash-flow` (`W/routes.ts:446-450`) · `W/views/reports/ReportCashFlowView.vue` — `onMounted` = `loadBranches()` (`:119-121`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/cash-flow` (`B/:484-496`) · `…/export.xlsx` (`B/:499-513`) · `…/branches` (`B/:475-481`) — `require_menu("finance.reports.cash_flow")` (`B/:19`) |
| Scope cabang | `_resolve_branch` (`B/:492, 507`); `None` = konsolidasi |
| Endpoint report-api | `GET /cash-flow` (`R/router.py:421-433`) · `…/export.xlsx` (`R/router.py:436-460`) |
| Parameter → bind | `begin`, `end` (wajib); `branch` opsional. CF.1: `$1 = begin`, `$2 = end`, `$3 = 'AK_MUT'`, [`$4 = branch`]. CF.2: `$1 = min(begin−1, L)`, `$2 = 'AK_BAL'`, `$3 = L`, `$4 = begin−1`, [`$5 = branch`] |
| Validasi | `begin > end` ⇒ 422 |
| Paginasi / urutan | Tanpa paginasi; layout 3 seksi tetap (Operasi, Investasi, Pendanaan) dari kode Python (`R/service.py:989-1035`) |
| Export | Memanggil `cash_flow` lagi + LK.2 → `build_cash_flow_xlsx` (`R/export.py:496`), file `cash_flow-<ts>.xlsx` |

Alur (`R/service.py:965-1045`):

```python
def cash_flow(branch, begin, end):
    tolak(422) bila begin > end
    mut   = sql("CF.1", begin, end, 'AK_MUT', branch)                    # {item: {net, debit, credit}}
    L     = sql("H.1/H.2")
    opening_d = sql("CF.2", branch, at=begin-1, 'AK_BAL', L)             # {item: saldo}
    opening   = sum(opening_d.values())                                  # = Saldo Awal Kas (item KasBalance)
    # baris laporan = fungsi dari item (tabel di bawah); kenaikan_bersih = Σ subtotal 3 seksi
    closing = opening + kenaikan_bersih
```

```sql
-- CF.1 (finance/reports/service.py:906) mutasi per item    [$1 = begin, $2 = end, $3 = group_code ('AK_MUT'), [$4 = branch]]
-- {branch_clause} = AND ai.branch_code = $4  (hanya bila branch ada)
SELECT v.item_code,
    SUM(CASE WHEN v.account_type IN ('A','X')
             THEN (ji.amount_debit - ji.amount_credit) * ji.nilai_kurs
             ELSE (ji.amount_credit - ji.amount_debit) * ji.nilai_kurs END)::float8 AS net,
    SUM(ji.amount_debit  * ji.nilai_kurs)::float8 AS debit,
    SUM(ji.amount_credit * ji.nilai_kurs)::float8 AS credit
FROM dwh.v_aruskas_item_account v
JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
JOIN transaction.journalitem ji     ON ji.accountinstance_id = ai.accountinstance_id
JOIN transaction.journal j           ON j.journal_no = ji.fl_journal
WHERE v.group_code = $3
  AND j.journal_date >= $1::date
  AND j.journal_date < ($2::date + INTERVAL '1 day')
  [AND ai.branch_code = $4]
GROUP BY v.item_code

-- CF.2 (finance/reports/service.py:939) saldo ekuivalen per item pada tanggal `at`
-- $1 = min(at, L), $2 = group_code ('AK_BAL'), $3 = L, $4 = at, [$5 = branch]
-- ‹H.3 lo=$3 hi=$4, ekuiv=True› → amount × ji.nilai_kurs
WITH cum AS (
    SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative_ekuiv AS bal
    FROM transaction.dailybalance d
    WHERE d.datevalue <= $1::date
    ORDER BY d.accountinstance_id, d.datevalue DESC
),
jd AS (
    SELECT accountinstance_id, SUM(bal) AS bal
    FROM ( ‹H.3 lo=$3 hi=$4 ekuiv› ) u
    GROUP BY accountinstance_id
)
SELECT v.item_code,
       COALESCE(SUM(COALESCE(c.bal, 0) + COALESCE(jd.bal, 0)), 0)::float8 AS bal
FROM dwh.v_aruskas_item_account v
JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
LEFT JOIN cum c ON c.accountinstance_id = ai.accountinstance_id
LEFT JOIN jd ON jd.accountinstance_id = ai.accountinstance_id
WHERE v.group_code = $2 [AND ai.branch_code = $5]
GROUP BY v.item_code
```

### Pemetaan config → baris laporan (`R/service.py:989-1026`)

`mb(x)` = `net` item `x` (CF.1), `td(x)` / `tc(x)` = `debit` / `credit`. Kode item = `lower(itemcode)` ([konfigurasi](#konfigurasi-balancesum)).

| Seksi | Baris laporan | Rumus (item AK_MUT) | Status item di seed |
|---|---|---|---|
| Operasi | Penerimaan Zakat | `mb(opscollectionzakat)` | ⚠ tak ada (seed `OpsPenerimaanZakat`) |
| Operasi | Penerimaan Infaq/Shadaqah | `mb(opscollectioninfaq)` | ⚠ tak ada |
| Operasi | Penerimaan Bagian Amil | `mb(opscollectionamil)` | ⚠ tak ada |
| Operasi | Penyaluran Zakat | `−mb(opsdistributionzakat)` | ⚠ tak ada |
| Operasi | Penyaluran Infaq/Shadaqah | `−(mb(opsdistributioninfaq) − mb(opsdepresiasikelolaaninfaq))` | ⚠ item 1 tak ada; item 2 ada (49) |
| Operasi | Penggunaan Dana Amil | `−(mb(opsdistributionamil) − mb(opsdepresiasiassetamil))` | ⚠ item 1 tak ada; item 2 ada (51) |
| Investasi | Pembelian Aset Tetap / Kelolaan | `−td(invassettetap)` / `−td(invassetkelolaan)` | ada (52, 53) |
| Investasi | Pelepasan Aset Tetap / Kelolaan | `+tc(invassettetap)` / `+tc(invassetkelolaan)` | ada |
| Pendanaan | Piutang Bergulir (Qardh) | `−mb(piutangbergulir)` | ada (55) |
| Pendanaan | Piutang Penyaluran | `−mb(piutangdistribution)` | ⚠ tak ada (seed `PiutangPenyaluran`) |
| Pendanaan | Persediaan, Barang Berharga, Uang Muka, Biaya Dibayar Dimuka | `−mb(persediaan / barangberharga / uangmuka / biayadibayardimuka)` | ada (57-60) |
| Pendanaan | Piutang Talangan Dana Zakat/Infaq/Amil | `−mb(piutangtalangandana{zakat,infaq,amil})` | ada (61-63) |
| Pendanaan | Hutang Pihak Ketiga, Biaya Masih Harus Dibayar, Titipan Dana, Dana Non Halal, Hutang Pajak | `+mb(hutangpihakketiga / biayayangmasihharusdibayar / titipandana / dananonhalal / hutangpajak)` | ada (64-68) |
| Pendanaan | Hutang Talangan Dana Zakat/Infaq/Amil | `+mb(hutangtalangandana{zakat,infaq,amil})` | ada (70-72) |
| Pendanaan | Kewajiban Imbalan Pasca Kerja | `+mb(kewajibanimbalanpascakerja)` | ada (73) |
| Pendanaan | Liabilitas Lainnya | `+mb(liabilitasjangkapendeklainnya) + mb(liabilitasjangkapanjanglainnya)` | ada (69, 74) |
| (ringkasan) | Kenaikan Bersih Kas | Σ subtotal Operasi + Investasi + Pendanaan | – |
| (ringkasan) | Saldo Kas Awal / Akhir | `opening = Σ CF.2('AK_BAL')` (`KasBalance` → akun 110100); `closing = opening + kenaikan` | ada (43) |

**View DWH**: [`dwh.v_aruskas_item_account`](#v-aruskas-item-account). **Helper**: [#helper-saldo](#helper-saldo). **Tabel sumber**: `balancesumitem`, `balancesumitemmember`, `accounthierarchy`, `account`, `accountinstance`, `journalitem`, `journal`, `dailybalance`.

**Catatan review**
- ⚠⚠ **Kode item tidak cocok dengan seed** (tabel di [Konfigurasi](#konfigurasi-balancesum)): 6 baris Operasi + "Piutang Penyaluran" akan **0** bila DB = seed. Harus dicek ke DB sebelum laporan dipakai audit.
- ⚠ `kenaikan_bersih` **tidak direkonsiliasi** dengan saldo kas akhir sebenarnya (CF.2 pada `end`); `closing_balance` hanyalah `opening + Σ mutasi`. Selisih (mis. akibat item yang hilang di atas) tidak terdeteksi.
- ⚠ CF.1 membaca `journalitem` langsung **tanpa** cermin CPA (berbeda dari CF.2 yang memakai H.3 + CPA), dan tanpa pemisahan Tutup Buku (selalu dari jurnal) — benar selama jurnal tidak dihapus setelah Tutup Buku.
- ⚠ Item bukan-kas (mis. akun piutang A) bertanda `debit−kredit` ⇒ kenaikan aset ⇒ negatif; liabilitas `kredit−debit` ⇒ positif (rumus arus kas tidak langsung). Tanda mengikuti `v.account_type` akun anak.
- ⚠ Tidak ada `DISTINCT` pada view → item dengan member tumpang-tindih dihitung ganda (lihat Konfigurasi).
- Cabang: filter `ai.branch_code` (bind). Konsolidasi menjumlah semua cabang tanpa eliminasi.
- Zakat vs wakaf: config **portal-spesifik** (`SEED` wakaf: 6 item, COA beda); kode Python mengunci label Zakat (`Penerimaan Zakat`, dst.). Pada wakaf item hilang ⇒ 0.

---

<a id="general-ledger"></a>
## Buku Besar

> **Diperbarui 2026-12-23 (#35, branch `fix/gl-correctness`)** — basis saldo disamakan dengan Trial Balance;
> diverifikasi ke `mziss_laz_dev` (lihat *Rekonsiliasi* di bawah). UX ringkasan→detail, paging, dan export
> tanpa cap ditangani #52.

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.general_ledger` (`MK:22`) |
| Route FE / view | `/finance/reports/general-ledger` (`W/routes.ts:452-456`) · `W/views/reports/ReportGeneralLedgerView.vue` — `onMounted` = `loadBranches()` + `loadAccounts()` (`:122-125`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/general-ledger` (`B/:551-566`) · `…/export.xlsx` (`B/:569-585`) · `…/branches` (`B/:528-534`) · lookup `…/accounts` (`B/:537-548`) — `require_menu("finance.reports.general_ledger")` (`B/:20`) |
| Scope cabang | `_resolve_branch` (`B/:560, 578`); `None` = semua cabang |
| Endpoint report-api | `GET /general-ledger` (`R/router.py:474-487`) · `…/export.xlsx` (`R/router.py:490-515`) · lookup `GET /general-ledger/accounts` (`R/router.py:466-471`) |
| Parameter → bind | `begin`, `end` (wajib); `branch`, `account` (kode akun detail, opsional). GL.1: `$1 = min(begin−1, L)`, `$2 = L+1` bila `begin−1 > L` selain itu `begin`, `$3 = begin`, `$4 = end`, [`$5 = branch`], [`$n = account`]. GL.2: `$1 = begin`, `$2 = end`, [branch], [account] |
| Validasi | `_gl_parse_dates` (`R/service.py:1080`): tanggal bukan ISO valid **atau** `begin > end` ⇒ `ReportValidationError` ⇒ 422 `INVALID_PARAM` (sebelumnya tanggal invalid ⇒ 500) |
| Paginasi / urutan | Tanpa paginasi; akun urut `account_code`; baris `ORDER BY account_code, CAST(journal_date AS DATE), transactionno, journal_no, journalitem_no, is_mirror`; **`LIMIT CAP + 1`** pada baris saja (preview) ⇒ `capped=true`. Total & saldo **tidak** terpengaruh cap |
| Export | Memanggil `general_ledger` lagi (alur identik; baris tetap dibatasi CAP — diganti #52) + LK.2 → `build_general_ledger_xlsx` (`R/export.py:553`), file `bukubesar-<ts>.xlsx` |

### Basis saldo (keputusan #35)

| Aspek | Keputusan | Rujukan |
|---|---|---|
| Unit agregasi | `accountinstance` (cabang = `ai.branch_code`, akun = `ai.account_code`) — sama dengan Trial Balance | `R/service.py:1093` (`_gl_inst_cte`) |
| Cermin CPA | Baris jurnal milik instance yang `fl_cpa_accountinstance`-nya = instance dalam scope **ikut** tampil di akun target (debit/kredit disalin apa adanya). Di data: akun I/X → akun Dana E (`310101`…`310301`) | legacy `fGeneralLedger_data.py:190-213` (`q.journal_cpa_accountcode = ac.account_code`); TB legacy `GetTrialBalancePerCabang.py:258-266` |
| CPA tingkat instance vs akun | Memakai `accountinstance.fl_cpa_accountinstance` (seperti TB/dailybalance), bukan `account.fl_cpa_accountcode` (legacy GL). Beda hanya `410301` (CPA akun kosong, CPA instance → `310101`, 5 instance) | `SELECT … FROM accountinstance ai1 JOIN account a USING (account_code) JOIN accountinstance ai2 ON ai2.accountinstance_id = ai1.fl_cpa_accountinstance WHERE ai2.account_code <> a.fl_cpa_accountcode` (5 baris, `fl_cpa_accountcode` kosong) |
| Ekuiv vs non-ekuiv | **Ekuivalen** (`balancecumulative_ekuiv`, `amount × nilai_kurs`) seperti legacy GL; = Trial Balance (non-ekuiv) selama `nilai_kurs = 1` — terverifikasi: 0 baris `nilai_kurs ≠ 1` (2026) dan 0 baris `balancecumulative ≠ balancecumulative_ekuiv` (dailybalance ≥ 2025) | legacy `fGeneralLedger_data.py:131, 159-160` |
| Saldo normal | `net = debit − kredit` untuk A/X, selain itu `kredit − debit`; `closing = opening + net` | legacy `fGeneralLedger_data.py:244-251`, `S_InfoLedger.py:445-451` |
| Saldo awal | cum `balancecumulative_ekuiv` dailybalance terakhir `<= min(begin−1, L)` + net jurnal (L+1 .. begin−1) (langsung + cermin) | [#helper-saldo](#helper-saldo) |
| Mutasi | Selalu dari jurnal (langsung + cermin) `[begin, end]` — sama dengan baris yang ditampilkan, sehingga `Σ baris = total` bila tidak terpotong | legacy `fGeneralLedger_data.py:173-216` |
| Akun tanpa mutasi | Tampil (`rows = []`) bila saldo awal ≠ 0; disembunyikan dengan `include_idle=False` (`gl_account_balances`). Akun saldo 0 tanpa mutasi dilewati (legacy menampilkan "TIDAK ADA TRANSAKSI" — deviasi sengaja) | `R/service.py:1202` |

```sql
-- GL.1 (finance/reports/service.py:1142 _gl_balances_sql) agregat per akun — dipakai gl_account_balances() & general_ledger()
-- $1 = min(begin-1, L), $2 = awal baca jurnal, $3 = begin, $4 = end, [$5 = branch], [$n = account]
WITH inst AS (
    SELECT ai.accountinstance_id, ai.account_code
    FROM transaction.accountinstance ai
    JOIN transaction.account a ON a.account_code = ai.account_code
    WHERE a.is_detail = 'T' [AND ai.branch_code = $5] [AND ai.account_code = $n]
),
opening AS (
    SELECT i.account_code, SUM(COALESCE(c.bal, 0)) AS cum_bal
    FROM inst i
    LEFT JOIN LATERAL (
        SELECT d.balancecumulative_ekuiv AS bal
        FROM transaction.dailybalance d
        WHERE d.accountinstance_id = i.accountinstance_id AND d.datevalue <= CAST($1 AS DATE)
        ORDER BY d.datevalue DESC LIMIT 1
    ) c ON TRUE
    GROUP BY i.account_code
),
lines AS (   -- ‹GL.L lo=$2 hi=$4›
    SELECT i.account_code, j.journal_date, tgt.is_mirror,
           ji.amount_debit * ji.nilai_kurs AS debit, ji.amount_credit * ji.nilai_kurs AS credit
    FROM transaction.journal j
    JOIN transaction.journalitem ji ON ji.fl_journal = j.journal_no
    JOIN transaction.accountinstance src ON src.accountinstance_id = ji.accountinstance_id
    CROSS JOIN LATERAL (VALUES (src.accountinstance_id, 0), (src.fl_cpa_accountinstance, 1)) AS tgt(accountinstance_id, is_mirror)
    JOIN inst i ON i.accountinstance_id = tgt.accountinstance_id
    WHERE j.journal_date >= CAST($2 AS DATE) AND j.journal_date < CAST($4 AS DATE) + INTERVAL '1 day'
),
mov AS (
    SELECT account_code,
           SUM(CASE WHEN journal_date <  CAST($3 AS DATE) THEN debit  ELSE 0 END) AS pre_debit,
           SUM(CASE WHEN journal_date <  CAST($3 AS DATE) THEN credit ELSE 0 END) AS pre_credit,
           SUM(CASE WHEN journal_date >= CAST($3 AS DATE) THEN debit  ELSE 0 END) AS debit,
           SUM(CASE WHEN journal_date >= CAST($3 AS DATE) THEN credit ELSE 0 END) AS credit,
           COUNT(*) FILTER (WHERE journal_date >= CAST($3 AS DATE)) AS row_count
    FROM lines GROUP BY account_code
)
SELECT a.account_code, a.account_name, a.account_type,
       CAST(COALESCE(o.cum_bal, 0) AS float8) AS cum_balance, … pre_debit, pre_credit, debit, credit, row_count
FROM opening o
JOIN transaction.account a ON a.account_code = o.account_code
LEFT JOIN mov m ON m.account_code = o.account_code
ORDER BY a.account_code

-- GL.2 (finance/reports/service.py:1268 _gl_rows_sql) baris preview   [$1 = begin, $2 = end, [branch], [account]]
WITH inst AS (… sama GL.1 …), lines AS (‹GL.L lo=$1 hi=$2› + journal_no, journalitem_no, id_journalblock, description, additionaldescription, subaccountcode, subaccountname)
SELECT x.account_code, to_char(x.journal_date, 'YYYY-MM-DD') AS journal_date,
       t.transactionno, x.additionaldescription, x.description, x.subaccountcode, x.subaccountname,
       CAST(COALESCE(x.debit, 0) AS float8) AS debit_ekuiv, CAST(COALESCE(x.credit, 0) AS float8) AS credit_ekuiv,
       a.fl_cpa_accountcode AS lawan_code, acpa.account_name AS lawan_name
FROM lines x
JOIN transaction.account a ON a.account_code = x.account_code
LEFT JOIN transaction.transaction t ON t.journalno = x.journal_no
LEFT JOIN transaction.account acpa ON acpa.account_code = a.fl_cpa_accountcode
ORDER BY x.account_code, CAST(x.journal_date AS DATE), t.transactionno, x.journal_no, x.journalitem_no, x.is_mirror
LIMIT 50001      -- f"LIMIT {CAP + 1}" — hanya baris; total dari GL.1
```

Python: `gl_account_balances(branch, begin, end, account=None, include_idle=True)` (`R/service.py:1247`) → `_gl_assemble_balances` (`:1202`): `opening = cum_balance + net(pre_debit, pre_credit)`, `net = net(debit, credit)`, `closing = opening + net`. `general_ledger` (`:1321`) = daftar akun dari GL.1 + baris GL.2 ditempel per akun (`_gl_attach_rows`, `:1294`); akun bisa punya `rows=[]` (tanpa mutasi, atau terpotong cap — bandingkan `len(rows)` dengan `row_count`). Lookup akun: LK.4. `dwh.v_general_ledger` **tidak lagi dipakai** oleh report-api (tidak memuat cermin CPA dan memfilter `ji.branch_code`); view dibiarkan (tanpa DDL).

**Tabel sumber**: `accountinstance`, `account`, `dailybalance`, `journal`, `journalitem`, `transaction`. **Helper**: [#helper-saldo](#helper-saldo) (`_split_range`, `_last_closed_date`).

### Rekonsiliasi BB vs Trial Balance (2026-12-23, `mziss_laz_dev`, L = 2025-12-31)

| Cabang · periode | Akun | Selisih opening | Selisih closing | Akun bersaldo tanpa mutasi (kini tampil) |
|---|---|---|---|---|
| 001 · 01-01-2026 s/d 30-11-2026 — **kode lama** | 368 | 0 | **7 akun** (`310101` 2.045.865.148,00; `310102` 62.638.787,12; `310103` 112.281.057,21; `310104` 454.618.204,20; `310201` 10.688.764.610,46; `310202` −11.692.474.081,44; `310301` 933.817.956,70) — semuanya akun Dana E target cermin CPA, dan tak tampil sama sekali di BB lama | — |
| 001 · 01-01-2026 s/d 30-11-2026 — kode baru | 368 | 0 | 0 | 46 |
| 001 · 01-03-2026 s/d 30-11-2026 (opening + jurnal L+1..begin−1) | 368 | 0 | 0 | 49 |
| 001 · 01-06-2025 s/d 28-02-2026 (melintasi L) | 368 | 0 | 0 | 23 |
| 002 · 01-01-2026 s/d 30-11-2026 | 368 | 0 | 0 | 0 |

Sebab yang diuji: (a) cermin CPA — **satu-satunya sebab** selisih; (b) `ji.branch_code ≠ ai.branch_code` — 0 baris (2026); `ji.fl_account ≠ ai.account_code` — 0 baris; (c) ekuiv vs non-ekuiv — 0 beda. Konsistensi baris: Σ baris GL.2 (tanpa LIMIT) = agregat GL.1 untuk 001/2026 (254.605 baris = 172.279 langsung + cermin; Σdebit/kredit per akun 0 beda).

**Catatan review**
- ✅ (#35) Akun tanpa mutasi tampil; total/closing dari agregat; basis = Trial Balance; tanggal invalid ⇒ 422.
- ⚠ Pemotongan `CAP` masih pada **baris** preview & export (akun di akhir urutan bisa `rows=[]` walau `row_count>0`) — diganti #52 (ringkasan→detail, paging, export tanpa cap).
- ⚠ `lawan_code/name` = CPA **terkonfigurasi** akun baris (`account.fl_cpa_accountcode`), bukan lawan jurnal aktual; untuk baris cermin (akun E) kolom ini kosong. Legacy (`fGeneralLedger_data.py:289-290`) menampilkan **akun sumber** (`journal_accountcode`) pada baris cermin. Tidak diubah di sini — dibahas #52.
- Legacy GL `INNER JOIN transaction` (`fGeneralLedger_data.py:205-209`) sehingga item jurnal tanpa `transaction` tidak tampil; kode memakai `LEFT JOIN` (8 item 2026 cabang 001 tanpa transaksi tetap ikut) agar = Trial Balance.
- No. transaksi di-join lewat `transaction.journalno = journal_no` (unik per jurnal; `journalblockid` obsolete sejak 2026-12-23). Jurnal tanpa transaksi ⇒ `transactionno` NULL; total tidak terpengaruh (agregat tanpa join `transaction`).

---

<a id="fund-changes"></a>
## Perubahan Dana

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.fund_changes` (`MK:23`) |
| Route FE / view | `/finance/reports/fund-changes` (`W/routes.ts:458-462`) · `W/views/reports/ReportFundChangeView.vue` — `onMounted` = `loadBranches()` (`:88-90`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/fund-changes` (`B/:600-614`) · `…/export.xlsx` (`B/:617-634`) · `…/branches` (`B/:591-597`) — `require_menu("finance.reports.fund_changes")` (`B/:21`) |
| Scope cabang | `_resolve_branch` (`B/:608, 625`); `None` = konsolidasi |
| Endpoint report-api | `GET /fund-changes` (`R/router.py:521-533`) · `…/export.xlsx` (`R/router.py:536-560`) |
| Parameter → bind | `begin`, `end` (wajib), `branch` (opsional). FC.1 = CF.1 dengan `$3='PD_MUT'`; FC.2 = CF.2 dengan `$2='PD_BAL'`, `at = begin−1`; FC.3: `$1 = begin`, `$2 = end`, [`$3 = branch`] |
| Validasi | `begin > end` ⇒ 422 |
| Paginasi / urutan | Tanpa paginasi; 4 dana tetap (Zakat, Infaq/Shadaqah, Non Halal, Amil) disusun di Python |
| Export | Memanggil `fund_changes` lagi + LK.2 → `build_fund_changes_xlsx` (`R/export.py:610`), file `perubahandana-<ts>.xlsx` |

Alur (`R/service.py:1237-1340`):

```python
def fund_changes(branch, begin, end):
    tolak(422) bila begin > end
    mut = sql("CF.1", begin, end, 'PD_MUT', branch)                      # FC.1 — net per item PD_MUT
    L   = sql("H.1/H.2")
    bal = sql("CF.2", branch, begin-1, 'PD_BAL', L)                      # FC.2 — saldo awal per item PD_BAL
    corporate, personal = sql("FC.3", begin, end, branch)               # pemisah Badan vs Perorangan
    # tiap dana: surplus = Σ collection − Σ distribution ; closing = opening + surplus
    total_closing_balance = Σ closing 4 dana
```

SQL FC.1 dan FC.2 **sama persis** dengan [CF.1 / CF.2](#cash-flow) (parameter `group_code` berbeda: `'PD_MUT'` / `'PD_BAL'`).

```sql
-- FC.3 (finance/reports/service.py:1216) penerimaan zakat dipisah per jenis muzakki (journalitem.rc_code)
-- $1 = begin, $2 = end, [$3 = branch]   {branch_clause} = AND ac.branch_code = $3
SELECT ji.rc_code AS rc, SUM((ji.amount_credit - ji.amount_debit) * ji.nilai_kurs)::float8 AS amount
FROM transaction.journal j
JOIN transaction.journalitem ji     ON j.journal_no = ji.fl_journal
JOIN transaction.accountinstance ac ON ji.accountinstance_id = ac.accountinstance_id
WHERE j.journal_date >= $1::date AND j.journal_date < ($2::date + INTERVAL '1 day')
  AND EXISTS (
    SELECT 1 FROM dwh.v_aruskas_item_account v
    WHERE v.group_code = 'PD_MUT' AND v.item_code = 'zakatcoll'
      AND v.account_code = ac.account_code
  )
  [AND ac.branch_code = $3]
GROUP BY ji.rc_code
```

Python: `by_rc[rc or ""]`; `corporate = by_rc['DON02']`; `personal = by_rc['DON01'] + by_rc['']` (`R/service.py:1231-1233`).

### Pemetaan config → baris laporan (`R/service.py:1273-1331`)

| Dana | Baris | Sumber (item `PD_*`, lower) |
|---|---|---|
| Dana Zakat | Penerimaan Muzakki Badan / Perorangan | FC.3 (`DON02` / `DON01` + NULL) |
| | Bagi Hasil/Penempatan Dana Zakat | `mb(bagihasilzakat)` ⚠ tak punya member di seed |
| | Distribusi: Hak Amil, Fakir, Riqab, Gharimin, Mualaf, Fisabilillah, Ibnu Sabil | `mb(zakatdistamil / zakatdistfakir / zakatdistriqob / zakatdistghorimin / zakatdistmualaf / zakatdistfisabilillah / zakatdistibnusabil)` |
| | Saldo awal | `bb(zakatbeginbalance)` |
| Dana Infaq/Shadaqah | Penerimaan Infaq Terikat; Hasil Kelolaan Infaq Terikat; Penerimaan Infaq Tidak Terikat; Bagi Hasil Infaq TT; Hasil Kelolaan Infaq TT | `infaqterikatcoll`; `infaqterikatkelolaan` ⚠ 0 member; `infaqtakterikatcoll`; `bagihasiltterikat` ⚠ 0 member; `infaqtterikatkelolaan` ⚠ 0 member |
| | Penyaluran Infaq Terikat; Hak Amil Infaq Terikat; Penyaluran Infaq TT; Hak Amil Infaq TT | `infaqterikatdist`; `amilbalanceterikat`; `infaqtakterikatdist`; `amilbalancetterikat` |
| | Saldo awal | `bb(infaqterikatbeginbalance) + bb(infaqumumbeginbalance)` |
| Dana Non Halal | Penerimaan / Penyaluran | `mb(fasumcoll)` / `mb(fasumdist)` ⚠ 0 member; saldo awal `bb(fasumbeginbalance)` ⚠ 0 member |
| Dana Amil | Bagian Amil dari Zakat / Infaq Terikat / Infaq TT | `amilporsizakat` / `amilporsiinfaqterikat` / `amilporsiinfaqtakterikat` |
| | Penerimaan Langsung Amil | `amilcollectionlangsung` ⚠ tak ada di seed (`AmilPenerimaanLangsung`) |
| | Bagi Hasil Bank Syariah; Deposito/Investasi/Kelolaan; Pendapatan Lain-lain | `bhsyariahcoll` ⚠ 0 member; `bhdepositocoll + bhinvestcoll + danakelolaancoll` ⚠ 0 member; `pendlain2coll` |
| | Beban Amil / Beban Amil Lainnya | `amilcost` / `amilothercost` |
| | Saldo awal | `bb(amilbeginbalance)` |

**View DWH**: [`dwh.v_aruskas_item_account`](#v-aruskas-item-account). **Helper**: [#helper-saldo](#helper-saldo), [konfigurasi](#konfigurasi-balancesum). **Tabel sumber**: sama dengan Arus Kas + `journalitem.rc_code`.

**Catatan review**
- ⚠ Kode item `amilcollectionlangsung` tidak ada di seed ⇒ "Penerimaan Langsung Amil" = 0 bila DB = seed; banyak item lain tanpa member (⚠ selalu 0) — lihat [Konfigurasi](#konfigurasi-balancesum).
- ⚠ `Penerimaan personal` hanya `DON01` + `rc_code` kosong; kode `rc_code` lain (mis. `DON03`) **hilang** dari kedua baris — total Penerimaan Zakat bisa lebih kecil daripada mutasi akun `zakatcoll` sebenarnya. Bandingkan [Detail](#fund-changes-detail) yang memasukkan semua non-`DON02` ke "Perorangan".
- ⚠ Mutasi item `zakatcoll` ikut ditarik di FC.1 tetapi tidak dipakai (penerimaan zakat diambil dari FC.3) — hitung ganda tidak terjadi, tetapi query berat dua kali atas `journalitem`.
- Sign net per baris: akun `A`/`X` ⇒ debit−kredit; `I`/lain ⇒ kredit−debit (`v.account_type`). Surplus = Σ penerimaan − Σ penyaluran; Dana Amil memperlakukan beban sebagai "distribution".
- Saldo awal `PD_BAL` memakai `balancecumulative_ekuiv`, tanpa sign mapping khusus ekuitas — ⚠ cek tanda terhadap akun ekuitas (310xxx, normal kredit; `balance_sign` diterapkan di H.3 untuk bagian jurnal saja).
- Konsolidasi menjumlah cabang tanpa eliminasi. Config zakat saja; **jangan** dipakai ke wakaf (config & COA berbeda).

---

<a id="fund-changes-detail"></a>
## Perubahan Dana Detail

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.fund_changes_detail` (`MK:24`) |
| Route FE / view | `/finance/reports/fund-changes-detail` (`W/routes.ts:464-468`) · `W/views/reports/ReportFundChangeDetailView.vue` — `onMounted` = `loadBranches()` (`:80-82`); data saat **Tampilkan** |
| Endpoint BFF | `GET /api/finance/report/fund-changes-detail` (`B/:646-660`) · `…/export.xlsx` (`B/:663-680`) · `…/branches` (`B/:637-643`) — `require_menu("finance.reports.fund_changes_detail")` (`B/:22`) |
| Scope cabang | `_resolve_branch` (`B/:654, 671`); `None` = konsolidasi |
| Endpoint report-api | `GET /fund-changes-detail` (`R/router.py:566-578`) · `…/export.xlsx` (`R/router.py:581-605`) |
| Parameter → bind | `begin`, `end` (wajib), `branch`. FD.1: `$1 = begin`, `$2 = end`, `$3 = 'PD_MUT'`, [`$4 = branch`]. FD.2: `$1 = begin`, `$2 = end`, [`$3 = branch`] |
| Validasi | `begin > end` ⇒ 422 |
| Paginasi / urutan | Tanpa paginasi; tiap seksi diurut `sorted(members.items())` menurut kode akun (`R/service.py:1423`); 4 dana → seksi (zakat 10, infaq 9, non halal 2, amil 9) |
| Export | Memanggil `fund_changes_detail` lagi + LK.2 → `build_fund_changes_detail_xlsx` (`R/export.py:670`), file `perubahandanadetail-<ts>.xlsx` |

```sql
-- FD.1 (finance/reports/service.py:1355) mutasi per item PER AKUN member
-- $1 = begin, $2 = end, $3 = 'PD_MUT', [$4 = branch]   {branch_clause} = AND ai.branch_code = $4
SELECT v.item_code, v.account_code, a.account_name AS account_name,
    SUM(CASE WHEN v.account_type IN ('A','X')
             THEN (ji.amount_debit - ji.amount_credit) * ji.nilai_kurs
             ELSE (ji.amount_credit - ji.amount_debit) * ji.nilai_kurs END)::float8 AS net
FROM dwh.v_aruskas_item_account v
JOIN transaction.account a          ON a.account_code = v.account_code
JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
JOIN transaction.journalitem ji     ON ji.accountinstance_id = ai.accountinstance_id
JOIN transaction.journal j           ON j.journal_no = ji.fl_journal
WHERE v.group_code = $3
  AND j.journal_date >= $1::date
  AND j.journal_date < ($2::date + INTERVAL '1 day')
  [AND ai.branch_code = $4]
GROUP BY v.item_code, v.account_code, a.account_name

-- FD.2 (finance/reports/service.py:1390) penerimaan zakat per akun & rc_code
-- $1 = begin, $2 = end, [$3 = branch]   {branch_clause} = AND ac.branch_code = $3
SELECT a.account_code, a.account_name, ji.rc_code AS rc,
       SUM((ji.amount_credit - ji.amount_debit) * ji.nilai_kurs)::float8 AS net
FROM transaction.journal j
JOIN transaction.journalitem ji     ON j.journal_no = ji.fl_journal
JOIN transaction.accountinstance ac ON ji.accountinstance_id = ac.accountinstance_id
JOIN transaction.account a          ON a.account_code = ac.account_code
WHERE j.journal_date >= $1::date AND j.journal_date < ($2::date + INTERVAL '1 day')
  AND EXISTS (
    SELECT 1 FROM dwh.v_aruskas_item_account v
    WHERE v.group_code = 'PD_MUT' AND v.item_code = 'zakatcoll'
      AND v.account_code = a.account_code
  )
  [AND ac.branch_code = $3]
GROUP BY a.account_code, a.account_name, ji.rc_code
```

Python: FD.2 ⇒ `corp` bila `rc == 'DON02'`, **selain itu** `pers` (`R/service.py:1410`). Setiap seksi = `{account_code, account_name, value}` + `total` (`_detail_section`). Seksi memakai item: Zakat — `bagihasilzakat`, `zakatdist{amil,fakir,riqob,ghorimin,mualaf,fisabilillah,ibnusabil}`; Infaq — `infaqterikatcoll`, `infaqterikatkelolaan`, `infaqtakterikatcoll`, `bagihasiltterikat`, `infaqtterikatkelolaan`, `infaqterikatdist`, `amilbalanceterikat`, `infaqtakterikatdist`, `amilbalancetterikat`; Non Halal — `fasumcoll`, `fasumdist`; Amil — `zakatamil`, `amilporsiinfaqterikat`, `amilporsiinfaqtakterikat`, `amilcollectionlangsung`, `bhsyariahcoll`, (`bhdepositocoll`+`bhinvestcoll`+`danakelolaancoll`), `pendlain2coll`, `amilcost`, `amilothercost` (`R/service.py:1442-1496`). Tidak ada saldo awal/akhir.

**View DWH**: [`dwh.v_aruskas_item_account`](#v-aruskas-item-account). **Tabel sumber**: sama dengan Perubahan Dana.

**Catatan review**
- ⚠ **Inkonsistensi dengan ringkasan**: "Bagian Amil atas Penerimaan Zakat" memakai item `zakatamil` (akun 430100), sedangkan Perubahan Dana memakai `amilporsizakat` (430101-430103) untuk "Bagian Amil dari Dana Zakat" ⇒ total Dana Amil kedua laporan bisa berbeda.
- ⚠ Pemisahan muzakki: Detail memasukkan **semua** `rc_code` selain `DON02` (termasuk NULL, `DON03`, …) ke Perorangan; ringkasan hanya `DON01` + kosong — total penerimaan zakat kedua laporan bisa berbeda.
- ⚠ `Penerimaan Hasil Kelolaan` memakai `{**a, **b, **c}` (`R/service.py:1489`): bila satu akun terdaftar di dua item, nilainya **tertimpa**, bukan dijumlah. Pada seed saat ini ketiga item tak punya member (seksi kosong).
- ⚠ Item bermasalah kode (`amilcollectionlangsung`) & item tanpa member ⇒ seksi kosong (`total 0`) — lihat [Konfigurasi](#konfigurasi-balancesum).
- FD.1 menggabung per `(item, akun)`; akun yang menjadi member dua item muncul di dua seksi (tanpa DISTINCT di view).
- Tidak ada keterkaitan otomatis ke total ringkasan (tidak ada baris rekonsiliasi).
- `net` FD.2 selalu `kredit − debit` (diasumsikan semua akun penerimaan tipe pendapatan).

---

<a id="view-dwh"></a>
## View DWH

Definisi view yang dibaca grup ini, disalin dari berkas migrasi (semua ≤ 80 baris). View `dwh.*` portal-neutral (diterapkan ke `mziss_laz` dan `mziss_wakaf`; komentar header file). Header komentar file tidak disalin.

<a id="v-journal-daily"></a>
### `dwh.v_journal_daily`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_journal_daily.sql` (definisi `:13-36`) |
| Dipakai oleh | [Jurnal Harian](#journal-daily) (JD.1-JD.3) |

Grain = baris `journalitem`. Sintaks `FROM a, b, c JOIN … WHERE` (join implisit gaya legacy). `LEFT JOIN transaction` hanya melekat pada `journalitem` (`ji`).

```sql
CREATE OR REPLACE VIEW dwh.v_journal_daily AS
SELECT
    j.branch_code                                   AS branch_code,
    j.journal_date                                  AS journal_date,
    j.journal_no                                    AS journal_no,
    t.transactionno                                 AS transactionno,
    ji.branch_code                                  AS account_branch_code,
    ac.account_code                                 AS account_code,
    ac.account_type                                 AS account_type,
    ac.account_name                                 AS account_name,
    ji.subaccountcode                               AS subaccountcode,
    ji.subaccountname                               AS subaccountname,
    CASE WHEN ji.additionaldescription IS NOT NULL
         THEN ji.description || ' ( ' || ji.additionaldescription || ' )'
         ELSE ji.description END                    AS description,
    (ji.amount_debit  * ji.nilai_kurs)              AS debit_ekuiv,
    (ji.amount_credit * ji.nilai_kurs)              AS credit_ekuiv,
    t.inputer                                       AS inputer
FROM transaction.account ac
   , transaction.journal j
   , transaction.journalitem ji
     LEFT JOIN transaction.transaction t ON t.journalblockid = ji.id_journalblock
WHERE ji.fl_account = ac.account_code
  AND ji.fl_journal = j.journal_no;
```

<a id="v-general-transaction"></a>
### `dwh.v_general_transaction`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_general_transaction.sql` (definisi `:15-44`) |
| Dipakai oleh | [List Transaksi Umum](#general-transaction) (GT.1-GT.5) |

Grain = `transactionitem`. Discriminator hardcoded `t.transactioncode = 'GT'`.

```sql
CREATE OR REPLACE VIEW dwh.v_general_transaction AS
SELECT
    t.branchcode                                   AS branch_code,
    t.actualdate                                   AS actualdate,
    t.transactionid                                AS transactionid,
    t.transactionno                                AS transactionno,
    t.transactiondate                              AS transactiondate,
    t.description                                  AS header_description,
    t.inputer                                      AS inputer,
    ti.refaccountno                                AS refaccountno,
    ti.refaccountname                              AS refaccountname,
    ti.mutationtype                                AS mutationtype,
    ti.amount                                      AS amount,
    ti.description                                 AS item_description,
    qb.budgetcode                                  AS budget_code,
    qb.budgetitemdescription                       AS budget_item_description
FROM transaction.transaction t
   , transaction.transactionitem ti
     LEFT JOIN (
        SELECT bdt.transactionitemid, bdg.budgetcode, bdip.budgetitemdescription
        FROM transaction.budget bdg
           , transaction.budgettransaction bdt
           , transaction.budgetitem bdi
           , transaction.budgetitem bdip
        WHERE bdg.budgetid = bdt.budgetid
          AND bdg.itemid = bdi.itemid
          AND bdi.parentitemid = bdip.itemid
     ) qb ON (qb.transactionitemid = ti.transactionitemid)
WHERE t.transactionid = ti.transactionid
  AND t.transactioncode = 'GT';
```

<a id="v-cash-mutation"></a>
### `dwh.v_cash_mutation`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_cash_mutation.sql` (definisi `:12-27`) |
| Dipakai oleh | [Transaksi Kas/Bank Harian](#cash-mutation) (DC.1-DC.6) |

Grain = `transactionitem` per rekening (`accounttransactionitem`). Tidak memfilter `authstatus`.

```sql
CREATE OR REPLACE VIEW dwh.v_cash_mutation AS
SELECT
    a.accountno          AS account_no,
    t.actualdate         AS actualdate,
    t.transactionid      AS transactionid,
    t.transactionno      AS transactionno,
    i.mutationtype       AS mutationtype,
    i.amount             AS amount,
    t.referenceno        AS reference_no,
    t.description        AS description,
    t.authstatus         AS auth_status,
    t.inputer            AS inputer,
    i.transactionitemid  AS transactionitemid
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t     ON i.transactionid = t.transactionid;
```

<a id="v-cash-summary-src"></a>
### `dwh.v_cash_summary_src`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_cash_summary_src.sql` (definisi `:12-25`) |
| Dipakai oleh | [Rekapitulasi Kas/Bank](#cash-summary) (CS.1), [Monitoring Saldo Bulanan](#cash-monthly) (MB.1) |

`branch_code` = `i.branchcode` (cabang item transaksi). Join `cashaccountall` membatasi ke rekening kas.

```sql
CREATE OR REPLACE VIEW dwh.v_cash_summary_src AS
SELECT
    ca.accountno        AS account_no,
    ca.accountname      AS account_name,
    ca.currencycode     AS currency_code,
    i.branchcode        AS branch_code,
    t.actualdate        AS actualdate,
    i.mutationtype      AS mutationtype,
    i.amount            AS amount,
    ca.cashaccounttype  AS account_type
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t     ON i.transactionid = t.transactionid
JOIN transaction.cashaccountall ca ON ca.accountno = a.accountno;
```

<a id="v-general-ledger"></a>
### `dwh.v_general_ledger`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_general_ledger.sql` (definisi `:13-35`) |
| Dipakai oleh | [Buku Besar](#general-ledger) (GL.2) |

Hanya akun detail (`is_detail = 'T'`); `branch_code` = `ji.branch_code`.

```sql
CREATE OR REPLACE VIEW dwh.v_general_ledger AS
SELECT
    ac.account_code                          AS account_code,
    ac.account_type                          AS account_type,
    ac.account_name                          AS account_name,
    ji.branch_code                           AS branch_code,
    j.journal_no                             AS journal_no,
    j.journal_date                           AS journal_date,
    t.transactionno                          AS transactionno,
    ji.additionaldescription                 AS additionaldescription,
    ji.description                           AS description,
    ji.subaccountcode                        AS subaccountcode,
    ji.subaccountname                        AS subaccountname,
    (ji.amount_debit  * ji.nilai_kurs)::float8 AS debit_ekuiv,
    (ji.amount_credit * ji.nilai_kurs)::float8 AS credit_ekuiv,
    ac.fl_cpa_accountcode                    AS lawan_code,
    acpa.account_name                        AS lawan_name
FROM transaction.journalitem ji
JOIN transaction.journal j   ON ji.fl_journal = j.journal_no
JOIN transaction.account ac  ON ji.fl_account = ac.account_code
LEFT JOIN transaction.transaction t ON t.journalblockid = ji.id_journalblock
LEFT JOIN transaction.account acpa  ON acpa.account_code = ac.fl_cpa_accountcode
WHERE ac.is_detail = 'T';
```

<a id="v-aruskas-item-account"></a>
### `dwh.v_aruskas_item_account`

| Item | Nilai |
|---|---|
| File migrasi | `infra/db/migrations/dwh/v_aruskas_item_account.sql` (definisi `:14-23`) |
| Dipakai oleh | [Arus Kas](#cash-flow) (CF.1, CF.2), [Perubahan Dana](#fund-changes) (FC.1-FC.3), [Perubahan Dana Detail](#fund-changes-detail) (FD.1, FD.2) |

Roll-up item konfigurasi → seluruh akun detail anak. Lihat [konfigurasi `balancesum*`](#konfigurasi-balancesum).

```sql
CREATE OR REPLACE VIEW dwh.v_aruskas_item_account AS
SELECT
    t.groupcode                 AS group_code,
    lower(t.itemcode)           AS item_code,
    ac.account_code             AS account_code,
    ac.account_type             AS account_type
FROM transaction.balancesumitem t
JOIN transaction.balancesumitemmember m ON m.itemid = t.itemid
JOIN transaction.accounthierarchy ah    ON m.account_code = ah.fl_parentaccountcode
JOIN transaction.account ac              ON ah.fl_childaccountcode = ac.account_code;
```

<a id="v-cashaccountall"></a>
### `transaction.cashaccountall` (view bisnis, bukan skema `dwh`)

| Item | Nilai |
|---|---|
| Sumber definisi | `docs/reference/datadictionary/ddl_all_schema.sql:17375-17388` (DDL baseline; ⚠ bukan file migrasi — definisi aktual belum dicek ke DB) |
| Dipakai oleh | [Lookup LK.3](#lookup-bersama), [Kas Harian](#cash-mutation) (DC.1-DC.7), `v_cash_summary_src` |

```sql
CREATE VIEW transaction.cashaccountall AS
 SELECT a.accountno,
    a.accountname,
    a.branchcode,
    a.currencycode,
    a.balance,
    b.bankaccountno,
    a.status,
    b.bankcode,
    b.bankname,
    b.cashaccounttype
   FROM transaction.financialaccount a,
    transaction.cashaccount b
  WHERE ((a.accountno)::text = (b.accountno)::text);
```

---

<a id="catatan-zakat-wakaf"></a>
## Perbedaan zakat vs wakaf (untuk grup ini)

| Laporan | Zakat | Wakaf |
|---|---|---|
| Jurnal Harian, List Transaksi Umum, Kas/Bank Harian, Rekapitulasi, Saldo Bulanan | Ada (dokumen ini) | Ada di `apps_wakaf/report-api/app/modules/finance/reports/router.py:57-258` (mirror; view `dwh.v_*` yang sama). ⚠ SQL service wakaf **tidak** dibandingkan baris-per-baris di dokumen ini |
| Trial Balance, Neraca, Arus Kas, Buku Besar, Perubahan Dana (+Detail) | Ada | **Tidak ada** endpoint di router wakaf (hanya 5 laporan di atas). Seed `balancesum-config-wakaf.sql` (6 item, COA beda) ada di repo tetapi tak ada endpoint pemakainya ⚠ |
| Config `balancesum*` | `SEED` (75 item, 176 member) | File terpisah; **jangan** cross-apply (CLAUDE.md) |

---

<a id="temuan"></a>
## Ringkasan temuan review

Semua temuan berasal dari pembacaan kode, DDL baseline, dan seed — **belum** diuji ke DB (`mziss_laz` / `_dev`). Rincian & bukti `file:baris` ada di bagian **Catatan review** tiap laporan.

| # | Laporan | Temuan | Dampak | Status |
|---|---|---|---|---|
| 1 | Arus Kas, Perubahan Dana (+Detail) | 8 literal item (`opscollection*`, `opsdistribution*`, `piutangdistribution`, `amilcollectionlangsung`) tidak ada di seed `balancesum-config-zakat.sql` (seed bernama `OpsPenerimaan*`, `OpsPenyaluran*`, `PiutangPenyaluran`, `AmilPenerimaanLangsung`); literal Inggris masuk via commit `7d47cdb4` [REFACTOR-NAMING] | 6 baris Operasi + Piutang Penyaluran (Arus Kas) dan Penerimaan Langsung Amil (PD & Detail) = 0 bila DB = seed; `kenaikan_bersih`/`closing_balance` Arus Kas salah | ⚠ verifikasi DB (query ada di [Konfigurasi](#konfigurasi-balancesum)) |
| 2 | Perubahan Dana, Detail | Banyak item `PD_*` tanpa member di seed (`BagiHasilZakat`, `InfaqTerikatKelolaan`, `Fasum*`, `BH*`, `DanaKelolaanColl`, …) | Baris tampil 0 | ⚠ konfirmasi memang belum dipakai |
| 3 | Perubahan Dana vs Detail | Item "Bagian Amil atas zakat" berbeda (`amilporsizakat` vs `zakatamil`); pemisah muzakki berbeda (`DON01`+kosong vs semua non-`DON02`) | Total antar-laporan tak rekonsiliasi | ⚠ |
| 4 | Buku Besar | `LIMIT CAP+1` memotong seluruh hasil (akun akhir hilang, akun terakhir parsial) tanpa blok export; akun tanpa mutasi tak tampil; saldo awal (accountinstance + CPA) ≠ basis baris (`fl_account`) | Saldo akhir salah pada hasil terpotong; akun Dana E (target cermin CPA) tak tampil & closing ≠ Trial Balance | ✅ basis/total/akun tanpa mutasi diperbaiki (#35, 2026-12-23; 0 selisih vs TB cabang 001 & 002, lihat [Buku Besar](#general-ledger)); cap baris preview/export → #52 |
| 5 | Kas Harian vs Rekap/Saldo Bulanan | Cabang di-scope berbeda (cabang rekening vs `i.branchcode`) | Saldo rekening sama bisa berbeda antar laporan | ⚠ |
| 6 | Kas/GT/Jurnal | Tidak ada filter `authstatus`/`isposted` (transaksi `'P'`/`'F'` ikut); terkait temuan README #3 & #10 | Angka laporan memuat transaksi belum/tidak terotorisasi | ⚠ |
| 7 | Trial Balance, Neraca, Buku Besar, Arus Kas | CTE `DISTINCT ON`/`MAX(datevalue)` atas seluruh `dailybalance` tanpa filter cabang/instance; GL tanpa filter akun menghitung semua instance | Query berat pada data besar | Buku Besar ✅ (#35): saldo awal via LATERAL per instance dalam scope (indeks `idx_dailybalance_instance_date`) GL.1 lama 55–99 ms → 4,6–8,6 ms; agregat GL baru (saldo + mutasi + cermin CPA, satu scan jurnal) 0,84–0,93 s vs 1,76–1,84 s bila langsung & cermin di-scan terpisah (dev, 001, 2026). TB/Neraca/Arus Kas ⚠ belum |
| 8 | Neraca | Hanya akun A/L/E; surplus berjalan (I/X) tidak masuk; `cum_*` tanpa `DISTINCT` | `TIDAK BALANCE` pada tanggal tengah tahun; duplikasi bila ada >1 baris/instance/tanggal | ⚠ |
| 9 | Semua | `date.fromisoformat` tanpa penangkapan `ValueError` ⇒ 500 (bukan 422) untuk tanggal tak valid; `year` Saldo Bulanan tanpa batas di BFF | Respons error tidak konsisten | rendah; Buku Besar ✅ (#35) |
| 10 | Semua | report-api tidak men-scope cabang (hanya BFF); `branch` dari BFF tidak divalidasi terhadap `enterprise.cabang` untuk user `all` | Aman selama token internal terjaga; kode cabang salah ⇒ hasil kosong | informatif |
| 11 | Arus Kas / PD | `v_aruskas_item_account` tanpa `DISTINCT`; bergantung baris self di `accounthierarchy` | Hitung ganda / member detail hilang bila data tak sesuai asumsi | ⚠ |
| 12 | Jurnal Harian | `LEFT JOIN transaction ON journalblockid` dapat menggandakan baris; ORDER BY tidak unik untuk OFFSET paging | Baris dobel/terlewat antar halaman | ⚠ |

SQL injection: tidak ditemukan pada 11 laporan (seluruh nilai user ter-bind; f-string hanya merakit nomor placeholder, nama kolom tetap, dan konstanta `CAP`).
