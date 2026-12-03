# Learning Lab

A phone app that teaches big ideas from ten subjects in short lessons, then brings each idea back just before you would forget it. I built it because reading about an idea once rarely makes it stick.

## Who it's for
Anyone who wants to understand the core ideas behind economics, psychology, persuasion, science and maths in a few minutes a day.

## What it does
- Covers 282 ideas, each with a short summary and a fuller explanation.
- Tests you with a quiz, a real-world exercise, and a step where you explain the idea in your own words and get feedback.
- Schedules a review: the better you scored, the longer until it comes back.
- Builds review quizzes around the gaps in your earlier answers.
- Turns each idea into a rule of thumb and three small challenges to try.
- Keeps you coming back with streaks, local-time reminders, trophies and a leaderboard.
- Supports separate accounts, plus an admin page for sign-ups and activity.

## What goes wrong without it
Most of what you read is gone within days. Without spaced reviews, learning stays at "I've heard of that".

## How it's built
- Python (FastAPI) with server-rendered pages (Jinja2, HTMX, Alpine.js, Tailwind) and a SQLite database.
- Anthropic's Claude writes lessons, quizzes and exercises and marks written answers. Explanations are generated in advance and cached.
- Installable on a phone, with web push reminders. Hosted on Railway.

## How to run it
```
pip install -r requirements.txt
# add ANTHROPIC_API_KEY and SECRET_KEY to .env
python run.py
```
