#!/usr/bin/env bash
# install.sh — Install nuwis-* untuk Antigravity (AGY)
# - Canonical Claude specs → shared .agents/skills/<name>/SKILL.md (Codex + AGY)
# - GEMINI.md.template         → GEMINI.md (project root, dibaca AGY sebagai rule)
#
# Usage: bash docs/nuwis-agents/agy/install.sh [--update] [--dry-run] [--regen] [--no-rules]
#   --update   : overwrite GEMINI.md yang sudah ada (shared skills selalu disinkronkan)
#   --dry-run  : preview tanpa menulis
#   --regen    : jalankan convert.py dulu (sinkron dari ../claude/)
#   --no-rules : jangan pasang GEMINI.md
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
TARGET="$PROJECT_ROOT/.agents/skills"
DRY_RUN=0; UPDATE=0; REGEN=0; RULES=1

for arg in "$@"; do
  case $arg in
    --dry-run)  DRY_RUN=1 ;;
    --update)   UPDATE=1 ;;
    --regen)    REGEN=1 ;;
    --no-rules) RULES=0 ;;
  esac
done

echo "nuwis-* Install (Antigravity)"
echo "  Source : $SCRIPT_DIR"
echo "  Target : $TARGET"
[ $DRY_RUN -eq 1 ] && echo "  Mode   : DRY RUN"
echo ""

if [ $REGEN -eq 1 ] && [ $DRY_RUN -eq 0 ]; then
  python3 "$SCRIPT_DIR/convert.py"
  echo ""
fi

install_one() {
  local src="$1" dst="$2" label="$3"
  if [ $DRY_RUN -eq 1 ]; then echo "  [dry] $label"; return; fi
  if [ -f "$dst" ] && [ $UPDATE -eq 0 ]; then
    echo "  skip  $label (sudah ada, pakai --update)"
  else
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
    echo "  ✓ $label"
  fi
}

echo "── shared skills ───────────────────────────────────"
if [ $DRY_RUN -eq 1 ]; then
  python3 "$SCRIPT_DIR/../sync.py" --target shared --dry-run
else
  python3 "$SCRIPT_DIR/../sync.py" --target shared
fi

if [ $RULES -eq 1 ]; then
  echo "── rules ──────────────────────────────────────"
  install_one "$SCRIPT_DIR/GEMINI.md.template" "$PROJECT_ROOT/GEMINI.md" "GEMINI.md"
fi

echo ""
if [ $DRY_RUN -eq 0 ]; then
  echo "✓ Install selesai. Mulai sesi agy baru agar skill & rules terbaca."
  echo "  Contoh: agy → 'nuwis-build MuzakkiPage --portal=zakat'"
else
  echo "Dry run selesai."
fi
