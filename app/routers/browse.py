from typing import Optional

from fastapi import APIRouter, Request, Depends, Query
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import Discipline, Subtopic, Concept, ConceptStatus, UserProgress, User, LearningSession, ReviewSchedule
from app.auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/browse")
async def browse(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    status: Optional[str] = Query(None),
):
    # Build user status lookup once
    user_statuses = {
        up.concept_id: up.status
        for up in db.query(UserProgress).filter(UserProgress.user_id == user.id).all()
    }

    # If filtering by status, show a flat list of matching concepts
    if status in ("mastered", "learning", "reviewing"):
        if status == "learning":
            filtered_concepts = (
                db.query(Concept)
                .join(UserProgress, (UserProgress.concept_id == Concept.id) & (UserProgress.user_id == user.id))
                .options(joinedload(Concept.discipline), joinedload(Concept.subtopic))
                .filter(UserProgress.status == ConceptStatus.LEARNING.value)
                .order_by(Concept.discipline_id, Concept.name)
                .all()
            )
        elif status == "reviewing":
            from datetime import date
            from app.scheduler import get_due_reviews
            due_ids = {c.id for c in get_due_reviews(db, user.id)}
            if due_ids:
                filtered_concepts = (
                    db.query(Concept)
                    .options(joinedload(Concept.discipline), joinedload(Concept.subtopic))
                    .filter(Concept.id.in_(due_ids))
                    .order_by(Concept.discipline_id, Concept.name)
                    .all()
                )
            else:
                filtered_concepts = []
        else:
            filtered_concepts = (
                db.query(Concept)
                .join(UserProgress, (UserProgress.concept_id == Concept.id) & (UserProgress.user_id == user.id))
                .options(joinedload(Concept.discipline), joinedload(Concept.subtopic))
                .filter(UserProgress.status == ConceptStatus.MASTERED.value)
                .order_by(Concept.discipline_id, Concept.name)
                .all()
            )

        titles = {"mastered": "Mastered Concepts", "learning": "Learning", "reviewing": "Due for Review"}
        return templates.TemplateResponse("browse_filtered.html", {
            "request": request,
            "active_nav": "browse",
            "user": user,
            "concepts": filtered_concepts,
            "title": titles[status],
            "status": status,
        })

    disciplines = (
        db.query(Discipline)
        .options(joinedload(Discipline.subtopics).joinedload(Subtopic.concepts))
        .order_by(Discipline.name)
        .all()
    )

    # Build stats per discipline using user-specific statuses
    disc_stats = {}
    for disc in disciplines:
        concepts = disc.concepts if hasattr(disc, 'concepts') else []
        total = len(concepts)
        mastered = sum(1 for c in concepts if user_statuses.get(c.id) == ConceptStatus.MASTERED.value)
        learning = sum(1 for c in concepts if user_statuses.get(c.id) in (ConceptStatus.LEARNING.value, ConceptStatus.REVIEWING.value))
        disc_stats[disc.id] = {"total": total, "mastered": mastered, "learning": learning}

    return templates.TemplateResponse("browse.html", {
        "request": request,
        "active_nav": "browse",
        "user": user,
        "disciplines": disciplines,
        "disc_stats": disc_stats,
        "user_statuses": user_statuses,
    })


@router.get("/concept/{concept_id}")
async def concept_detail(
    concept_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    concept = (
        db.query(Concept)
        .options(
            joinedload(Concept.discipline),
            joinedload(Concept.subtopic),
        )
        .filter(Concept.id == concept_id)
        .first()
    )
    if not concept:
        return templates.TemplateResponse("404.html", {"request": request, "user": user}, status_code=404)

    # User-specific progress
    progress = db.query(UserProgress).filter_by(user_id=user.id, concept_id=concept_id).first()
    concept_status = progress.status if progress else ConceptStatus.NEW.value

    # User-specific review schedule
    review_schedule = db.query(ReviewSchedule).filter_by(user_id=user.id, concept_id=concept_id).first()

    # User-specific sessions
    sessions = (
        db.query(LearningSession)
        .filter_by(user_id=user.id, concept_id=concept_id)
        .order_by(LearningSession.started_at.desc())
        .all()
    )

    latest_session = sessions[0] if sessions else None

    return templates.TemplateResponse("concept.html", {
        "request": request,
        "active_nav": "browse",
        "user": user,
        "concept": concept,
        "concept_status": concept_status,
        "review_schedule": review_schedule,
        "sessions": sessions,
        "latest_session": latest_session,
    })
