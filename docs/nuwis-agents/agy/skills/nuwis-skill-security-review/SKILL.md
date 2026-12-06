---
name: nuwis-skill-security-review
description: >-
  Metodologi security review isf-app (diadaptasi dari anthropics/claude-code-security-review): checklist require_menu, resolve_branch/branch_scope, IDOR, SQL param $n, maker-checker otorisasi, secret/PII di log & audit_log, v-html, filter false positive, confidence >= 8. Gunakan saat me-review diff/PR/fitur dari sisi keamanan.
---

# Skill: nuwis-skill-security-review
## Metodologi Security Review isf-app (diadaptasi dari anthropics/claude-code-security-review)

---

## Tujuan

Menemukan kerentanan **yang benar-benar bisa dieksploitasi** dan **baru diperkenalkan** oleh
perubahan (diff / fitur). Bukan code review umum, bukan audit hardening.

- Laporkan hanya temuan dengan confidence ≥ 8/10
- Lebih baik melewatkan isu teoretis daripada membanjiri laporan dengan false positive
- Jangan laporkan isu keamanan lama yang tidak disentuh diff (kecuali diminta mode `--full`)

Sumber upstream: https://github.com/anthropics/claude-code-security-review
(`.claude/commands/security-review.md`). Skill ini = upstream + threat model isf-app.

---

## Threat Model isf-app

```
Browser (Vue SPA, untrusted)
   │  session cookie + X-Requested-With (CSRF)
   ▼
bff-api :7000/:7001   ← SATU-SATUNYA batas kepercayaan dari internet
   │  require_menu(menu_key, action) · resolve_branch / branch_scope · read_upload
   │  internal_client() → X-Internal-Token
   ▼
api-python :8000 / report-api :8010   ← internal, tolak request tanpa X-Internal-Token
   ▼
PostgreSQL mziss_* (business) · isf_auth_* (auth)
```

Aset paling bernilai: saldo & jurnal (integritas keuangan), data muzakki/mustahiq (PII),
kredensial & session, pemisahan cabang (branch RBAC), maker-checker (otorisasi).

---

## Checklist Spesifik isf-app (cek ini DULU)

> Audit penuh (`--full`): pecah per layer/portal (BFF zakat, api-python zakat, web-vue+report-api+infra, wakaf)
> dan bandingkan zakat ↔ wakaf — perbaikan sering hanya diterapkan di satu portal.

### A. BFF — otorisasi & cabang (paling sering bocor)
| # | Cek | Temuan bila dilanggar |
|---|---|---|
| A1 | Setiap route baru di `apps_*/bff-api/app/modules/**` punya `Depends(require_menu(...))` (atau `require_any_menu`) | HIGH `authz_bypass` — endpoint terbuka tanpa cek menu |
| A2 | `action=` sesuai efek: route GET yang **memutasi** data, atau POST read-only yang di-set `action="view"` padahal menulis | HIGH/MEDIUM `privilege_escalation` |
| A3 | Branch untuk tulis/filter diambil dari `resolve_branch(request, requested)`, bukan langsung dari body/query | HIGH `branch_bypass` — user `single` bisa akses cabang lain |
| A4 | Route by-id (`/{id}` GET/PUT/PATCH/DELETE, POST `/{id}/...`) meneruskan `branch_scope(request)` ke api-python | HIGH `idor` — ID cabang lain bisa dibaca/diubah |
| A5 | Identitas (`inputer_id`, `user_id`, `approver`) diambil dari session (`session_user_id`), bukan dari payload client | HIGH `identity_spoofing` — bisa memalsukan maker/checker |
| A6 | Menu key route cocok dengan fiturnya (tidak meminjam menu key lain yang lebih longgar) | MEDIUM `authz_bypass` |
| A7 | HTTP ke service internal hanya via `internal_client()` / helper proxy; URL tujuan tidak dirakit dari input user (host/scheme) | HIGH `ssrf` |
| A8 | Upload hanya via `read_upload(file, allowed_ext=...)` | MEDIUM/HIGH `unsafe_upload` |
| A9 | Path proxy ke api-python tidak menyisipkan input mentah yang bisa `../` keluar dari prefix modul | MEDIUM `path_traversal` |
| A10 | Pengecualian CSRF (`app/shared/csrf.py`) atau CORS `allow_origins` tidak dilonggarkan (`*` + credentials) | HIGH `csrf` |
| A11 | Scope cabang juga di route **laporan, list, dashboard, export** — bukan hanya by-id. Identifier yang menunjuk data cabang (`account`/no. rekening, `batch_id`, `mustahiq_id`) divalidasi milik cabang hasil `resolve_branch`, tidak diteruskan mentah. Lookup yang mengembalikan identifier (daftar rekening dll.) ikut di-scope | HIGH `branch_bypass` (audit 2026-12-04: `/cash-mutation`, laporan penyaluran, list batch) |
| A12 | Path param string ke URL internal di-`quote(x, safe="")` | LOW `path_traversal` |

