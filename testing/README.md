# Testing

Struktur folder:

| Folder | Isi |
|---|---|
| `testing/api-e2e/` | Skrip curl bash untuk endpoint BFF/API (`e2e-<fitur>.sh`, `_internal-token.sh`, `setup-e2e-users.sh`). Jalankan dari root repo: `bash testing/api-e2e/e2e-<fitur>.sh`. |
| `testing/ui-e2e/` | Tool QA browser Playwright (headless/headed, skenario dapat dipilih & dikonfigurasi, cross-platform Windows/Linux/macOS). Mulai: `cd testing/ui-e2e && npm install && npx playwright install chromium`, lalu `node run.mjs --list`. Lihat [`ui-e2e/README.md`](ui-e2e/README.md). |

## Konfigurasi URL target (jangan hardcode)

Semua URL target bisa diganti lewat environment/parameter — tidak perlu mengedit skrip:

| Tool | Cara |
|---|---|
| `api-e2e/*.sh` | `BFF_URL`, `API_URL`, `REPORT_URL`, `WEB_URL` (nama umum; default `http://localhost:<port>`). Skrip lama yang memakai `BASE_URL`/`BFF_API`/`API_PYTHON` tetap berlaku dan otomatis mengikuti nama umum. Contoh: `BFF_URL=https://dev.example.test bash testing/api-e2e/e2e-budget.sh`. `e2e-program-rutin.sh` juga menerima argumen posisi (BFF, API). |
| `ui-e2e` | `baseUrl` di `qa.config.json`, env `QA_BASE_URL`, atau flag `--base-url` (prioritas CLI > env > file). |

---

# API E2E — manual verification scripts (`testing/api-e2e/`)

Folder ini berisi skrip untuk **end-to-end manual verification** stack `isf-app` (zakat & wakaf) di luar unit test pytest. Skrip dipakai untuk smoke test setelah deploy/perubahan besar — terutama fitur role-menu mapping (lihat `docs/superpowers/specs/2026-05-24-role-menu-mapping-design.md`).

## Prasyarat

- Stack target (zakat dan/atau wakaf) sudah up: `podman-compose -f infra/docker-compose.{zakat,wakaf}.yml up -d`
- Container `api-python` & `bff-api` healthy
- DB existing (`mziss_laz` / `mziss_wakaf`) sudah punya schema `isf_auth` + seed `role_menu` (migration 001, 002, 003 sudah di-apply — lihat `docs/runbook-local.md` §11)

## Skrip

| Skrip | Fungsi | Idempotent |
|---|---|:-:|
| `setup-e2e-users.sh [zakat\|wakaf]` | Tambahkan 2 user E2E ke BFF SQLite (`auth.sqlite`): user dengan akses penuh + user akses terbatas. Username = id_user existing di `enterprise.userapp` (uppercase — konvensi BFF). Password fix `e2e-test-123`. | ✓ (boleh re-run; UPSERT) |
| `e2e-rbac.sh [zakat\|wakaf]` | Run 9 checks RBAC end-to-end: health, identity profile, login happy-path, /me, gated endpoint allow, gated endpoint deny, refresh-profile, fail-closed (stop api-python), UNKNOWN_IDENTITY untuk demo user. | ✓ |
| `e2e-wakaf-budget-owner-maker-checker.sh` | Maker-checker Pemilik Anggaran **wakaf** via BFF `:7001`: create/edit(+reject+revisi)/delete lewat `save-and-submit` → PENDING → approve checker → AUTHORIZED; jalur tulis lama 404/405, hold 409, maker≠checker 403, entity/action asing 403, notes/ids 422, riwayat `my-submissions`. Env wajib: `MAKER_USER`/`MAKER_PASS` (KEU/ACC), `CHECKER_USER`/`CHECKER_PASS` (SPVKEU/SPVACC/SPVADM/ADM), user berbeda; kosong → exit 2. Prasyarat: migrasi otorisasi 001–006+008 & seed `entity_config` di `mziss_wakaf`, seed menu di `isf_auth_wakaf`, user logout/login. Perlu `curl` + `jq`. | ✓ (kode owner unik per run, owner uji dihapus via alur delete; sisa dicetak bila gagal) |

## Cara pakai

```bash
# Setup user test (sekali per stack)
./testing/api-e2e/setup-e2e-users.sh zakat
./testing/api-e2e/setup-e2e-users.sh wakaf

# Jalankan RBAC checks
./testing/api-e2e/e2e-rbac.sh zakat
./testing/api-e2e/e2e-rbac.sh wakaf
```

Output akhir setiap script: tabel PASS/FAIL untuk setiap check. Exit code 0 kalau semua pass, !=0 kalau ada fail.

## User test yang dibuat

Script `setup-e2e-users.sh` query `enterprise.userapp` + `enterprise.listperanuser` + `isf_auth.role_menu` untuk cari otomatis:

- **FULL_USER:** user dengan menu paling banyak (idealnya 7 menu). Untuk uji happy-path.
- **LIMITED_USER:** user dengan menu paling sedikit (idealnya 1-2 menu). Untuk uji deny-path.

User test diasosiasikan ke tenant `perusahaan_a` (seed default BFF). Password fix `e2e-test-123` di-bcrypt-hash. Username disimpan uppercase di BFF SQLite (selaras dengan `enterprise.userapp.id_user`); login dari frontend menerima input case apapun (di-normalize ke uppercase di boundary BFF).

## Mengembalikan state setelah test

User test tetap di `auth.sqlite`. Aman karena password fix dan hanya bisa login kalau punya peran di `enterprise.peran` + `isf_auth.role_menu` mapping. Hapus manual jika perlu:

```bash
podman-compose -f infra/docker-compose.zakat.yml exec -T bff-api python -c "
import asyncio
from app.services.auth_db import AuthDB
async def run():
    db = AuthDB('/data/auth.sqlite')
    async with db.connect() as conn:
        await conn.execute(\"DELETE FROM users WHERE display_name = 'E2E Test'\")
        await conn.commit()
asyncio.run(run())
"
```

## Unit test

Untuk test pytest di tiap service, pakai wrapper `apps_{zakat,wakaf}/{api-python,bff-api}/test.sh` (lihat masing-masing folder service).
