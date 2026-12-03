"""Pre-generate theory content for all concepts and save to JSON cache file."""

import asyncio
import json
import time
from pathlib import Path

from app.database import SessionLocal, engine, Base
from app.models import Concept, Discipline, TheoryCache
from app.ai import generate_theory
from sqlalchemy.orm import joinedload

CONCURRENCY = 5  # Run 5 API calls in parallel


async def generate_one(concept_name, discipline_name, key):
    """Generate theory for a single concept."""
    try:
        html = await generate_theory(concept_name, discipline_name)
        return key, html, None
    except Exception as e:
        return key, None, str(e)


async def pregenerate():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    concepts = (
        db.query(Concept)
        .options(joinedload(Concept.discipline))
        .order_by(Concept.id)
        .all()
    )

    # Load existing cache file if it exists
    cache_path = Path(__file__).parent / "data" / "theory_cache.json"
    if cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            cache = json.load(f)
    else:
        cache = {}

    # Filter to only concepts we haven't cached yet
    to_generate = []
    for concept in concepts:
        key = f"{concept.discipline.name}::{concept.name}"
        if key not in cache:
            to_generate.append((concept.name, concept.discipline.name, key))

    total = len(concepts)
    already_cached = total - len(to_generate)
    generated = 0
    failed = 0

    print(f"{already_cached}/{total} already cached. Generating {len(to_generate)} remaining...\n")

    # Process in batches of CONCURRENCY
    semaphore = asyncio.Semaphore(CONCURRENCY)
    start_time = time.time()

    async def bounded_generate(name, discipline, key, index):
        async with semaphore:
            print(f"  [{index}/{len(to_generate)}] {name} ({discipline})...", flush=True)
            return await generate_one(name, discipline, key)

    # Launch all tasks with semaphore controlling concurrency
    tasks = [
        bounded_generate(name, discipline, key, i + 1)
        for i, (name, discipline, key) in enumerate(to_generate)
    ]

    batch_size = 10
    for batch_start in range(0, len(tasks), batch_size):
        batch = tasks[batch_start:batch_start + batch_size]
        results = await asyncio.gather(*batch)

        for key, html, error in results:
            if html:
                cache[key] = html
                generated += 1
            else:
                failed += 1
                print(f"  FAILED: {key} - {error}")

        # Save after each batch
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)

        done = batch_start + len(batch)
        elapsed = time.time() - start_time
        rate = done / elapsed if elapsed > 0 else 0
        remaining = (len(to_generate) - done) / rate if rate > 0 else 0
        print(f"\n  Batch done: {done}/{len(to_generate)} | {elapsed:.0f}s elapsed | ~{remaining:.0f}s remaining\n")

    elapsed = time.time() - start_time
    print(f"\nDone! Generated: {generated}, Already cached: {already_cached}, Failed: {failed}")
    print(f"Total time: {elapsed:.0f}s ({elapsed/60:.1f} min)")
    db.close()


if __name__ == "__main__":
    asyncio.run(pregenerate())