### B. api-python / report-api — query & logika
| # | Cek | Temuan |
|---|---|---|
| B1 | Nilai user masuk SQL lewat parameter asyncpg (`$1`, `$2`). f-string / `.format()` / `%` HANYA untuk nama kolom/tabel **konstanta kode** atau whitelist | HIGH `sql_injection` |
| B2 | `ORDER BY` / `sort` / nama kolom dinamis divalidasi via whitelist dict, bukan diinterpolasi | HIGH `sql_injection` |
| B3 | Endpoint by-id menerima `scope_branch: ScopeBranch` dan memakai `add_branch_filter` | HIGH `idor` |
| B4 | Error ke client memakai `safe_error(e)`, bukan `str(e)` / traceback | MEDIUM `info_disclosure` (bocor SQL/DSN/path) |
| B5 | Jalur tulis memakai `require_actor(...)`, tidak fallback ke `'SYSTEM'` | MEDIUM `audit_bypass` |
| B6 | Transaksi keuangan/master sensitif lewat `otorisasi` (`save-and-submit`), tidak INSERT langsung ke tabel target | HIGH `maker_checker_bypass` |
| B7 | Approve/reject mengecek status saat ini (`PENDING`) secara atomik (`UPDATE ... WHERE status='PENDING' RETURNING`), approver ≠ maker bila aturan mensyaratkan | HIGH `maker_checker_bypass` / double posting |
| B8 | Dispatcher idempoten (`dispatch_started_at`/`dispatched_at`) tidak dilemahkan | HIGH `double_posting` |
| B9 | Limit otorisasi (`ENTITY_TRANSACTION_CODE`) tidak bisa dilewati dengan memecah/mengubah `entity_type` dari payload | HIGH `maker_checker_bypass` |
| B10 | `subprocess`, `eval`, `pickle`, `yaml.load` (non-safe), openpyxl formula dari input user (CSV/Excel injection `=...` pada export) | HIGH `rce` / MEDIUM `formula_injection` |
| B11 | Middleware `internal_auth` tidak dikecualikan untuk path baru selain `/health`/`/ready` | HIGH `authn_bypass` |
| B12 | Nominal untuk **cek limit otorisasi** dihitung dari field yang **benar-benar diposting** dispatcher (mis. Σ produk per baris), bukan dari `amount`/`total`/`is_valid` kiriman client; server memvalidasi konsistensi (`abs(amount − Σ) < 0.005`), menolak negatif/NaN/inf | HIGH `maker_checker_bypass` (audit 2026-12-04: ZIS Multi Bank) |
| B13 | Larangan maker = checker berlaku di **semua** jalur approve (otorisasi, batch upload, jalur khusus), dicek di api-python sebelum klaim status; `inputer` hasil posting tetap pembuat, bukan approver | HIGH `maker_checker_bypass` |
| B14 | Hapus/batal transaksi: filter diskriminator modul (`transactioncode`), tolak `authstatus='A'`/`isposted='T'` (arahkan ke jalur reversal yang membalik jurnal & saldo), `SELECT ... FOR UPDATE` di dalam transaksi | HIGH `maker_checker_bypass` / integritas buku besar |
| B15 | Tulis multi-statement (header + item + hierarchy + saldo) dalam satu `conn.transaction()`; cek-lalu-ubah status memakai `UPDATE ... WHERE status IN (...) RETURNING` / `FOR UPDATE` (cegah double-click) | MEDIUM `race_condition` |
| B16 | Export xlsx: semua nilai teks data ditulis lewat helper `safe_cell()` (prefix `'` untuk awalan `= + - @ \t \r`) | MEDIUM `formula_injection` |
| B17 | Gate approver per-entity (`_ENTITY_APPROVER_MENU` → `allow_entity_type`/`deny_entity_type`) ditegakkan di dalam transaksi `FOR UPDATE` (approve/reject/bulk) dan di list/detail (sembunyikan PII); hold guard mengkanonikkan target ID (mis. `"05"` → `5`) agar ID non-kanonik tak lolos 409; `save_and_submit` fail-closed (400) untuk `entity_type` tanpa dispatcher (wakaf D1); jangan percaya snapshot `before` dari client (ADR-0001/0002) | HIGH `maker_checker_bypass` / `idor` |

