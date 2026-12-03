"""Trophy definitions and computation — all computed on-the-fly from DB stats."""

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    LearningSession, UserProgress, ConceptStatus, PlaybookCache,
    Concept, Discipline, ActiveChallenge,
)

TROPHIES = [
    # Sessions
    {"id": "first_session", "name": "First Steps", "icon": "🎯", "desc": "Complete your first session", "check": lambda s: s["sessions"] >= 1},
    {"id": "ten_sessions", "name": "Getting Serious", "icon": "📚", "desc": "Complete 10 sessions", "check": lambda s: s["sessions"] >= 10},
    {"id": "fifty_sessions", "name": "Knowledge Machine", "icon": "⚡", "desc": "Complete 50 sessions", "check": lambda s: s["sessions"] >= 50},
    # Mastery
    {"id": "first_mastery", "name": "First Mastery", "icon": "⭐", "desc": "Master your first concept", "check": lambda s: s["mastered"] >= 1},
    {"id": "ten_mastered", "name": "Model Collector", "icon": "🏆", "desc": "Master 10 concepts", "check": lambda s: s["mastered"] >= 10},
    {"id": "fifty_mastered", "name": "Polymath", "icon": "🧠", "desc": "Master 50 concepts", "check": lambda s: s["mastered"] >= 50},
    # Streaks
    {"id": "streak_7", "name": "One Week Strong", "icon": "🔥", "desc": "7-day study streak", "check": lambda s: s["streak"] >= 7},
    {"id": "streak_30", "name": "Monthly Habit", "icon": "💎", "desc": "30-day study streak", "check": lambda s: s["streak"] >= 30},
    # Scores
    {"id": "perfect_session", "name": "Nailed It", "icon": "💯", "desc": "Score 95%+ on a session", "check": lambda s: s["best_score"] >= 95},
    # Playbook
    {"id": "playbook_10", "name": "Tactician", "icon": "📖", "desc": "Collect 10 playbook cards", "check": lambda s: s["playbook_cards"] >= 10},
]


def get_user_trophies(db: Session, user_id: int, streak: int = 0) -> list[dict]:
    """Compute which trophies the user has earned. Returns list of trophy dicts with 'earned' bool."""
    # Gather stats
    sessions = db.query(func.count(LearningSession.id)).filter(
        LearningSession.user_id == user_id,
        LearningSession.completed_at.isnot(None),
    ).scalar() or 0

    mastered = db.query(func.count(UserProgress.id)).filter(
        UserProgress.user_id == user_id,
        UserProgress.status == ConceptStatus.MASTERED.value,
    ).scalar() or 0

    best_score = db.query(func.max(LearningSession.composite_score)).filter(
        LearningSession.user_id == user_id,
        LearningSession.completed_at.isnot(None),
    ).scalar() or 0

    # Playbook cards = distinct concepts where user scored >= 70% AND cache exists
    playbook_cards = (
        db.query(func.count(func.distinct(LearningSession.concept_id)))
        .filter(
            LearningSession.user_id == user_id,
            LearningSession.completed_at.isnot(None),
            LearningSession.composite_score >= 70,
            LearningSession.concept_id.in_(db.query(PlaybookCache.concept_id)),
        )
        .scalar() or 0
    )

    stats = {
        "sessions": sessions,
        "mastered": mastered,
        "streak": streak,
        "best_score": best_score,
        "playbook_cards": playbook_cards,
    }

    result = []
    for trophy in TROPHIES:
        result.append({
            "id": trophy["id"],
            "name": trophy["name"],
            "icon": trophy["icon"],
            "desc": trophy["desc"],
            "earned": trophy["check"](stats),
        })

    # Discipline mastery badges: one per discipline, earned when ALL concepts in that discipline are mastered
    disciplines = db.query(Discipline).order_by(Discipline.name).all()
    for disc in disciplines:
        total_in_disc = db.query(func.count(Concept.id)).filter(Concept.discipline_id == disc.id).scalar() or 0
        mastered_in_disc = (
            db.query(func.count(UserProgress.id))
            .join(Concept, UserProgress.concept_id == Concept.id)
            .filter(
                UserProgress.user_id == user_id,
                UserProgress.status == ConceptStatus.MASTERED.value,
                Concept.discipline_id == disc.id,
            )
            .scalar() or 0
        )
        result.append({
            "id": f"disc_{disc.id}",
            "name": f"{disc.name} Master",
            "icon": disc.icon_emoji,
            "desc": f"Master all {total_in_disc} concepts in {disc.name}",
            "earned": total_in_disc > 0 and mastered_in_disc >= total_in_disc,
        })

    return result
