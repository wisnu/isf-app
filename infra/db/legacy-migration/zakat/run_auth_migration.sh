#!/usr/bin/env bash
# Migrasi auth DB isf_auth_zakat (portal ZAKAT) — wrapper untuk tools/run_auth_migration.sh.
#
#   PGPASSWORD=... ./run_auth_migration.sh init       <business_db> <auth_db> [--dry-run] [--out FILE]
#   PGPASSWORD=... ./run_auth_migration.sh upgrade    <business_db> <auth_db> [--dry-run]
#   PGPASSWORD=... ./run_auth_migration.sh sync-users <business_db> <auth_db> [--dry-run] [--out FILE]
#
# Detail mode/opsi: lihat header tools/run_auth_migration.sh.
# ⚠️ Jangan start bff-api ke auth DB ini sebelum init selesai: bila isf_auth.users kosong,
#    BFF otomatis men-seed akun demo ADMIN/admin123 (app/services/auth_seed.py).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export AUTH_SQL_DIR="$HERE/auth" MIGRATED_SCHEMA=otorisasi
# Pembeda zakat/wakaf = COA: di wakaf akun 410103 = "PENERIMAAN OPERASIONAL WAKAF ..." (lihat 00_preflight.sql)
export PORTAL_CHECK_SQL="SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM transaction.account WHERE account_code = '410103' AND account_name ILIKE '%WAKAF%')"
export BFF_IMAGE="${BFF_IMAGE:-localhost/isf-zakat-bff-api:dev}"
exec "$HERE/../tools/run_auth_migration.sh" "$@"
