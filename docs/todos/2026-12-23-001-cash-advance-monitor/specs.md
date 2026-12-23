# Specs: Monitoring Uang Muka (Cash Advance Monitor)

Portal: zakat (wakaf tidak dicakup — lihat "Batasan & gap")
Domain: finance.inquiry.cash_advance_monitor
Tipe: Report (monitoring read-only, **auto-load** saat halaman dibuka)
Legacy Ref: — (fitur baru; laporan "List Transaksi Uang Muka" `finance.reports.cash_advance_list` tetap apa adanya)
Slug: `cash-advance-monitor` · Tanggal: 2026-12-23

## Tujuan

Memantau Uang Muka (UM) yang **sudah diserahkan tetapi belum di-LPJ** (outstanding), dengan
fokus umur UM sejak tanggal penyerahan, supaya keuangan tahu UM mana yang perlu ditindaklanjuti.
Tampilan: kartu ringkasan gelap + panel komposisi umur + tab filter + grid kartu per karyawan.

## Keputusan (final, dari user 2026-12-23)

| # | Keputusan |
|---|---|
| 1 | Halaman **baru**: menu grup Inquiry, label "Monitoring Uang Muka", route `/finance/inquiry/cash-advance-monitor`, name `finance-inquiry-cash-advance-monitor`, menu key `finance.inquiry.cash_advance_monitor`. |
| 2 | **Auto-load** saat dibuka (lihat "Pengecualian aturan #7"). Tanpa export xlsx. |
| 3 | 1 kartu = 1 transaksi UM belum LPJ; dikelompokkan per karyawan (header grup: nama/rekening, cabang, jumlah UM, total outstanding, UM tertua). |
| 4 | Umur = `CURRENT_DATE − actualdate` (tanggal penyerahan), dihitung **server**. Bucket: 0–30 / 31–60 / >60 hari. |
| 5 | Kartu gelap "Perlu ditindaklanjuti" = UM >30 hari (total nominal + jumlah UM + jumlah karyawan). Panel kanan: bar komposisi + nominal & jumlah UM per bucket. Tab: Semua / >30 hari / 0–30 / 31–60 / >60. |
| 6 | Badge kartu "N hari" berwarna per bucket. Tidak ada konsep jatuh tempo. |
| 7 | Aksi per kartu: **Buat LPJ** dan **Lihat riwayat**. Tanpa "Ingatkan". |
| 8 | Cabang: `branch_access='all'` boleh pilih cabang / konsolidasi; `'single'` dikunci `primary_branch` di BFF (`_resolve_branch`). |

## Keputusan teknis (hasil analisis codebase + data dev)

1. **Lapisan = report-api** (read-only ke DWH), bukan api-python. Konsisten dengan `cashadvance-list`
   (`report-api/.../reports/service.py` `_ca_where`/`cashadvance_page`). Tidak ada tulis, tidak ada maker-checker.
2. **Sumber = `dwh.v_cashadvance_trx`** (tanpa view baru). Hanya **1 kolom ditambah** ke view
   (append di akhir, aman untuk `CREATE OR REPLACE VIEW`): `f.employeeid AS employee_id`.
   Alasan: tombol "Buat LPJ" butuh `employee_id` (kunci `ar.employeeid`) — kolom `employeeidnumber`
   di view **kosong** di data dev (diverifikasi: `accountreceivable.employeeidnumber` NULL), jadi tak bisa dipakai
   sebagai kunci karyawan. Nama karyawan = `accountname` (identik dengan `employee.employeename`, diverifikasi).
3. **Filter**: `NOT has_lpj AND authstatus = 'T'`.
   - `authstatus='T'` = terotorisasi; selaras dengan `lookup_open_cash_advance` api-python
     (`t.authstatus='T'`) yang dipakai form LPJ, sehingga kartu monitor ⇔ opsi UM yang bisa dipilih di form LPJ.
   - UM yang masih menunggu otorisasi ada di `otorisasi.submission` (belum di `transaction.transaction`),
     jadi tidak muncul. Data dev: 170/170 baris `T`; filter bersifat defensif untuk data legacy.
