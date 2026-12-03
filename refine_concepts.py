"""Refine concept list: start from Notion data, trim basics, add Munger essentials."""

import json

with open("data/notion_concepts.json", encoding="utf-8") as f:
    notion = json.load(f)


# === REMOVALS: textbook basics that aren't mental models ===

REMOVALS = {
    "Algorithms": {
        "Basic Arithmetic & Logic": [
            "Counting, addition, subtraction",
            "Multiplication as repeated addition",
            "Division as grouping",
            "Comparisons (> < =)",
        ],
        "Programming Fundamentals": [
            "Variables & state",
            "Loops (for / while)",
            "Data types (numbers, strings, booleans)",
            "Conditionals (if / else)",
        ],
        "Algebraic Thinking": [
            "Simple inequalities",
            "Variables (x, n)",
            "Expressions vs equations",
            "Solving for unknowns",
        ],
    },
    "Biology": {
        "Mathematical Reasoning & Complexity": [
            "Big-O notation",
            "Step counting",
            "Best / worst / average cases",
            "Growth rates",
            "Correctness (why it always works)",
        ],
        "Cells as the Unit of Life": [
            "Prokaryotes vs eukaryotes",
        ],
    },
    "Chemistry": {
        "Atoms & Atomic Structure": [
            "Protons, neutrons, electrons",
            "Atomic number vs atomic mass",
            "Electron shells & valence electrons",
        ],
        "The Periodic Table": [
            "Periods vs groups",
        ],
        "Chemical Bonds": [
            "Metallic bonds",
            "Bond polarity",
        ],
        "Molecules & Compounds": [
            "Chemical formulas",
        ],
    },
    "Math": {
        "Arithmetic": [
            "Percentages",
            "Ratios & proportions",
            "Exponents & roots",
        ],
        "Graphs & Visualization": [
            "Reading graphs",
        ],
    },
    "Physics": {
        "Electricity & Magnetism": [
            "Current vs voltage",
            "Electric charge",
            "Fields (electric & magnetic)",
        ],
    },
}


# === ADDITIONS: classic Munger mental models missing from Notion ===

ADDITIONS = {
    "Psychology": {
        "Cognitive Biases": [
            "Dunning-Kruger effect (incompetence breeds overconfidence)",
            "Survivorship bias (only seeing the winners)",
            "Hindsight bias (I knew it all along)",
        ],
        "Social Psychology": [
            "Bystander effect (diffusion of responsibility)",
            "Milgram obedience (authority overrides morality)",
            "Groupthink (conformity suppresses dissent)",
        ],
        "Perception & Reality Construction": [
            "Peak-end rule (memories defined by peaks and endings)",
            "Mere exposure effect (familiarity breeds liking)",
            "Selective attention (we see what we focus on)",
        ],
        "Conditioning & Learning": [
            "Learned helplessness",
        ],
    },
    "Math": {
        "Probability": [
            "Bayes' theorem (updating beliefs with evidence)",
            "Law of large numbers",
            "Regression to the mean",
        ],
        "Exponentials & Compounding": [
            "Fat tails and black swans",
        ],
        "Numbers & Estimation": [
            "Fermi estimation (order-of-magnitude reasoning)",
            "Dimensionality and units analysis",
        ],
    },
    "Microeconomics": {
        "Game Theory": [
            "Nash equilibrium",
            "Zero-sum vs positive-sum games",
        ],
        "Information & Asymmetry": [
            "Signaling theory",
        ],
        "Competition & Strategy": [
            "Winner-take-all markets",
            "Barriers to entry",
        ],
        "Supply, Demand & Prices": [
            "Consumer surplus and producer surplus",
        ],
    },
    "Physics": {
        "Mechanics & Forces": [
            "Leverage and mechanical advantage",
            "Center of gravity and stability",
        ],
        "Waves & Oscillations": [
            "Superposition (waves combining)",
        ],
    },
    "Persuasion": {
        "Cialdini's Principles": [
            "Reciprocity (give before you ask)",
            "Commitment and consistency",
            "Liking (we say yes to people we like)",
            "Scarcity (fear of missing out)",
        ],
        "Rhetoric & Argumentation": [
            "Steel-manning (strongest version of opponent's argument)",
            "The power of asking questions (Socratic method)",
        ],
    },
    "Computers": {
        "Scaling & Performance": [
            "Horizontal vs vertical scaling",
            "Latency vs throughput",
            "Amdahl's law (limits of parallelism)",
        ],
        "Reliability & Failure": [
            "Single points of failure",
            "Graceful degradation",
        ],
    },
    "Ethics": {
        "Applied Ethics": [
            "Precautionary principle",
            "Rawls' veil of ignorance",
            "Ethical fading (gradual normalization of wrongdoing)",
        ],
    },
    "Biology": {
        "Evolution by Natural Selection": [
            "Red Queen effect (running to stay in place)",
            "Convergent evolution (independent solutions to same problem)",
            "Genetic drift (randomness in small populations)",
        ],
        "Systems & Feedback Loops": [
            "Carrying capacity",
            "Punctuated equilibrium",
        ],
    },
    "Algorithms": {
        "Computational Limits": [
            "NP-completeness (problems that are hard to solve)",
            "Approximation when perfection is impossible",
        ],
        "Graph & Network Thinking": [
            "Network effects and connectivity",
            "Bottlenecks and critical paths",
        ],
    },
}


