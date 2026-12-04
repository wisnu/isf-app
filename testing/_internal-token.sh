# shellcheck shell=bash
# S7 — autentikasi antar-service. Di-source oleh script E2E yang memanggil
# api-python (:8000) / report-api (:8010/:8011) langsung, bukan lewat BFF.
#
# Bila INTERNAL_API_TOKEN (atau INTERNAL_API_TOKEN_ZAKAT) di-set, semua `curl` di
# script mengirim header `X-Internal-Token`. Token dibaca dari environment saja —
# JANGAN menulis nilainya ke script. Contoh:
#   set -a; source infra/.env; set +a; bash testing/e2e-budget.sh
_ISF_INTERNAL_TOKEN="${INTERNAL_API_TOKEN:-${INTERNAL_API_TOKEN_ZAKAT:-}}"
if [ -n "$_ISF_INTERNAL_TOKEN" ]; then
  curl() { command curl -H "X-Internal-Token: ${_ISF_INTERNAL_TOKEN}" "$@"; }
fi