4. **Agregasi di Python, umur di SQL**. SQL hanya mengambil baris outstanding + `age_days`
   (`GREATEST(CURRENT_DATE - actualdate::date, 0)`); bucket/summary dihitung fungsi murni `build_monitor(rows)`
   (unit-test tanpa DB). Volume kecil (ratusan baris) → **satu endpoint, tanpa paginasi server**;
   pengaman `LIMIT 5000` + flag `truncated`.
5. **Zona waktu**: `CURRENT_DATE` mengikuti timezone sesi Postgres. `actualdate` bertipe tanggal (timestamp 00:00);
   selisih hari dihitung sebagai date − date sehingga bebas jam. Dicatat sebagai batasan.

## Alur Data

```mermaid
sequenceDiagram
    actor U as User (finance)
    participant V as Vue CashAdvanceMonitorView
    participant B as BFF :7000
    participant R as report-api :8010
    participant D as DWH dwh.v_cashadvance_trx
    U->>V: buka /finance/inquiry/cash-advance-monitor
    V->>B: GET /api/finance/inquiry/cash-advance-monitor/branches
    B->>R: GET /api/finance/report/branches?scope=all|{primary}
    R-->>V: [{code,name}]
    V->>B: GET /api/finance/inquiry/cash-advance-monitor?branch=
    B->>B: require_menu(finance.inquiry.cash_advance_monitor) + _resolve_branch
    B->>R: GET /api/finance/report/cash-advance-monitor?branch=
    R->>D: SELECT ... WHERE NOT has_lpj AND authstatus='T' [AND branch_code=$1]
    D-->>R: rows (+ age_days)
    R->>R: build_monitor(rows) → summary + buckets + items
    R-->>V: {data:{summary,buckets,items,truncated}}
    U->>V: klik "Buat LPJ" → router.push LPJ create (query prefill)
    U->>V: klik "Lihat riwayat" → router.push inquiry (query account_no)
```

Tidak ada panggilan UI → api-python/report-api langsung; semua via BFF.

## Endpoint API

### report-api (internal; BFF → report-api)
- `GET /api/finance/report/cash-advance-monitor?branch=<code|ALL>` — summary + bucket + semua UM outstanding.
  Router: `apps_zakat/report-api/app/modules/finance/reports/router.py` (pakai `_tb_branch`: kosong/`ALL` → konsolidasi).
- Cabang: reuse `GET /api/finance/report/branches?scope=` yang sudah ada.

### BFF (UI → BFF) — router baru di `apps_zakat/bff-api/app/modules/finance/inquiry.py`
- `GET /api/finance/inquiry/cash-advance-monitor` — `require_menu('finance.inquiry.cash_advance_monitor')`, `_resolve_branch` (reuse helper dari `reports.py`/`session_ctx`, jangan duplikasi logika), proxy ke report-api.
- `GET /api/finance/inquiry/cash-advance-monitor/branches` — `_branches_for_session` (reuse).

Path English kebab-case; field JSON English snake_case.

### Query params
| Param | Tipe | Keterangan |
|---|---|---|
| `branch` | string? | kode cabang; kosong/`ALL` = konsolidasi **hanya** untuk `branch_access='all'`. `single` → dipaksa `primary_branch`; cabang lain → 403 `BRANCH_DENIED`. |

