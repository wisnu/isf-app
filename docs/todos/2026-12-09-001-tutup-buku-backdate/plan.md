# Plan: Tutup Buku & BackDate (+ prasyarat posting & report-api)
**Dibuat**: 2026-12-09
**Target Portal**: zakat
**Spec**: `specs.md` (folder ini) — semua rujukan "§" menunjuk ke sana.

## Urutan Eksekusi & Paket Kerja Paralel

Lima paket, masing-masing di **git worktree terpisah** (lingkungan herdr: `hc run --bg --name <paket> --cwd <worktree> -- claude --agent <agent>`,
lihat `.claude/rules/herdr-subagents.md`). File antar paket **tidak bertabrakan** kecuali yang disebut "titik sambung".

| Paket | Agent | Isi | Bergantung pada | Titik sambung |
|---|---|---|---|---|
| **P1** Posting | nuwis-python-builder (sonnet/opus — logika GL) | `app/shared/accounting/*` + 13 file posting + 5 jalur hapus/ubah + GA + backfill SQL + pytest | — (mulai dulu) | P2 meng-import `app/shared/accounting/close_lock.py` & `period_guard.py` |
| **P2** Closing | nuwis-python-builder + nuwis-db-migrator | modul `finance/closing/*`, DDL 015/016, registry otorisasi, saklar config, pytest | antarmuka P1 (`close_lock`) — boleh mulai paralel dengan **stub** kontrak di bawah | `finance/monitoring/authorization/service.py` (hanya P2 yang mengubah) |
| **P3** Report | nuwis-python-builder | report-api TB/Neraca/Arus Kas/PD/Buku Besar + pytest | — | — |
| **P4** BFF + Seed | nuwis-bff-builder + nuwis-seed-gen | `bff-api/.../closing.py`, `monitoring.py`, `main.py`, 2 seed | kontrak endpoint §Endpoint (tidak perlu kode P2) | — |
| **P5** UI | nuwis-ui-builder | halaman + modal + renderer + registry menu | kontrak BFF (P4) | `types/authorization.ts`, `AuthorizationView.vue`, `SubmissionHistoryView.vue` (hanya P5) |

Kontrak antarmuka P1 → P2 (dibekukan sekarang, agar paralel):
```python
# app/shared/accounting/close_lock.py
CLOSE_LOCK_NAME = 'isf:accounting_close'
async def acquire_close_lock(conn) -> None    # SELECT pg_advisory_xact_lock(hashtext($1))
async def acquire_posting_lock(conn) -> None  # SELECT pg_advisory_xact_lock_shared(hashtext($1))
# app/shared/accounting/period_guard.py
class PeriodClosedError(ValueError): ...
async def assert_posting_date_open(conn, tx_date: date) -> dict  # {fl_accountingyear, fl_accountingperiode, periode_code}
```
P2 membuat `close_lock.py` **hanya bila** P1 belum merge — gunakan isi identik di atas; konflik merge diselesaikan dengan memilih versi P1.

Urutan merge: **P1 → P3 → P2 → P4 → P5**. Aturan keras: lingkungan mana pun dengan `ACCOUNTING_CLOSE_ENABLED=true` wajib sudah memuat P1 + P3.

---

## Layer 0 — Gate keputusan (sebelum coding)

- [ ] Jawab pertanyaan terbuka di `AGENT-REPORT.md` (Q1–Q10) — minimal Q1 (posting isf-app di produksi?), Q2 (saklar cek periode), Q3 (62 transaksi tanpa jurnal), Q7 (tanggal jurnal hc_zis).
- [ ] ADR `docs/adr/00NN-tutup-buku-isf-app.md`: saklar produksi off, cek periode tidak digating, tidak auto-create accountinstance, B7 hari kerja, CPA gabung (deviasi legacy), tabel `accounting_close_run`.

---

## P1 — Helper accountinstance + cek periode + semua jalur posting + backfill (nuwis-python-builder)

Worktree: `../isf-app-wt/tb-p1`. Path relatif `apps_zakat/api-python/`.

