from fastapi import APIRouter, Request, Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import User, UserProgress, ConceptStatus, LearningSession
from app.auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/leaderboard")
async def leaderboard_page(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Get all users with their stats
    users = db.query(User).all()

    rows = []
    for u in users:
        mastered = db.query(func.count(UserProgress.id)).filter(
            UserProgress.user_id == u.id,
            UserProgress.status == ConceptStatus.MASTERED.value,
        ).scalar() or 0

        sessions = db.query(func.count(LearningSession.id)).filter(
            LearningSession.user_id == u.id,
            LearningSession.completed_at.isnot(None),
        ).scalar() or 0

        avg_score = db.query(func.avg(LearningSession.composite_score)).filter(
            LearningSession.user_id == u.id,
            LearningSession.completed_at.isnot(None),
        ).scalar() or 0

        if sessions == 0:
            continue

        rows.append({
            "user_id": u.id,
            "display_name": u.display_name,
            "mastered": mastered,
            "sessions": sessions,
            "avg_score": round(avg_score, 1),
        })

    # Sort: mastered desc, then sessions desc
    rows.sort(key=lambda r: (r["mastered"], r["sessions"]), reverse=True)

    # Assign ranks
    for i, row in enumerate(rows):
        row["rank"] = i + 1

    return templates.TemplateResponse("leaderboard.html", {
        "request": request,
        "active_nav": "leaderboard",
        "user": user,
        "rows": rows,
    })
