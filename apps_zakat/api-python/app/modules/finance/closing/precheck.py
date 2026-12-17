"""Precheck Tutup Buku untuk rentang [from_date, process_date] (spec §Aturan Validasi, tabel P).

Satu fungsi `precheck_close(conn, from_date, process_date)` dipakai endpoint GET /precheck, guard
submit, dan dispatcher (per chunk). Legacy hanya memeriksa hari pertama (`CloseDay.py:96-153`);
port memeriksa SELURUH rentang (deviasi tercatat di spec).

Sampel hanya id/nomor/tanggal/kode (tanpa nama donor / nominal) — maks 20 per isu.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any, Callable

from . import service
from .service import HEAVY_TIMEOUT, as_date, fmt, ts

SAMPLE_LIMIT = 20

ERROR = 'error'
INFO = 'info'


def _issue(code: str, count: int, message: str, samples: list[dict] | None = None,
           severity: str = ERROR) -> dict:
    return {
        'code': code,
        'severity': severity,
        'count': int(count),
        'message': message,
        'samples': samples or [],
    }


def has_errors(issues: list[dict]) -> bool:
    return any(i['severity'] == ERROR for i in issues)


def first_error_message(issues: list[dict]) -> str | None:
    for i in issues:
        if i['severity'] == ERROR:
            return i['message']
    return None


# ── Registry tanggal submission posting (PENDING_POSTING_SUBMISSION) ──────────
# Extractor(payload, today) → tanggal jurnal TERKECIL yang akan dipakai dispatcher, atau None
# (tak dapat ditentukan → blokir, fail-closed). Entity di luar registry = non-posting (tidak dicek).

def _date_or_none(v: Any) -> date | None:
    try:
        return as_date(v) if v not in (None, '') else None
    except (TypeError, ValueError):
        return None


def _actual_date(payload: dict, today: date) -> date | None:
    return _date_or_none(payload.get('actual_date'))


def _zis_multi_bank_upload(payload: dict, today: date) -> date | None:
    rows = payload.get('rows')
    if not isinstance(rows, list) or not rows:
        return None
    dates: list[date] = []
    for r in rows:
        d = _date_or_none(r.get('transaction_date')) if isinstance(r, dict) else None
        dates.append(d or today)  # baris tanpa tanggal → dispatcher memakai "sekarang"
    return min(dates)


def _hc_zis_upload(payload: dict, today: date) -> date | None:
    # Sebelum P1: journal_date = now() saat approve (temuan #3); setelah P1: tanggal_transaksi.
    # Ambil yang terkecil agar aman di kedua versi.
    d = _date_or_none(payload.get('tanggal_transaksi'))
    return min(d, today) if d else today


def _min_journal_dates(payload: dict) -> date | None:
    raw = payload.get('journal_dates')
    if not isinstance(raw, list) or not raw:
        return None
    dates = [_date_or_none(x) for x in raw]
    if any(d is None for d in dates):
        return None
    return min(dates)  # type: ignore[type-var]


def _hc_zis_update_date(payload: dict, today: date) -> date | None:
    new = _date_or_none(payload.get('tanggal_baru'))
    old = _min_journal_dates(payload)  # tanggal jurnal lama hanya diketahui bila P1 menstempelnya
    if new is None or old is None:
        return None
    return min(new, old)


def _journal_dates_only(payload: dict, today: date) -> date | None:
    return _min_journal_dates(payload)


def _ga_depreciation(payload: dict, today: date) -> date | None:
    rows = payload.get('preview_rows')
    if not isinstance(rows, list) or not rows:
        return None
    dates = [_date_or_none(r.get('process_date')) if isinstance(r, dict) else None for r in rows]
    if any(d is None for d in dates):
        return None
    return min(dates)  # type: ignore[type-var]


POSTING_ENTITY_DATE: dict[str, Callable[[dict, date], date | None]] = {
    'penghimpunan': _actual_date,
    'penyaluran': _actual_date,
    'transaksi_umum': _actual_date,
    'uang_muka_pengembalian': _actual_date,
    'transfer_antar_rekening': _actual_date,
    'amil_income': _actual_date,
    'amil_expense': _actual_date,
    # batch harian piutang dicari dengan CAST(batchdate AS DATE) = actual_date
    # (receivable/posting.py:get_or_create_daily_batch) → batch_date selalu = actual_date.
    'piutang': _actual_date,
    'zis_multi_bank_upload': _zis_multi_bank_upload,
    'hc_zis_upload': _hc_zis_upload,
    'hc_zis_update_date': _hc_zis_update_date,
    'hc_zis_delete': _journal_dates_only,
    'zis_multi_bank_delete': _journal_dates_only,
    # Upload ZIS Non Rutin: payload sama bentuknya (rows[*].transaction_date / journal_dates)
    'zis_non_routine_upload': _zis_multi_bank_upload,
    'zis_non_routine_delete': _journal_dates_only,
    'ga_asset_depreciation': _ga_depreciation,
    # 'uang_muka' tidak membuat jurnal (temuan #5) → tidak dicek.
}


def blocking_submission(entity_type: str, status: str, payload: dict, process_date: date,
                        today: date) -> tuple[bool, date | None]:
    """(blokir?, tanggal) untuk satu submission posting PENDING/PROCESSING."""
    extractor = POSTING_ENTITY_DATE.get(entity_type)
    if extractor is None:
        return False, None
    try:
        d = extractor(payload if isinstance(payload, dict) else {}, today)
    except Exception:  # noqa: BLE001 — payload rusak → fail-closed
        d = None
    if status == 'PROCESSING':
        return True, d
    return (d is None or d <= process_date), d


# ── Query ─────────────────────────────────────────────────────────────────────

async def _fetch(conn: Any, sql: str, *args: Any) -> list[dict]:
    return [dict(r) for r in await conn.fetch(sql, *args, timeout=HEAVY_TIMEOUT)]


async def _count_and_samples(conn: Any, sql: str, *args: Any) -> tuple[int, list[dict]]:
    """`sql` harus memilih kolom `total` (COUNT(*) OVER ()) + kolom sampel, LIMIT SAMPLE_LIMIT."""
    rows = await _fetch(conn, sql, *args)
    if not rows:
        return 0, []
    total = int(rows[0].pop('total'))
    for r in rows[1:]:
        r.pop('total', None)
    return total, rows


_JOURNAL_RANGE = 'j.journal_date >= $1 AND j.journal_date < $2'


async def precheck_close(conn: Any, from_date: date, process_date: date) -> list[dict]:
    """Jalankan 14 cek untuk [from_date, process_date]. Return daftar isu (kosong = lolos)."""
    issues: list[dict] = []
    start = ts(from_date)
    end_excl = ts(process_date + timedelta(days=1))
    end_incl = ts(process_date)  # batas legacy `<= to_date(ProcessDayFlat)` (00:00)

    # JOURNAL_NOT_POSTED — CloseDay.py:96-103 (legacy hanya hari pertama)
    n, samples = await _count_and_samples(
        conn,
        'SELECT j.journal_no, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date, '
        '       COUNT(*) OVER () AS total '
        'FROM transaction.journal j '
        f"WHERE {_JOURNAL_RANGE} AND COALESCE(j.is_posted, 'F') <> 'T' "
        f'ORDER BY j.journal_date, j.journal_no LIMIT {SAMPLE_LIMIT}',
        start, end_excl,
    )
    if n:
        issues.append(_issue('JOURNAL_NOT_POSTED', n,
                             f'Masih ada jurnal yang belum diposting ({n} jurnal).', samples))

    # TXN_WITHOUT_JOURNAL — SQL identik CloseDay.py:116-130 (batas `>= hari aktif AND <= tgl proses`),
    # dihitung per transaksi (legacy menghitung per transactionitem).
    n, samples = await _count_and_samples(
        conn,
        'SELECT t.transactionid AS transaction_id, t.transactionno AS transaction_no, '
        '       CAST(CAST(t.actualdate AS DATE) AS TEXT) AS date, t.transactioncode AS transaction_code, '
        '       COUNT(*) OVER () AS total '
        'FROM transaction.transaction t '
        'WHERE t.actualdate >= $1 AND t.actualdate <= $2 '
        "  AND COALESCE(t.flag_omit_journal, 'F') <> 'T' "
        '  AND EXISTS (SELECT 1 FROM transaction.transactionitem ti WHERE ti.transactionid = t.transactionid) '
        '  AND NOT EXISTS ( '
        '      SELECT 1 FROM transaction.journal j '
        '      JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal '
        '      WHERE j.journal_date >= $1 AND j.journal_date <= $2 AND j.journal_no = t.journalno) '
        f'ORDER BY t.actualdate, t.transactionid LIMIT {SAMPLE_LIMIT}',
        start, end_incl,
    )
    if n:
        issues.append(_issue(
            'TXN_WITHOUT_JOURNAL', n,
            f'Masih ada transaksi yang belum berhasil dijurnal ({n} transaksi). '
            'Selesaikan atau tandai dikecualikan.',
            samples,
        ))

    # ITEM_WITHOUT_INSTANCE / ITEM_WITHOUT_RATE / ITEM_INSTANCE_MISMATCH / CPA_PARTICIPANT_MISSING
    # (CloseDay.py:136-153 untuk CPA; legacy join instance via account_code → port via accountinstance_id)
    item_rows = await _fetch(
        conn,
        'SELECT '
        '  COUNT(*) FILTER (WHERE ai.accountinstance_id IS NULL) AS no_instance, '
        '  COUNT(*) FILTER (WHERE i.nilai_kurs IS NULL) AS no_rate, '
        '  COUNT(*) FILTER (WHERE ai.accountinstance_id IS NOT NULL AND ( '
        '      ai.account_code IS DISTINCT FROM i.fl_account '
        '      OR ai.branch_code IS DISTINCT FROM i.branch_code)) AS mismatch, '
        "  COUNT(*) FILTER (WHERE a.account_type IN ('I', 'X') "
        '      AND ai.accountinstance_id IS NOT NULL AND ai.fl_cpa_accountinstance IS NULL) AS cpa_missing '
        'FROM transaction.journalitem i '
        'JOIN transaction.journal j ON i.fl_journal = j.journal_no '
        'LEFT JOIN transaction.accountinstance ai ON ai.accountinstance_id = i.accountinstance_id '
        'LEFT JOIN transaction.account a ON a.account_code = ai.account_code '
        f'WHERE {_JOURNAL_RANGE}',
        start, end_excl,
    )
    agg = item_rows[0] if item_rows else {}
    item_checks = (
        ('ITEM_WITHOUT_INSTANCE', 'no_instance', 'ai.accountinstance_id IS NULL',
         'Ada item jurnal tanpa account instance ({n} item). Jalankan backfill/perbaiki posting.'),
        ('ITEM_WITHOUT_RATE', 'no_rate', 'i.nilai_kurs IS NULL',
         'Ada item jurnal tanpa nilai kurs ({n} item).'),
        ('ITEM_INSTANCE_MISMATCH', 'mismatch',
         'ai.accountinstance_id IS NOT NULL AND (ai.account_code IS DISTINCT FROM i.fl_account '
         'OR ai.branch_code IS DISTINCT FROM i.branch_code)',
         'Ada item jurnal yang akun/cabangnya tidak sesuai account instance ({n} item).'),
        ('CPA_PARTICIPANT_MISSING', 'cpa_missing',
         "a.account_type IN ('I', 'X') AND ai.accountinstance_id IS NOT NULL "
         'AND ai.fl_cpa_accountinstance IS NULL',
         'Ada item jurnal ke akun pendapatan/beban tanpa akun CPA ({n} item).'),
    )
    for code, key, cond, msg in item_checks:
        n = int(agg.get(key) or 0)
        if not n:
            continue
        # cond = konstanta modul (bukan input user)
        samples = await _fetch(
            conn,
            'SELECT i.fl_journal AS journal_no, i.journalitem_no AS item_no, i.fl_account AS account_code, '
            '       i.branch_code, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date '
            'FROM transaction.journalitem i '
            'JOIN transaction.journal j ON i.fl_journal = j.journal_no '
            'LEFT JOIN transaction.accountinstance ai ON ai.accountinstance_id = i.accountinstance_id '
            'LEFT JOIN transaction.account a ON a.account_code = ai.account_code '
            f'WHERE {_JOURNAL_RANGE} AND {cond} '
            f'ORDER BY j.journal_date, i.fl_journal, i.journalitem_no LIMIT {SAMPLE_LIMIT}',
            start, end_excl,
        )
        issues.append(_issue(code, n, msg.format(n=n), samples))

    # JOURNAL_OFF_CALENDAR — JOIN legacy `d.datevalue = q.journal_date` (CloseDay.py:225) membuang
    # jurnal ber-jam / di luar kalender secara diam-diam.
    n, samples = await _count_and_samples(
        conn,
        'SELECT j.journal_no, CAST(j.journal_date AS TEXT) AS date, COUNT(*) OVER () AS total '
        'FROM transaction.journal j '
        f'WHERE {_JOURNAL_RANGE} '
        '  AND EXISTS (SELECT 1 FROM transaction.journalitem i WHERE i.fl_journal = j.journal_no) '
        "  AND (j.journal_date <> date_trunc('day', j.journal_date) "
        '       OR NOT EXISTS (SELECT 1 FROM transaction.accountingday d WHERE d.datevalue = j.journal_date)) '
        f'ORDER BY j.journal_date, j.journal_no LIMIT {SAMPLE_LIMIT}',
        start, end_excl,
    )
    if n:
        issues.append(_issue('JOURNAL_OFF_CALENDAR', n,
                             f'Ada jurnal bertanggal-jam atau di luar kalender akuntansi ({n} jurnal).',
                             samples))

    # NEXT_YEAR_MISSING — accounting_period.py:214-215 ("Tidak ada hari berikutnya!")
    nxt_row = await _fetch(
        conn,
        "SELECT datevalue FROM transaction.accountingday WHERE datevalue > $1 AND isworkday = 'T' "
        'ORDER BY datevalue LIMIT 1',
        ts(process_date),
    )
    next_workday = as_date(nxt_row[0]['datevalue']) if nxt_row else None
    if next_workday is None:
        issues.append(_issue(
            'NEXT_YEAR_MISSING', 1,
            f'Tidak ada hari kerja berikutnya setelah {fmt(process_date)}. '
            f'Buat tahun akuntansi {process_date.year + 1} terlebih dahulu.',
        ))
    elif next_workday > process_date + timedelta(days=1):
        # JOURNAL_ON_SKIPPED_HOLIDAY — hari libur (process_date, next_workday) ditutup SetActiveDay
        # tanpa dailybalance (celah legacy).
        n, samples = await _count_and_samples(
            conn,
            'SELECT j.journal_no, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date, '
            '       COUNT(*) OVER () AS total '
            'FROM transaction.journal j '
            'WHERE j.journal_date >= $1 AND j.journal_date < $2 '
            '  AND EXISTS (SELECT 1 FROM transaction.journalitem i WHERE i.fl_journal = j.journal_no) '
            f'ORDER BY j.journal_date, j.journal_no LIMIT {SAMPLE_LIMIT}',
            end_excl, ts(next_workday),
        )
        if n:
            issues.append(_issue(
                'JOURNAL_ON_SKIPPED_HOLIDAY', n,
                f'Ada jurnal pada hari libur setelah {fmt(process_date)} yang akan ikut ditutup ({n} jurnal).',
                samples,
            ))

    # DAILYBALANCE_EXISTS — idempotensi (MIGRATION §5.5)
    rows = await _fetch(
        conn,
        'SELECT COUNT(*) AS n, CAST(CAST(MIN(datevalue) AS DATE) AS TEXT) AS min_date '
        'FROM transaction.dailybalance WHERE datevalue >= $1',
        start,
    )
    n = int(rows[0]['n'] or 0) if rows else 0
    if n:
        issues.append(_issue(
            'DAILYBALANCE_EXISTS', n,
            f'Daily balance untuk tanggal ≥ {fmt(from_date)} sudah ada ({n} baris). Lakukan BackDate dahulu.',
            [{'date': rows[0]['min_date']}],
        ))

    # PENDING_POSTING_SUBMISSION — registry POSTING_ENTITY_DATE (fail-closed)
    subs = await _fetch(
        conn,
        'SELECT s.id, s.entity_type, s.status, s.payload FROM otorisasi.submission s '
        "WHERE s.status IN ('PENDING', 'PROCESSING') AND s.entity_type = ANY(CAST($1 AS TEXT[])) "
        'ORDER BY s.id',
        sorted(POSTING_ENTITY_DATE),
    )
    today = service.today_wib()
    blocked: list[dict] = []
    for s in subs:
        payload = s.get('payload')
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                payload = {}
        block, d = blocking_submission(s['entity_type'], s['status'], payload or {}, process_date, today)
        if block:
            blocked.append({
                'submission_id': s['id'], 'entity_type': s['entity_type'], 'status': s['status'],
                'date': d.isoformat() if d else None,
            })
    if blocked:
        issues.append(_issue(
            'PENDING_POSTING_SUBMISSION', len(blocked),
            f'Masih ada pengajuan transaksi yang menunggu otorisasi/diproses untuk tanggal ≤ '
            f'{fmt(process_date)} ({len(blocked)} pengajuan). Otorisasi atau tolak terlebih dahulu.',
            blocked[:SAMPLE_LIMIT],
        ))

    # PENDING_UPLOAD_BATCH — batchupload 'Q' atau 'P' dengan item ≤ process_date / tanpa tanggal
    n, samples = await _count_and_samples(
        conn,
        'SELECT b.batchid AS batch_id, b.authstatus AS status, COUNT(*) OVER () AS total '
        'FROM transaction.batchupload b '
        "WHERE b.authstatus = 'Q' OR (b.authstatus = 'P' AND EXISTS ( "
        '  SELECT 1 FROM transaction.batchuploaditem bi WHERE bi.batchid = b.batchid '
        '    AND (bi.transactiondate IS NULL OR bi.transactiondate < $1))) '
        f'ORDER BY b.batchid LIMIT {SAMPLE_LIMIT}',
        end_excl,
    )
    if n:
        issues.append(_issue('PENDING_UPLOAD_BATCH', n,
                             f'Masih ada batch upload yang menunggu otorisasi/diproses ({n} batch).',
                             samples))

    # PENDING_DAY_UPDATE — koeksistensi Periode Akuntansi tahap 2
    n, samples = await _count_and_samples(
        conn,
        "SELECT s.id AS submission_id, s.status, s.payload->>'date' AS date, COUNT(*) OVER () AS total "
        'FROM otorisasi.submission s '
        "WHERE s.entity_type = 'accounting_day_update' AND s.status IN ('PENDING', 'PROCESSING') "
        "  AND s.payload->>'date' >= $1 AND s.payload->>'date' <= $2 "
        f'ORDER BY s.id LIMIT {SAMPLE_LIMIT}',
        from_date.isoformat(), process_date.isoformat(),
    )
    if n:
        issues.append(_issue('PENDING_DAY_UPDATE', n,
                             f'Masih ada perubahan hari libur/kerja yang menunggu otorisasi di rentang ini '
                             f'({n} pengajuan).', samples))

    # INSTANCE_SIGN_NULL (info) — akan diisi langkah S1 (CloseDay.py:77-94)
    rows = await _fetch(
        conn, 'SELECT COUNT(*) AS n FROM transaction.accountinstance WHERE balance_sign IS NULL',
    )
    n = int(rows[0]['n'] or 0) if rows else 0
    if n:
        issues.append(_issue('INSTANCE_SIGN_NULL', n,
                             f'{n} account instance belum memiliki balance_sign; akan diisi otomatis.',
                             severity=INFO))

    return issues
