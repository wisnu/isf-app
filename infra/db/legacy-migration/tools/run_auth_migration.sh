#!/usr/bin/env bash
# Migrasi auth DB isf-app (isf_auth_<portal>) untuk data produksi legacy — GENERIK.
# Jangan dipanggil langsung: pakai wrapper per portal (zakat/run_auth_migration.sh,
# wakaf/run_auth_migration.sh) yang menyetel:
#   AUTH_SQL_DIR     folder 10_preflight / 11_schema / 12_reference_data / 13_postcheck portal
#   MIGRATED_SCHEMA  schema penanda business DB sudah dimigrasi (zakat: otorisasi, wakaf: dwh)
#   BFF_IMAGE        image bff-api portal (fallback python untuk provisioning)
#   PORTAL_CHECK_SQL query ke business DB yang mengembalikan 1 bila DB = portal yang benar
#
# Pemakaian (via wrapper):
#   PGPASSWORD=... <portal>/run_auth_migration.sh init       <business_db> <auth_db> [--dry-run] [--out FILE]
#   PGPASSWORD=... <portal>/run_auth_migration.sh upgrade    <business_db> <auth_db> [--dry-run]
#   PGPASSWORD=... <portal>/run_auth_migration.sh sync-users <business_db> <auth_db> [--dry-run] [--out FILE]
#
#   init        auth DB baru/kosong: 10 preflight → 11 schema → 12 menu/RBAC/tenant → 14/15 tambahan
#               (satu transaksi), lalu provisioning user dari enterprise.userapp, lalu 13/16 postcheck.
#   upgrade     auth DB sudah di-init tools versi sebelumnya: 14/15 + 13/16 postcheck (satu transaksi, aman
#               diulang). User & password tidak disentuh.
#   sync-users  auth DB sudah di-init: hanya provisioning user + postcheck (ulangi sebelum cut-over
#               untuk menangkap user baru legacy). Password yang sudah ada TIDAK diubah.
#   --dry-run   init/upgrade: jalankan SQL lalu ROLLBACK (init: provisioning & postcheck dilewati);
#               sync-users: provisioning lalu ROLLBACK.
#   --out FILE  CSV password sementara (default: ./out/initial-passwords-<auth_db>-<ts>.csv, mode 0600)
#
# Prasyarat: auth DB sudah dibuat (createdb, owner = role aplikasi) dan business DB sudah
# dimigrasi (run_migration.sh). Provisioning butuh python + asyncpg + bcrypt; bila tidak ada
# di host, dijalankan di image bff-api (BFF_IMAGE).
#
# ⚠️ Jangan start bff-api ke auth DB ini sebelum langkah ini selesai: bila isf_auth.users
#    kosong, BFF otomatis men-seed akun demo ADMIN/admin123 (app/services/auth_seed.py).
set -euo pipefail

MODE="${1:?Usage: $0 init|upgrade|sync-users <business_db> <auth_db> [--dry-run] [--out FILE]}"
BIZ_DB="${2:?business_db wajib}"
AUTH_DB="${3:?auth_db wajib}"
shift 3
DRY=""; OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1; shift ;;
    --out) OUT="$2"; shift 2 ;;
    *) echo "argumen tidak dikenal: $1" >&2; exit 1 ;;
  esac
done

TOOLS="$(cd "$(dirname "$0")" && pwd)"
SQL="${AUTH_SQL_DIR:?AUTH_SQL_DIR wajib — jalankan lewat <portal>/run_auth_migration.sh}"
MIGRATED_SCHEMA="${MIGRATED_SCHEMA:?MIGRATED_SCHEMA wajib}"
PORTAL_CHECK_SQL="${PORTAL_CHECK_SQL:?PORTAL_CHECK_SQL wajib}"
export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}" PGUSER="${PGUSER:-transaction}"
BFF_IMAGE="${BFF_IMAGE:?BFF_IMAGE wajib}"
OUT="${OUT:-$PWD/out/initial-passwords-$AUTH_DB-$(date +%Y%m%d-%H%M%S).csv}"
[[ "$MODE" == upgrade ]] || mkdir -p "$(dirname "$OUT")"
[[ "$MODE" == upgrade ]] || OUT="$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")"

