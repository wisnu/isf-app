from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from app.modules.finance.inquiry.transaction_history import repo
from app.modules.finance.inquiry.transaction_history.schema import (
    JournalItem, RepostResult, SearchPage, TransactionDetail, TransactionRow,
)
from app.shared.accounting import (
    PostingItem, assert_posting_date_open, build_lines, gl_for_account, gl_for_collection,
    gl_for_distribution, to_posting_date, write_journal,
)
from app.shared.db import get_pool


def _to_row(r: dict) -> TransactionRow:
    return TransactionRow(
        transaction_id=int(r['transactionid']),
        transaction_no=r.get('transactionno'),
        transaction_date=str(r.get('transactiondate') or '')[:10],
        actual_date=str(r.get('actualdate') or '')[:10],
        amount=float(r.get('amount') or 0),
        donor_no=r.get('donorno'),
        donor_name=r.get('donorname'),
        reference_no=r.get('referenceno'),
        description=r.get('description'),
        inputer=r.get('inputer'),
        auth_status=r.get('authstatus'),
        is_posted=r.get('isposted'),
        auth_operation_mode=r.get('authoperationmode'),
        branch_code=r.get('branchcode'),
        channel_account_no=r.get('channelaccountno'),
        channel_name=r.get('channelname'),
        external_transaction_id=r.get('exttransactionid'),
        title_subsystem=r.get('titlesubsystem'),
    )


