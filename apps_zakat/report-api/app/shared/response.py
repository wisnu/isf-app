from contextvars import ContextVar, Token
from typing import Any
from uuid import uuid4

REQUEST_ID_HEADER = "X-Request-ID"

# request_id request yang sedang diproses (di-set oleh RequestIDMiddleware).
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def new_request_id() -> str:
    return f"req_{uuid4().hex[:12]}"


def current_request_id() -> str | None:
    return _request_id.get()


def set_request_id(request_id: str | None) -> Token:
    return _request_id.set(request_id)


def reset_request_id(token: Token) -> None:
    _request_id.reset(token)


def make_meta(request_id: str | None = None) -> dict[str, Any]:
    return {"request_id": request_id or current_request_id() or new_request_id()}


def ok(data: Any, *, request_id: str | None = None) -> dict[str, Any]:
    return {"data": data, "meta": make_meta(request_id)}


def err(code: str, message: str, *, details: Any = None, request_id: str | None = None) -> dict[str, Any]:
    return {
        "error": {"code": code, "message": message, "details": details},
        "meta": make_meta(request_id),
    }
