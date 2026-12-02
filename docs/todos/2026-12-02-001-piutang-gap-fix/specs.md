# Specs: Piutang (Pinjam/Bayar) — Gap Fix

**Dibuat**: 2026-12-02
**Portal**: zakat (`mziss_laz` / `isf_auth_zakat`)
**Workflow type**: Approval (save-and-submit → otorisasi → dispatcher)
**MIGRATION_ANALYSIS**: [../migration-analysis-piutang.md](../migration-analysis-piutang.md)
**Scope**: HANYA gap. Yang sudah ada di `finance/transaction/receivable` dan `finance/inquiry/receivable` dipertahankan.

---

## 1. Status Implementasi Saat Ini

| Fitur legacy | Status | Lokasi |
|---|---|---|
| (Pinjam/Bayar) Piutang — list | ⚠️ ada, data dummy | `ReceivableListView.vue`, api `GET /api/transaction/receivable` |
| (Pinjam/Bayar) Piutang — input | ⚠️ ada, **rusak end-to-end** | `ReceivableCreateView.vue`, `service.create_from_payload` |
| Dispatcher otorisasi `piutang` | ✅ terdaftar | `monitoring/authorization/service.py:38` |
| Daftar Debitur Non Karyawan (fDaftarExternalDebtor) | ❌ tidak ada halaman/menu (endpoint ada tapi query rusak) | — |
| Laporan Piutang Karyawan | ✅ ada | `/finance/reports/employee-receivable` |
| Laporan Piutang Non Karyawan | ✅ ada | `/finance/reports/non-employee-receivable` |
| Inquiry Piutang | ✅ ada | `/finance/inquiry/receivable` |

> DWH view `v_piutang_*` dari MIGRATION_ANALYSIS **tidak dibuat** — laporan sudah dilayani report-api.

---

## 2. Gap yang Ditemukan (diverifikasi ke kode + DB `mziss_laz`, 2026-12-02)

### G1 — Wiring BFF ↔ api-python putus (KRITIS)
| Caller | Memanggil | Kenyataan |
|---|---|---|
| Vue create | `GET /api/finance/transaction/receivable/cash-accounts/` | **Tidak ada di BFF** |
| Vue create | `GET /api/finance/transaction/receivable/gl-accounts/` | **Tidak ada di BFF** |
| BFF `/debtor/` | api `/api/transaction/receivable/debtor/` | api route = `/debtor/lookup` |
| BFF `/debtor-external/` | api `/api/transaction/receivable/debtor-external/` | api route = `/debtor-external/list` |
| BFF `PUT /{transaction_no}` | api `PUT /{transaction_no}` | **Tidak ada di api-python** |
| BFF list/create | path dengan trailing `/` | api route `""` (tanpa slash) → risiko 307 |

### G2 — Query tidak cocok dengan schema DB (KRITIS)
- `INSERT accountreceivable (... isactive, createddate, createdby)` → kolom **tidak ada**. Kolom asli: `accountno, accountreceivabletype, employeeid, employeeidnumber, externaldebtorid, debtorid, partnerid`.
- Tidak membuat baris induk `transaction.financialaccount` (`financialaccounttype='R'`, `accountcode='110201'`).
- `externaldebtor.isactive` → kolom **tidak ada**.
- Format accountno salah: kode `AR-{type}-{id}-{seq}`; legacy:
  - Karyawan (E): `AR.{branch}.IDR.{employeeid}`
  - Non karyawan (D): `EXT.AR.{seq:07d}`
- `debtor_id` di schema bertipe `str`, di DB `integer`.