### C. Auth / session (bff-api `services/auth.py`, `isf_auth`)
| # | Cek | Temuan |
|---|---|---|
| C1 | Password di-hash (bcrypt/argon2), tidak pernah dilog/dikembalikan di response | HIGH |
| C2 | Session di-regenerate saat login; `roles`/`menus`/`branch_access` di session tidak bisa di-set dari request | HIGH `session_fixation` / `privilege_escalation` |
| C3 | Endpoint admin user/role (`appadmin`) mencegah user menaikkan role/menu dirinya sendiri | HIGH `privilege_escalation` |
| C4 | Query lintas tenant memfilter `active_tenant_id` | HIGH `tenant_isolation` |
| C5 | Perbandingan token/secret memakai `hmac.compare_digest` | MEDIUM |
| C6 | **Semua** jalur login (password, Google SSO, jalur baru) menolak user tanpa tenant/membership **sebelum** `establish_session`; tidak ada cookie sah untuk user yang diblokir | MEDIUM `authz_bypass` (audit 2026-12-04) |
| C7 | Admin user/role: tolak ubah roles/branches/`branch_access`/status/password untuk **diri sendiri**; role admin hanya diberikan/dicabut oleh pemegang role itu; role-menu tidak boleh mengubah role milik actor; semua mutasi user diaudit (metadata saja) | MEDIUM/HIGH `privilege_escalation` |
| C8 | Logout membatalkan session di server (naikkan `session_version`), bukan hanya `session.clear()` | LOW |
| C9 | Google SSO mewajibkan `email_verified`; parameter `error` callback di-allowlist + `quote()` + dibatasi panjangnya sebelum masuk audit/redirect | LOW |

### D. Frontend (web-vue)
| # | Cek | Temuan |
|---|---|---|
| D1 | `v-html`, `innerHTML`, `new Function`, `eval` dengan data dari API/user | HIGH `xss` (stored) |
| D2 | `:href` / `window.open` / `router.push` dengan URL dari data API (skema `javascript:`) | MEDIUM `xss` |
| D3 | Secret/token tertanam di bundle (`VITE_*` berisi secret, hardcoded key) | HIGH `secret_exposure` |
| D4 | Pemanggilan langsung ke `:8000` / `:8010` (melewati BFF) | MEDIUM `authz_bypass` |

> Catatan: cek role di UI (`v-if` + `auth.menus`) BUKAN kontrol keamanan. Tidak adanya cek di FE
> **bukan** temuan — yang dicek adalah BFF. Sebaliknya, cek yang hanya ada di FE tanpa padanan
> di BFF = temuan A1/A2.

### E. Infra / secrets
| # | Cek | Temuan |
|---|---|---|
| E1 | Password DB, `SESSION_SECRET`, `INTERNAL_API_TOKEN`, API key ter-commit di kode/compose/script/markdown (selain placeholder `CHANGE_ME` di `.env.example`) | HIGH `hardcoded_secret` |
| E2 | `infra/.env` masuk git | HIGH |
| E3 | Script `testing/*.sh` / log mencetak DSN atau password | MEDIUM |
| E4 | Workflow `.github/workflows/*` memakai `pull_request_target` + checkout head PR, atau interpolasi `${{ github.event.* }}` ke `run:` | HIGH (hanya bila jalur serangan konkret) |
| E5 | Stack yang **bisa diakses publik** (overlay easypanel/Traefik, termasuk dev) wajib `APP_ENV=production` + `SESSION_SECRET`/`INTERNAL_API_TOKEN` via `${VAR:?}` (tanpa fallback default). Fallback `dev-secret-*-change-me` hanya untuk stack lokal | HIGH `hardcoded_secret` / `session_forgery` (audit 2026-12-04: H1) |
| E6 | Seed akun dev ber-password lemah hanya dengan flag eksplisit, tidak otomatis karena `APP_ENV != production` | LOW |

