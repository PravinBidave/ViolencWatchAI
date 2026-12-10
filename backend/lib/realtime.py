"""Socket.IO real-time channel. Only signed-in admins can connect; they join the "admins" room.

Events emitted to the room:
  incident:new      full Incident JSON, for every newly recorded incident (model, demo or manual)
  incident:updated  full Incident JSON, after a status/severity change (clears banners everywhere)
"""
import logging
import os

import socketio
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from authz import current_member
from clerk_auth import verify_session_token

logger = logging.getLogger(__name__)
ADMIN_ROOM = "admins"
SOCKET_PATH = "/api/socket.io"

_origins = os.environ.get("CORS_ORIGINS", "*")
sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*" if _origins.strip() == "*" else [o.strip() for o in _origins.split(",")],
    logger=False,
    engineio_logger=False,
)


@sio.event
async def connect(sid, environ, auth):
    token = (auth or {}).get("token") if isinstance(auth, dict) else None
    if not token or not os.environ.get("CLERK_SECRET_KEY"):
        raise socketio.exceptions.ConnectionRefusedError("unauthorized")
    try:
        claims = await run_in_threadpool(verify_session_token, token)  # JWKS fetch is blocking
    except HTTPException:
        raise socketio.exceptions.ConnectionRefusedError("unauthorized")
    member = await current_member({"user_id": claims["sub"], "claims": claims})
    if member.get("role") != "admin":
        raise socketio.exceptions.ConnectionRefusedError("forbidden")
    await sio.enter_room(sid, ADMIN_ROOM)
    await sio.save_session(sid, {"user_id": claims["sub"]})


async def broadcast(event: str, payload: dict) -> None:
    """Best effort: a realtime failure must never break the API write that triggered it."""
    try:
        await sio.emit(event, payload, room=ADMIN_ROOM)
    except Exception:
        logger.exception("Socket.IO broadcast of %s failed", event)


def asgi_app():
    # socketio_path is matched against the full request path, so mount at "/" semantics via other_asgi_app.
    return socketio.ASGIApp(sio, socketio_path=SOCKET_PATH.strip("/"))