EMOJIS = {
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

COLORS = {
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


def main():
    refined = {}

    # Start with Notion data
    for topic, subs in notion.items():
        refined[topic] = {}
        removals_for_topic = REMOVALS.get(topic, {})

        for sub_name, concepts in subs.items():
            clean_sub = sub_name.strip()
            if not clean_sub:
                continue

            # Clean concepts
            concepts = [c.strip() for c in concepts if c.strip()]
            # Remove duplicates
            concepts = list(dict.fromkeys(concepts))

            # Apply removals
            to_remove = set(removals_for_topic.get(clean_sub, []))
            concepts = [c for c in concepts if c not in to_remove]

            if concepts:
                refined[topic][clean_sub] = concepts

    # Apply additions
    for topic, subs in ADDITIONS.items():
        if topic not in refined:
            refined[topic] = {}
        for sub_name, new_concepts in subs.items():
            if sub_name not in refined[topic]:
                refined[topic][sub_name] = []
            existing = set(refined[topic][sub_name])
            for c in new_concepts:
                if c not in existing:
                    refined[topic][sub_name].append(c)

    # Remove empty subtopics
    for topic in list(refined.keys()):
        for sub in list(refined[topic].keys()):
            if not refined[topic][sub]:
                del refined[topic][sub]

    # Build seed JSON
    disciplines = []
    total = 0
    removed = 0
    added = 0

    # Count removals
    for topic, subs in REMOVALS.items():
        for sub, concepts in subs.items():
            removed += len(concepts)

    # Count additions
    for topic, subs in ADDITIONS.items():
        for sub, concepts in subs.items():
            added += len(concepts)

    for topic in sorted(refined.keys()):
        subs = refined[topic]
        disc = {
            "name": topic,
            "icon": EMOJIS.get(topic, "\U0001f4da"),
            "color": COLORS.get(topic, "#6366f1"),
            "subtopics": [],
        }
        for sub_name in sorted(subs.keys()):
            concepts = subs[sub_name]
            disc["subtopics"].append({
                "name": sub_name,
                "concepts": concepts,
            })
            total += len(concepts)
        disciplines.append(disc)

    new_seed = {"disciplines": disciplines}

    with open("data/seed_concepts.json", "w", encoding="utf-8") as f:
        json.dump(new_seed, f, indent=2, ensure_ascii=False)

    print(f"Original Notion: 378 concepts")
    print(f"Removed (basics): ~{removed}")
    print(f"Added (Munger essentials): ~{added}")
    print(f"Final: {total} concepts across {len(disciplines)} disciplines")
    print()
    for disc in disciplines:
        count = sum(len(s["concepts"]) for s in disc["subtopics"])
        print(f"  {disc['name']}: {count} concepts in {len(disc['subtopics'])} subtopics")


if __name__ == "__main__":
    main()
