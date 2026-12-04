"""Registry otorisasi khusus portal wakaf.

Core (`service.py`) generik dan tidak mengimpor modul entity; semua entity wakaf
didaftarkan di sini. Entity baru: tambahkan dispatcher (+ validator/guard bila perlu)
di `register_defaults()` dan baris `otorisasi.entity_config` (seed).
"""
from __future__ import annotations

from . import service


def register_defaults() -> None:
    """Dipanggil di lifespan startup."""
    from app.modules.finance.master.parameter import service as parameter_service

    service.register_dispatcher('budget_owner', parameter_service.create_from_payload)
    service.register_validator('budget_owner', parameter_service.validate_payload)
    service.register_submit_guard('budget_owner', parameter_service.hold_guard)
