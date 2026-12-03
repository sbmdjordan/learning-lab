import json
import asyncio
import random
import re
from datetime import datetime

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.config import TEMPLATES_DIR
from app.database import get_db, SessionLocal
from app.models import (
    Concept, LearningSession, SessionType, TheoryCache,
    QuizAttempt, ActivityAttempt, TeachbackAttempt, ConceptStatus,
    UserProgress, User, ReviewSchedule, PlaybookCache, ActiveChallenge,
)
from app.ai import (
    generate_theory, generate_theory_summary, generate_quiz, generate_activity,
    evaluate_teachback, evaluate_activity, extract_knowledge_gaps, generate_review_quiz,
    evaluate_short_answer,
)
from app.scheduler import update_schedule
from app.auth import get_current_user

router = APIRouter(prefix="/learn")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

_background_tasks = set()


# ── Background pre-loading ───────────────────────────────────────────

async def preload_session_content(concept_id: int, session_id: int, session_type: str, user_id: int = None):
    """Pre-generate quiz and activity in background so they're ready when needed."""
    db = SessionLocal()
    try:
        concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
        if not concept:
            return

        is_review = session_type == SessionType.REVIEW.value

        # For reviews: generate gap-based quiz (no activity needed)
        if is_review and user_id:
            # Find knowledge gaps from the most recent completed session
            last_session = (
                db.query(LearningSession)
                .filter(
                    LearningSession.user_id == user_id,
                    LearningSession.concept_id == concept_id,
                    LearningSession.completed_at.isnot(None),
                    LearningSession.id != session_id,
                )
                .order_by(LearningSession.completed_at.desc())
                .first()
            )

            knowledge_gaps = []
            if last_session and last_session.knowledge_gaps:
                knowledge_gaps = json.loads(last_session.knowledge_gaps)

            existing_quiz = db.query(QuizAttempt).filter_by(session_id=session_id).first()
            if not existing_quiz:
                if knowledge_gaps:
                    questions = await generate_review_quiz(concept.name, concept.discipline.name, knowledge_gaps)
                else:
                    # No gaps recorded yet — use generic quiz with 7 questions
                    questions = await generate_quiz(concept.name, concept.discipline.name, 7)
                attempt = QuizAttempt(
                    session_id=session_id,
                    concept_id=concept_id,
                    questions_json=json.dumps(questions),
                )
                db.add(attempt)
            db.commit()
            return

        # For initial sessions: generate quiz + activity
        theory_example = ""
        cached_theory = db.query(TheoryCache).filter_by(concept_id=concept_id).first()
        if cached_theory and cached_theory.summary_html:
            theory_example = cached_theory.summary_html

        quiz_task = generate_quiz(concept.name, concept.discipline.name, 5)
        activity_task = generate_activity(concept.name, concept.discipline.name, theory_example)

        questions, activity = await asyncio.gather(quiz_task, activity_task)

        existing_quiz = db.query(QuizAttempt).filter_by(session_id=session_id).first()
        if not existing_quiz:
            attempt = QuizAttempt(
                session_id=session_id,
                concept_id=concept_id,
                questions_json=json.dumps(questions),
            )
            db.add(attempt)

        existing_activity = db.query(ActivityAttempt).filter_by(session_id=session_id).first()
        if not existing_activity:
            attempt = ActivityAttempt(
                session_id=session_id,
                concept_id=concept_id,
                activity_type=activity["type"],
                prompt_text=activity["prompt"],
            )
            db.add(attempt)

        db.commit()
    except Exception:
        import traceback
        traceback.print_exc()
    finally:
        db.close()


# ── Start a learning session ──────────────────────────────────────────

@router.get("/{concept_id}/start")
async def start_session(concept_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
    if not concept:
        return RedirectResponse("/browse", status_code=302)

    # Check for an incomplete session to resume (user-scoped)
    incomplete = (
        db.query(LearningSession)
        .filter_by(concept_id=concept_id, user_id=user.id, completed_at=None)
        .order_by(LearningSession.id.desc())
        .first()
    )

    if incomplete:
        is_review = incomplete.session_type == SessionType.REVIEW.value
        return RedirectResponse(f"/learn/{concept_id}/session/{incomplete.id}/theory", status_code=302)

    # Get user's progress for this concept
    progress = db.query(UserProgress).filter_by(user_id=user.id, concept_id=concept_id).first()
    current_status = progress.status if progress else ConceptStatus.NEW.value

    is_review = current_status in (ConceptStatus.REVIEWING.value, ConceptStatus.LEARNING.value)
    session_type = SessionType.REVIEW.value if is_review else SessionType.INITIAL.value

    # Create session (user-scoped)
    session = LearningSession(concept_id=concept_id, user_id=user.id, session_type=session_type)
    db.add(session)

    # Mark concept as learning if new
    if current_status == ConceptStatus.NEW.value:
        if not progress:
            progress = UserProgress(user_id=user.id, concept_id=concept_id, status=ConceptStatus.LEARNING.value)
            db.add(progress)
        else:
            progress.status = ConceptStatus.LEARNING.value

    db.commit()
    db.refresh(session)

    task = asyncio.create_task(preload_session_content(concept_id, session.id, session_type, user.id))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return RedirectResponse(f"/learn/{concept_id}/session/{session.id}/theory", status_code=302)


# ── Theory ────────────────────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/theory")
async def theory_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline), joinedload(Concept.subtopic)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)

    return templates.TemplateResponse("learn/theory.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session": session,
    })


