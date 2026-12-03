from __future__ import annotations

from datetime import datetime, date
from typing import Optional
from sqlalchemy import (
    Integer, String, Text, Float, DateTime, Date, ForeignKey, JSON, Boolean, Enum as SAEnum,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.database import Base


class ConceptStatus(str, enum.Enum):
    NEW = "new"
    LEARNING = "learning"
    REVIEWING = "reviewing"
    MASTERED = "mastered"


class SessionType(str, enum.Enum):
    INITIAL = "initial"
    REVIEW = "review"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    has_seen_tutorial: Mapped[bool] = mapped_column(Boolean, default=False)

    progress: Mapped[list[UserProgress]] = relationship(back_populates="user", cascade="all, delete-orphan")
    sessions: Mapped[list[LearningSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    review_schedules: Mapped[list[ReviewSchedule]] = relationship(back_populates="user", cascade="all, delete-orphan")
    push_subscriptions: Mapped[list[PushSubscription]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Discipline(Base):
    __tablename__ = "disciplines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    icon_emoji: Mapped[str] = mapped_column(String(10), default="📚")
    color: Mapped[str] = mapped_column(String(20), default="#6366f1")

    subtopics: Mapped[list[Subtopic]] = relationship(back_populates="discipline", cascade="all, delete-orphan")
    concepts: Mapped[list[Concept]] = relationship(back_populates="discipline", cascade="all, delete-orphan")


class Subtopic(Base):
    __tablename__ = "subtopics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("disciplines.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    discipline: Mapped[Discipline] = relationship(back_populates="subtopics")
    concepts: Mapped[list[Concept]] = relationship(back_populates="subtopic", cascade="all, delete-orphan")


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("disciplines.id"), nullable=False)
    subtopic_id: Mapped[Optional[int]] = mapped_column(ForeignKey("subtopics.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)

    discipline: Mapped[Discipline] = relationship(back_populates="concepts")
    subtopic: Mapped[Optional[Subtopic]] = relationship(back_populates="concepts")
    sessions: Mapped[list[LearningSession]] = relationship(back_populates="concept", cascade="all, delete-orphan")
    theory_cache: Mapped[list[TheoryCache]] = relationship(back_populates="concept", cascade="all, delete-orphan")
    user_progress: Mapped[list[UserProgress]] = relationship(back_populates="concept", cascade="all, delete-orphan")


class UserProgress(Base):
    __tablename__ = "user_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ConceptStatus.NEW.value)

    user: Mapped[User] = relationship(back_populates="progress")
    concept: Mapped[Concept] = relationship(back_populates="user_progress")

    __table_args__ = (
        UniqueConstraint("user_id", "concept_id", name="uq_user_concept"),
    )


class LearningSession(Base):
    __tablename__ = "learning_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    session_type: Mapped[str] = mapped_column(String(20), default=SessionType.INITIAL.value)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    composite_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    knowledge_gaps: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")
    concept: Mapped[Concept] = relationship(back_populates="sessions")
    quiz_attempts: Mapped[list[QuizAttempt]] = relationship(back_populates="session", cascade="all, delete-orphan")
    activity_attempts: Mapped[list[ActivityAttempt]] = relationship(back_populates="session", cascade="all, delete-orphan")
    teachback_attempts: Mapped[list[TeachbackAttempt]] = relationship(back_populates="session", cascade="all, delete-orphan")


class TheoryCache(Base):
    __tablename__ = "theory_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    content_html: Mapped[str] = mapped_column(Text, nullable=False)
    summary_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    concept: Mapped[Concept] = relationship(back_populates="theory_cache")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("learning_sessions.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    questions_json: Mapped[str] = mapped_column(Text, nullable=False)
    answers_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session: Mapped[LearningSession] = relationship(back_populates="quiz_attempts")


class ActivityAttempt(Base):
    __tablename__ = "activity_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("learning_sessions.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    user_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session: Mapped[LearningSession] = relationship(back_populates="activity_attempts")


class TeachbackAttempt(Base):
    __tablename__ = "teachback_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("learning_sessions.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    user_text: Mapped[str] = mapped_column(Text, nullable=False)
    ai_feedback_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session: Mapped[LearningSession] = relationship(back_populates="teachback_attempts")


class ReviewSchedule(Base):
    __tablename__ = "review_schedule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    next_review: Mapped[date] = mapped_column(Date, nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, default=1)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
    consecutive_correct: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped[User] = relationship(back_populates="review_schedules")
    concept: Mapped[Concept] = relationship()

    __table_args__ = (
        UniqueConstraint("user_id", "concept_id", name="uq_user_review"),
    )


class PlaybookCache(Base):
    __tablename__ = "playbook_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), unique=True, nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    challenges_json: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array of 3 strings

    concept: Mapped[Concept] = relationship()


class ActiveChallenge(Base):
    __tablename__ = "active_challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), nullable=False)
    challenge_text: Mapped[str] = mapped_column(Text, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship()
    concept: Mapped[Concept] = relationship()


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    auth: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="push_subscriptions")
