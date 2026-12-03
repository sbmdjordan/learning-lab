from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse as StarletteRedirect

import asyncio
import json
import logging
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import TEMPLATES_DIR, STATIC_DIR, BASE_DIR, SECRET_KEY, VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, VAPID_CLAIMS_EMAIL
from app.database import engine, SessionLocal, Base
from app.models import Concept, TheoryCache, PlaybookCache, Discipline, LearningSession, PushSubscription, ReviewSchedule
from app.routers import dashboard, browse, learn, api, stats, auth, admin, playbook, leaderboard, trophies

logger = logging.getLogger(__name__)


def load_theory_cache(db):
    """Load pre-generated theory from JSON cache into database."""
    cache_path = BASE_DIR / "data" / "theory_cache.json"
    if not cache_path.exists():
        return

    with open(cache_path, "r", encoding="utf-8") as f:
        cache = json.load(f)

    # Build lookup: "discipline::concept_name" -> concept_id
    concepts = db.query(Concept).join(Discipline).all()
    lookup = {}
    for c in concepts:
        key = f"{c.discipline.name}::{c.name}"
        lookup[key] = c.id

    cached_ids = {tc.concept_id for tc in db.query(TheoryCache.concept_id).all()}

    loaded = 0
    for key, html in cache.items():
        concept_id = lookup.get(key)
        if concept_id and concept_id not in cached_ids:
            db.add(TheoryCache(concept_id=concept_id, content_html=html))
            loaded += 1

    if loaded:
        db.commit()


def load_summary_cache(db):
    """Load pre-generated theory summaries from JSON cache into database."""
    cache_path = BASE_DIR / "data" / "summary_cache.json"
    if not cache_path.exists():
        return

    with open(cache_path, "r", encoding="utf-8") as f:
        cache = json.load(f)

    concepts = db.query(Concept).join(Discipline).all()
    lookup = {}
    for c in concepts:
        key = f"{c.discipline.name}::{c.name}"
        lookup[key] = c.id

    loaded = 0
    for key, html in cache.items():
        concept_id = lookup.get(key)
        if not concept_id:
            continue
        tc = db.query(TheoryCache).filter_by(concept_id=concept_id).first()
        if tc and not tc.summary_html:
            tc.summary_html = html
            loaded += 1

    if loaded:
        db.commit()


def load_playbook_cache(db):
    """Load pre-generated playbook rules + challenges from JSON cache into database."""
    cache_path = BASE_DIR / "data" / "playbook_cache.json"
    if not cache_path.exists():
        return

    with open(cache_path, "r", encoding="utf-8") as f:
        cache = json.load(f)

    concepts = db.query(Concept).join(Discipline).all()
    lookup = {}
    for c in concepts:
        key = f"{c.discipline.name}::{c.name}"
        lookup[key] = c.id

    cached_ids = {pc.concept_id for pc in db.query(PlaybookCache.concept_id).all()}

    loaded = 0
    for key, data in cache.items():
        concept_id = lookup.get(key)
        if concept_id and concept_id not in cached_ids:
            db.add(PlaybookCache(
                concept_id=concept_id,
                rule_text=data["rule"],
                challenges_json=json.dumps(data["challenges"]),
            ))
            loaded += 1

    if loaded:
        db.commit()


# ── Curated notification messages ─────────────────────────────────────

MORNING_MESSAGES = [
    # Feynman
    {"title": "Richard Feynman", "body": "\"The first principle is that you must not fool yourself — and you are the easiest person to fool.\" Start today's lesson."},
    {"title": "Richard Feynman", "body": "\"I would rather have questions that can't be answered than answers that can't be questioned.\" Time to question your assumptions."},
    {"title": "Richard Feynman", "body": "\"Study hard what interests you the most in the most undisciplined, irreverent and original manner possible.\" Your morning session awaits."},
    {"title": "Richard Feynman", "body": "\"What I cannot create, I do not understand.\" Can you teach today's concept to someone? Let's find out."},
    # Munger
    {"title": "Charlie Munger", "body": "\"Go to bed smarter than when you woke up.\" It starts with this morning's session."},
    {"title": "Charlie Munger", "body": "\"The best thing a human being can do is to help another human being know more.\" Start by knowing more yourself."},
    {"title": "Charlie Munger", "body": "\"Develop into a lifelong self-learner through voracious reading. Cultivate curiosity.\" Your daily mental models practice is ready."},
    # Tesla
    {"title": "Nikola Tesla", "body": "\"The present is theirs; the future, for which I really worked, is mine.\" Invest in your future — learn something today."},
    {"title": "Nikola Tesla", "body": "\"The mind is sharper and keener in seclusion and uninterrupted solitude.\" A focused morning session can change your day."},
    # Others
    {"title": "Leonardo da Vinci", "body": "\"Learning never exhausts the mind.\" A fresh concept is waiting for you this morning."},
    {"title": "Marie Curie", "body": "\"Nothing in life is to be feared, it is only to be understood.\" Expand your understanding today."},
    {"title": "Albert Einstein", "body": "\"The more I learn, the more I realize how much I don't know.\" 282 concepts, infinite connections. Start one."},
]

