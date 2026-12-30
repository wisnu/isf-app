# lib_migration.sh — di-source oleh runner (bukan dijalankan langsung). Butuh python3 (stdlib) + psql.
LIB_TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

db_fingerprint() { psql -X -At -v ON_ERROR_STOP=1 -d "$1" -f "$LIB_TOOLS/sql/fingerprint.sql"; }

# run_tx <db> <commit|rollback> <langkah.sql>... — semua langkah (termasuk isi \ir) dalam SATU transaksi.
# Mode rollback: struktur & nilai sequence dibandingkan sebelum/sesudah; beda → gagal.
run_tx() {
  local db="$1" mode="$2" sql before="" after="" rc=0; shift 2
  sql="$(mktemp)"
  python3 "$LIB_TOOLS/render_sql.py" --mode "$mode" --out "$sql" "$@" || { rm -f "$sql"; return 1; }
  if [[ "$mode" == rollback ]]; then before="$(db_fingerprint "$db")" || { rm -f "$sql"; return 1; }; fi
  psql -X -q -v ON_ERROR_STOP=1 -d "$db" -f "$sql" || rc=$?
  rm -f "$sql"
  if [[ $rc -ne 0 ]]; then
    echo "ERROR: gagal pada langkah terakhir yang tercetak di atas — seluruh transaksi di-ROLLBACK, tidak ada perubahan" >&2
    return "$rc"
  fi
  if [[ "$mode" == rollback ]]; then
    after="$(db_fingerprint "$db")" || return 1
    if [[ "$before" != "$after" ]]; then
      echo "ERROR: struktur/sequence $db berubah selama dry-run (ada sesi lain yang menulis, atau bug runner)" >&2
      return 1
    fi
    echo ">> dry-run: di-ROLLBACK; struktur & sequence $db terbukti tidak berubah"
  fi
}

# Tolak jalan bila ada file migration yang belum dipanggil tools / belum dikecualikan dengan alasan.
check_registry() { python3 "$LIB_TOOLS/check_registry.py" "$1"; }
