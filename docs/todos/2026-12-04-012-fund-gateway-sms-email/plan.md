# plan — Fund Gateway SMS & Email

**Tanggal:** 2026-12-04 · **Status:** MENUNGGU keputusan user (D1–D9 di SUMMARY.md). Tidak ada kode/migrasi dijalankan.
Urutan eksekusi (setelah gerbang konfirmasi): **Fase 1 (Opsi A)** → **Fase 2 (Opsi B)** → **Fase 3 (Opsi C)**. Tiap fase bisa berhenti sendiri.
Build lewat `/nuwis-migrate fund --portal=zakat` (worktree per grup, bukan di sesi analisis); migrasi DB/seed/restart hanya dengan persetujuan user.

## Fase 0 — Gerbang keputusan
- [ ] User menjawab D1–D9 (SUMMARY.md)
- [ ] nuwis-architect memutuskan mapping role AMBIGU `PHP`, `SPVPHP`, `SPVADM` → role isf-app
- [ ] Rotasi kredensial lama (Zenziva, SMTP/Gmail, root legacy) — tindakan operasional oleh user (bukan oleh agent)

## Fase 1 — Opsi A: template + log read-only
### db-migration
- [ ] Tidak ada tabel baru. Cek index `fund.smslog(log_date)`; jika tidak ada → usulkan `CREATE INDEX CONCURRENTLY` (butuh persetujuan; 437k baris)
### api-python (`app/modules/fundraising/notification/`: `router.py`, `service.py`, `schema.py`, `repo.py`)
- [ ] `GET/PUT /templates/{kind}` (versioning append-only, validasi panjang SMS≤160 / subject≤30 / body≤2000, `require_actor`)
- [ ] `GET /templates/{kind}/placeholders` (+ riwayat opsional)
- [ ] `GET /sms/logs` (legacy `smslog` ⟕ `donor` ⟕ `enum_int[eSMSContent]`, filter tanggal wajib, paginated, tanggal ISO)
- [ ] `GET /sms/logs/export` (xlsx via `shared/xlsx.py`, status tak dikenal tidak error)
- [ ] `GET /sms/logs/deleted` + export (`smslogdeleted`)
- [ ] pytest: validasi template, versioning (satu aktif), status mapping, filter tanggal, 422 tanpa tanggal
### bff-api (`app/modules/fundraising/notification.py`)
- [ ] route proxy dgn `require_menu('fundraising.sms.*' / 'fundraising.email.*')`, `inputer_id` dari session, export stream + `Content-Disposition`
- [ ] test authz (MENU_DENIED, tanpa session → 401)
### seed (nuwis-seed-gen)
- [ ] `isf_auth.menu` + `role_menu_permission` untuk: sms.template-donation, sms.template-birthday, sms.log, sms.log-deleted, email.template-donation, email.template-birthday (+ sisanya di fase berikut) — role sesuai D-role; apply ke `isf_auth_zakat` (user logout/login)
### web-vue (`modules/fundraising/`)
- [ ] `MENU_KEYS` + `menu.ts` group "SMS Gateway"/"Email Gateway" + `routes.ts` (`meta.menu_key`)
- [ ] `SmsTemplateView`, `EmailTemplateView` (counter karakter, placeholder chip), `SmsLogView` (tanpa auto-load, Paginator atas, export), api client + types (`vue-tsc`)
### e2e
- [ ] `testing/api-e2e/e2e-fund-gateway-log.sh` (template get/put, log list/export, authz negatif)

