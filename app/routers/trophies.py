from fastapi import APIRouter, Request, Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import User
from app.auth import get_current_user
from app.trophies import get_user_trophies
from app.routers.dashboard import calculate_streak

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/trophies")
async def trophies_page(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    streak = calculate_streak(db, user.id)
    trophies = get_user_trophies(db, user.id, streak=streak)
    earned_count = sum(1 for t in trophies if t["earned"])

    return templates.TemplateResponse("trophies.html", {
        "request": request,
        "active_nav": "trophies",
        "user": user,
        "trophies": trophies,
        "earned_count": earned_count,
    })
