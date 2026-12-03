import logging

from fastapi import APIRouter, Request, Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

logger = logging.getLogger(__name__)

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import (
    ActiveChallenge, Concept, Discipline, LearningSession, PlaybookCache, User,
)
from app.auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/playbook")
async def playbook_page(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Get concepts where user has completed a session with >= 70%
    earned_concept_ids = (
        db.query(LearningSession.concept_id)
        .filter(
            LearningSession.user_id == user.id,
            LearningSession.completed_at.isnot(None),
            LearningSession.composite_score >= 70,
        )
        .distinct()
        .subquery()
    )

    # Join with PlaybookCache to get rule text, and with Concept/Discipline for display
    cards = (
        db.query(PlaybookCache, Concept, Discipline)
        .join(Concept, PlaybookCache.concept_id == Concept.id)
        .join(Discipline, Concept.discipline_id == Discipline.id)
        .filter(PlaybookCache.concept_id.in_(earned_concept_ids))
        .order_by(Discipline.name, Concept.name)
        .all()
    )

    # Group by discipline
    grouped = {}
    for pb, concept, discipline in cards:
        if discipline.name not in grouped:
            grouped[discipline.name] = {"discipline": discipline, "cards": []}
        grouped[discipline.name]["cards"].append({
            "concept_name": concept.name,
            "rule_text": pb.rule_text,
        })

    # Get all challenges for this user
    challenges_grouped = {}
    try:
        challenges = (
            db.query(ActiveChallenge, Concept, Discipline)
            .join(Concept, ActiveChallenge.concept_id == Concept.id)
            .join(Discipline, Concept.discipline_id == Discipline.id)
            .filter(ActiveChallenge.user_id == user.id)
            .order_by(ActiveChallenge.created_at.desc())
            .all()
        )

        for ch, concept, discipline in challenges:
            if discipline.name not in challenges_grouped:
                challenges_grouped[discipline.name] = {"discipline": discipline, "challenges": []}
            challenges_grouped[discipline.name]["challenges"].append({
                "concept_name": concept.name,
                "challenge_text": ch.challenge_text,
                "completed": ch.completed,
                "created_at": ch.created_at,
            })
    except Exception as e:
        logger.error(f"Failed to load challenges: {e}")
        db.rollback()

    return templates.TemplateResponse("playbook.html", {
        "request": request,
        "active_nav": "playbook",
        "user": user,
        "grouped": grouped,
        "total_cards": sum(len(g["cards"]) for g in grouped.values()),
        "challenges_grouped": challenges_grouped,
        "total_challenges": sum(len(g["challenges"]) for g in challenges_grouped.values()),
    })
