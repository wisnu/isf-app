"""registry.register_defaults() mendaftarkan budget_owner ke core generik."""
from __future__ import annotations

from unittest.mock import patch

from app.modules.finance.master.parameter import service as parameter_service
from app.modules.finance.monitoring.authorization import registry, service

SVC = 'app.modules.finance.monitoring.authorization.service'


def test_register_defaults_wires_budget_owner():
    with patch.dict(f'{SVC}._DISPATCHERS', {}, clear=True), \
         patch.dict(f'{SVC}._VALIDATORS', {}, clear=True), \
         patch.dict(f'{SVC}._SUBMIT_GUARDS', {}, clear=True):
        registry.register_defaults()
        assert service._DISPATCHERS == {'budget_owner': parameter_service.create_from_payload}
        assert service._VALIDATORS == {'budget_owner': parameter_service.validate_payload}
        assert service._SUBMIT_GUARDS == {'budget_owner': parameter_service.hold_guard}


def test_register_helpers_roundtrip():
    f = lambda *a: None  # noqa: E731
    with patch.dict(f'{SVC}._DISPATCHERS', {}, clear=True), \
         patch.dict(f'{SVC}._VALIDATORS', {}, clear=True), \
         patch.dict(f'{SVC}._SUBMIT_GUARDS', {}, clear=True), \
         patch.dict(f'{SVC}.ENTITY_AMOUNT_EXTRACTOR', {}, clear=True):
        service.register_dispatcher('x', f)
        service.register_validator('x', f)
        service.register_submit_guard('x', f)
        service.register_amount_extractor('x', f)
        assert service._DISPATCHERS['x'] is f and service._VALIDATORS['x'] is f
        assert service._SUBMIT_GUARDS['x'] is f and service.ENTITY_AMOUNT_EXTRACTOR['x'] is f