async def search(
    begin: str, end: str,
    date_type: str = 'actual',
    sort_by: str = 'actual_date',
    search_category: str = 'none',
    search_text: str | None = None,
    cash_account_no: str | None = None,
    page: int = 1,
    page_size: int = 50,
    branch: str | None = None,
    is_spv: bool = False,
    user_id: str = '',
) -> SearchPage:
    page_size = min(max(1, page_size), 200)
    page = max(1, page)
    total, rows_raw = await __import__('asyncio').gather(
        repo.count_transactions(
            begin=begin, end=end, date_type=date_type,
            search_category=search_category, search_text=search_text,
            cash_account_no=cash_account_no, branch=branch,
            is_spv=is_spv, user_id=user_id,
        ),
        repo.search_transactions(
            begin=begin, end=end, date_type=date_type, sort_by=sort_by,
            search_category=search_category, search_text=search_text,
            cash_account_no=cash_account_no, page=page, page_size=page_size,
            branch=branch, is_spv=is_spv, user_id=user_id,
        ),
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return SearchPage(
        rows=[_to_row(r) for r in rows_raw],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def detail(transaction_id: int, scope_branch: str | None = None) -> TransactionDetail | None:
    row = await repo.get_transaction(transaction_id, scope_branch=scope_branch)
    if not row:
        return None
    journal_no = row.get('journalno')
    ji_raw = await repo.get_journal_items(journal_no) if journal_no else []
    journal_items = [
        JournalItem(
            journalitem_no=int(ji['journalitem_no']),
            fl_account=ji.get('fl_account'),
            account_name=ji.get('account_name'),
            branch_code=ji.get('branch_code'),
            currency_code=ji.get('valuta_code'),
            amount_debit=float(ji.get('amount_debit') or 0),
            amount_credit=float(ji.get('amount_credit') or 0),
            description=ji.get('description'),
            subaccount_code=ji.get('subaccountcode'),
            subaccount_name=ji.get('subaccountname'),
        )
        for ji in ji_raw
    ]
    return TransactionDetail(**_to_row(row).model_dump(), journal_items=journal_items)


async def _repost_posting_items(conn, transaction_id: int) -> list[PostingItem]:
    """Rekonstruksi item jurnal dari transactionitem — pemetaan GL legacy:
    D (penghimpunan) → GetCollectionInterface(fundentity); Z (penyaluran) → GetDistributionInterface
    rekening sumber dana; kas/bank & piutang → GetAccountInterface; item GL (tanpa ATI) → accountcode.
    Kode jurnal = `transactionitem.parameterjournalid` (kosong/'GT' → '10', legacy GeneralTransaction).
    """
    rows = await conn.fetch(
        """SELECT ti.transactionitemid, ti.amount, ti.mutationtype, ti.branchcode,
                  ti.currencycode, ti.rate, ti.parameterjournalid, ti.accountcode,
                  ti.refaccountno, ti.refaccountname, ti.description, ti.transactionitemtype,
                  ati.accounttitype, ati.accountno, ati.fundentity, ati.ashnaf,
                  ati.fundaccountno, ati.percentageofamil,
                  pa.productid AS product_id, fpa.productid AS fund_product_id
           FROM transaction.transactionitem ti
           LEFT JOIN transaction.accounttransactionitem ati
             ON ati.transactionitemid = ti.transactionitemid
           LEFT JOIN transaction.productaccount pa ON pa.accountno = ati.accountno
           LEFT JOIN transaction.productaccount fpa ON fpa.accountno = ati.fundaccountno
           WHERE ti.transactionid = $1
           ORDER BY ti.transactionitemid""",
        transaction_id,
    )
    if not rows:
        raise ValueError(f'Transaksi {transaction_id} tidak memiliki item')
    out: list[PostingItem] = []
    for r in rows:
        accountno = (r['accountno'] or '').strip()
        ati_type = (r['accounttitype'] or '').strip().upper()
        if not accountno:
            gl = (r['accountcode'] or r['refaccountno'] or '').strip()
            source_class = 'GLTransactionItem'
        elif ati_type == 'D':
            gl = await gl_for_collection(conn, accountno, r['fundentity'])
            source_class = 'DonorTransactionItem'
        elif ati_type == 'Z':
            if not r['fundaccountno']:
                raise ValueError(
                    f"Rekening sumber dana item penyaluran {r['transactionitemid']} kosong"
                )
            gl = await gl_for_distribution(conn, r['fundaccountno'], accountno, r['ashnaf'])
            source_class = 'ZakahDistTransactItem'
        else:
            gl = await gl_for_account(conn, accountno)
            source_class = 'AccountTransactionItem'
        code = (r['parameterjournalid'] or '').strip()
        if code in ('', 'GT'):
            code = '10'
        pct = r['percentageofamil']
        out.append(PostingItem(
            transaction_item_id=int(r['transactionitemid']), journal_code=code, account_code=gl,
            branch_code=(r['branchcode'] or '').strip(), mutation_type=(r['mutationtype'] or '').strip(),
            amount=Decimal(str(r['amount'] or 0)), currency_code=(r['currencycode'] or 'IDR').strip(),
            rate=Decimal(str(r['rate'] or 1)), ref_account_no=accountno or gl,
            ref_account_name=r['refaccountname'], description=r['description'],
            source_class_id=source_class,
            product_id=r['fund_product_id'] or r['product_id'],
            percentage_of_amil=Decimal(str(pct)) if pct is not None else None,
        ))
    return out


async def repost_journal(
    transaction_id: int,
    user_id: str,
    branch_code: str,
    is_spv: bool,
    scope_branch: str | None = None,
) -> RepostResult:
    pool = get_pool()
    async with pool.acquire() as conn:
        tx = await conn.fetchrow(
            """SELECT transactionid, transactionno, transactiondate, actualdate,
                      transactioncode, description, branchcode, isposted
               FROM transaction.transaction WHERE transactionid = $1""",
            transaction_id,
        )
        # Scope branch (user single-branch): cabang lain = tidak ada, termasuk untuk SPV.
        if not tx or (scope_branch and (tx['branchcode'] or '').strip() != scope_branch):
            raise LookupError(f'Transaksi {transaction_id} tidak ditemukan')
        if not is_spv and (tx['branchcode'] or '').strip() != (branch_code or '').strip():
            raise PermissionError('BRANCH_FORBIDDEN')
        if (tx['isposted'] or 'F') == 'T':
            raise ValueError('ALREADY_POSTED')

        # Tanggal jurnal = tanggal transaksi (actualdate; legacy InsertJournalBlock ActualDate)
        trans_date = to_posting_date(tx['actualdate'] or tx['transactiondate'])
        branch = (tx['branchcode'] or branch_code or '001').strip()
        year = trans_date.year
        journal_type = (tx['transactioncode'] or '').strip() or 'GT'

        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, trans_date)
            posting_items = await _repost_posting_items(conn, transaction_id)

            seq = await conn.fetchval(
                "SELECT nextval('transaction.seq_transactionnumber')"
            )
            journal_no = f'J{branch}-{year}-{int(seq):07d}'

            jblock_id = int(await conn.fetchval(
                "SELECT nextval('transaction.seq_journalblock')"
            ))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, journal_no, system_id, class_id, key_id,
                    subsystemcode, transaction_tag)
                   VALUES ($1,$2,'TRANS','Transaction',$3,'CORE',$4)""",
                jblock_id, journal_no, transaction_id, journal_type,
            )

            lines = await build_lines(conn, posting_items, tx_branch_code=branch)
            await write_journal(
                conn, journal_no=journal_no, journal_type=journal_type, tx_date=trans_date,
                period=period, description=tx['description'] or tx['transactionno'] or '',
                userid=(user_id or '').upper(), branch_code=branch,
                source_app_ref=str(transaction_id), block_id=jblock_id, lines=lines,
            )
            await conn.execute(
                """UPDATE transaction.transaction
                   SET journalno = $1, journalblockid = $3, isposted = 'T'
                   WHERE transactionid = $2""",
                journal_no, transaction_id, jblock_id,
            )

    return RepostResult(journal_no=journal_no, success=True)
