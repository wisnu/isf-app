"""Request ID: middleware (ASGI murni, lihat app.shared.errors) + header untuk
diteruskan ke service downstream (api-python / report-api) agar satu request bisa
ditelusuri lintas log."""

from app.shared.errors import RequestIDMiddleware
from app.shared.response import REQUEST_ID_HEADER, current_request_id

__all__ = ["RequestIDMiddleware", "forward_headers"]


def forward_headers() -> dict[str, str]:
    """Header untuk request BFF → downstream (berisi `X-Request-ID` request aktif)."""
    rid = current_request_id()
    return {REQUEST_ID_HEADER: rid} if rid else {}
