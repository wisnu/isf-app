"""List ribuan baris upload hanya berisi ringkasan; detail tetap lengkap."""
import json
from pathlib import Path

import pytest

from app.modules.finance.monitoring.authorization import repo
from app.modules.finance.monitoring.authorization.upload_summary import attach_upload_summary
from app.modules.finance.upload.hc_zis.parse import parse_hc_zis_xls


@pytest.mark.parametrize('entity_type,payload,expected', [
    ('hc_zis_upload', {'items': [
        {'zakat_amount': 30, 'infaq_amount': -10, 'wakaf_amount': 5},
        {'wakaf_amount': 20}, {'taqurma_amount': 2}, {'zakat_amount': -8},
    ]}, {'total_rows': 4, 'total_amount': 57, 'posted_rows': 2}),
    ('zis_multi_bank_upload', {'rows': [
        {'amount': 999, 'zakat_profesi': 10, 'infaq': 20},
        {'amount': 5, 'zakat_maal': 5},
    ]}, {'total_rows': 2, 'total_amount': 35}),
    ('zis_non_routine_upload', {'rows': [{'amount': 25}, {'amount': 10}]},
     {'total_rows': 2, 'total_amount': 35}),
])
def test_upload_summary_recomputed_from_rows(entity_type, payload, expected):
    payload['_list_summary'] = {'total_amount': 123456789}
    attach_upload_summary(entity_type, payload)
    assert payload['_list_summary'] == expected
    attach_upload_summary(entity_type, payload)
    assert payload['_list_summary'] == expected


@pytest.mark.asyncio
@pytest.mark.usefixtures('db_pool')
async def test_hc_list_compact_with_old_and_new_payload():
    fixture = Path(__file__).resolve().parents[4] / 'testing/ui-e2e/fixtures/zis-hc.xls'
    payload = parse_hc_zis_xls(fixture.read_bytes()).model_dump()
    assert len(payload['items']) == 7229

    old_id = await repo.create_submission('hc_zis_upload', 'keuangan', '001', payload, 'PYTEST_UPLOAD_LIST')
    attach_upload_summary('hc_zis_upload', payload)
    new_id = await repo.create_submission('hc_zis_upload', 'keuangan', '001', payload, 'PYTEST_UPLOAD_LIST')
    other_id = await repo.create_submission(
        'penghimpunan', 'keuangan', '001', {'items': [{'amount': 100}]}, 'PYTEST_UPLOAD_LIST',
    )
    rows, total = await repo.list_submissions(submitted_by='PYTEST_UPLOAD_LIST')
    assert total == 3
    by_id = {row['id']: row for row in rows}
    for submission_id in (old_id, new_id):
        small = by_id[submission_id]['payload']
        if isinstance(small, str):
            small = json.loads(small)
        assert 'items' not in small
        assert small['_list_summary'] == payload['_list_summary']
        assert len(json.dumps(small)) < len(json.dumps(payload)) * 0.05
        detail = await repo.get_submission(submission_id, submitted_by='PYTEST_UPLOAD_LIST')
        assert detail['payload']['items'] == payload['items']
        assert await repo.get_submission(submission_id, submitted_by='OTHER_USER') is None
    other = by_id[other_id]['payload']
    if isinstance(other, str):
        other = json.loads(other)
    assert other['items'] == [{'amount': 100}]


@pytest.mark.asyncio
@pytest.mark.usefixtures('db_pool')
@pytest.mark.parametrize('entity_type,rows,amount', [
    ('zis_multi_bank_upload', [{'zakat_profesi': 30, 'infaq': 20, 'amount': 75}], 50),
    ('zis_non_routine_upload', [{'amount': 20}, {'amount': 30}], 50),
    ('upload_penghimpunan', [{'amount': 50}], 50),
])
async def test_old_upload_list_summary(entity_type, rows, amount):
    payload = {'filename': 'batch.xls', 'rows': rows}
    if entity_type == 'upload_penghimpunan':
        payload['total_amount'] = amount
    submission_id = await repo.create_submission(
        entity_type, 'keuangan', '001', payload, 'PYTEST_UPLOAD_LIST',
    )
    result, _ = await repo.list_submissions(submitted_by='PYTEST_UPLOAD_LIST')
    small = result[0]['payload']
    if isinstance(small, str):
        small = json.loads(small)
    assert 'rows' not in small
    summary = small if entity_type == 'upload_penghimpunan' else small['_list_summary']
    assert summary['total_rows'] == len(rows)
    assert summary['total_amount'] == amount
    detail = await repo.get_submission(submission_id)
    assert detail['payload'] == payload
