"""Claude API integration for generating learning content."""

import json
import re
import random
import markdown
from anthropic import AsyncAnthropic

from app.config import ANTHROPIC_API_KEY

client = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
MODEL = "claude-sonnet-4-5-20250929"       # Theory (quality matters)
FAST_MODEL = "claude-haiku-4-5-20251001"   # Quizzes, activities, evaluations (speed matters)

md = markdown.Markdown(extensions=["extra"])


def md_to_html(text: str) -> str:
    """Convert markdown to HTML."""
    md.reset()
    return md.convert(text)


async def generate_theory(concept: str, discipline: str) -> str:
    """Generate a theory explanation for a concept. Returns HTML string."""
    response = await client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": f"""You are an expert teacher explaining the mental model "{concept}" from {discipline}.
Explain it so a smart adult with no background in this field can deeply understand it.

Structure your response with these sections:

## Core Principle
1-2 short paragraphs explaining what this concept IS in plain language. Be concise — every sentence should earn its place.

## Why This Mental Model Matters
1 short paragraph on how it helps with thinking and decision-making. Be specific and practical.

## Real-World Example
ONE vivid, concrete example from a domain OUTSIDE {discipline} that makes the concept click. Keep it to 3-5 sentences.

## Connections to Other Mental Models
How it relates to 2-3 ideas from other fields. Brief — 1-2 sentences each.

## Common Misconceptions
2-3 things people get wrong. Brief — 1-2 sentences each.

IMPORTANT: The first three sections (Core Principle, Why This Mental Model Matters, Real-World Example) are shown by default. Keep them tight and focused — aim for the reader to "get it" in under 60 seconds of reading. The last two sections are behind a "read more" toggle for those who want depth.

Use clear, engaging prose. No jargon without explanation. Use **bold** for key terms.
Use bullet lists where helpful, and > blockquotes for important insights.
Do NOT include a title/h1 — the app already shows the concept name.
Write in markdown format."""
        }],
    )
    return md_to_html(response.content[0].text)


async def generate_theory_summary(concept: str, discipline: str) -> str:
    """Generate a concise 3-paragraph theory summary. Returns HTML string."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=600,
        messages=[{
            "role": "user",
            "content": f"""Write a SHORT, engaging explanation of the mental model "{concept}" from {discipline} for a smart adult with no background.

Write EXACTLY 3 sections:

## Core Principle
2-3 clear sentences explaining what this concept IS. Use **bold** for the concept name.

## Why It Matters
2 sentences max on how it helps with thinking or decisions.

## Real-World Example
One vivid, concrete example from OUTSIDE {discipline} in 2-3 sentences that makes the concept click.

The whole thing should take under 30 seconds to read. No jargon. No fluff. Every sentence earns its place.
Write in markdown format."""
        }],
    )
    return md_to_html(response.content[0].text)


async def generate_quiz(concept: str, discipline: str, num_questions: int = 5) -> list[dict]:
    """Generate quiz questions. Returns list of question dicts."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": f"""Generate {num_questions} questions testing understanding of the mental model "{concept}" from {discipline}.

IMPORTANT: Keep questions SHORT. Each question should be 1-2 sentences max — no long paragraphs or elaborate scenarios. Be punchy and direct.

Return ONLY a JSON array. Each question object must have:
- "type": either "multiple_choice" or "true_false"
- "question": the question text (1-2 sentences MAX)
- For multiple_choice: "options" (array of 4 SHORT strings), "correct_index" (0-3), "explanation" (1 sentence why)
- For true_false: "correct_answer" (boolean true/false), "explanation" (1 sentence why)

Focus on: core principle understanding, applying it to a quick scenario, recognizing when it applies.
Keep answer options short too — ideally under 15 words each.
Do NOT use markdown formatting (no *asterisks*, no **bold**) — write plain text only.

Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


ACTIVITY_TYPES = [
    "scenario_analysis",
    "prediction_game",
    "analogy_builder",
    "case_study",
    "example_generator",
]

