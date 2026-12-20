"""Ringkasan upload untuk list otorisasi; payload detail tetap utuh."""
from __future__ import annotations

import math

from app.modules.finance.upload.zis_multi_bank.schema import PRODUCT_COLUMN_MAP

HC_FIELDS = ('zakat_amount', 'infaq_amount', 'anak_asuh_amount',
             'anak_yatim_amount', 'wakaf_amount', 'taqurma_amount')
ZMB_FIELDS = tuple(field for _, field, _ in PRODUCT_COLUMN_MAP)
UPLOAD_FIELDS = {
    'hc_zis_upload': ('items', HC_FIELDS),
    'zis_multi_bank_upload': ('rows', ZMB_FIELDS),
    'zis_non_routine_upload': ('rows', ('amount',)),
}


def _number(value: object) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else 0.0
    except (TypeError, ValueError):
        return 0.0


def attach_upload_summary(entity_type: str, payload: dict) -> None:
    """Hitung dari data asli di server, termasuk saat payload diubah/resubmit."""
    payload.pop('_list_summary', None)
    config = UPLOAD_FIELDS.get(entity_type)
    if config is None:
        return
    array_key, fields = config
    rows = payload.get(array_key)
    if not isinstance(rows, list):
        return
    total = 0.0
    posted = 0
    hc_totals = dict.fromkeys(fields, 0.0)
    for row in rows:
        values = {field: _number(row.get(field)) for field in fields} if isinstance(row, dict) else {}
        if entity_type == 'hc_zis_upload':
            for field, value in values.items():
                hc_totals[field] += max(0, value)
            posted += any(value > 0 for field, value in values.items() if field != 'wakaf_amount')
        else:
            total += sum(values.values())
    if entity_type == 'hc_zis_upload':
        total = sum(hc_totals.values())
    payload['_list_summary'] = {
        'total_rows': len(rows),
        'total_amount': total,
        **({'posted_rows': posted} if entity_type == 'hc_zis_upload' else {}),
    }


def _fallback_summary_sql(array_key: str, fields: tuple[str, ...], *, hc: bool) -> str:
    """Fallback SQL untuk submission lama. Nama field berasal dari konstanta server."""
    values = ', '.join(f"('{field}')" for field in fields)
    amount = "GREATEST(amount, 0)" if hc else "amount"
    posted = """
        , 'posted_rows', COUNT(*) FILTER (WHERE row_summary.posted)
    """ if hc else ''
    posted_expr = ", BOOL_OR(field <> 'wakaf_amount' AND amount > 0) AS posted" if hc else ''
    return f"""(
        SELECT jsonb_build_object(
            'total_rows', COUNT(*),
            'total_amount', COALESCE(SUM(row_summary.total), 0)
            {posted}
        )
        FROM jsonb_array_elements(s.payload->'{array_key}') AS item(value)
        CROSS JOIN LATERAL (
            SELECT COALESCE(SUM({amount}), 0) AS total{posted_expr}
            FROM (
                SELECT field, CASE
                    WHEN TRIM(item.value->>field) ~ '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$'
                    THEN CAST(TRIM(item.value->>field) AS numeric)
                    ELSE 0
                END AS amount
                FROM (VALUES {values}) AS fields(field)
            ) AS amounts
        ) AS row_summary
    )"""


def _list_payload_sql() -> str:
    cases = []
    for entity_type, (array_key, fields) in UPLOAD_FIELDS.items():
        fallback = _fallback_summary_sql(array_key, fields, hc=entity_type == 'hc_zis_upload')
        cases.append(f"""WHEN s.entity_type = '{entity_type}'
            AND jsonb_typeof(s.payload->'{array_key}') = 'array'
            THEN (s.payload - 'items' - 'rows') || jsonb_build_object(
                '_list_summary', CASE
                    WHEN jsonb_typeof(s.payload->'_list_summary') = 'object'
                    THEN s.payload->'_list_summary'
                    ELSE {fallback}
                END
            )""")
    return """CASE
        """ + "\n        ".join(cases) + """
        WHEN s.entity_type = 'upload_penghimpunan'
            AND jsonb_typeof(s.payload->'rows') = 'array'
            THEN (s.payload - 'rows') || jsonb_build_object(
                'total_rows', COALESCE(NULLIF(s.payload->'total_rows', CAST('null' AS jsonb)), to_jsonb(jsonb_array_length(s.payload->'rows')))
            )
        ELSE s.payload
    END"""


LIST_PAYLOAD_SQL = _list_payload_sql()
