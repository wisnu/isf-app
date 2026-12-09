"""Parity GL: rekonstruksi baris jurnal dengan mesin baru (hanya SELECT) vs journalitem legacy 2026.
# Jalankan: sudo -n docker run --rm --network host --env-file <infra/.env> -e PARITY_N=500 -v "$PWD/apps_zakat/api-python":/app -v <dir-skrip>:/parity -w /app isf-zakat-api-python:dev python /parity/parity_gl_check.py
Berjalan di transaksi READ ONLY yang selalu di-ROLLBACK (raise _Rollback)."""
import asyncio, json, os, sys
from collections import Counter, defaultdict
from decimal import Decimal
import asyncpg

sys.path.insert(0, '/app')
from app.modules.finance.inquiry.transaction_history.service import _repost_posting_items
from app.shared.accounting import build_lines, resolve_lines

N = int(os.environ.get('PARITY_N', '60'))


class _Rollback(Exception):
    pass


def q2(v):
    return Decimal(str(v or 0)).quantize(Decimal('0.01'))


async def main():
    dsn = os.environ['DATABASE_URL_ZAKAT'].replace('host.containers.internal', 'localhost')
    conn = await asyncpg.connect(dsn)
    out = {}
    try:
        async with conn.transaction(readonly=True):
            codes = [r['transactioncode'] for r in await conn.fetch(
                """SELECT DISTINCT transactioncode FROM transaction.transaction
                   WHERE actualdate >= '2026-01-01' AND actualdate < '2027-01-01'""")]
            for code in sorted(codes):
                txs = await conn.fetch(
                    """SELECT t.transactionid, t.journalno, t.branchcode FROM transaction.transaction t
                       JOIN transaction.journal j ON j.journal_no = t.journalno
                       WHERE t.transactioncode = $1 AND t.actualdate >= '2026-01-01'
                         AND t.actualdate < '2027-01-01'
                       ORDER BY md5(CAST(t.transactionid AS TEXT)) LIMIT $2""", code, N)
                stat = Counter(); examples = []
                for t in txs:
                    legacy = await conn.fetch(
                        """SELECT fl_account, branch_code, amount_debit, amount_credit, accountinstance_id,
                                  subaccountcode, nilai_kurs, kode_kurs
                           FROM transaction.journalitem WHERE fl_journal = $1""", t['journalno'])
                    L = Counter((r['fl_account'].strip(), (r['branch_code'] or '').strip(),
                                 q2(r['amount_debit']), q2(r['amount_credit'])) for r in legacy)
                    Li = {(r['fl_account'].strip(), (r['branch_code'] or '').strip()): r['accountinstance_id']
                          for r in legacy}
                    try:
                        sp = await conn.execute('SAVEPOINT p')
                        items = await _repost_posting_items(conn, t['transactionid'])
                        lines = await build_lines(conn, items, tx_branch_code=(t['branchcode'] or '').strip())
                        res = await resolve_lines(conn, lines, default_branch=(t['branchcode'] or '').strip())
                        await conn.execute('RELEASE SAVEPOINT p')
                    except Exception as e:  # noqa: BLE001
                        await conn.execute('ROLLBACK TO SAVEPOINT p')
                        stat['error'] += 1
                        if len(examples) < 4:
                            examples.append({'tx': t['transactionid'], 'error': f'{type(e).__name__}: {e}'})
                        continue
                    Nw = Counter((r.gl_account_code, r.branch_code, q2(r.debit), q2(r.credit)) for r in res)
                    inst_ok = all(Li.get((r.gl_account_code, r.branch_code)) in (None, r.accountinstance_id)
                                  for r in res)
                    if Nw == L:
                        stat['identical'] += 1
                        if not inst_ok:
                            stat['instance_diff'] += 1
                    else:
                        stat['diff'] += 1
                        if len(examples) < 4:
                            examples.append({'tx': t['transactionid'], 'legacy_only': [list(map(str, k)) for k in (L - Nw)],
                                             'new_only': [list(map(str, k)) for k in (Nw - L)]})
                out[code] = {'sampled': len(txs), **stat, 'examples': examples}
            raise _Rollback()
    except _Rollback:
        pass
    finally:
        await conn.close()
    print(json.dumps(out, indent=1, default=str))

asyncio.run(main())