### F. Logging & data sensitif
Data yang dianggap **sensitif** di isf-app:
- **Secret**: password (plain/hash), `user_credentials.*`, session cookie / session id, `SESSION_SECRET`,
  `INTERNAL_API_TOKEN` / header `X-Internal-Token`, Google OAuth token/code, DSN (`DATABASE_URL_*`,
  `ISF_AUTH_DATABASE_URL_*`), API key
- **PII**: NIK/no. KTP, NPWP, no. HP, email, alamat, tanggal lahir muzakki/mustahiq/donatur/pegawai,
  no. rekening bank pihak ketiga, data kesehatan/ekonomi mustahiq (asnaf, penghasilan)

| # | Cek | Temuan |
|---|---|---|
| F1 | `logger.*` / `print` / `logging` mencetak secret: `password`, `token`, header `Authorization`/`Cookie`/`X-Internal-Token`, `request.session`, objek settings/config utuh, DSN | HIGH `secret_logging` |
| F2 | Log memuat `str(exc)` / `repr(exc)` / `exc_info` dari error **koneksi DB / httpx** (pesan asyncpg & httpx bisa berisi DSN, host, user). Pola proyek: `type(exc).__name__` atau `safe_error(e)` | MEDIUM `secret_logging` |
| F3 | Log mencetak **request body / payload utuh** (`await request.json()`, `payload.dict()`, `payload.model_dump()`) pada endpoint login, ganti password, user admin, muzakki/mustahiq/donatur, upload | HIGH bila ada password; MEDIUM bila PII |
| F4 | `audit.log(..., payload={...})` → `isf_auth.audit_log` (JSONB, bisa dibaca admin). Payload tidak boleh berisi password/hash, token, isi session, atau PII lengkap — cukup id/menu_key/endpoint/aksi | HIGH (secret) / MEDIUM (PII) `sensitive_audit_payload` |
| F5 | `otorisasi.submission.dispatch_error` / `batchupload` error message diisi `str(exc)` mentah — kolom ini **tampil di UI** (drawer Otorisasi) | MEDIUM `info_disclosure` |
| F6 | Response API mengembalikan field sensitif yang tidak dibutuhkan UI: `password_hash`, `user_credentials`, token, NIK lengkap di endpoint list/lookup (`SELECT *` / `RETURNING *` ke client) | HIGH (secret) / MEDIUM (PII) `data_exposure` |
| F7 | Error/traceback/SQL dikirim ke client: `detail=str(e)`, `traceback.format_exc()` di response, `debug=True` FastAPI | MEDIUM `info_disclosure` |
| F8 | Export xlsx/report (report-api `export.py`) menambah kolom PII/secret di luar yang dispesifikasikan laporan, atau tanpa `require_menu` report yang sesuai | MEDIUM `data_exposure` |
| F9 | Frontend: `console.log/info/debug` dengan payload/response/session (aturan CLAUDE.md #9 melarang `console.log`); token/session/PII disimpan di `localStorage`/`sessionStorage` (preferensi UI seperti favorit/filter boleh) | MEDIUM `client_storage` |
| F10 | Script `testing/*.sh`, `Makefile`, compose, CI: `echo $DATABASE_URL`, `set -x` saat memuat `infra/.env`, `curl -v` yang mencetak cookie/password, password di argumen command line | MEDIUM `secret_logging` |
| F11 | URL membawa secret/PII di query string (`?password=`, `?token=`, `?nik=`) — tercatat di access log Traefik/uvicorn | MEDIUM `secret_in_url` |

Pola aman di proyek (rujukan rekomendasi):
- `logger.warning("... %s", type(exc).__name__)` — lihat `bff-api/app/services/auth.py`
- `safe_error(e)` untuk pesan ke client / `dispatch_error`
- `audit.log("menu_denied", user_id=..., payload={"menu_key", "action", "endpoint"})` — hanya metadata
- Logging **id** (submission_id, batch_id, user_id) boleh; logging **isi** data sensitif tidak

---

## Kategori Umum (upstream)

- **Input validation**: SQL/command/template/NoSQL injection, XXE, path traversal
- **AuthN/AuthZ**: bypass, privilege escalation, session flaw, JWT, IDOR
- **Crypto & secrets**: hardcoded key, algoritma lemah, randomness, validasi sertifikat
- **Code execution**: deserialization, pickle, YAML, eval, XSS
- **Data exposure**: logging secret/PII, kebocoran data API, debug info

---

## Metodologi (3 fase)

1. **Konteks** — baca diff, lalu pola yang sudah ada: `bff-api/app/services/{auth,session_ctx,proxy,upload}.py`,
   `bff-api/app/shared/csrf.py`, `api-python/app/shared/{actor,errors,internal_auth}.py`,
   modul sejenis yang sudah benar. Skill `nuwis-skill-bff-proxy` dan `nuwis-skill-fastapi-isf`
   adalah definisi "pola aman" proyek ini.
2. **Perbandingan** — bandingkan kode baru dengan pola aman; tandai penyimpangan dan permukaan serangan baru
   (route baru, kolom dinamis, upload, export, perubahan auth).
3. **Asesmen** — telusuri aliran data dari input (body/query/path/file upload) ke operasi sensitif
   (SQL, mutasi saldo, perubahan role, file system, HTTP keluar). Untuk setiap kandidat, jalankan
   **filter false positive** di bawah, beri confidence 1–10, buang < 8.

Lingkup default: `git diff --merge-base origin/main` (+ perubahan belum di-commit).
Lingkup fitur: semua file yang disebut di `docs/todos/*-{slug}/plan.md`.

---

## Filter False Positive

**HARD EXCLUSIONS — jangan laporkan:**
1. DoS, resource exhaustion, rate limiting, memory/CPU
2. Secret di disk yang sudah diamankan (mis. `infra/.env` mode 600, gitignored)
3. Validasi input pada field non-kritis tanpa dampak keamanan terbukti
4. Kurangnya hardening umum (header, audit log) tanpa kerentanan konkret
5. Race condition teoretis — kecuali menyentuh approve/dispatch/saldo dengan skenario konkret (B7/B8)
6. Library usang (dikelola terpisah)
7. File test saja (`tests/`, `testing/`) — kecuali mencetak/commit secret (E1/E3)
8. Log spoofing; logging URL (kecuali URL membawa secret/PII — F11)
9. SSRF yang hanya mengontrol path (host/scheme tetap)
10. Regex injection / ReDoS
11. Dokumentasi markdown (`docs/**`, termasuk `docs/legacy-apps/**` — kode legacy tidak dijalankan)
12. Tidak adanya cek otorisasi di kode **frontend**
13. Credential dev `transaction:CHANGE_ME` di `.env.example` / CLAUDE.md (placeholder yang disengaja)

**PRECEDENTS:**
- Env var & CLI flag = trusted
- UUID tidak perlu divalidasi (tidak bisa ditebak) — tapi ID integer berurutan BISA ditebak → IDOR relevan
- Vue `{{ }}` sudah auto-escape; hanya `v-html` / render function dengan `innerHTML` yang relevan
- Logging data non-PII bukan temuan; logging password/token/NIK/no. rekening donatur = temuan (checklist F)
- Logging id (submission_id, user_id, batch_id) bukan temuan
- MEDIUM hanya bila jelas dan konkret

---

## Severity

| Severity | Kondisi |
|---|---|
| **HIGH** | Langsung dapat dieksploitasi: SQLi, authz/branch bypass, IDOR data cabang lain, maker-checker bypass, double posting, RCE, secret ter-commit, secret tertulis ke log/audit_log/response |
| **MEDIUM** | Butuh kondisi khusus tapi dampaknya signifikan: info disclosure via error, PII di log/audit_log/export, formula injection export, XSS via URL |
| **LOW** | Defense-in-depth — **jangan dilaporkan** kecuali mode `--full` |

---

## Format Output

```
==== SECURITY REVIEW ====

LINGKUP:  {diff origin/main...HEAD | fitur <slug> | full}
PORTAL:   {zakat | wakaf | keduanya}
TANGGAL:  {hari ini}
HASIL:    [PASS | FINDINGS: N HIGH, M MEDIUM]

# Vuln 1: {kategori}: `{file}:{line}`
* Severity:    HIGH
* Confidence:  9/10
* Checklist:   A4
* Deskripsi:   {apa yang salah}
* Skenario:    {langkah eksploit konkret — siapa, request apa, hasilnya}
* Rekomendasi: {perbaikan sesuai pola isf-app, sebut helper yang dipakai}

...

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────
A1 require_menu ✅  A3 resolve_branch ✅  B1 SQL param ✅  F1–F4 logging ✅ ...

==== END SECURITY REVIEW ====
```

Bila portal zakat dan wakaf punya kode cermin (`apps_zakat/` ↔ `apps_wakaf/`), periksa keduanya
dan sebutkan bila temuan hanya ada di salah satu.
