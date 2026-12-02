#!/usr/bin/env python3
"""Build Arbox workout payloads from a monthly training program file.

Input:  an HTML file that embeds `const DAYS = {"DD-MM": {"weekday": ..., "lines": [...]}}`,
        or a JSON file with the same `DAYS` object,
        or a plain text file (.txt or .md) where each day starts with a "## DD-MM Weekday" line.
Output: one payload per date in ./payloads/YYYY-MM-DD.json plus ./preview.txt.

Nothing is sent to Arbox here. Review preview.txt, then use send_days.py.
Standard library only.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Header lines that open a section. "metcon_keep" headers stay in the text.
LEAD = {
    "Strength:": "strength",
    "Practice:": "practice",
    "Skill / Practice:": "practice",
    "Practice BMU:": "practice",
    "Prep:": "prep",
    "Metcon:": "metcon",
    "Heavy Metcon:": "metcon",
    "Partner Metcon:": "metcon_keep",
}
# Lines that open a block inside a section. Coach-only blocks are dropped.
MARKERS = {
    "Stimulus:": "stimulus",
    "Stimuls:": "stimulus",
    "Notes:": "notes",
    "Scaling:": "scaling",
    "Logistics / Scaling:": "scaling",
    "Coaching Goals:": "coach",
}

# Practice blocks are classified by movement: gymnastics skills vs barbell technique.
SKILL_WORDS = [
    "muscle-up", "muscle up", "bmu", "rmu", "toes to bar", "toes-to-bar", "ttb",
    "handstand", "hspu", "pull-up", "chest to bar", "c2b", "kip", "rope climb",
    "double under", "pistol", "ring dip", "l-sit",
]
TECHNIQUE_WORDS = ["snatch", "clean", "jerk", "deadlift", "complex", "barbell", "squat"]


def extract_days(text):
    """Return the DAYS object embedded in an HTML file (string-aware brace matching)."""
    start = text.index("const DAYS =") + len("const DAYS =")
    start = text.index("{", start)
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("DAYS object is not closed")


def parse_text(text):
    """Parse a plain text program: a '## DD-MM Weekday' line starts each day, blank lines are ignored."""
    days = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^##\s+(\d{1,2})-(\d{1,2})\b\s*(.*)$", line)
        if match:
            current = f"{int(match.group(1)):02d}-{int(match.group(2)):02d}"
            days[current] = {"weekday": match.group(3), "lines": []}
        elif current is not None:
            days[current]["lines"].append(line)
        else:
            raise ValueError(f"text before the first '## DD-MM' heading: {line[:40]}")
    if not days:
        raise ValueError("no '## DD-MM' headings found")
    return days


def load_days(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    lower = path.lower()
    if lower.endswith(".json"):
        return json.loads(text)
    if lower.endswith((".txt", ".md")):
        return parse_text(text)
    return extract_days(text)


def to_iso(key, program_start):
    """Turn 'DD-MM' into an ISO date; months before the start month belong to the next year."""
    day, month = (int(x) for x in key.split("-"))
    start_year, start_month = int(program_start[:4]), int(program_start[5:7])
    year = start_year + 1 if month < start_month else start_year
    return f"{year:04d}-{month:02d}-{day:02d}"


def classify_practice(lines):
    """Return 'skill', 'technique', or None when the movements do not decide it."""
    text = " ".join(lines).lower()
    skill = any(w in text for w in SKILL_WORDS)
    technique = any(w in text for w in TECHNIQUE_WORDS)
    if skill and not technique:
        return "skill"
    if technique and not skill:
        return "technique"
    return None


def split_blocks(lines):
    blocks = {"workout": [], "scaling": [], "stimulus": [], "notes": [], "coach": []}
    current = "workout"
    for line in lines:
        if line in MARKERS:
            current = MARKERS[line]
            continue
        blocks[current].append(line)
    return blocks


def compose(lines):
    """Workout, then Scaling, then Stimulus, with blank lines between them. Coach blocks are dropped."""
    b = split_blocks(lines)
    parts = ["\n".join(b["workout"]).strip()]
    if b["scaling"]:
        parts.append("Scaling:\n" + "\n".join(b["scaling"]).strip())
    if b["stimulus"]:
        parts.append("Stimulus:\n\n" + "\n".join(b["stimulus"]).strip())
    return "\n\n".join(p for p in parts if p)


def split_sections(lines):
    """Return [(kind, body_lines)]. A day with no section header is a single Metcon."""
    starts = [
        i for i, line in enumerate(lines)
        if line in LEAD and (i == 0 or LEAD[line] in ("metcon", "metcon_keep"))
    ]
    if not starts or starts[0] != 0:
        return [("metcon", lines)]
    bounds = starts + [len(lines)]
    sections = []
    for a, z in zip(bounds, bounds[1:]):
        kind = LEAD[lines[a]]
        body = lines[a:z] if kind == "metcon_keep" else lines[a + 1 : z]
        sections.append(("metcon" if kind == "metcon_keep" else kind, body))
    return sections


def build_payload(key, day, config, iso):
    sections = []
    for kind, body in split_sections(day["lines"]):
        if kind == "practice":
            kind = config.get("practice_overrides", {}).get(key) or classify_practice(body)
            if kind is None:
                raise AmbiguousPractice(key)
        sections.append((kind, body))
    payload = {
        "date": iso,
        "box_category_id": config["box_category_id"],
        "workouts": [
            {
                "section_id": config["sections"][kind],
                "workout_type_id": config["workout_type_id"],
                "comment": compose(body),
            }
            for kind, body in sections
        ],
    }
    return payload, [k for k, _ in sections]


class AmbiguousPractice(Exception):
    pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program", help="HTML or JSON program file")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--from", dest="from_date", help="first date to build (YYYY-MM-DD); overrides config")
    ap.add_argument("--out", default=HERE, help="folder for payloads/ and preview.txt")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        config = json.load(f)
    from_date = args.from_date or config.get("from_date") or config["program_start"]
    days = load_days(args.program)

    payload_dir = os.path.join(args.out, "payloads")
    os.makedirs(payload_dir, exist_ok=True)
    preview, ambiguous, built = [], [], 0
    for key in sorted(days, key=lambda k: to_iso(k, config["program_start"])):
        iso = to_iso(key, config["program_start"])
        if iso < from_date:
            continue
        try:
            payload, kinds = build_payload(key, days[key], config, iso)
        except AmbiguousPractice:
            ambiguous.append(key)
            continue
        with open(os.path.join(payload_dir, iso + ".json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        preview.append(f"##### {iso} ({days[key].get('weekday', '')}) -> " + " + ".join(kinds))
        for kind, w in zip(kinds, payload["workouts"]):
            preview += [f"--- {kind}", w["comment"]]
        preview.append("")
        built += 1

    with open(os.path.join(args.out, "preview.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(preview))
    print(f"{built} payloads built in {payload_dir}")
    print(f"review {os.path.join(args.out, 'preview.txt')} before sending")
    if ambiguous:
        print("\nPractice blocks that need a decision (skill or technique):", ", ".join(ambiguous))
        print('Add them to "practice_overrides" in config.json, e.g. {"05-12": "skill"}, then build again.')
        sys.exit(2)


if __name__ == "__main__":
    main()
