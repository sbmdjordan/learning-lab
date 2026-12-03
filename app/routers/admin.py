"""Admin dashboard: user overview and stats."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func, distinct

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import (
    User, UserProgress, LearningSession, ConceptStatus,
)
from app.auth import get_current_user

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("")
async def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not user or not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")

    users = db.query(User).order_by(User.created_at.desc()).all()

    user_stats = []
    for u in users:
        mastered = db.query(func.count(UserProgress.id)).filter(
            UserProgress.user_id == u.id,
            UserProgress.status == ConceptStatus.MASTERED.value,
        ).scalar() or 0

        learning = db.query(func.count(UserProgress.id)).filter(
            UserProgress.user_id == u.id,
            UserProgress.status.in_([ConceptStatus.LEARNING.value, ConceptStatus.REVIEWING.value]),
        ).scalar() or 0

        completed_sessions = db.query(func.count(LearningSession.id)).filter(
            LearningSession.user_id == u.id,
            LearningSession.completed_at.isnot(None),
        ).scalar() or 0

        study_days = db.query(
            func.count(distinct(func.date(LearningSession.started_at)))
        ).filter(LearningSession.user_id == u.id).scalar() or 0

        last_session = (
            db.query(LearningSession.completed_at)
            .filter(
                LearningSession.user_id == u.id,
                LearningSession.completed_at.isnot(None),
            )
            .order_by(LearningSession.completed_at.desc())
            .first()
        )
        last_active = last_session[0] if last_session else None

        avg_score = db.query(func.avg(LearningSession.composite_score)).filter(
            LearningSession.user_id == u.id,
            LearningSession.composite_score.isnot(None),
        ).scalar()

        user_stats.append({
            "user": u,
            "mastered": mastered,
            "learning": learning,
            "completed_sessions": completed_sessions,
            "study_days": study_days,
            "last_active": last_active,
            "avg_score": round(avg_score, 1) if avg_score else None,
        })

    # Summary stats
    ever_active = sum(1 for s in user_stats if s["completed_sessions"] > 0)
    week_ago = datetime.utcnow() - timedelta(days=7)
    active_this_week = db.query(func.count(distinct(LearningSession.user_id))).filter(
        LearningSession.completed_at.isnot(None),
        LearningSession.completed_at >= week_ago,
    ).scalar() or 0

    return templates.TemplateResponse("admin/dashboard.html", {
        "request": request,
        "active_nav": "admin",
        "user": user,
        "user_stats": user_stats,
        "total_users": len(users),
        "ever_active": ever_active,
        "active_this_week": active_this_week,
    })
