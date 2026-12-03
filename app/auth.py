"""Authentication utilities: password hashing and current user dependency."""

import bcrypt

from fastapi import Request, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """FastAPI dependency: returns the logged-in User or None.

    The AuthMiddleware in main.py already redirects unauthenticated users
    on protected routes, so this will typically return a User.
    """
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()
