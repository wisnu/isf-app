"""Detail Dokumen Masuk/Keluar harus membawa id_jenis_dokumen agar form edit terisi."""
import asyncio
import re

import pytest

from app.modules.generalaffair.document import service


@pytest.mark.parametrize('detail', [service.get_incoming_detail, service.get_outgoing_detail])
def test_detail_membawa_id_jenis_dokumen(monkeypatch, detail):
    async def fetch_one(sql, *args):
        # Seperti DB: hanya kolom yang benar-benar di-SELECT yang tersedia.
        select = sql.split('FROM')[0].replace('SELECT', '')
        cols = [re.split(r'\s+AS\s+', c.strip())[-1].split('.')[-1] for c in re.split(r',(?![^(]*\))', select)
                if 'CAST' not in c] + re.findall(r'AS VARCHAR\) AS (\w+)', select)
        row = dict.fromkeys(cols)
        row['dokumenid'] = args[0]
        if 'idjenisdokumen' in row:
            row['idjenisdokumen'] = 7
        return row

    async def fetch_all(sql, *args):
        return []

    monkeypatch.setattr(service, 'fetch_one', fetch_one)
    monkeypatch.setattr(service, 'fetch_all', fetch_all)
    hasil = asyncio.run(detail(5)).model_dump()
    assert hasil['dokumen_id'] == 5
    assert hasil.get('id_jenis_dokumen') == 7