### Response (`GET .../cash-advance-monitor`)
```json
{
  "data": {
    "as_of": "2026-12-23",
    "branch": "001",                       // null = konsolidasi
    "summary": {
      "outstanding_count": 12, "outstanding_amount": 48500000, "employee_count": 7,
      "follow_up": { "count": 5, "amount": 31000000, "employee_count": 3 }   // umur > 30 hari
    },
    "buckets": [
      { "key": "d0_30",   "label": "0–30 hari",  "count": 7, "amount": 17500000, "percent": 36.1 },
      { "key": "d31_60",  "label": "31–60 hari", "count": 3, "amount": 12000000, "percent": 24.7 },
      { "key": "d60_plus","label": "> 60 hari",  "count": 2, "amount": 19000000, "percent": 39.2 }
    ],
    "items": [
      {
        "transaction_item_id": 123456, "transaction_no": "CA-001-...", "reference_no": "REF-1",
        "actual_date": "2026-10-26",          // ISO; tampil via dmy()
        "age_days": 58, "bucket": "d31_60",
        "branch_code": "001",
        "account_no": "CA.001.IDR.087781948114", "employee_id": "087781948114", "employee_name": "YANITA KOMALASARI",
        "description": "…", "amount": 5000000, "amount_idr": 5000000, "currency": "IDR"
      }
    ],
    "truncated": false
  },
  "meta": { "request_id": "…" }
}
```
- `items` diurut `employee_name, actual_date, transaction_item_id` (tertua dulu dalam grup). Klien yang menyusun grup.
- `percent` = share nominal bucket terhadap `outstanding_amount` (0 bila total 0). `amount` summary = `SUM(ekuiv)` (ekuivalen IDR); `amount` item = nominal asli, `amount_idr` = ekuiv.
- Error: 401 `UNAUTHORIZED`, 403 `MENU_DENIED` / `BRANCH_DENIED`, 503 bila DWH tidak tersedia (`_DB_UNAVAILABLE` seperti report lain).

## DB / DWH
- Tabel sumber: `transaction.accounttransactionitem`, `transactionitem`, `transaction`, `accountreceivable`, `financialaccount`, `cashadvancereturninfo` (via view).
- DWH view: **ubah** `dwh.v_cashadvance_trx` di `infra/db/migrations/dwh/v_program_reports.sql` — tambah kolom `employee_id` di **akhir** daftar SELECT. Kolom lain tidak berubah (laporan `cashadvance-list` aman).
- Query inti (report-api):
```sql
SELECT to_char(actualdate,'YYYY-MM-DD') AS actual_date,
       GREATEST(CURRENT_DATE - CAST(actualdate AS date), 0) AS age_days,
       transactionitemid, transactionno, referenceno, description,
       branch_code, accountno, accountname, employee_id,
       amount, ekuiv, currency_name
FROM dwh.v_cashadvance_trx
WHERE has_lpj = false AND authstatus = 'T' [AND branch_code = $1]
ORDER BY accountname, actualdate, transactionitemid
LIMIT 5001   -- 5001 untuk mendeteksi truncated
```
  Tanpa `::` (pakai `CAST`), bind parameter untuk cabang.
- Tanpa migrasi tabel. Tanpa view baru.

## Menu Key
Key: `finance.inquiry.cash_advance_monitor` ← daftarkan di `shared/constants/menu-keys.ts`
Label: Monitoring Uang Muka (grup Inquiry, di bawah "Uang Muka Kegiatan")
Roles: ADM, SPVKEU, KEU, ACC (sama dengan `finance.inquiry.cash_advance`)
Seed: `infra/db/migrations/seed/seed-menu-cash-advance-monitor.sql` → hanya `isf_auth_zakat_dev` (prod lewat prosedur deploy, jangan seed ke `isf_auth_zakat` dari sesi ini).

## UI

