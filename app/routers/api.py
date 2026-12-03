"""API endpoints for HTMX partials and push notifications."""

from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import TEMPLATES_DIR, VAPID_PUBLIC_KEY
from app.database import get_db
from app.models import PushSubscription, User
from app.auth import get_current_user

router = APIRouter(prefix="/api")


@router.get("/vapid-public-key")
async def vapid_public_key():
    """Return the VAPID public key so the browser can subscribe."""
    if not VAPID_PUBLIC_KEY:
        return JSONResponse({"error": "Push not configured"}, status_code=503)
    return JSONResponse({"publicKey": VAPID_PUBLIC_KEY})


@router.post("/push/subscribe")
async def push_subscribe(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Save a push subscription from the browser."""
    data = await request.json()
    endpoint = data.get("endpoint")
    keys = data.get("keys", {})
    p256dh = keys.get("p256dh")
    auth = keys.get("auth")

    timezone = data.get("timezone", "UTC")

    if not all([endpoint, p256dh, auth]):
        return JSONResponse({"error": "Missing subscription data"}, status_code=400)

    # Upsert: update keys/timezone if endpoint already exists
    existing = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).first()
    if existing:
        existing.p256dh = p256dh
        existing.auth = auth
        existing.timezone = timezone
        existing.user_id = user.id
    else:
        db.add(PushSubscription(endpoint=endpoint, p256dh=p256dh, auth=auth, timezone=timezone, user_id=user.id))
    db.commit()

    return JSONResponse({"ok": True})


@router.post("/push/unsubscribe")
async def push_unsubscribe(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Remove a push subscription."""
    data = await request.json()
    endpoint = data.get("endpoint")
    if endpoint:
        db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).delete()
        db.commit()
    return JSONResponse({"ok": True})
