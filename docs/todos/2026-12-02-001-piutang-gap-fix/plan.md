# Plan: Piutang (Pinjam/Bayar) — Gap Fix
**Dibuat**: 2026-12-02
**Target Portal**: zakat
**Specs**: [specs.md](specs.md)

## Urutan Eksekusi
Layer 1 + 2 paralel → Layer 3 (butuh path api final) → Layer 4 (butuh menu_key + endpoint) → Layer 5–6.

---

## Layer 1 — DB (nuwis-db-migrator) — SKIP
Tidak ada tabel/kolom baru. Semua tabel sudah ada (diverifikasi `\d` di `mziss_laz`).
- [ ] Verifikasi sequence: `transaction.seq_accountno`, `seq_transaction`, `seq_transactionnumber`, sequence transactionitem/journal (ambil dari `_shared/commit.py`)

## Layer 2 — Seed (nuwis-seed-gen, flash)
- [ ] `infra/db/migrations/seed/seed-menu-receivable-external-debtors.sql`
  - menu `finance.receivable.external_debtors` → `/finance/receivable/external-debtors`
  - role_menu: SPVKEU, KEU, ACC, SPVACC
- [ ] `shared/constants/menu-keys.ts`, `modules/finance/menu.ts`, `modules/finance/routes.ts` (3-way consistency)

## Layer 3 — api-python (nuwis-python-builder, flash) — terima DISCRIMINATORS dari specs §3.1
- [ ] `schema.py`: `debtor_id: int`, `ReceivableUpdate`, hapus `fund_entity` input
- [ ] `posting.py` (baru): ensure_ar_account (financialaccount + accountreceivable, format legacy), daily batch, nomor transaksi unik, transactionitem + accounttransactionitem (AR D/C + lawan), update balance, journal + journalitem + journalblock, transhistoryofchanges; `cancel_receivable()`
- [ ] `service.py`: `create_from_payload` → posting (cast debtor_id int, tolak `fund_entity≠4`); list fix (debtor_type, status dari authstatus, filter debtor_type, nama dari paidto); `list_external_debtors` hapus `isactive`, tambah search + pagination; lookup cash/GL account
- [ ] `router.py`: route baru `/debtors`, `/external-debtors`, `/cash-accounts`, `/gl-accounts`, `PUT /{transaction_id}`; `module='finance.transactions.receivable'`
- [ ] Dispatcher edit: cancel lama + posting baru dalam 1 DB transaction
- [ ] pytest: `tests/finance/test_receivable_posting.py` (EAR auto-create AR, PEAR tanpa AR → error, jurnal seimbang D=C, channel G)

## Layer 4 — BFF (nuwis-bff-builder, flash)
- [ ] `receivable_router`: samakan path (tanpa trailing slash mismatch), tambah `/cash-accounts`, `/gl-accounts`, `/external-debtors`, fix `PUT /{transaction_id}`

## Layer 5 — Vue (nuwis-ui-builder, flash)
- [ ] `ReceivableCreateView.vue`: endpoint baru, mode edit, tampilkan TransactionNo
- [ ] `ReceivableListView.vue`: kolom Jenis Debitur/Status, filter debtor_type, tombol Edit
- [ ] `ExternalDebtorListView.vue` (baru)
- [ ] route `/finance/transactions/receivable/:id/edit`

## Layer 6 — Test & Validasi
- [ ] `testing/api-e2e/e2e-receivable.sh` (nuwis-test-gen): login ACC → lookup debtor/cash → create EAR → approve → list → create PEAR → edit → external-debtors
- [ ] nuwis-validator: parity vs MIGRATION_ANALYSIS + cek jurnal di DB

## Apply
```bash
psql -U transaction -d isf_auth_zakat -f infra/db/migrations/seed/seed-menu-receivable-external-debtors.sql
cd infra && podman-compose -f docker-compose.zakat.yml restart api-python bff-api web-vue
bash testing/api-e2e/e2e-receivable.sh
```

## Commit
`[RECOVERY] fix(receivable): perbaiki wiring, posting jurnal, dan edit piutang` (+ commit terpisah untuk seed/UI)