# shellcheck source=lib_migration.sh
source "$TOOLS/lib_migration.sh"
INCREMENTAL=("$SQL/14_isf_auth_incremental.sql")
[[ -f "$SQL/15_menu_incremental.sql" ]] && INCREMENTAL+=("$SQL/15_menu_incremental.sql")
POSTCHECK=("$SQL/13_postcheck.sql")
[[ -f "$SQL/16_postcheck_incremental.sql" ]] && POSTCHECK+=("$SQL/16_postcheck_incremental.sql")
TX=commit; [[ -n "$DRY" ]] && TX=rollback

psql_auth() { psql -X -v ON_ERROR_STOP=1 -d "$AUTH_DB" "$@"; }

provision() {
  local args=(--business-dsn "postgresql://$PGUSER@$PGHOST:$PGPORT/$BIZ_DB"
              --auth-dsn "postgresql://$PGUSER@$PGHOST:$PGPORT/$AUTH_DB")
  [[ -n "$DRY" ]] && args+=(--dry-run)
  [[ -n "${EXTRA_PROVISION_ARGS:-}" ]] && read -r -a extra <<< "$EXTRA_PROVISION_ARGS" && args+=("${extra[@]}")
  if python3 -c 'import asyncpg, bcrypt' 2>/dev/null; then
    python3 "$TOOLS/provision_auth_users.py" "${args[@]}" --out "$OUT"
  else
    echo ">> python host tanpa asyncpg/bcrypt — menjalankan di image $BFF_IMAGE"
    podman run --rm --network host --security-opt label=disable \
      -e PGPASSWORD -v "$TOOLS:/tools:ro" -v "$(dirname "$OUT"):/out" \
      --entrypoint python "$BFF_IMAGE" /tools/provision_auth_users.py \
      "${args[@]}" --out "/out/$(basename "$OUT")"
  fi
}

echo ">> auth migration [$MODE${DRY:+, dry-run}] business=$BIZ_DB auth=$AUTH_DB @ $PGHOST:$PGPORT"

# Business DB harus sudah dimigrasi (schema penanda ada) — user identity dibaca dari sana.
psql -X -At -d "$BIZ_DB" -c "SELECT 1 FROM pg_namespace WHERE nspname='$MIGRATED_SCHEMA'" | grep -q 1 \
  || { echo "ERROR: $BIZ_DB belum dimigrasi (jalankan run_migration.sh dulu)" >&2; exit 1; }
# Portal guard: jangan provisikan user zakat ke auth DB wakaf (atau sebaliknya).
psql -X -At -d "$BIZ_DB" -c "$PORTAL_CHECK_SQL" | grep -q 1 \
  || { echo "ERROR: $BIZ_DB bukan business DB portal ini (PORTAL_CHECK_SQL gagal)" >&2; exit 1; }

# Registry baru ada di zakat; portal tanpa daftar pengecualian dilewati.
if [[ -f "$SQL/../migrations_excluded.tsv" ]]; then check_registry "$SQL/.."; fi

case "$MODE" in
  init)
    run_tx "$AUTH_DB" "$TX" "$SQL/10_preflight.sql" "$SQL/11_schema_isf_auth.sql" "$SQL/12_reference_data.sql" "${INCREMENTAL[@]}"
    [[ -n "$DRY" ]] && { echo ">> dry-run: SQL init valid (provisioning dilewati)"; exit 0; }
    echo ">> schema + data referensi isf_auth OK"
    provision
    ;;
  upgrade)
    run_tx "$AUTH_DB" "$TX" "$TOOLS/sql/auth_preflight_upgrade.sql" "${INCREMENTAL[@]}" "${POSTCHECK[@]}"
    exit 0
    ;;
  sync-users)
    provision
    [[ -n "$DRY" ]] && exit 0
    ;;
  *) echo "mode tidak dikenal: $MODE" >&2; exit 1 ;;
esac

LUNAK=""; [[ "$MODE" == sync-users ]] && LUNAK=1  # izin boleh sudah diubah admin → peringatan saja
for f in "${POSTCHECK[@]}"; do psql_auth -c "SET isf.izin_lunak = '$LUNAK'" -f "$f"; done
if [[ -f "$OUT" ]]; then
  echo ">> ⚠️  $OUT berisi password sementara (plaintext): bagikan lewat jalur aman lalu HAPUS file ini."
fi  # bukan `[[ ]] &&`: tanpa user baru tidak ada CSV, dan itu bukan kegagalan
