#!/bin/bash
# E2E Test: Export Penghimpunan Website
# Tests: HC Batch export + Date Range export
# Generated: 2026-06-26
# Requires: curl, jq, running isf-app zakat stack

set -e

BASE_URL="${BASE_URL:-http://localhost:7000}"
LOGIN_USER="${LOGIN_USER:-ADM}"
LOGIN_PASS="${LOGIN_PASS:-test1234}"

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Counters
PASSED=0
FAILED=0

# Helper: print test header
test_header() {
  echo ""
  echo -e "${YELLOW}TEST: $1${NC}"
}

# Helper: assert HTTP status
assert_status() {
  local expected=$1
  local actual=$2
  local test_name=$3

  if [ "$actual" = "$expected" ]; then
    echo -e "${GREEN}✓ $test_name${NC}"
    ((PASSED++))
    return 0
  else
    echo -e "${RED}✗ $test_name (expected $expected, got $actual)${NC}"
    ((FAILED++))
    return 1
  fi
}

# Helper: download blob and check
download_blob_ok() {
  local url=$1
  local token=$2
  local outfile=$3

  local status=$(curl -s -w "%{http_code}" -o "$outfile" \
    -X GET "$url" \
    -H "Authorization: Bearer $token")

  if [ "$status" = "200" ]; then
    local size=$(stat -c%s "$outfile" 2>/dev/null || stat -f%z "$outfile" 2>/dev/null || echo 0)
    if [ "$size" -gt 0 ]; then
      return 0
    fi
  fi
  return 1
}

echo "======================================"
echo "E2E: Export Penghimpunan Website"
echo "======================================"
echo "Base URL: $BASE_URL"
echo "Login user: $LOGIN_USER"
echo ""

# === STEP 1: Login ===
test_header "Step 1: Authentication"

echo -n "Logging in as $LOGIN_USER... "
LOGIN_RESPONSE=$(curl -s -X POST "$BASE_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\": \"$LOGIN_USER\", \"password\": \"$LOGIN_PASS\"}")

TOKEN=$(echo "$LOGIN_RESPONSE" | jq -r '.data.token // empty')

if [ -z "$TOKEN" ] || [ "$TOKEN" = "null" ]; then
  echo -e "${RED}FAILED - Could not get token${NC}"
  echo "Response: $LOGIN_RESPONSE"
  exit 1
fi
echo -e "${GREEN}OK${NC}"
echo "Token: ${TOKEN:0:20}..."

# === STEP 2: Get batch data ===
test_header "Step 2: Fetch test data"

echo -n "Fetching batch list... "
BATCH_RESPONSE=$(curl -s -X GET "$BASE_URL/api/fundraising/batch" \
  -H "Authorization: Bearer $TOKEN")

BATCH_ID=$(echo "$BATCH_RESPONSE" | jq -r '.data[0].id // empty')

if [ -z "$BATCH_ID" ]; then
  echo -e "${RED}FAILED - No batch data available${NC}"
  echo "Response: $BATCH_RESPONSE"
  echo "Note: Ensure transaction.batchupload has test data"
  exit 1
fi
echo -e "${GREEN}OK (batch_id=$BATCH_ID)${NC}"

# === STEP 3: HC Batch Export Tests ===
test_header "Step 3: HC Batch export"

# Test 3a: Valid batch_id
echo -n "3a. Export with valid batch_id ($BATCH_ID)... "
if download_blob_ok "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=$BATCH_ID" \
  "$TOKEN" "/tmp/test_hc_batch_valid.xlsx"; then
  echo -e "${GREEN}✓ File downloaded${NC}"
  ((PASSED++))
else
  echo -e "${RED}✗ Failed to download file${NC}"
  ((FAILED++))
fi

# Test 3b: Invalid batch_id (should return 404)
echo -n "3b. Export with invalid batch_id (99999)... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_hc_batch_invalid.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=99999" \
  -H "Authorization: Bearer $TOKEN")
assert_status "404" "$STATUS" "HTTP 404 Not Found"

# Test 3c: Missing batch_id parameter (should return 422)
echo -n "3c. Export without batch_id parameter... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_hc_batch_missing.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Validation Error"

# Test 3d: Invalid batch_id type (should return 422)
echo -n "3d. Export with non-integer batch_id... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_hc_batch_badtype.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=abc" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Validation Error"

# === STEP 4: Date Range Export Tests ===
test_header "Step 4: Date Range export"

DATE_FROM="2026-01-01"
DATE_TO="2026-06-26"

# Test 4a: Valid date range
echo -n "4a. Export with valid date range ($DATE_FROM to $DATE_TO)... "
if download_blob_ok "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=$DATE_FROM&date_to=$DATE_TO" \
  "$TOKEN" "/tmp/test_date_range_valid.xlsx"; then
  echo -e "${GREEN}✓ File downloaded${NC}"
  ((PASSED++))
else
  echo -e "${RED}✗ Failed to download file${NC}"
  ((FAILED++))
fi

# Test 4b: Invalid date range (date_from > date_to) — should return 422
echo -n "4b. Export with date_from > date_to... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_date_range_invalid.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=2026-06-26&date_to=2026-01-01" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Invalid Date Range"

# Test 4c: Missing date_from — should return 422
echo -n "4c. Export without date_from parameter... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_date_range_missing_from.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_to=$DATE_TO" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Missing date_from"

# Test 4d: Missing date_to — should return 422
echo -n "4d. Export without date_to parameter... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_date_range_missing_to.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=$DATE_FROM" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Missing date_to"

# Test 4e: Invalid date format — should return 422
echo -n "4e. Export with invalid date format... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_date_range_badformat.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=01-01-2026&date_to=$DATE_TO" \
  -H "Authorization: Bearer $TOKEN")
assert_status "422" "$STATUS" "HTTP 422 Invalid Date Format"

# === STEP 5: Authorization Tests ===
test_header "Step 5: Authorization checks"

# Test 5a: Missing auth header
echo -n "5a. Export without Authorization header... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_no_auth.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=$BATCH_ID")
assert_status "401" "$STATUS" "HTTP 401 Unauthorized"

# Test 5b: Invalid token
echo -n "5b. Export with invalid token... "
STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_bad_token.json \
  -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=$BATCH_ID" \
  -H "Authorization: Bearer invalid_token_xyz")
assert_status "401" "$STATUS" "HTTP 401 Invalid Token"

# === SUMMARY ===
echo ""
echo "======================================"
echo "Test Summary"
echo "======================================"
echo -e "${GREEN}Passed: $PASSED${NC}"
echo -e "${RED}Failed: $FAILED${NC}"
echo ""

if [ $FAILED -eq 0 ]; then
  echo -e "${GREEN}✓ All tests passed!${NC}"
  echo ""
  echo "Excel files generated (for manual inspection):"
  echo "  - /tmp/test_hc_batch_valid.xlsx"
  echo "  - /tmp/test_date_range_valid.xlsx"
  exit 0
else
  echo -e "${RED}✗ Some tests failed${NC}"
  exit 1
fi
