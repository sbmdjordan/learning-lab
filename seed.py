"""Seed the database with concepts from seed_concepts.json."""

import json
from pathlib import Path

from app.database import engine, SessionLocal, Base
from app.models import Discipline, Subtopic, Concept


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    data_path = Path(__file__).parent / "data" / "seed_concepts.json"
    with open(data_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Clear existing data
    db.query(Concept).delete()
    db.query(Subtopic).delete()
    db.query(Discipline).delete()
    db.commit()

    concept_count = 0

    for disc_data in data["disciplines"]:
        discipline = Discipline(
            name=disc_data["name"],
            icon_emoji=disc_data.get("icon", "📚"),
            color=disc_data.get("color", "#6366f1"),
            description=disc_data.get("description", ""),
        )
        db.add(discipline)
        db.flush()  # Get the ID

        for sub_data in disc_data.get("subtopics", []):
            subtopic = Subtopic(
                discipline_id=discipline.id,
                name=sub_data["name"],
            )
            db.add(subtopic)
            db.flush()

            for concept_name in sub_data.get("concepts", []):
                concept = Concept(
                    discipline_id=discipline.id,
                    subtopic_id=subtopic.id,
                    name=concept_name,
                )
                db.add(concept)
                concept_count += 1

    db.commit()
    db.close()
    print(f"Seeded {concept_count} concepts across {len(data['disciplines'])} disciplines.")


if __name__ == "__main__":
    seed()
