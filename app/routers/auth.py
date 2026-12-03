"""Authentication routes: register, login, logout."""

import json
import logging

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import TEMPLATES_DIR, ADMIN_EMAIL, VAPID_PRIVATE_KEY, VAPID_CLAIMS_EMAIL
from app.database import get_db
from app.models import User, PushSubscription
from app.auth import hash_password, verify_password

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/login")
async def login_page(request: Request):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("auth/login.html", {
        "request": request,
        "error": None,
    })


@router.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse("auth/login.html", {
            "request": request,
            "error": "Invalid email or password",
        }, status_code=401)

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=302)


@router.get("/register")
async def register_page(request: Request):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("auth/register.html", {
        "request": request,
        "error": None,
    })


@router.post("/register")
async def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    display_name: str = Form(...),
    db: Session = Depends(get_db),
):
    email_clean = email.lower().strip()

    existing = db.query(User).filter(User.email == email_clean).first()
    if existing:
        return templates.TemplateResponse("auth/register.html", {
            "request": request,
            "error": "An account with this email already exists",
        }, status_code=400)

    if len(password) < 8:
        return templates.TemplateResponse("auth/register.html", {
            "request": request,
            "error": "Password must be at least 8 characters",
        }, status_code=400)

    user = User(
        email=email_clean,
        password_hash=hash_password(password),
        display_name=display_name.strip(),
        is_admin=(email_clean == ADMIN_EMAIL and ADMIN_EMAIL != ""),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    _notify_admins_new_signup(db, user)

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=302)


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=302)


def _notify_admins_new_signup(db: Session, new_user: User):
    """Send push notification to admin users about a new signup."""
    if not VAPID_PRIVATE_KEY:
        return

    from pywebpush import webpush, WebPushException

    admin_subs = (
        db.query(PushSubscription)
        .join(User, PushSubscription.user_id == User.id)
        .filter(User.is_admin == True)
        .all()
    )
    if not admin_subs:
        return

    payload = json.dumps({
        "title": "New User Signed Up",
        "body": f"{new_user.display_name} ({new_user.email}) just joined Learning Lab.",
    })

    for sub in admin_subs:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_CLAIMS_EMAIL},
            )
        except WebPushException as e:
            if "410" in str(e) or "404" in str(e):
                db.delete(sub)
            else:
                logger.warning(f"Admin push failed: {e}")
        except Exception as e:
            logger.warning(f"Admin push failed: {e}")

    db.commit()