## Fase 2 — Opsi B: outbox + adaptor SMS
### db-migration (nuwis-db-migrator)
- [ ] `infra/db/migrations/…/V###__fund_notification_outbox.sql` (spec 5.2; `CAST` bukan `::`; portal zakat saja; unik `idempotency_key`; index status/next_attempt)
### api-python
- [ ] `providers/base.py` (protocol), `providers/zenziva.py` (httpx, TLS verify, env creds), `providers/null.py`; factory via `NOTIFICATION_SMS_PROVIDER` (default `null`)
- [ ] `config.py` env: `NOTIFICATION_SMS_PROVIDER`, `NOTIFICATION_ZENZIVA_*`, `NOTIFICATION_BULK_MAX`, `NOTIFICATION_DAILY_MAX`, `NOTIFICATION_BIRTHDAY_ENABLED` (+ `.env.example` tanpa nilai rahasia)
- [ ] `recipients_repo.py` (SQL parametrik: donasi per tanggal 5-JOIN, HC batch, semua donor ber-HP, ulang tahun); normalisasi nomor (08→62)
- [ ] `render.py` (`[NOMINAL]`, `[PERIODE]`, `[NAMA]`, potong 160) + unit test parity vs contoh legacy
- [ ] `POST /generate/*`, `POST /sms/send`, `POST /outbox/enqueue` (re-generate server-side, idempotent), `GET /outbox/batches/{id}`, cancel
- [ ] `worker.py` (claim `FOR UPDATE SKIP LOCKED`, retry+backoff, status `99` non-retry, sweeper `SENDING`→`UNKNOWN`) didaftarkan di `lifespan` (`main.py`) — pola `run_sweeper_forever`
- [ ] Penulisan balik HC (`humancapitalbatchitem.smslog_id/time`) sesuai D7
- [ ] Log gabungan (legacy + outbox) & hapus log (soft delete, ADMIN, alasan, audit)
- [ ] `scheduler.py` birthday (advisory lock, idempotency key harian, flag default off)
- [ ] pytest: idempotensi (enqueue 2×), klaim konkuren (2 worker), retry/backoff, non-retryable, NullProvider, scope cabang, batas harian, import Excel (error per baris), render
### bff-api
- [ ] route generate/enqueue/send/batches/cancel/delete; `branch_scope` + `inputer_id`; upload xlsx dibatasi (ukuran, content-type)
- [ ] test authz + 403 BRANCH_DENIED (jika D4=ya)
### seed
- [ ] key: sms.generate-donation-hc, sms.generate-donation, sms.generate-bulk, sms.send (+ aksi create/delete untuk log)
### web-vue
- [ ] `SmsGenerateHcView`, `SmsGenerateDonationView`, `SmsGenerateBulkView` (+ import Excel & unduh template), `SmsSendView` (pilih donor via SearchSelect atau nomor manual), progress batch (poll 5 dtk, `useFetch`), konfirmasi Modal jumlah penerima, nomor ter-mask
- [ ] `SmsLogView` mode deleted + aksi hapus (v-if action delete)
### e2e
- [ ] `testing/api-e2e/e2e-fund-gateway-sms.sh` (NullProvider: generate → enqueue → batch SENT; enqueue ulang = skipped_duplicates; authz negatif; tanpa SMS nyata)
- [ ] `/nuwis-verify fund-gateway-sms-email` (parity + security review, `/nuwis-security`)

## Fase 3 — Opsi C: Email (hanya bila D2 = email dipakai)
### api-python
- [ ] `providers/smtp.py` (STARTTLS, env password), `GET/PUT /email/sender` (+ test), `POST /generate/email-donation`, `/generate/email-bulk` (perbaiki join korporat), enqueue channel=email, log email (menu tambahan "Email Log" — baru, bukan di legacy; konfirmasi D3)
- [ ] email birthday (baru) hanya bila D3=ya
- [ ] pytest: SMTP provider dengan server palsu (aiosmtpd) — tanpa kirim nyata
### bff/seed/web-vue
- [ ] key email.* ; `EmailSenderSettingView` (password tidak ditampilkan/diubah dari UI), `EmailGenerateView`
### e2e
- [ ] `testing/api-e2e/e2e-fund-gateway-email.sh`

## Rollout
- [ ] Produksi: `NOTIFICATION_SMS_PROVIDER=zenziva` + kredensial hanya setelah user setuju & uji 1 nomor sendiri
- [ ] Matikan proses terjadwal legacy (`sms_milad_generator.py`) saat scheduler baru dinyalakan → **jangan jalan dobel**
- [ ] Update panduan operator `/nuwis-userguide` untuk menu gateway
- [ ] Commit: tag `[FUND-GATEWAY]` (tag baru, `[TAG] type(scope): subject`)