@router.get("/{concept_id}/session/{session_id}/theory/content")
async def theory_content(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """HTMX endpoint — serves bite-sized theory summary."""
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    cached = db.query(TheoryCache).filter_by(concept_id=concept_id).first()

    # Ensure full theory exists (needed for full theory page)
    if not cached:
        html = await generate_theory(concept.name, concept.discipline.name)
        cached = TheoryCache(concept_id=concept_id, content_html=html)
        db.add(cached)
        db.commit()
        db.refresh(cached)

    # Generate summary if missing
    if not cached.summary_html:
        summary = await generate_theory_summary(concept.name, concept.discipline.name)
        cached.summary_html = summary
        db.commit()

    return templates.TemplateResponse("components/theory_content.html", {
        "request": request,
        "summary_html": cached.summary_html,
        "concept": concept,
        "session_id": session_id,
    })


@router.get("/{concept_id}/session/{session_id}/theory/full")
async def theory_full_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Full theory page — shows complete theory with navigation."""
    concept = db.query(Concept).options(joinedload(Concept.discipline), joinedload(Concept.subtopic)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)

    cached = db.query(TheoryCache).filter_by(concept_id=concept_id).first()
    theory_html = cached.content_html if cached else ""

    return templates.TemplateResponse("learn/theory_full.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session": session,
        "theory_html": theory_html,
    })


# ── Activity ──────────────────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/activity")
async def activity_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    return templates.TemplateResponse("learn/activity.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session_id": session_id,
    })


@router.get("/{concept_id}/session/{session_id}/activity/generate")
async def activity_generate(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """HTMX endpoint — serves pre-generated activity or generates on demand."""
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    existing = db.query(ActivityAttempt).filter_by(
        session_id=session_id, user_response=None
    ).first()

    if existing:
        activity = {"type": existing.activity_type, "prompt": existing.prompt_text}
        attempt = existing
    else:
        theory_example = ""
        cached_theory = db.query(TheoryCache).filter_by(concept_id=concept_id).first()
        if cached_theory and cached_theory.summary_html:
            theory_example = cached_theory.summary_html
        activity = await generate_activity(concept.name, concept.discipline.name, theory_example)
        attempt = ActivityAttempt(
            session_id=session_id,
            concept_id=concept_id,
            activity_type=activity["type"],
            prompt_text=activity["prompt"],
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)

    return templates.TemplateResponse("components/activity_prompt.html", {
        "request": request,
        "activity": activity,
        "attempt_id": attempt.id,
        "concept": concept,
        "session_id": session_id,
    })


@router.post("/{concept_id}/session/{session_id}/activity/submit")
async def activity_submit(
    concept_id: int,
    session_id: int,
    request: Request,
    attempt_id: int = Form(...),
    response: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = db.query(ActivityAttempt).get(attempt_id)
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    attempt.user_response = response
    feedback = await evaluate_activity(concept.name, concept.discipline.name, attempt.prompt_text, response)
    attempt.ai_feedback = feedback["feedback"]
    attempt.score = feedback["score"]
    db.commit()

    return templates.TemplateResponse("components/activity_feedback.html", {
        "request": request,
        "feedback": feedback,
        "concept": concept,
        "session_id": session_id,
    })


# ── Quiz ──────────────────────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/quiz")
async def quiz_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)
    is_review = session.session_type == SessionType.REVIEW.value
    num_questions = 7 if is_review else 5

    return templates.TemplateResponse("learn/quiz.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session": session,
        "session_id": session_id,
        "num_questions": num_questions,
    })


@router.get("/{concept_id}/session/{session_id}/quiz/generate")
async def quiz_generate(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """HTMX endpoint — serves pre-generated quiz or generates on demand."""
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)
    is_review = session.session_type == SessionType.REVIEW.value
    num_questions = 7 if is_review else 5

    existing = db.query(QuizAttempt).filter_by(
        session_id=session_id, answers_json=None
    ).first()

    if existing:
        questions = json.loads(existing.questions_json)
        attempt = existing
    else:
        # For reviews: try gap-based quiz generation
        if is_review:
            last_session = (
                db.query(LearningSession)
                .filter(
                    LearningSession.user_id == user.id,
                    LearningSession.concept_id == concept_id,
                    LearningSession.completed_at.isnot(None),
                    LearningSession.id != session_id,
                )
                .order_by(LearningSession.completed_at.desc())
                .first()
            )
            knowledge_gaps = []
            if last_session and last_session.knowledge_gaps:
                knowledge_gaps = json.loads(last_session.knowledge_gaps)

            if knowledge_gaps:
                questions = await generate_review_quiz(concept.name, concept.discipline.name, knowledge_gaps)
            else:
                questions = await generate_quiz(concept.name, concept.discipline.name, num_questions)
        else:
            questions = await generate_quiz(concept.name, concept.discipline.name, num_questions)

        attempt = QuizAttempt(
            session_id=session_id,
            concept_id=concept_id,
            questions_json=json.dumps(questions),
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)

    return templates.TemplateResponse("components/quiz_questions.html", {
        "request": request,
        "questions": questions,
        "attempt_id": attempt.id,
        "concept": concept,
        "session_id": session_id,
    })


@router.post("/{concept_id}/session/{session_id}/quiz/submit")
async def quiz_submit(
    concept_id: int,
    session_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    form = await request.form()
    attempt_id = int(form.get("attempt_id"))
    attempt = db.query(QuizAttempt).get(attempt_id)
    questions = json.loads(attempt.questions_json)
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    answers = {}
    correct = 0
    short_text_evals = {}

    for i, q in enumerate(questions):
        user_answer = form.get(f"q{i}")
        answers[str(i)] = user_answer
        if q["type"] == "multiple_choice" and user_answer == str(q["correct_index"]):
            correct += 1
        elif q["type"] == "true_false" and user_answer == str(q["correct_answer"]).lower():
            correct += 1
        elif q["type"] == "short_text":
            # AI evaluation for short text answers
            if user_answer and user_answer.strip():
                evaluation = await evaluate_short_answer(
                    q["question"], q.get("model_answer", ""), user_answer,
                    concept.name, concept.discipline.name,
                )
                short_text_evals[str(i)] = evaluation
                if evaluation.get("correct"):
                    correct += 1
            else:
                short_text_evals[str(i)] = {"correct": False, "feedback": "No answer provided."}

    score = (correct / len(questions)) * 100 if questions else 0
    attempt.answers_json = json.dumps(answers)
    attempt.score = score
    db.commit()

    return templates.TemplateResponse("components/quiz_results.html", {
        "request": request,
        "questions": questions,
        "answers": answers,
        "score": score,
        "correct": correct,
        "total": len(questions),
        "concept": concept,
        "session_id": session_id,
        "short_text_evals": short_text_evals,
    })


# ── Teach-Back ────────────────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/teachback")
async def teachback_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)

    return templates.TemplateResponse("learn/teachback.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session": session,
        "session_id": session_id,
    })


@router.post("/{concept_id}/session/{session_id}/teachback/submit")
async def teachback_submit(
    concept_id: int,
    session_id: int,
    request: Request,
    explanation: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    feedback = await evaluate_teachback(concept.name, concept.discipline.name, explanation)

    attempt = TeachbackAttempt(
        session_id=session_id,
        concept_id=concept_id,
        user_text=explanation,
        ai_feedback_json=json.dumps(feedback),
        score=feedback["total_score"],
    )
    db.add(attempt)
    db.commit()

    return templates.TemplateResponse("components/teachback_feedback.html", {
        "request": request,
        "feedback": feedback,
        "concept": concept,
        "session_id": session_id,
    })


# ── Review: Quick Recall ──────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/recall")
async def recall_page(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()

    return templates.TemplateResponse("review/recall.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session_id": session_id,
    })


@router.post("/{concept_id}/session/{session_id}/recall/submit")
async def recall_submit(
    concept_id: int,
    session_id: int,
    request: Request,
    recall_text: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return RedirectResponse(
        f"/learn/{concept_id}/session/{session_id}/quiz",
        status_code=302,
    )


# ── Session Complete ──────────────────────────────────────────────────

@router.get("/{concept_id}/session/{session_id}/complete")
async def session_complete(concept_id: int, session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    concept = db.query(Concept).options(joinedload(Concept.discipline)).filter(Concept.id == concept_id).first()
    session = db.query(LearningSession).filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return RedirectResponse("/", status_code=302)

    is_review = session.session_type == SessionType.REVIEW.value

    quiz_score = 0
    activity_score = 0
    teachback_score = 0

    # Get the scored quiz attempt (not the empty preloaded one)
    quiz = (
        db.query(QuizAttempt)
        .filter_by(session_id=session_id)
        .filter(QuizAttempt.score.isnot(None))
        .first()
    )
    if quiz:
        quiz_score = quiz.score

    if not is_review:
        activity = db.query(ActivityAttempt).filter_by(session_id=session_id).first()
        if activity and activity.score is not None:
            activity_score = activity.score

    teachback = db.query(TeachbackAttempt).filter_by(session_id=session_id).first()
    if teachback and teachback.score is not None:
        teachback_score = teachback.score

    # Reviews: 60% quiz + 40% teachback (no activity)
    # Initial: 40% quiz + 40% teachback + 20% activity
    if is_review:
        composite = quiz_score * 0.6 + teachback_score * 0.4
    else:
        composite = quiz_score * 0.4 + teachback_score * 0.4 + activity_score * 0.2

    # Only finalize once — don't re-process on page refresh
    if not session.completed_at:
        session.composite_score = composite
        session.completed_at = datetime.utcnow()

        # Extract knowledge gaps for future review quizzes
        wrong_questions = []
        if quiz:
            questions = json.loads(quiz.questions_json) if quiz.questions_json else []
            answers = json.loads(quiz.answers_json) if quiz.answers_json else {}
            for i, q in enumerate(questions):
                user_answer = answers.get(str(i), "")
                is_correct = False
                if q["type"] == "multiple_choice" and user_answer == str(q.get("correct_index")):
                    is_correct = True
                elif q["type"] == "true_false" and user_answer == str(q.get("correct_answer", "")).lower():
                    is_correct = True
                elif q["type"] == "short_text":
                    is_correct = False  # Conservative — gaps from short_text are useful
                if not is_correct:
                    correct_answer = ""
                    if q["type"] == "multiple_choice":
                        correct_answer = q.get("options", [])[q.get("correct_index", 0)] if q.get("options") else ""
                    elif q["type"] == "true_false":
                        correct_answer = str(q.get("correct_answer", ""))
                    elif q["type"] == "short_text":
                        correct_answer = q.get("model_answer", "")
                    wrong_questions.append({"question": q["question"], "correct_answer": correct_answer})

            activity_feedback = ""
            if not is_review:
                activity = db.query(ActivityAttempt).filter_by(session_id=session_id).first()
                if activity and activity.score is not None:
                    activity_feedback = f"Score: {activity.score}/100"

            teachback_feedback = ""
            if teachback:
                try:
                    tb_data = json.loads(teachback.ai_feedback_json) if teachback.ai_feedback_json else {}
                    teachback_feedback = tb_data.get("feedback", "")
                except (json.JSONDecodeError, TypeError):
                    pass

            try:
                gaps = await extract_knowledge_gaps(
                    concept.name, concept.discipline.name,
                    wrong_questions, activity_feedback, teachback_feedback,
                )
                session.knowledge_gaps = json.dumps(gaps)
            except Exception:
                pass  # Non-critical — don't break session completion

        db.commit()

        # Update spaced repetition schedule (user-scoped)
        update_schedule(db, user.id, concept_id, composite)
    else:
        # Already completed — use stored score
        composite = session.composite_score or 0

    # Get updated review schedule for template
    review_schedule = db.query(ReviewSchedule).filter_by(user_id=user.id, concept_id=concept_id).first()

    # Action Challenge (every session) + Playbook (only if score >= 70%)
    playbook_rule = None
    challenge_text = None
    pb = db.query(PlaybookCache).filter_by(concept_id=concept_id).first()
    if pb:
        # Challenge: always shown
        challenges = json.loads(pb.challenges_json)
        challenge_text = random.choice(challenges)
        db.add(ActiveChallenge(
            user_id=user.id,
            concept_id=concept_id,
            challenge_text=challenge_text,
        ))
        db.commit()
        # Playbook: only if score >= 70%
        if composite >= 70:
            playbook_rule = pb.rule_text

    return templates.TemplateResponse("learn/complete.html", {
        "request": request,
        "user": user,
        "concept": concept,
        "session": session,
        "quiz_score": quiz_score,
        "activity_score": activity_score,
        "teachback_score": teachback_score,
        "composite": composite,
        "review_schedule": review_schedule,
        "playbook_rule": playbook_rule,
        "challenge_text": challenge_text,
    })