ACTIVITY_PROMPTS = {
    "scenario_analysis": """Create a Scenario Analysis activity for the mental model "{concept}" from {discipline}.

Present a short, vivid scenario (2 sentences max) where this mental model is at play — don't name the model.
Then ask ONE clear question about how "{concept}" applies.

Return JSON: {{"type": "scenario_analysis", "title": "Scenario Analysis", "scenario": "...", "prompt": "..."}}""",

    "prediction_game": """Create a Prediction Game activity for the mental model "{concept}" from {discipline}.

Describe a situation in 2 sentences from a domain DIFFERENT from {discipline}. Ask the student to predict what happens next using "{concept}".

Return JSON: {{"type": "prediction_game", "title": "Prediction Game", "setup": "...", "prompt": "..."}}""",

    "analogy_builder": """Create an Analogy Builder activity for the mental model "{concept}" from {discipline}.

Give a partial analogy (1-2 sentences) connecting the concept to one domain. Ask the student to extend it to a different domain and briefly explain why it works.

Return JSON: {{"type": "analogy_builder", "title": "Analogy Builder", "partial_analogy": "...", "prompt": "..."}}""",

    "case_study": """Create a Case Study activity for the mental model "{concept}" from {discipline}.

Write a short case (2-3 sentences) from business, history, nature, or everyday life where "{concept}" played a key role. Don't name the model. Ask one clear question.

Return JSON: {{"type": "case_study", "title": "Case Study", "case": "...", "prompt": "..."}}""",

    "example_generator": """Create an Example Generator activity for the mental model "{concept}" from {discipline}.

Ask the student to come up with their own example of "{concept}" from a field different from {discipline}. Keep the prompt to 2 sentences.

Return JSON: {{"type": "example_generator", "title": "Your Own Example", "prompt": "..."}}""",
}


async def generate_activity(concept: str, discipline: str, theory_example: str = "") -> dict:
    """Generate an interactive activity. Returns activity dict with type, prompt, etc."""
    activity_type = random.choice(ACTIVITY_TYPES)
    prompt_template = ACTIVITY_PROMPTS[activity_type]

    avoid_hint = ""
    if theory_example:
        avoid_hint = f"\n\nThe theory already used this example, so use a COMPLETELY DIFFERENT scenario/domain:\n{theory_example}\n"

    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": prompt_template.format(concept=concept, discipline=discipline)
            + avoid_hint
            + "\n\nIMPORTANT: Keep the TOTAL activity text under 60 words. Be punchy and direct — no padding.\nDo NOT use markdown formatting (no *asterisks*, no **bold**) — write plain text only.\nReturn valid JSON only, no markdown fences.",
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    activity = json.loads(text)

    # Flatten into a single prompt string for display
    parts = []
    for key in ["scenario", "setup", "partial_analogy", "case"]:
        if key in activity:
            parts.append(activity[key])
    parts.append(activity.get("prompt", ""))
    activity["prompt"] = "\n\n".join(parts)

    return activity


async def evaluate_activity(concept: str, discipline: str, prompt_text: str, user_response: str) -> dict:
    """Evaluate a student's activity response. Returns {feedback, score}."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=1000,
        messages=[{
            "role": "user",
            "content": f"""You are evaluating a student's response to a learning activity about the mental model "{concept}" from {discipline}.

The activity prompt was:
{prompt_text}

The student's response:
{user_response}

Evaluate their response on a 0-100 scale considering:
- Understanding of the core concept (0-30)
- Quality of reasoning (0-30)
- Relevance and accuracy (0-20)
- Depth of insight (0-20)

Keep feedback to 2-3 SHORT sentences: what they got right, one thing to improve.
Do NOT use markdown formatting (no *asterisks*, no **bold**) — write plain text only.

Return JSON: {{"score": <0-100>, "feedback": "<2-3 sentences>"}}
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


async def generate_playbook_and_challenges(concept: str, discipline: str) -> dict:
    """Generate a playbook rule + 3 action challenges for a concept. Returns {rule, challenges}."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=800,
        messages=[{
            "role": "user",
            "content": f"""For the mental model "{concept}" from {discipline}, generate:

1. A **playbook rule** — a practical, actionable heuristic someone can use in daily life. Write it as a "When you..." rule (1-3 sentences). It should be a decision-making shortcut, NOT a definition of the concept.

2. **Three action challenges** — specific, concrete micro-tasks someone can do in the next 24-48 hours to practice this mental model. Each should be different (different contexts/domains). Make them specific enough that someone knows exactly what to do.

Return JSON:
{{"rule": "When you...", "challenges": ["Challenge 1...", "Challenge 2...", "Challenge 3..."]}}

Do NOT use markdown formatting (no *asterisks*, no **bold**) — write plain text only.
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