### G3 — Tidak ada akuntansi (KRITIS)
Dispatcher hanya insert header `transaction`. Legacy membuat (contoh EAR #1652880):

| item | mutation | refaccountno | accountcode | fundentity | isupdatebalance |
|---|---|---|---|---|---|
| AR | D | `AR.001.IDR.5071975` | 110201 | 4 | T |
| Kas | C | `BANK0013` | 110113 | — | T |

PEAR: AR **C**, lawan **D** (kas, atau GL mis. `530101` bila ChannelType=G).
Yang hilang: `transactionitem`, `accounttransactionitem`, update `financialaccount.balance` (AR + kas), `journal` + `journalitem` + `journalblock`, `transhistoryofchanges`. Pola referensi: `finance/transaction/_shared/commit.py`.

### G4 — Nomor transaksi & batch
- `transaction_no = {tx_code}-{branch}-{yyyy}-{mm}-{dd}` → **tidak unik**; sequence diambil tapi tidak dipakai.
- Legacy: `KK-{yyyy}-{branch}-LAZ-{seq:07d}` (prefix dari kode kas) dan `batchid` dari batch harian; `actualdate` = BatchDate.

### G5 — List & detail
- `debtor_type` selalu `''`, `status` hardcoded `'AUTHORIZED'`, filter `debtor_type` diabaikan.
- Nama debitur diambil dari `donorname` (kosong di data legacy) → legacy simpan di `paidto`.
- Gunakan `authstatus` (`T`/`F`/…) → mapping label.

### G6 — Edit (UPDATE)
Legacy: hapus jurnal → cancel transaksi → buat ulang. Belum ada sama sekali.

### G7 — Daftar Debitur Non Karyawan
Halaman read-only + menu key belum ada.

### G8 — Penamaan
`module='keuangan.piutang.pinjam-bayar'` dan `entity_type='piutang'` melanggar aturan naming English.
`entity_type` dipertahankan (sudah tersimpan di data otorisasi & dipakai Vue), `module` → `finance.transactions.receivable`.

---

## 3. Desain Solusi

### 3.1 api-python — `finance/transaction/receivable/`
```
router.py   GET  ""                      list (fix G5)
            GET  "/debtors"              lookup DEBTOR_ALL        (rename dari /debtor/lookup)
            GET  "/external-debtors"     list ExternalDebtor      (rename, fix kolom)
            GET  "/cash-accounts"        lookup kas/bank          (baru)
            GET  "/gl-accounts"          lookup rekening ledger   (baru)
            GET  "/{transaction_id}"     detail
            POST ""                      save-and-submit          (module → finance.transactions.receivable)
            PUT  "/{transaction_id}"     save-and-submit edit     (baru, payload + original_transaction_id)
service.py  create_from_payload  → panggil posting.post_receivable()
posting.py  (baru) ensure_ar_account, generate_transaction_no, get_or_create_daily_batch,
            insert items (AR + lawan), update balance, create_journal, audit
            cancel_receivable (untuk edit: hapus jurnal + set cancel + reverse balance)
schema.py   debtor_id: int; ReceivableUpdate; hapus fund_entity dari input (selalu 4 di server)
```

**DISCRIMINATORS (wajib dipakai builder)**

| Field | Value | Arti |
|---|---|---|
| `transactioncode` | `EAR` / `PEAR` | Pinjam / Bayar |
| `financialaccounttype` | `R` | Piutang |
| `accountreceivabletype` | `E` / `D` | Karyawan / Non Karyawan (`P` = realisasi, **jangan disentuh**) |
| `debtortype` (debtor_all) | `E` / `X` | Karyawan / Non Karyawan |
| `channel_type` | `C` / `G` | Kas-Bank / Rekening Ledger |
| `fundentity` | `4` | Dana Amil — hardcoded server |
| `accountcode` AR | `110201` | COA Piutang |
| `transactionitemtype` | `A` | item akun |
| `parameterjournalid` | `10` | sesuai legacy |

**Business rules**: EAR auto-create rekening AR; PEAR hanya lookup (error jika belum ada); amount > 0; ChannelType mutual exclusive; DebtorType dari lookup.

### 3.2 BFF — `bff-api/app/modules/finance/transaction.py` (`receivable_router`)
Samakan path dengan api-python, tambah `/cash-accounts`, `/gl-accounts`, `/external-debtors` (menu baru), perbaiki `PUT /{transaction_id}`. Semua `require_menu('finance.transactions.receivable')` kecuali external-debtors list (`finance.receivable.external_debtors` atau transaksi).

### 3.3 Seed — `isf_auth_zakat`
Menu baru: `finance.receivable.external_debtors` — "Daftar Debitur Non Karyawan" → `/finance/receivable/external-debtors`
Roles: SPVKEU, KEU, ACC, SPVACC.

### 3.4 Vue
- `ReceivableCreateView.vue`: endpoint baru, `debtor_id` number, mode edit (`/finance/transactions/receivable/:id/edit`), `v-show` toggle ChannelType, tampilkan TransactionNo setelah sukses.
- `ReceivableListView.vue`: kolom Jenis Debitur + Status dari API, filter debtor_type, tombol Edit (v-if menu).
- `ExternalDebtorListView.vue` (baru): read-only, Paginator di atas, search.

### 3.5 Alur
```mermaid
sequenceDiagram
  participant V as Vue
  participant B as BFF
  participant A as api-python
  participant O as authorization
  participant D as mziss_laz
  V->>B: POST /api/finance/transaction/receivable
  B->>A: POST /api/transaction/receivable
  A->>O: save_and_submit(entity_type=piutang)
  O-->>V: PENDING / AUTO-AUTHORIZED (limit)
  O->>A: dispatcher create_from_payload
  A->>D: batch, AR account, transaction, items, balance, journal, audit (1 DB tx)
```

---

## 4. Out of Scope
- Laporan piutang karyawan / non karyawan (sudah ada).
- CRUD master ExternalDebtor (legacy hanya query list).
- `accountreceivabletype='P'` (piutang realisasi penyaluran).
- Portal wakaf.

## 5. Risiko / Pertanyaan Terbuka
1. **Format nomor transaksi**: ikut legacy `KK-…` (butuh kode kas dari cash account) atau prefix baru `EAR-/PEAR-` + sequence? → usulan: ikut legacy.
2. **Data PENDING lama** dengan payload `debtor_id` string — dispatcher harus cast ke int.
3. Menu key external debtors: `finance.receivable.external_debtors` vs taruh di `finance.parameters.*`? → usulan pertama.
