"""Manage the authenticated user's device sessions."""
from fastapi import APIRouter, Depends, Request

from app.modules.core.push import require_user
from app.services.auth import AppHTTPError
from app.shared.response import err, ok

router = APIRouter(prefix="/api/auth/sessions", tags=["sessions"])


def device_label(agent: str | None) -> str:
    ua = agent or ""
    browser = next((label for marker, label in (
        ("Edg", "Edge"), ("OPR", "Opera"), ("Chrome", "Chrome"),
        ("CriOS", "Chrome"), ("Firefox", "Firefox"), ("Safari", "Safari"),
    ) if marker in ua), "Browser")
    os = next((label for marker, label in (
        ("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iOS"),
        ("Windows", "Windows"), ("Mac OS", "macOS"), ("Linux", "Linux"),
    ) if marker in ua), "Unknown")
    return f"{browser} · {os}"


@router.get("")
async def list_sessions(request: Request, user_id: str = Depends(require_user)):
    rows = await request.state.session_store.list_active(
        user_id, request.app.state.settings.session_idle_timeout_seconds,
    )
    return ok([{
        "id": row["id"], "current": row["id"] == request.state.session_id,
        "auth_method": row["auth_method"], "device": device_label(row["user_agent"]),
        "created_at": row["created_at"].isoformat(),
        "last_seen_at": row["last_seen_at"].isoformat(),
    } for row in rows])


@router.delete("/{session_id}")
async def revoke_session(session_id: int, request: Request, user_id: str = Depends(require_user)):
    ids = await request.state.session_store.revoke(user_id, session_id)
    if not ids:
        raise AppHTTPError(404, err("NOT_FOUND", "Sesi tidak ditemukan"))
    current = session_id == request.state.session_id
    if current:
        request.session.clear()
    await request.app.state.audit.log(
        "session_revoked", user_id=user_id, payload={"session_id": session_id, "scope": "one"},
    )
    return ok({"revoked": True, "current": current})


@router.post("/revoke-others")
async def revoke_others(request: Request, user_id: str = Depends(require_user)):
    session_id = request.state.session_id
    ids = await request.state.session_store.revoke(user_id, session_id, others=True)
    await request.app.state.audit.log(
        "session_revoked", user_id=user_id, payload={"session_id": session_id, "scope": "others"},
    )
    return ok({"revoked": len(ids)})
