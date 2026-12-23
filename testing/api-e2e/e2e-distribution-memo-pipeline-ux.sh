#!/usr/bin/env bash
# E2E smoke: distribution-memo-pipeline-ux (portal Zakat).
# GET only, except POST login to obtain session cookies.
# Usage: ./testing/api-e2e/e2e-distribution-memo-pipeline-ux.sh
set -euo pipefail
export BFF_URL="${BFF_URL:-http://localhost:7000}"
export E2E_USER="${E2E_USER:-HADI}"
export E2E_PASSWORD="${E2E_PASSWORD:-test1234}"
export SINGLE_USER="${SINGLE_USER:-RAIS}"
export E2E_TOKEN_HELPER="$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"

# Keep the shared curl headers, including CSRF protection, for every request.
e2e_curl() {
    source "$E2E_TOKEN_HELPER"
    curl "$@"
}
export -f e2e_curl

python3 - <<'PY'
import json
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

BASE = os.environ["BFF_URL"].rstrip("/")
PIPELINE = "/api/distribution/dashboard/memo-pipeline"
STAGES = ("memo", "partial", "awaiting_lpj", "done")
SUMMARY_FIELDS = {
    "open_count", "open_remaining_amount", "aged_count",
    "awaiting_lpj_count", "over_realized_count",
}
CARD_FIELDS = {"remaining_amount", "realized_pct", "over_realized", "lpj_pending_days"}
TODAY = date.today()
PERIOD = {
    "date_from": (TODAY - timedelta(days=365)).isoformat(),
    "date_to": TODAY.isoformat(),
}
OPEN_SINCE = PERIOD["date_from"]
results = {"PASS": 0, "FAIL": 0, "SKIP": 0}


class SkipCheck(Exception):
    pass


def record(status, label, detail=""):
    results[status] += 1
    print(f"[{status}] {label}" + (f" — {detail}" if detail else ""), flush=True)


@contextmanager
def check(label):
    try:
        yield
    except SkipCheck as exc:
        record("SKIP", label, str(exc))
    except AssertionError as exc:
        record("FAIL", label, str(exc) or "assertion failed")
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        record("FAIL", label, "invalid response or request failure")
    else:
        record("PASS", label)