### Wireframe
```
┌ Monitoring Uang Muka ───────────────────────────── Cabang [Semua ▾]  (⟳ Muat ulang) ┐
│ ┌──────────────────────────┐ ┌───────────────────────────────────────────────────┐ │
│ │ (gelap)                  │ │ Komposisi umur uang muka                           │ │
│ │ PERLU DITINDAKLANJUTI    │ │ ▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇ ▇▇▇▇▇▇▇▇▇▇ ▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇ │ │
│ │ Rp 31.000.000            │ │ ■ 0–30 hari   Rp 17,5 jt · 7 UM                    │ │
│ │ 5 UM · 3 karyawan        │ │ ■ 31–60 hari  Rp 12,0 jt · 3 UM                    │ │
│ │ umur > 30 hari           │ │ ■ >60 hari    Rp 19,0 jt · 2 UM                    │ │
│ └──────────────────────────┘ └───────────────────────────────────────────────────┘ │
│ [Semua 12] [>30 hari 5] [0–30 7] [31–60 3] [>60 2]                                  │
│ Menampilkan 1–7 dari 7 karyawan (12 uang muka)                 [‹ 1 ›]   ← di ATAS  │
│ ┌ YANITA KOMALASARI · 001 · 2 UM · Rp 9.000.000 · tertua 58 hari ──────────────┐   │
│ │ ┌ CA-001-… ───────[58 hari]┐ ┌ CA-001-… ───────[12 hari]┐                      │   │
│ │ │ 26-10-2026  Rp 5.000.000 │ │ 11-12-2026  Rp 4.000.000 │                      │   │
│ │ │ ref · keterangan         │ │ ref · keterangan         │                      │   │
│ │ │ [Buat LPJ][Lihat riwayat]│ │ [Buat LPJ][Lihat riwayat]│                      │   │
│ │ └──────────────────────────┘ └──────────────────────────┘                      │   │
│ └────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────┘
```
Empty state (tidak ada outstanding): ikon + "Tidak ada uang muka yang belum di-LPJ" (kartu ringkasan tetap tampil dengan 0). Error: `Alert` + tombol "Coba lagi". Loading: skeleton kartu.

### Komponen & aturan
- Hybrid stack: kartu/badge/tab = Tailwind + `shared/components` (`Card`, `Button`, `Alert`, `Select`/`SearchSelect` untuk cabang); **tidak** memakai DataTable (grid kartu). Ikon Lucide. Skrip `<script setup lang="ts">`, `api` dari `shared/api/client.ts`.
- Tanggal tampil `dmy()`; payload ISO. Nominal `Intl.NumberFormat('id-ID')`. Tidak ada `alert()/console.log`.
- Warna bucket mengikuti token di `styles.css` (success / warning / danger); badge + bar memakai teks/ikon selain warna (aksesibilitas).
- Filter cabang tampil hanya bila `auth.user.branch_access==='all'`; `single` → label cabang statis.
- Tombol aksi di-`v-if` menurut `auth.menus` (bukan CSS): "Buat LPJ" bila punya `finance.transactions.cash_advance_lpj`; "Lihat riwayat" bila punya `finance.inquiry.cash_advance`. Memakai helper cek-menu yang sudah ada (builder: grep helper di `auth.store.ts`/sidebar, jangan buat baru jika ada).

### Pengecualian aturan #7 (Report tanpa auto-load)
Aturan "report tidak auto-load, tunggu Tampilkan" ada karena laporan berat dengan rentang tanggal wajib.
Monitoring ini berbeda: **tidak ada filter wajib** (snapshot "hari ini"), query ringan atas ratusan baris, dan
tujuannya dashboard-like — user ingin melihat kondisi terkini begitu halaman dibuka. Maka auto-load di `onMounted`
(branch default: `primary_branch` untuk single; konsolidasi/`ALL` untuk all). Tombol "Muat ulang" tersedia; ganti cabang memuat ulang.
Tidak ada export, jadi aturan "export disabled sampai data ada" tidak relevan. Pengecualian ini disetujui user dan ditulis di komentar header view.

