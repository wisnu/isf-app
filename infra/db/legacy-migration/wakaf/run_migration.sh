#!/usr/bin/env bash
# Migrasi struktur DB legacy (backup produksi) → struktur isf-app, portal WAKAF.
#
# Pemakaian:
#   PGPASSWORD=... ./run_migration.sh <db_target> [--dry-run]
#
#   <db_target>  DB legacy hasil restore, mis. mziss_wakaf_origin
#   --dry-run    jalankan semua langkah lalu ROLLBACK (tidak ada perubahan permanen, termasuk sequence)
#
# Env: PGHOST (localhost) PGPORT (5432) PGUSER (transaction)
#
# Seluruh langkah berjalan dalam SATU transaksi (tools/lib_migration.sh): gagal di langkah mana pun → tidak ada perubahan sama sekali.
set -euo pipefail

DB="${1:?Usage: $0 <db_target> [--dry-run]}"
DRY="${2:-}"
[[ -z "$DRY" || "$DRY" == "--dry-run" ]] || { echo "argumen tidak dikenal: $DRY" >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../tools/lib_migration.sh
source "$HERE/../tools/lib_migration.sh"
export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}" PGUSER="${PGUSER:-transaction}"

FILES=(
  00_preflight.sql
  01_legacy_tables.sql
  03_schema_dwh.sql      # wakaf tidak punya otorisasi (02) maupun data referensi (04)
  05_postcheck.sql
)

if [[ -n "$DRY" ]]; then TX=rollback; echo ">> DRY-RUN pada $DB@$PGHOST:$PGPORT (akan di-ROLLBACK)"
else TX=commit; echo ">> MIGRASI pada $DB@$PGHOST:$PGPORT"; fi
START=$(date +%s)
run_tx "$DB" "$TX" "${FILES[@]/#/$HERE/}"
echo ">> selesai dalam $(( $(date +%s) - START )) detik${DRY:+ (dry-run, tidak ada perubahan)}"