def request(path, *, cookie=None, params=None, login_user=None):
    args = ["bash", "-c", 'e2e_curl "$@"', "curl",
            "-sS", "--connect-timeout", "10", "--max-time", "60",
            "-w", "\n%{http_code}"]
    payload = None
    if login_user is not None:
        args += ["-X", "POST", "-c", str(cookie),
                 "-H", "Content-Type: application/json", "--data-binary", "@-"]
        payload = json.dumps({
            "username": login_user, "password": os.environ["E2E_PASSWORD"],
        })
    else:
        args += ["-G"]
        if cookie is not None:
            args += ["-b", str(cookie)]
        for key, value in (params or {}).items():
            args += ["--data-urlencode", f"{key}={value}"]
    completed = subprocess.run(
        args + [BASE + path], input=payload, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    assert completed.returncode == 0, "curl transport error"
    body, _, status = completed.stdout.rpartition("\n")
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    return int(status), data


def expect(response, status=200):
    actual, body = response
    assert actual == status, f"HTTP {actual}, expected {status}"
    if status == 422:
        assert body["error"]["code"] == "VALIDATION_ERROR", "wrong error code"
    if status == 200:
        return body["data"]


def pipeline(cookie, **filters):
    return expect(request(PIPELINE, cookie=cookie, params={**PERIOD, **filters}))


def stage_list(cookie, stage, **filters):
    return expect(request(f"{PIPELINE}/stage/{stage}", cookie=cookie,
                          params={**PERIOD, **filters}))


def columns(data):
    assert [s["stage"] for s in data["stages"]] == list(STAGES), "stage order"
    return {s["stage"]: s for s in data["stages"]}


def cards(data):
    return [card for stage in columns(data).values() for card in stage["items"]]


def check_shape(data):
    assert SUMMARY_FIELDS <= data["summary"].keys(), "missing summary fields"
    assert isinstance(data["item_limit"], int) and data["item_limit"] > 0, "item_limit"
    for stage, column in columns(data).items():
        assert {"remaining_amount", "aged_count", "default_sort"} <= column.keys(), "stage fields"
        assert column["default_sort"] == ("newest" if stage == "done" else "oldest"), "default_sort"
        assert isinstance(column["items"], list), "items must be an array"
        assert len(column["items"]) <= data["item_limit"], "item limit exceeded"
        assert len(column["items"]) == min(column["count"], data["item_limit"]), "item count"
        for card in column["items"]:
            assert CARD_FIELDS <= card.keys(), "missing card fields"


def ordered(rows, stage, sort):
    if sort == "amount":
        key = "memo_amount" if stage == "done" else "remaining_amount"
        values = [card[key] for card in rows]
        assert values == sorted(values, reverse=True), "amount order"
    else:
        # PostgreSQL ASC places NULL last, DESC places NULL first.
        values = [(card["memo_date"] is None, card["memo_date"] or "") for card in rows]
        assert values == sorted(values, reverse=sort == "newest"), "memo_date order"


def check_page(data, page, size, total):
    pagination = data["pagination"]
    assert {"page", "page_size", "total", "total_pages"} <= pagination.keys(), "pagination fields"
    assert pagination["page"] == page and pagination["page_size"] == size, "page metadata"
    assert pagination["total"] == total, "total differs from kanban count"
    assert pagination["total_pages"] == max(1, (total + size - 1) // size), "total_pages"
    rows = data["rows"]
    assert isinstance(rows, list), "rows must be an array"
    assert len(rows) == min(size, max(0, total - (page - 1) * size)), "page row count"
    assert len({card["memo_id"] for card in rows}) == len(rows), "duplicate memo on page"
    return rows


def run_main(cookie):
    baseline = None
    with check("Default open: HTTP 200, summary, stages, card fields"):
        data = pipeline(cookie)
        assert data["mode"] == "open", "default mode"
        check_shape(data)
        for card in columns(data)["done"]["items"]:
            assert PERIOD["date_from"] <= card["memo_date"] <= PERIOD["date_to"], "done date"
        baseline = data

    with check("Range: dates of all stages within selected period"):
        data = pipeline(cookie, mode="range")
        assert data["mode"] == "range", "range mode"
        for card in cards(data):
            assert PERIOD["date_from"] <= card["memo_date"] <= PERIOD["date_to"], "date outside range"

    with check("Open with open_since: lower bound and response echo"):
        data = pipeline(cookie, mode="open", open_since=OPEN_SINCE)
        assert data["mode"] == "open" and data["open_since"] == OPEN_SINCE, "open_since echo"
        for stage, column in columns(data).items():
            for card in column["items"]:
                if stage == "done":
                    assert PERIOD["date_from"] <= card["memo_date"] <= PERIOD["date_to"], "done date"
                else:
                    assert card["memo_date"] >= OPEN_SINCE, "memo before open_since"
        assert baseline is not None, "baseline unavailable"
        assert columns(baseline)["memo"]["count"] >= columns(data)["memo"]["count"], "open count decreased without bound"

    with check("Default column sort"):
        assert baseline is not None, "baseline unavailable"
        for stage, column in columns(baseline).items():
            ordered(column["items"], stage, "newest" if stage == "done" else "oldest")
        if not any(len(c["items"]) > 1 for c in columns(baseline).values()):
            raise SkipCheck("insufficient cards for ordering")

    for flag in ("aged_only", "over_realized_only"):
        with check(f"{flag}=true: card filter and unchanged summary"):
            data = pipeline(cookie, **{flag: "true"})
            assert baseline is not None, "baseline unavailable"
            assert data["summary"] == baseline["summary"], "summary changed with toggle"
            if flag == "aged_only":
                matching = [card for stage in ("memo", "partial")
                            for card in columns(data)[stage]["items"]]
                assert all(card["age_days"] > 90 for card in matching), "card age <= 90"
                for stage in ("awaiting_lpj", "done"):
                    assert columns(data)[stage]["count"] == columns(baseline)[stage]["count"], "unrelated stage filtered"
                assert sum(columns(data)[s]["count"] for s in ("memo", "partial")) == baseline["summary"]["aged_count"], "aged total mismatch"
            else:
                assert all(card["over_realized"] is True for card in cards(data)), "card not over-realized"
                assert sum(c["count"] for c in columns(data).values()) == baseline["summary"]["over_realized_count"], "over-realized total mismatch"

    with check("Search: memo number/subject contains case-insensitive text"):
        assert baseline is not None, "baseline unavailable"
        first = next((card for card in cards(baseline) if card.get("memo_number")), None)
        if first is None:
            raise SkipCheck("no memo number available")
        # Choose a literal substring, avoiding SQL LIKE wildcard characters.
        pieces = re.findall(r"[^%_\\]+", first["memo_number"])
        if not pieces:
            raise SkipCheck("memo number contains no literal search text")
        term = max(pieces, key=len)[:100].swapcase()
        data = pipeline(cookie, search=term)
        found = cards(data)
        assert found, "search returned no cards for existing memo number"
        assert all(any(term.casefold() in (card.get(key) or "").casefold()
                       for key in ("memo_number", "memo_subject")) for card in found), "search mismatch"

    for stage in STAGES:
        for sort in ("oldest", "newest", "amount"):
            with check(f"Stage {stage}: pagination, total and sort={sort}"):
                assert baseline is not None, "baseline unavailable"
                total = columns(baseline)[stage]["count"]
                data = stage_list(cookie, stage, sort=sort, page=1, page_size=25)
                rows = check_page(data, 1, 25, total)
                ordered(rows, stage, sort)
        with check(f"Stage {stage}: page 2 has no overlap with page 1"):
            assert baseline is not None, "baseline unavailable"
            total = columns(baseline)[stage]["count"]
            if total < 2:
                raise SkipCheck("fewer than two cards")
            # Ensure page 2 exists even for small stages.
            size = min(25, total - 1)
            query = {"sort": "oldest", "page_size": size}
            first = check_page(stage_list(cookie, stage, page=1, **query), 1, size, total)
            second = check_page(stage_list(cookie, stage, page=2, **query), 2, size, total)
            assert {c["memo_id"] for c in first}.isdisjoint(c["memo_id"] for c in second), "overlapping pages"
            ordered(first + second, stage, "oldest")

    # Check forwarded filters with the same kanban and stage query.
    with check("Stage: total and open_since match filtered kanban"):
        filters = {"mode": "open", "open_since": OPEN_SINCE, "aged_only": "true"}
        data = pipeline(cookie, **filters)
        total = columns(data)["memo"]["count"]
        rows = check_page(stage_list(cookie, "memo", **filters), 1, 25, total)
        assert all(c["memo_date"] >= OPEN_SINCE and c["age_days"] > 90 for c in rows), "stage filters"

    invalid_filters = (
        ("mode=x", {"mode": "x"}),
        ("open_since=bad", {"open_since": "bad"}),
        ("search 101 characters", {"search": "x" * 101}),
        ("missing date_from", {"date_from": None}),
    )
    for path in (PIPELINE, f"{PIPELINE}/stage/memo"):
        for label, filters in invalid_filters:
            with check(f"{path}: {label} → 422 VALIDATION_ERROR"):
                params = {**PERIOD, **filters}
                expect(request(path, cookie=cookie,
                               params={k: v for k, v in params.items() if v is not None}), 422)
    for stage, filters in (
        ("foo", {}), ("memo", {"sort": "bad"}),
        ("memo", {"page": 0}), ("memo", {"page_size": 101}),
    ):
        with check(f"Stage {stage} {filters}: 422 VALIDATION_ERROR"):
            expect(request(f"{PIPELINE}/stage/{stage}", cookie=cookie,
                           params={**PERIOD, **filters}), 422)


def run_single(cookie):
    with check("Single-branch user: branch injection on kanban and stage"):
        status, _ = request("/api/auth/login", cookie=cookie,
                            login_user=os.environ["SINGLE_USER"])
        if status != 200:
            raise SkipCheck(f"single user login HTTP {status}")
        profile = expect(request("/api/auth/me", cookie=cookie))["user"]
        if profile["branch_access"] != "single":
            raise SkipCheck("configured user is not single-branch")
        primary = profile["primary_branch"]
        assert primary, "missing primary_branch"
        status, body = request(PIPELINE, cookie=cookie, params=PERIOD)
        if status == 403:
            raise SkipCheck("single user has no memo menu")
        own = expect((status, body))
        other = "002" if primary != "002" else "001"
        forced = pipeline(cookie, branch_code=other)
        for stage in STAGES:
            expected = columns(own)[stage]["count"]
            column = columns(forced)[stage]
            assert column["count"] == expected, "injected branch changed column count"
            assert all(c["branch_code"] == primary for c in column["items"]), "kanban foreign branch"
            rows = check_page(stage_list(cookie, stage, branch_code=other), 1, 25, expected)
            assert all(c["branch_code"] == primary for c in rows), "stage foreign branch"
        if not cards(forced):
            raise SkipCheck("single branch has no cards")


with tempfile.TemporaryDirectory(prefix="memo-pipeline-e2e-") as temp:
    main_cookie = Path(temp) / "main.cookie"
    single_cookie = Path(temp) / "single.cookie"
    logged_in = False
    with check("Login all-branch user"):
        expect(request("/api/auth/login", cookie=main_cookie,
                       login_user=os.environ["E2E_USER"]))
        profile = expect(request("/api/auth/me", cookie=main_cookie))["user"]
        assert profile["branch_access"] == "all", "E2E_USER must have all-branch access"
        logged_in = True
    if logged_in:
        run_main(main_cookie)
    run_single(single_cookie)
    for endpoint in (PIPELINE, f"{PIPELINE}/stage/memo"):
        with check(f"{endpoint}: without login → 401"):
            expect(request(endpoint, params=PERIOD), 401)

print("\n" + " ".join(f"{status}={count}" for status, count in results.items()))
raise SystemExit(1 if results["FAIL"] else 0)
PY