AFTERNOON_MESSAGES = [
    # Feynman
    {"title": "Feynman would ask:", "body": "\"But WHY does it work that way?\" Haven't studied today — can you spare 10 minutes to dig deeper?"},
    {"title": "Richard Feynman", "body": "\"You can know the name of a bird in all the languages of the world, but know absolutely nothing about the bird.\" Go beyond names — understand."},
    # Munger
    {"title": "Munger's reminder:", "body": "\"You must know the big ideas in the big disciplines, and use them routinely.\" Today's mental model won't learn itself."},
    {"title": "Charlie Munger", "body": "\"In my whole life, I have known no wise people who didn't read all the time — none, zero.\" Quick afternoon session?"},
    {"title": "Charlie Munger", "body": "\"You've got to have models in your head. And you've got to array your experience on this latticework of models.\" Build your lattice today."},
    # Inventors
    {"title": "James Dyson", "body": "\"Enjoy failure and learn from it. You can never learn from success.\" Push through a challenging concept this afternoon."},
    {"title": "Steve Jobs", "body": "\"Creativity is just connecting things.\" The more mental models you know, the more connections you make."},
    {"title": "Elon Musk", "body": "\"It is important to view knowledge as a semantic tree. Understand the trunk before you get to the leaves.\" Study the fundamentals."},
    # Scientists
    {"title": "Carl Sagan", "body": "\"Somewhere, something incredible is waiting to be known.\" That something might be today's concept."},
    {"title": "Darwin's method:", "body": "\"A man who dares to waste one hour of time has not discovered the value of life.\" A quick session before the day slips away."},
]

EVENING_MESSAGES = [
    # Munger — evening reflection
    {"title": "Munger's evening rule:", "body": "\"Go to bed smarter than when you woke up.\" Still time to keep the streak alive tonight."},
    {"title": "Charlie Munger", "body": "\"Spend each day trying to be a little wiser than you were when you woke up.\" One session before bed?"},
    # Feynman
    {"title": "Feynman's challenge:", "body": "\"If you can't explain it simply, you don't understand it well enough.\" One teach-back session tonight and you're sharper tomorrow."},
    {"title": "Richard Feynman", "body": "\"Nobody ever figures out what life is all about, and it doesn't matter. Explore the world. Nearly everything is really interesting.\" One more concept tonight?"},
    # Others
    {"title": "Benjamin Franklin", "body": "\"An investment in knowledge pays the best interest.\" Compound your returns — study before bed."},
    {"title": "Isaac Newton", "body": "\"If I have seen further it is by standing on the shoulders of Giants.\" Each concept you learn is another shoulder to stand on."},
    {"title": "Marcus Aurelius", "body": "\"You have power over your mind — not outside events. Realize this, and you will find strength.\" Sharpen your mind tonight."},
    {"title": "Naval Ravikant", "body": "\"The most important skill for getting rich is becoming a perpetual learner.\" Don't let today end without learning."},
    {"title": "Last chance today!", "body": "Your streak is on the line. One quick session keeps the flame alive. 🔥"},
    {"title": "Learning Lab", "body": "The day's almost over — 10 minutes is all you need to keep your streak going."},
]

# Reminder hours in local time: morning, afternoon, evening
REMINDER_LOCAL_HOURS = [9, 14, 20]


