from fastapi import APIRouter, Request, Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, distinct

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import (
    Concept, Discipline, ConceptStatus, LearningSession,
    QuizAttempt, ActivityAttempt, TeachbackAttempt, UserProgress, User,
)
from app.auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/stats")
async def stats(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Overall counts (user-specific via UserProgress)
    total = db.query(func.count(Concept.id)).scalar() or 0

    mastered = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user.id,
        UserProgress.status == ConceptStatus.MASTERED.value,
    ).scalar() or 0

    learning = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user.id,
        UserProgress.status == ConceptStatus.LEARNING.value,
    ).scalar() or 0

    reviewing = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user.id,
        UserProgress.status == ConceptStatus.REVIEWING.value,
    ).scalar() or 0

    has_progress = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user.id,
    ).scalar() or 0
    new_count = total - has_progress

    # Sessions (user-specific)
    total_sessions = db.query(func.count(LearningSession.id)).filter(
        LearningSession.user_id == user.id,
    ).scalar() or 0

    completed_sessions = db.query(func.count(LearningSession.id)).filter(
        LearningSession.user_id == user.id,
        LearningSession.completed_at.isnot(None),
    ).scalar() or 0

    # Average scores (user-specific via session join)
    avg_quiz = db.query(func.avg(QuizAttempt.score)).join(
        LearningSession, QuizAttempt.session_id == LearningSession.id
    ).filter(
        LearningSession.user_id == user.id,
        QuizAttempt.score.isnot(None),
    ).scalar()

    avg_activity = db.query(func.avg(ActivityAttempt.score)).join(
        LearningSession, ActivityAttempt.session_id == LearningSession.id
    ).filter(
        LearningSession.user_id == user.id,
        ActivityAttempt.score.isnot(None),
    ).scalar()

    avg_teachback = db.query(func.avg(TeachbackAttempt.score)).join(
        LearningSession, TeachbackAttempt.session_id == LearningSession.id
    ).filter(
        LearningSession.user_id == user.id,
        TeachbackAttempt.score.isnot(None),
    ).scalar()

    # Study days (user-specific)
    study_days = db.query(
        func.count(distinct(func.date(LearningSession.started_at)))
    ).filter(
        LearningSession.user_id == user.id,
    ).scalar() or 0

    # Per-discipline breakdown
    disciplines = (
        db.query(Discipline)
        .options(joinedload(Discipline.concepts))
        .order_by(Discipline.name)
        .all()
    )

    user_statuses = {
        up.concept_id: up.status
        for up in db.query(UserProgress).filter(UserProgress.user_id == user.id).all()
    }

    discipline_stats = []
    for d in disciplines:
        d_total = len(d.concepts)
        d_mastered = sum(1 for c in d.concepts if user_statuses.get(c.id) == ConceptStatus.MASTERED.value)
        d_learning = sum(1 for c in d.concepts if user_statuses.get(c.id) in (ConceptStatus.LEARNING.value, ConceptStatus.REVIEWING.value))
        d_new = sum(1 for c in d.concepts if c.id not in user_statuses)
        pct = round(((d_mastered + d_learning) / d_total * 100) if d_total else 0)
        discipline_stats.append({
            "name": d.name,
            "icon": d.icon_emoji,
            "color": d.color,
            "total": d_total,
            "mastered": d_mastered,
            "learning": d_learning,
            "new": d_new,
            "pct": pct,
        })

    # Recent completed sessions (user-specific)
    recent_sessions = (
        db.query(LearningSession)
        .options(joinedload(LearningSession.concept).joinedload(Concept.discipline))
        .filter(
            LearningSession.user_id == user.id,
            LearningSession.completed_at.isnot(None),
        )
        .order_by(LearningSession.completed_at.desc())
        .limit(10)
        .all()
    )

    return templates.TemplateResponse("stats.html", {
        "request": request,
        "active_nav": "stats",
        "user": user,
        "total": total,
        "mastered": mastered,
        "learning": learning,
        "reviewing": reviewing,
        "new_count": new_count,
        "total_sessions": total_sessions,
        "completed_sessions": completed_sessions,
        "avg_quiz": round(avg_quiz, 1) if avg_quiz else None,
        "avg_activity": round(avg_activity, 1) if avg_activity else None,
        "avg_teachback": round(avg_teachback, 1) if avg_teachback else None,
        "study_days": study_days,
        "discipline_stats": discipline_stats,
        "recent_sessions": recent_sessions,
    })