async def evaluate_teachback(concept: str, discipline: str, user_text: str) -> dict:
    """Evaluate a teach-back explanation. Returns scoring dict."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=1000,
        messages=[{
            "role": "user",
            "content": f"""A student was asked to explain the mental model "{concept}" (from {discipline}) as if teaching it to someone who has never heard of it.

They were taught: the core principle, why it matters, and a real-world example. Only assess them on what they were taught — do NOT penalize for missing connections to other models or common misconceptions.

Their explanation:
{user_text}

Evaluate on these criteria (each 0-20, total 0-100):
1. Accuracy — Is the core principle explained correctly?
2. Completeness — Do they cover the core principle, why it matters, and an example?
3. Clarity — Is it easy to understand?
4. Examples — Do they include a good, illustrative example?
5. Depth — Does it show genuine understanding vs. surface-level parroting?

Keep feedback to 2-3 SHORT sentences: what was strong, one thing to improve.
Do NOT use markdown formatting (no *asterisks*, no **bold**) — write plain text only.

Return JSON:
{{
  "accuracy": <0-20>,
  "completeness": <0-20>,
  "clarity": <0-20>,
  "examples": <0-20>,
  "depth": <0-20>,
  "total_score": <0-100>,
  "feedback": "<2-3 sentences>"
}}
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


async def extract_knowledge_gaps(
    concept: str, discipline: str,
    wrong_questions: list[dict], activity_feedback: str, teachback_feedback: str,
) -> list[str]:
    """Extract specific knowledge gaps from session feedback. Returns list of gap strings."""
    parts = []
    if wrong_questions:
        parts.append("Quiz questions answered incorrectly:")
        for wq in wrong_questions:
            parts.append(f"- Q: {wq['question']} (Correct: {wq['correct_answer']})")
    if activity_feedback:
        parts.append(f"\nActivity feedback: {activity_feedback}")
    if teachback_feedback:
        parts.append(f"\nTeach-back feedback: {teachback_feedback}")

    if not parts:
        return []

    feedback_text = "\n".join(parts)

    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=500,
        messages=[{
            "role": "user",
            "content": f"""A student just completed a session on "{concept}" ({discipline}). Based on their performance, identify their specific knowledge gaps.

{feedback_text}

Extract 3-7 specific, actionable knowledge gaps. Each gap should be a short phrase describing what the student doesn't understand or got wrong. Be specific — not "needs more practice" but "cannot distinguish X from Y" or "missing understanding of how Z works".

Return ONLY a JSON array of strings.
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


async def generate_review_quiz(concept: str, discipline: str, knowledge_gaps: list[str]) -> list[dict]:
    """Generate a review quiz targeting specific knowledge gaps. Returns 7 questions."""
    gaps_text = "\n".join(f"- {gap}" for gap in knowledge_gaps)

    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=3000,
        messages=[{
            "role": "user",
            "content": f"""Generate 7 review quiz questions for "{concept}" ({discipline}) that specifically target these knowledge gaps:

{gaps_text}

Each question MUST directly address one or more of the gaps above. Create a MIX of question types:

- "multiple_choice": For testing recognition, definitions, distinguishing concepts. Include "options" (4 short strings), "correct_index" (0-3), "explanation" (1 sentence).
- "short_text": For testing recall and application. The student types a short answer (1 word to 1 sentence max). Include "model_answer" (the ideal short answer) and "explanation" (1 sentence).

Rules:
- Keep ALL questions SHORT (1-2 sentences max)
- Keep answer options under 15 words each
- short_text answers should be brief — never require a paragraph
- Use multiple_choice when testing definitions or recognition
- Use short_text when testing recall or asking for examples
- Do NOT use markdown formatting — plain text only

Return ONLY a JSON array. Each object must have "type" ("multiple_choice" or "short_text") and "question".
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


async def evaluate_short_answer(
    question: str, model_answer: str, user_answer: str, concept: str, discipline: str,
) -> dict:
    """Evaluate a short text answer. Returns {correct: bool, feedback: str}."""
    response = await client.messages.create(
        model=FAST_MODEL,
        max_tokens=200,
        messages=[{
            "role": "user",
            "content": f"""Evaluate this short answer about "{concept}" ({discipline}).

Question: {question}
Model answer: {model_answer}
Student answer: {user_answer}

Is the student's answer correct or substantially correct (captures the key idea, even if worded differently)?

Return JSON: {{"correct": true/false, "feedback": "one sentence explanation"}}
Return valid JSON only, no markdown fences."""
        }],
    )
    text = response.content[0].text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)