- [ ] `app/shared/accounting/__init__.py`, `close_lock.py`, `period_guard.py`, `account_instance.py` sesuai §"Prasyarat P1" (pesan error persis spec).
- [ ] Resolver GL: `gl_for_cash_account`, `gl_for_collection` (PHP_* per fund_entity), `gl_for_distribution` (port `L:script_modules/FinancialAccount.py:193-…`, `glinterfaceidentifier`), validasi akun detail.
- [ ] Ubah 21 INSERT `journalitem` (tabel §P1 #1–21): `fl_account`=GL, `subaccountcode`=nomor rekening, `accountinstance_id`, `nilai_kurs=1`, `kode_kurs='BOOKING'`, `journalitemtype='V'`; `journal_date` tanggal murni; isi `journal.periode_code/fl_accountingperiode/fl_accountingyear` dari `tx_date`.
- [ ] Panggil `assert_posting_date_open(conn, tx_date)` di dalam transaksi posting, **sebelum** INSERT, di 13 file + `gl_posting.py` (ganti `validate_accounting_period`).
- [ ] Cek periode di jalur hapus/ubah: `transaction_history/delete.py`, `zis_multi_bank/commit.py:delete_from_payload`, `hc_zis/commit.py:delete_from_payload` & `update_date_from_payload` (tanggal lama + baru; isi `periode_code`), `receivable/posting.py:cancel_receivable`.
- [ ] `hc_zis` journal_date = tanggal transaksi payload (setelah Q7 dijawab); `_shared/commit.py` tanpa fallback `now`.
- [ ] Perbaiki `transaction_history/service.py:179` (`isposted`, `transactionid`).
- [ ] Saklar opsional `ACCOUNTING_PERIOD_CHECK_ENABLED` (bila Q2 = ya) di `app/shared/config.py` — **koordinasi**: P2 juga menambah field di file ini → P1 menambah baris tepat di bawah `jobdesk_repo_dir`, P2 di bawahnya lagi (konflik trivial).
- [ ] **Parity GL**: untuk tiap kode transaksi (SD001/penghimpunan, DD001/penyaluran, GT/umum, TI, EAR/PEAR, amil, SDMULTI, HC, LPJ) buat 1 transaksi uji di DB tes dan bandingkan baris `journalitem` (`fl_account`, D/K, nominal) dengan jurnal legacy setara (SELECT contoh dari `mziss_laz_dev` 2026). Catat hasil di `docs/todos/2026-12-09-001-tutup-buku-backdate/parity-gl.md`. Kaki amil (`parameterjournal C10/C15`) yang belum ada → laporkan, jangan diam.
- [ ] Backfill `infra/db/migrations/transaction/017_backfill_journalitem_accountinstance.sql` (Bagian A dry-run / B update idempoten / C verifikasi) — **jangan dijalankan** oleh builder.
- [ ] Pytest `tests/test_shared_accounting_period_guard.py`: tidak ada di kalender, status C (lalu & libur), A, O, < aktif, lock shared dipanggil.
- [ ] Pytest `tests/test_shared_accounting_account_instance.py`: GL valid/tidak detail, instance hilang → pesan legacy, cash interface kosong, collection per fund_entity, batch lookup.
- [ ] Pytest regresi per jalur (minimal: fund_collection, fund_distribution, general, receivable, upload _shared, GA) memastikan INSERT memuat `accountinstance_id` & `nilai_kurs`, dan tanggal tertutup → error.

**Kriteria selesai P1**: semua pytest hijau; `grep -rn "INSERT INTO transaction.journalitem" app` → setiap INSERT memuat `accountinstance_id` dan `nilai_kurs`; parity-gl.md tanpa selisih yang tak dijelaskan.
```bash
cd ../isf-app-wt/tb-p1
sudo -n docker run --rm -v "$PWD/apps_zakat/api-python":/app -w /app isf-zakat-api-python:dev \
  python -m pytest tests/test_shared_accounting_period_guard.py tests/test_shared_accounting_account_instance.py -v
sudo -n docker run --rm -v "$PWD/apps_zakat/api-python":/app -w /app isf-zakat-api-python:dev python -m pytest -q
```
(Ingat memori: `docker exec` pytest di container berjalan memberi 401 palsu — pakai `docker run` di worktree.)

---

## P2 — Modul closing api-python + DDL + registry (nuwis-db-migrator → nuwis-python-builder)

Worktree: `../isf-app-wt/tb-p2`.

### DB (nuwis-db-migrator)
- [ ] `infra/db/migrations/transaction/015_accounting_close_run.sql` — DDL persis §Database.
- [ ] `infra/db/migrations/transaction/016_accounting_close_indexes.sql` — index opsional (IF NOT EXISTS; catatan CONCURRENTLY produksi).

**Apply (dev saja, oleh operator/architect setelah review)**:
```bash
bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/transaction/015_accounting_close_run.sql'
```
(Pastikan DSN menunjuk `mziss_laz_dev`; cek `SELECT current_database()` dulu.)

### api-python (`apps_zakat/api-python/app/modules/finance/closing/`)
- [ ] `schema.py` — model respons status/precheck/pending.
- [ ] `service.py` — `get_status()`, `list_pending()`, `list_runs(limit=10)`, `today_wib()`, `last_closed_date()`, rencana chunk (fungsi murni `plan_chunks(active, process_date, calendar)`).
- [ ] `precheck.py` — `precheck_close(conn, from_date, process_date) -> list[Issue]` (14 kode isu, tabel precheck spec) + registry `POSTING_ENTITY_DATE` (fail-closed).
- [ ] `authorization.py` — `canonical_close_payload`, `canonical_backdate_payload`, `close_day_submit_guard`, `backdate_submit_guard` (hold bersama + lock `acc_close:submit` + stempel `run_token`/`summary`), `dispatch_close_day` (langkah S0–S8 + resume rule + heartbeat), `dispatch_backdate` (D0–D9). Semua SQL `timeout=600`, `CAST`, parameter bind.
- [ ] `router.py` — `GET /finance/closing/status`, `/precheck`, `/pending`; daftarkan di `app/main.py` (`prefix="/api"`).
- [ ] `app/shared/config.py` — `accounting_close_enabled: bool = False`.
- [ ] `finance/monitoring/authorization/service.py` — `register_dispatcher('accounting_close_day'|'accounting_backdate', …)` di `_register_defaults`; 2 baris `_HOLD_GUARD_PROVIDERS`.
- [ ] `finance/master/accounting_period/authorization.py` — `dispatch_day_update` & `day_update_submit_guard` memanggil `acquire_posting_lock(conn)` (shared) agar tidak berjalan bersamaan dengan chunk tutup buku.
- [ ] Pytest `tests/test_closing_plan_chunks.py` (fungsi murni: 1 hari, lintas bulan, libur awal bulan, lintas tahun, tidak ada hari berikut).
- [ ] Pytest `tests/test_closing_authorization.py` (mock DB): saklar off → 409 di guard & dispatcher; V3/V4/V5/B3/B4/B5/B7; hold bersama 409; payload asing dibuang; `run_token` distempel; resume rule.
- [ ] Pytest `tests/test_closing_sql_parity.py` (opsional, butuh DB tes): S2/S3 pada data sintetis 2 instance I + 1 CPA dengan jurnal langsung → satu baris CPA per tanggal, kumulatif benar; tanpa jurnal langsung = hasil SQL legacy.

**Kriteria selesai P2**: pytest hijau; endpoint status/precheck jalan di dev dengan `ACCOUNTING_CLOSE_ENABLED=false` dan `true`; precheck dev `2026-01-01` melaporkan `TXN_WITHOUT_JOURNAL` (2).
```bash
cd ../isf-app-wt/tb-p2
sudo -n docker run --rm -v "$PWD/apps_zakat/api-python":/app -w /app isf-zakat-api-python:dev \
  python -m pytest tests/test_closing_plan_chunks.py tests/test_closing_authorization.py -v
```

---

## P3 — report-api anti hitung ganda (nuwis-python-builder)

Worktree: `../isf-app-wt/tb-p3`. File: `apps_zakat/report-api/app/modules/finance/reports/service.py` (+ router bila perlu meneruskan `last_closed_date`).

- [ ] `_last_closed_date()` + fungsi murni `_split_range(begin, end, L)`.
- [ ] `trial_balance` / `_tb_per_instance_sql` — rumus §P3 (opening/mutasi/closing), `with_journal = end > L`, tambah `last_closed_date` ke respons.
- [ ] `balance_sheet` / `_neraca_balance_cte` — `DB_cum(min(t,L)) + Δj(L+1..t)` (now & prev).
- [ ] `_balancesum_balance` (Arus Kas AK_BAL, Perubahan Dana PD_BAL) — tambah Δj ekuiv + cermin CPA.
- [ ] `_gl_opening` (Buku Besar) — tambah Δj ekuiv `L+1..begin−1`.
- [ ] Pytest `apps_zakat/report-api/tests/test_closing_aware_balances.py`: `_split_range` semua kasus; SQL dipanggil dengan batas tanggal yang benar (mock `fetch_all_dwh`).
- [ ] Verifikasi manual dev (SELECT): TB `2025-12-01..2025-12-31` sebelum = sesudah; TB `2026-01-01..2026-01-31` debit/kredit = Σ jurnal Jan.

**Kriteria selesai P3**:
```bash
cd ../isf-app-wt/tb-p3
sudo -n docker run --rm -v "$PWD/apps_zakat/report-api":/app -w /app isf-zakat-report-api:dev python -m pytest -q
```

---

## P4 — BFF + Seed (nuwis-bff-builder, nuwis-seed-gen)

Worktree: `../isf-app-wt/tb-p4`.

### BFF (`apps_zakat/bff-api/app/`)
- [ ] `modules/finance/closing.py` — 5 route §Endpoint bff-api; `CloseDayBody`/`BackdateBody` `extra="forbid"`; validasi ISO; `notes` ≤ 200, `reason` 10–200; payload `action`; `_submit` + audit metadata (pola `accounting_period.py`).
- [ ] `main.py` — include router.
- [ ] `modules/finance/monitoring.py` — `_ENTITY_MENU`, `_APPROVER_MENU_FINANCE_CLOSING`, `_ENTITY_APPROVER_MENU`, `_GLOBAL_ONLY_ENTITIES`.
- [ ] Pytest BFF `tests/test_finance_closing.py`: tanpa menu 403; single-branch non-001 403 `BRANCH_DENIED`; field asing 422; reason kosong 422; upstream dipanggil dengan entity benar; SPVACC masuk `deny_entity_type` untuk 2 entity.

### Seed (nuwis-seed-gen) — DB dev saja
- [ ] `infra/db/migrations/seed/seed-menu-closing.sql` → `isf_auth_zakat_dev`: 4 menu (sort 1171–1174, cek ulang max) + role_menu_permission matriks §RBAC + bump `menu_cache_version`.
- [ ] `infra/db/migrations/seed/seed-entity-config-closing.sql` → `mziss_laz_dev`: 2 baris `otorisasi.entity_config` (module `keuangan`, level 1, menu_key `finance.monitoring.authorization`). Apply **setelah** kode P2 berjalan.
- [ ] 3-way consistency: `menu-keys.ts` (P5) ↔ route `meta.menu_key` ↔ seed.

**Apply (dev)**:
```bash
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/seed-menu-closing.sql'
# pastikan current_database() = isf_auth_zakat_dev (BUKAN isf_auth_zakat produksi)
```

**Kriteria selesai P4**:
```bash
cd ../isf-app-wt/tb-p4
sudo -n docker run --rm -v "$PWD/apps_zakat/bff-api":/app -w /app isf-zakat-bff-api:dev python -m pytest tests/test_finance_closing.py -v
```

---

## P5 — UI (nuwis-ui-builder; skill `vue-primevue-zakat-ui` + `vue-best-practices`)

Worktree: `../isf-app-wt/tb-p5`. Path `apps_zakat/web-vue/src/`.

- [ ] `shared/constants/menu-keys.ts` — 4 key.
- [ ] `modules/finance/routes.ts` — `/finance/closing`, name `finance-closing`, `meta: { title: 'Tutup Buku', menu_key, domain: 'finance' }`.
- [ ] `modules/finance/menu.ts` — item "Tutup Buku" terakhir di grup **Transaksi** (parity legacy Transaksi → Tutup Buku).
- [ ] `modules/finance/views/closing/ClosingView.vue` — kartu status, Alert saat `enabled=false`, pending + progres (auto-refresh 5 dtk selama PROCESSING), riwayat run (pagination atas bila > 25), tombol v-if sub-key menu.
- [ ] `CloseDayModal.vue` — `DateField` (default hari aktif, maks `max_process_date`), "Periksa" (GET precheck, tanpa auto-load), daftar isu, catatan, "Ajukan" aktif bila `ok`.
- [ ] `BackdateModal.vue` — `DateField` (maks `last_closed_date`), alasan wajib, peringatan penghapusan daily balance.
- [ ] `types/authorization.ts` — `ENTITY_APPROVER_MENU` + 2 entity → `finance.approval.closing`.
- [ ] `components/authorization/payload/ClosingPayload.vue` + `index.ts`.
- [ ] `views/monitoring/AuthorizationView.vue` & `SubmissionHistoryView.vue` — opsi filter "Tutup Buku", "BackDate" + ringkasan baris.
- [ ] Semua async: loading + toast sukses/gagal + `finally`; tanggal tampil `dmy()`; tanpa `alert/confirm`.
- [ ] Vitest komponen modal (validasi alasan, tombol ajukan disabled tanpa precheck ok).

**Kriteria selesai P5**:
```bash
cd ../isf-app-wt/tb-p5
sudo -n docker run --rm -v "$PWD/apps_zakat/web-vue":/app -w /app isf-zakat-web-vue:dev npx vue-tsc --noEmit
sudo -n docker run --rm -v "$PWD/apps_zakat/web-vue":/app -w /app isf-zakat-web-vue:dev npx vitest run src/modules/finance/views/closing
```

---

## Layer Infra

- [ ] `infra/docker-compose.zakat.yml` api-python: `ACCOUNTING_CLOSE_ENABLED: ${ACCOUNTING_CLOSE_ENABLED_ZAKAT:-false}` (P2).
- [ ] `infra/.env` dev host: `ACCOUNTING_CLOSE_ENABLED_ZAKAT=true` (operator, bukan commit).
- [ ] `infra/EASYPANEL_ZAKAT_DEPLOY.md`: catatan "jangan set true sampai cutover" (P2).

---

## Layer 6 — Test & Security

- [ ] `testing/api-e2e/e2e-closing.sh` (template ada; nuwis-test-gen melengkapi assert detail setelah P2/P4 merge).
- [ ] Pytest P1–P4 hijau di worktree masing-masing dan setelah merge ke satu branch.
- [ ] Security review (`/nuwis-security tutup-buku-backdate`) lulus **tanpa HIGH** — fokus: bypass maker-checker, branch global, double posting dailybalance, race posting vs chunk, payload asing.
- [ ] `/nuwis-verify tutup-buku-backdate` (E2E + parity S2/S3 vs SQL legacy).

---

## Verifikasi (dev)

```bash
# 1) Restart setelah merge semua paket (lihat memory dev-environment)
cd /home/ubuntu/workshop/isf-app/infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml up -d

# 2) E2E non-destruktif (password dari env, jangan ditulis di script)
MAKER_USER=<SPVACC all/001> CHECKER_USER=<ADM, beda orang> NOMENU_USER=HADI E2E_PASS=... \
  BASE_URL=https://isf-zakat.ekyqmp.easypanel.host bash testing/api-e2e/e2e-closing.sh

# 3) E2E destruktif (tutup 1 hari lalu BackDate kembali) — hanya bila precheck hari aktif ok
E2E_ALLOW_CLOSE=1 MAKER_USER=... CHECKER_USER=... NOMENU_USER=... E2E_PASS=... bash testing/api-e2e/e2e-closing.sh
```

- [ ] E2E lulus (non-destruktif), dan destruktif bila data dev mengizinkan (lihat specs §Cara Uji butir 3).
- [ ] Login manual SPVACC → menu Transaksi → Tutup Buku tampil; ADM melihat halaman tanpa tombol ajukan.
- [ ] Parity numerik dailybalance 1 hari vs SQL legacy (specs §Cara Uji butir 5).
- [ ] TB/Neraca dev setelah tutup 1 hari = sebelum tutup (tidak berubah angka, hanya sumbernya).

## Runbook Cutover Produksi (catatan, dieksekusi terpisah)

1. Rilis P1 + P3 (cek periode aktif, posting mengisi instance) — saklar closing tetap `false`.
2. Jalankan backfill dry-run di produksi → keputusan BackDate legacy bila ada baris terdampak di hari tertutup.
3. Matikan menu legacy TR0037/BackDate (AllowedGroups `HIDDEN`), pastikan tidak ada proses legacy berjalan.
4. Set `ACCOUNTING_CLOSE_ENABLED_ZAKAT=true`, restart api-python, apply seed menu + entity_config produksi (instruksi eksplisit user).
5. Tutup buku pertama oleh SPVACC → ADM; pantau `accounting_close_run`.
