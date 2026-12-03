"""Compare Notion concepts with seed data and generate a new seed file."""

import json


def main():
    with open("data/notion_concepts.json", encoding="utf-8") as f:
        notion = json.load(f)

    # Use Notion as the source of truth, generate a new seed file
    icons = {
        "Algorithms": "gear",
        "Biology": "dna",
        "Chemistry": "test-tube",
        "Computers": "monitor",
        "Ethics": "scale",
        "Math": "calculator",
        "Microeconomics": "chart",
        "Persuasion": "megaphone",
        "Physics": "atom",
        "Psychology": "brain",
    }
    colors = {
        "Algorithms": "#6366f1",
        "Biology": "#22c55e",
        "Chemistry": "#f59e0b",
        "Computers": "#3b82f6",
        "Ethics": "#8b5cf6",
        "Math": "#ef4444",
        "Microeconomics": "#14b8a6",
        "Persuasion": "#f97316",
        "Physics": "#06b6d4",
        "Psychology": "#ec4899",
    }
    emojis = {
        "Algorithms": "\u2699\ufe0f",
        "Biology": "\U0001f9ec",
        "Chemistry": "\U0001f9ea",
        "Computers": "\U0001f5a5\ufe0f",
        "Ethics": "\u2696\ufe0f",
        "Math": "\U0001f4d0",
        "Microeconomics": "\U0001f4c8",
        "Persuasion": "\U0001f4e3",
        "Physics": "\u269b\ufe0f",
        "Psychology": "\U0001f9e0",
    }

    disciplines = []
    total = 0

    for topic in sorted(notion.keys()):
        subs = notion[topic]
        disc = {
            "name": topic,
            "icon": emojis.get(topic, "\U0001f4da"),
            "color": colors.get(topic, "#6366f1"),
            "subtopics": [],
        }
        for sub_name in sorted(subs.keys()):
            concepts = subs[sub_name]
            # Clean up concept names (remove leading/trailing whitespace and newlines)
            concepts = [c.strip() for c in concepts if c.strip()]
            # Remove duplicates within a subtopic
            concepts = list(dict.fromkeys(concepts))
            if sub_name.strip() and concepts:
                disc["subtopics"].append({
                    "name": sub_name.strip(),
                    "concepts": concepts,
                })
                total += len(concepts)
        disciplines.append(disc)

    new_seed = {"disciplines": disciplines}

    with open("data/seed_concepts.json", "w", encoding="utf-8") as f:
        json.dump(new_seed, f, indent=2, ensure_ascii=False)

    print(f"Generated new seed with {total} concepts across {len(disciplines)} disciplines.")
    for disc in disciplines:
        count = sum(len(s["concepts"]) for s in disc["subtopics"])
        print(f"  {disc['name']}: {count} concepts in {len(disc['subtopics'])} subtopics")


if __name__ == "__main__":
    main()