def _get_local_hour(tz_name: str) -> int:
    """Get the current hour in a subscriber's timezone."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).hour


def _pick_message(local_hour: int) -> dict:
    """Pick a random message appropriate for the time of day."""
    if local_hour < 12:
        return random.choice(MORNING_MESSAGES)
    elif local_hour < 18:
        return random.choice(AFTERNOON_MESSAGES)
    else:
        return random.choice(EVENING_MESSAGES)


async def send_reminders():
    """Send push notifications to subscribers whose local time matches a reminder hour."""
    if not VAPID_PRIVATE_KEY or not VAPID_PUBLIC_KEY:
        return

    db = SessionLocal()
    try:
        from sqlalchemy import func
        from pywebpush import webpush, WebPushException

        subs = db.query(PushSubscription).all()
        if not subs:
            return

        for sub in subs:
            local_hour = _get_local_hour(sub.timezone)

            if local_hour not in REMINDER_LOCAL_HOURS:
                continue

            # Check if THIS user studied today (per-user)
            today_sessions = (
                db.query(func.count(LearningSession.id))
                .filter(
                    LearningSession.user_id == sub.user_id,
                    LearningSession.completed_at.isnot(None),
                    func.date(LearningSession.started_at) == func.date("now"),
                )
                .scalar() or 0
            )
            if today_sessions > 0:
                continue

            msg = _pick_message(local_hour)

            try:
                webpush(
                    subscription_info={
                        "endpoint": sub.endpoint,
                        "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                    },
                    data=json.dumps(msg),
                    vapid_private_key=VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": VAPID_CLAIMS_EMAIL},
                )
            except WebPushException as e:
                if "410" in str(e) or "404" in str(e):
                    db.delete(sub)
                else:
                    logger.warning(f"Push failed: {e}")
            except Exception as e:
                logger.warning(f"Push failed: {e}")

        db.commit()
    finally:
        db.close()


async def reminder_loop():
    """Background loop: check every 30 minutes, send to subscribers at their local reminder hours."""
    while True:
        await asyncio.sleep(1800)  # 30 minutes
        try:
            await send_reminders()
        except Exception as e:
            logger.warning(f"Reminder error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    # Add new columns to existing tables (create_all won't do this)
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    if "has_seen_tutorial" not in user_cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN has_seen_tutorial BOOLEAN DEFAULT 0"))
    theory_cols = {c["name"] for c in insp.get_columns("theory_cache")}
    if "summary_html" not in theory_cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE theory_cache ADD COLUMN summary_html TEXT"))
    session_cols = {c["name"] for c in insp.get_columns("learning_sessions")}
    if "knowledge_gaps" not in session_cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE learning_sessions ADD COLUMN knowledge_gaps TEXT"))

    db = SessionLocal()
    try:
        if db.query(Concept).count() == 0:
            from seed import seed
            seed()
        load_theory_cache(db)
        load_summary_cache(db)
        load_playbook_cache(db)

        # One-time migration: recalculate existing review schedules with new score-based algorithm
        from app.scheduler import get_base_interval, COMPOUND_MULTIPLIER
        schedules = db.query(ReviewSchedule).all()
        recalc_count = 0
        for sched in schedules:
            last_session = (
                db.query(LearningSession)
                .filter(
                    LearningSession.user_id == sched.user_id,
                    LearningSession.concept_id == sched.concept_id,
                    LearningSession.completed_at.isnot(None),
                )
                .order_by(LearningSession.completed_at.desc())
                .first()
            )
            if not last_session or last_session.composite_score is None:
                continue
            score = last_session.composite_score
            base = get_base_interval(score)
            multiplier = COMPOUND_MULTIPLIER ** max(0, sched.consecutive_correct - 1)
            new_interval = max(1, int(base * multiplier))
            completed_date = last_session.completed_at.date() if last_session.completed_at else date.today()
            new_next = completed_date + timedelta(days=new_interval)
            if new_next != sched.next_review:
                sched.interval_days = new_interval
                sched.next_review = new_next
                recalc_count += 1
        if recalc_count:
            db.commit()
            logger.info(f"Recalculated {recalc_count} review schedules with new algorithm")
    finally:
        db.close()

    # Start background reminder task
    reminder_task = asyncio.create_task(reminder_loop())
    yield
    reminder_task.cancel()


# ── Auth middleware ────────────────────────────────────────────────────

PUBLIC_PATHS = {"/login", "/register", "/sw.js", "/manifest.json"}
PUBLIC_PREFIXES = ("/static/", "/api/vapid-public-key")


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path in PUBLIC_PATHS or any(path.startswith(p) for p in PUBLIC_PREFIXES):
            return await call_next(request)
        user_id = request.session.get("user_id")
        if not user_id:
            return StarletteRedirect(url="/login")
        # Verify user still exists (DB may have been recreated on deploy)
        db = SessionLocal()
        try:
            from app.models import User as UserModel
            user = db.query(UserModel).filter(UserModel.id == user_id).first()
            if not user:
                request.session.clear()
                return StarletteRedirect(url="/login")
        finally:
            db.close()
        return await call_next(request)


app = FastAPI(title="Learning Lab", lifespan=lifespan)

# Middleware order: Starlette is LIFO, so SessionMiddleware added AFTER AuthMiddleware
# means it runs BEFORE it (decodes cookie first, then auth checks it).
app.add_middleware(AuthMiddleware)
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)


@app.get("/sw.js")
async def service_worker():
    return FileResponse(str(STATIC_DIR / "sw.js"), media_type="application/javascript")


@app.get("/manifest.json")
async def manifest():
    return FileResponse(str(STATIC_DIR / "manifest.json"), media_type="application/json")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(browse.router)
app.include_router(learn.router)
app.include_router(api.router)
app.include_router(stats.router)
app.include_router(playbook.router)
app.include_router(leaderboard.router)
app.include_router(trophies.router)
app.include_router(admin.router)
