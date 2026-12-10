import os
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pymongo import ReturnDocument
try:
    from backend.clerk_auth import require_user
except ModuleNotFoundError:
    from clerk_auth import require_user
from lib.db import db

ROLES = ["admin", "member"]
DEFAULT_ROLE = "admin"  # Single-operator MVP fallback until ADMIN_EMAIL is configured.
ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"


async def current_member(user: dict = Depends(require_user)) -> dict:
    uid = user["user_id"]
    member = await db.users.find_one_and_update(
        {"user_id": uid},
        {"$setOnInsert": {"user_id": uid, "role": DEFAULT_ROLE, "env": ENV,
                           "created_at": datetime.now(timezone.utc)}},
        upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER,
    )
    if member.get("env") != ENV:
        await db.users.update_one({"user_id": uid}, {"$set": {"env": ENV}})
    claims = user.get("claims", {})
    return {**member, "role": member.get("role", DEFAULT_ROLE),
            "email": claims.get("email", "Operator"), "env": ENV}


def require_admin(member: dict = Depends(current_member)) -> dict:
    if member.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return member