### Paginasi untuk tampilan kartu
Aturan "Pagination always on top" berlaku untuk daftar; di grid kartu tetap dipatuhi:
- `TablePagination` standalone **di atas grid**, default **25 per halaman**, teks "Menampilkan X–Y dari Z karyawan (N uang muka)".
- Unit paginasi = **grup karyawan** (bukan kartu) supaya header grup tidak terbelah antar halaman.
- Paginasi sisi klien (server mengembalikan seluruh outstanding; lihat Keputusan teknis #4). Ganti tab/cabang → halaman 1.
- Total grup/kartu pada header mengikuti tab aktif (dihitung klien dari `items` terfilter); kartu ringkasan & panel komposisi **selalu** menampilkan total tanpa filter tab.

### Deep-link aksi (perubahan minimal pada halaman existing)
**Buat LPJ** → `router.push({ name: 'finance-transactions-cash-advance-lpj-create', query: { employee_id, employee_name, ref_transaction_no } })`.
`CashAdvanceLPJCreateView.vue` saat ini **tidak** membaca query param (hanya `useRouter`). Perubahan minimal:
1. `useRoute()`; di `onMounted`, bila `route.query.employee_id` & `employee_name` ada → panggil `searchEmployees(employee_name)` (lookup hanya mencari berdasar nama), cari hasil dengan `employee_id` persis sama → set `selectedEmployee` (watch yang ada memicu `loadOpenCA`).
2. `loadOpenCA` menerima argumen opsional `preselectTransactionNo`; setelah `openCAOptions` terisi, `selectedOpenCA = openCAOptions.find(o => o.transaction_no === preselect)` (watch `selectedOpenCA` yang ada mengisi nominal & keterangan).
3. Query param hanya **prefill UI**; semua validasi & scope cabang tetap di server saat submit. Bila karyawan/UM tidak ditemukan → form tetap kosong (tanpa error keras; boleh toast info).

**Lihat riwayat** → `router.push({ name: 'finance-inquiry-cash-advance', query: { account_no } })`.
`CashAdvanceInquiryView.vue` saat ini tidak membaca query. Perubahan minimal: `useRoute()`; di `onMounted` setelah `loadAccounts()`, bila `route.query.account_no` ada di `accounts` (daftar sudah ter-scope cabang oleh BFF) → set `selectedAccount` dan panggil `load()` (rentang default tahun berjalan; UM tua sebelum 1 Jan tampil tanpa awal periode — saldo awal sudah dihitung `beginning_balance`, jadi tetap konsisten). Param tak dikenal → diabaikan.

## Keamanan

- **Menu key per aksi**: baca-saja; satu key `finance.inquiry.cash_advance_monitor` (aksi view). Tidak ada tulis/export. Tombol deep-link bergantung key halaman tujuan (server tetap menegakkan di endpoint tujuan).
- **Scope cabang**: endpoint monitor dan `/branches` di BFF memakai `_resolve_branch` / `_branches_for_session`. `single` → paksa `primary_branch`, cabang lain 403; konsolidasi hanya `all`. report-api tidak mempercayai klien (hanya dipanggil dari BFF; token internal sesuai pola yang ada). Kartu tidak membawa data cabang lain bagi user `single`.
- **Maker-checker / limit nominal**: tidak berlaku (read-only). "Buat LPJ" memakai jalur resmi `save-and-submit` form LPJ yang sudah ada — tidak diubah.
- **Identitas pelaku**: tidak ada tulis; tidak ada `inputer` yang dikembalikan (field `inputer` sengaja **tidak** disertakan di `items`).
- **PII**: hanya nama karyawan, nomor rekening UM, `employee_id` (sudah terlihat di inquiry/LPJ). Tanpa export → tidak ada kolom PII yang keluar sebagai file. Tidak ada logging payload.
- **SQL**: bind parameter; tanpa interpolasi input user; `CAST` bukan `::`.
- **Query param deep-link**: hanya prefill; tidak dipakai di HTML mentah (`v-html` dilarang) dan divalidasi ulang server.
- Brief builder: jangan sentuh `infra/.env`, jangan tulis secret, jangan push/merge, jangan migrasi DB tanpa izin.
- Akhiri build dengan `nuwis-security-reviewer` pada diff (HIGH wajib diperbaiki).

## Strategi uji (data dev: 170 UM semua sudah LPJ → halaman kosong)

1. **Unit (tanpa DB)** — pytest `apps_zakat/report-api/tests/test_cash_advance_monitor.py` untuk `build_monitor(rows)`: batas bucket (30/31/60/61), umur 0, umur negatif→0, total 0 (percent 0), `follow_up`, hitung karyawan distinct, `truncated`, urutan.
2. **E2E curl** `testing/api-e2e/e2e-cash-advance-monitor.sh` (BFF :7000, user `RAIS` single-branch 001, `ADMALLTEST` all-branch): kontrak response (shape/tipe), `MENU_DENIED` untuk user tanpa key, single dikunci cabang (`branch=<lain>` → 403), all boleh `branch=ALL`/spesifik, `/branches`, `requires auth` 401.
3. **Data uji lewat jalur resmi (dev DB saja)** — mode `E2E_SEED_CA=1`: skrip membuat 3 UM via `POST /api/finance/transaction/cash-advance` (save-and-submit) dengan `actual_date` mundur (hari ini − 10, −45, −90) lalu menyetujui sebagai supervisor (`/approve`, tunggu `AUTHORIZED`), memverifikasi: 3 kartu masuk bucket `d0_30`/`d31_60`/`d60_plus`, `follow_up.count=2`; lalu **membuat LPJ** salah satu via `cash-advance-settlement` dan memverifikasi kartu tersebut hilang (has_lpj flip). Mode `E2E_CLEANUP=1` meng-LPJ-kan sisa UM uji sehingga dev kembali kosong. Tanpa flag → hanya tes kontrak/RBAC (aman dijalankan kapan saja). UM tidak bisa dihapus (jejak akuntansi) — data uji dev dibiarkan/di-LPJ-kan, **tidak** menyentuh prod/`isf_auth_zakat`.
   - Alternatif ringan (opsional, di luar skrip): transaksi psql `BEGIN; … ROLLBACK;` hanya memvalidasi SQL view di sesi yang sama; **tidak** bisa dipakai untuk uji end-to-end lewat API (report-api memakai koneksi lain), jadi bukan jalur utama.
4. **Paritas ⇔ form LPJ**: assert tiap kartu monitor muncul di `lookup/open-cash-advance?employee_id=` (konsistensi `has_lpj` vs `returntransactionitemid IS NULL`).
5. **UI-E2E**: tambahkan menu baru ke skenario `testing/ui-e2e/scenarios/finance-menus.mjs` (profil `admall` + 1 profil single) bila skenario itu mengenumerasi menu; verifikasi empty state di dev dan kartu setelah `E2E_SEED_CA=1`.

## Batasan & gap (dicatat, bukan bug)
- **LPJ parsial tidak dihitung**: `has_lpj` biner (`EXISTS cashadvancereturninfo`). UM yang di-LPJ sebagian (`returnamount` < nominal) dianggap selesai dan hilang dari monitor. Perbaikan butuh definisi sisa-saldo per UM; di luar cakupan ini.
- Umur dihitung dari tanggal penyerahan, bukan jatuh tempo; tidak ada SLA per jenis UM.
- Hanya UM berstatus `authstatus='T'`; UM menunggu otorisasi tidak tampil (ada di halaman Otorisasi).
- Nominal bucket memakai `ekuiv` (ekuivalen IDR); data dev seluruhnya IDR, kasus multi-currency tidak diuji.
- `CURRENT_DATE` mengikuti timezone sesi DB.
- Maks 5000 baris outstanding (flag `truncated` + banner peringatan di UI).
- **Portal wakaf**: tidak dibangun (kolom `employee_id` pada view DWH bersifat portal-neutral tetapi hanya di-apply ke zakat dev/prod). Dicatat sebagai gap portal lain.
- **Deploy prod**: urutan = apply `v_program_reports.sql` (DWH) ke `mziss_laz` → deploy report-api/BFF → seed menu → deploy web-vue (lihat prosedur prod deploy). Tidak dilakukan dari sesi ini.
