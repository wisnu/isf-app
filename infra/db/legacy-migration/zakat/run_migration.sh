#!/usr/bin/env bash
# Migrasi struktur DB legacy (backup produksi) → struktur isf-app, portal ZAKAT.
#
# Pemakaian:
#   PGPASSWORD=... ./run_migration.sh <db_target> [--upgrade] [--dry-run]
#
#   <db_target>  DB legacy hasil restore, mis. mziss_laz_origin
#   --upgrade    DB SUDAH dimigrasi tools versi lama: hanya 05–07 (aman diulang)
#   --dry-run    jalankan semua langkah lalu ROLLBACK (tidak ada perubahan permanen, termasuk sequence)
#
# Env: PGHOST (localhost) PGPORT (5432) PGUSER (transaction)
#
# Seluruh langkah berjalan dalam SATU transaksi (tools/lib_migration.sh): gagal di langkah mana pun → tidak ada perubahan sama sekali.
set -euo pipefail

DB="${1:?Usage: $0 <db_target> [--upgrade] [--dry-run]}"; shift
DRY=""; UPGRADE=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --upgrade) UPGRADE=1 ;;
    *) echo "argumen tidak dikenal: $arg" >&2; exit 1 ;;
  esac
done
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../tools/lib_migration.sh
source "$HERE/../tools/lib_migration.sh"
export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}" PGUSER="${PGUSER:-transaction}"

FILES=(
  00_preflight.sql
  01_legacy_tables.sql
  02_schema_otorisasi.sql
  03_schema_dwh.sql
  04_reference_data.sql
  05_postcheck.sql
  06_incremental.sql
  07_postcheck_incremental.sql
)
[[ -n "$UPGRADE" ]] && FILES=(00_preflight_upgrade.sql "${FILES[@]:5}")

check_registry "$HERE"
if [[ -n "$DRY" ]]; then TX=rollback; echo ">> DRY-RUN pada $DB@$PGHOST:$PGPORT (akan di-ROLLBACK)"
else TX=commit; echo ">> MIGRASI pada $DB@$PGHOST:$PGPORT"; fi
START=$(date +%s)
run_tx "$DB" "$TX" "${FILES[@]/#/$HERE/}"
echo ">> selesai dalam $(( $(date +%s) - START )) detik${DRY:+ (dry-run, tidak ada perubahan)}"
