"""Spaced repetition scheduler — score-based intervals with daily review queue."""

from datetime import date, timedelta
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from app.models import ReviewSchedule, Concept, ConceptStatus, UserProgress, LearningSession


# Score-based intervals: higher score = longer until next review
SCORE_INTERVALS = [
    (90, 45),   # 90%+ → 45 days
    (80, 21),   # 80-89% → 21 days
    (70, 7),    # 70-79% → 7 days
    (60, 3),    # 60-69% → 3 days
    (0, 1),     # < 60% → 1 day
]

COMPOUND_MULTIPLIER = 1.5  # Each consecutive good review (>= 70%) multiplies interval


def get_base_interval(score: float) -> int:
    """Get the base interval in days based on the composite score."""
    for threshold, days in SCORE_INTERVALS:
        if score >= threshold:
            return days
    return 1


def update_schedule(db: Session, user_id: int, concept_id: int, composite_score: float):
    """Update the review schedule for a user's concept based on its composite score.

    Score-based intervals with compounding:
      >= 90% → 45 days base
      80-89% → 21 days base
      70-79% → 7 days base
      60-69% → 3 days base
      < 60%  → 1 day (reset streak)

    Each consecutive review with >= 70% multiplies interval by 1.5x.
    """
    schedule = db.query(ReviewSchedule).filter_by(user_id=user_id, concept_id=concept_id).first()

    if not schedule:
        schedule = ReviewSchedule(
            user_id=user_id,
            concept_id=concept_id,
            next_review=date.today() + timedelta(days=1),
            interval_days=1,
            consecutive_correct=0,
        )
        db.add(schedule)

    if composite_score >= 70:
        schedule.consecutive_correct += 1
    else:
        schedule.consecutive_correct = 0

    base = get_base_interval(composite_score)
    # Apply compounding for consecutive good reviews
    multiplier = COMPOUND_MULTIPLIER ** max(0, schedule.consecutive_correct - 1)
    schedule.interval_days = max(1, int(base * multiplier))
    schedule.next_review = date.today() + timedelta(days=schedule.interval_days)

    # Update user's progress status
    progress = db.query(UserProgress).filter_by(user_id=user_id, concept_id=concept_id).first()
    if progress:
        if schedule.consecutive_correct >= 4 and composite_score >= 70:
            progress.status = ConceptStatus.MASTERED.value
        elif schedule.consecutive_correct >= 1:
            progress.status = ConceptStatus.REVIEWING.value
        else:
            progress.status = ConceptStatus.LEARNING.value

    db.commit()


def get_due_count(db: Session, user_id: int) -> int:
    """Get total count of concepts due for review."""
    today = date.today()
    return (
        db.query(func.count(ReviewSchedule.id))
        .filter(ReviewSchedule.user_id == user_id, ReviewSchedule.next_review <= today)
        .scalar() or 0
    )


def get_review_queue(db: Session, user_id: int, limit: int = 3) -> list[Concept]:
    """Get top N concepts due for review, ordered by least understood first.

    Priority: lowest last composite score first, then most overdue as tiebreaker.
    """
    today = date.today()

    # Get due review schedules
    due_schedules = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user_id, ReviewSchedule.next_review <= today)
        .all()
    )

    if not due_schedules:
        return []

    # For each due concept, find the most recent completed session's score
    scored = []
    for sched in due_schedules:
        last_session = (
            db.query(LearningSession)
            .filter(
                LearningSession.user_id == user_id,
                LearningSession.concept_id == sched.concept_id,
                LearningSession.completed_at.isnot(None),
            )
            .order_by(LearningSession.completed_at.desc())
            .first()
        )
        last_score = last_session.composite_score if last_session and last_session.composite_score is not None else 0
        scored.append((sched, last_score))

    # Sort: lowest score first, then most overdue
    scored.sort(key=lambda x: (x[1], x[0].next_review))

    # Load concepts with discipline/subtopic eagerly
    concept_ids = [s.concept_id for s, _ in scored[:limit]]
    concepts = (
        db.query(Concept)
        .options(joinedload(Concept.discipline), joinedload(Concept.subtopic))
        .filter(Concept.id.in_(concept_ids))
        .all()
    )

    # Preserve the priority order
    concept_map = {c.id: c for c in concepts}
    return [concept_map[cid] for cid in concept_ids if cid in concept_map]


def get_due_reviews(db: Session, user_id: int) -> list[Concept]:
    """Get all concepts due for review today or earlier for a specific user."""
    today = date.today()
    schedules = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user_id, ReviewSchedule.next_review <= today)
        .all()
    )
    return [s.concept for s in schedules if s.concept]


def get_new_concepts(db: Session, user_id: int, limit: int = 3) -> list[Concept]:
    """Get new concepts from different disciplines — one random pick per discipline.

    A concept is 'new' for a user if they have no UserProgress row for it.
    """
    import random

    # Subquery: concept IDs this user has started (has a UserProgress row)
    started_ids = (
        db.query(UserProgress.concept_id)
        .filter(UserProgress.user_id == user_id)
        .subquery()
    )

    # Find disciplines that still have un-started concepts for this user
    discipline_ids = [
        d[0] for d in
        db.query(Concept.discipline_id)
        .filter(~Concept.id.in_(db.query(started_ids.c.concept_id)))
        .distinct()
        .all()
    ]
    if not discipline_ids:
        return []

    random.shuffle(discipline_ids)
    picks = []
    for did in discipline_ids[:limit]:
        concept = (
            db.query(Concept)
            .options(joinedload(Concept.discipline), joinedload(Concept.subtopic))
            .filter(
                ~Concept.id.in_(db.query(started_ids.c.concept_id)),
                Concept.discipline_id == did,
            )
            .order_by(func.random())
            .first()
        )
        if concept:
            picks.append(concept)
    return picks
