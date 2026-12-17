# shellcheck shell=bash
# Header umum untuk `curl` di script E2E. Di-source di baris awal setiap script.
#
# S10 — CSRF: BFF (:7000/:7001) menolak POST/PUT/PATCH/DELETE `/api/*` tanpa
# `X-Requested-With: XMLHttpRequest` (403 CSRF_REJECTED). Header ini selalu
# dikirim (diabaikan oleh api-python / report-api).
#
# S7 — autentikasi antar-service untuk script yang memanggil api-python (:8000) /
# report-api (:8010/:8011) langsung. Bila INTERNAL_API_TOKEN (atau
# INTERNAL_API_TOKEN_ZAKAT) di-set, semua `curl` mengirim header `X-Internal-Token`.
# Token dibaca dari environment saja — JANGAN menulis nilainya ke script. Contoh:
#   set -a; source infra/.env; set +a; bash testing/api-e2e/e2e-budget.sh
_ISF_CURL_HEADERS=(-H "X-Requested-With: XMLHttpRequest")
_ISF_INTERNAL_TOKEN="${INTERNAL_API_TOKEN:-${INTERNAL_API_TOKEN_ZAKAT:-}}"
if [ -n "$_ISF_INTERNAL_TOKEN" ]; then
  _ISF_CURL_HEADERS+=(-H "X-Internal-Token: ${_ISF_INTERNAL_TOKEN}")
fi
curl() { command curl "${_ISF_CURL_HEADERS[@]}" "$@"; }

# URL target — satu set nama umum untuk SEMUA skrip (override lewat environment, tanpa edit skrip):
#   BFF_URL     BFF         (default skrip: http://localhost:7000 zakat / :7001 wakaf)
#   API_URL     api-python  (default skrip: http://localhost:8000)
#   REPORT_URL  report-api  (default skrip: http://localhost:8010 zakat / :8011 wakaf)
#   WEB_URL     web-vue     (default skrip: http://localhost:5173 zakat / :5174 wakaf)
# Skrip lama memakai nama berbeda (BASE_URL, BFF_API, API_PYTHON); nilai nama umum diteruskan ke
# nama lama di sini hanya bila nama lama belum di-set, sehingga `BFF_URL=... bash e2e-x.sh` selalu bekerja.
# Contoh: BFF_URL=https://dev.example.test bash testing/api-e2e/e2e-budget.sh
if [ -n "${BFF_URL:-}" ]; then
  export BASE_URL="${BASE_URL:-$BFF_URL}" BFF_API="${BFF_API:-$BFF_URL}" BASE_BFF="${BASE_BFF:-$BFF_URL}"
fi
if [ -n "${API_URL:-}" ]; then
  export API_PYTHON="${API_PYTHON:-$API_URL}" BASE_API="${BASE_API:-$API_URL}"
fi
