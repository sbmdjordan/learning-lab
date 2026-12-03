from datetime import date, datetime, timedelta

from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import Concept, ConceptStatus, LearningSession, UserProgress, User, ActiveChallenge, ReviewSchedule
from app.auth import get_current_user
from app.scheduler import get_due_reviews, get_new_concepts, get_review_queue, get_due_count

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def calculate_streak(db: Session, user_id: int) -> int:
    """Count consecutive days with at least one completed session for this user."""
    rows = (
        db.query(func.date(LearningSession.completed_at))
        .filter(LearningSession.user_id == user_id, LearningSession.completed_at.isnot(None))
        .group_by(func.date(LearningSession.completed_at))
        .order_by(func.date(LearningSession.completed_at).desc())
        .all()
    )
    if not rows:
        return 0

    study_dates = []
    for r in rows:
        val = r[0]
        if isinstance(val, str):
            val = date.fromisoformat(val)
        study_dates.append(val)

    today = date.today()
    if study_dates[0] != today and study_dates[0] != today - timedelta(days=1):
        return 0

    streak = 1
    for i in range(1, len(study_dates)):
        if (study_dates[i - 1] - study_dates[i]).days == 1:
            streak += 1
        else:
            break
    return streak


@router.post("/api/tutorial/complete")
async def tutorial_complete(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.has_seen_tutorial = True
    db.commit()
    return JSONResponse({"ok": True})


@router.post("/api/challenge/complete/{challenge_id}")
async def challenge_complete(challenge_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    challenge = db.query(ActiveChallenge).filter_by(id=challenge_id, user_id=user.id).first()
    if challenge:
        challenge.completed = True
        db.commit()
    return JSONResponse({"ok": True})


@router.get("/")
async def dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), tutorial: int = Query(0)):
    review_queue = get_review_queue(db, user.id, limit=3)
    total_due = get_due_count(db, user.id)
    new_concepts = get_new_concepts(db, user.id, limit=3)

    mastered = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user.id,
        UserProgress.status == ConceptStatus.MASTERED.value,
    ).scalar() or 0

    streak = calculate_streak(db, user.id)
    show_tutorial = tutorial == 1 or not user.has_seen_tutorial

    # Active challenge: most recent incomplete challenge within last 48h
    cutoff = datetime.utcnow() - timedelta(hours=48)
    active_challenge = (
        db.query(ActiveChallenge)
        .options(joinedload(ActiveChallenge.concept))
        .filter(
            ActiveChallenge.user_id == user.id,
            ActiveChallenge.completed == False,
            ActiveChallenge.created_at >= cutoff,
        )
        .order_by(ActiveChallenge.created_at.desc())
        .first()
    )

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "active_nav": "dashboard",
        "user": user,
        "review_queue": review_queue,
        "total_due": total_due,
        "new_concepts": new_concepts,
        "mastered": mastered,
        "streak": streak,
        "show_tutorial": show_tutorial,
        "active_challenge": active_challenge,
    })
