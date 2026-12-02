#!/usr/bin/env python3
"""Build Arbox workout payloads from a monthly training program file.

Input:  an HTML file that embeds `const DAYS = {"DD-MM": {"weekday": ..., "lines": [...]}}`,
        or a JSON file with the same `DAYS` object,
        or a plain text file (.txt or .md) where each day starts with a "## DD-MM Weekday" line.
Output: one payload per date in ./payloads/YYYY-MM-DD.json plus ./preview.txt.

The year is worked out from the file title or today's date, and past days are skipped by default
(use --from to start at another date). If anything cannot be built, nothing is written, so a
later `send_days.py --all` can never send a partial month.

Nothing is sent to Arbox here. Review preview.txt, then use send_days.py.
Standard library only.
"""
import argparse
import collections
import datetime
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
SECTION_LABELS = {"strength": "Strength", "skill": "Skill", "technique": "Technique", "metcon": "Metcon", "prep": "Prep"}

# Practice blocks are classified by movement: gymnastics skills vs barbell technique.
SKILL_WORDS = [
    "muscle-up", "muscle up", "bmu", "rmu", "toes to bar", "toes-to-bar", "ttb",
    "handstand", "hspu", "pull-up", "chest to bar", "c2b", "kip", "rope climb",
    "double under", "pistol", "ring dip", "l-sit",
]
TECHNIQUE_WORDS = ["snatch", "clean", "jerk", "deadlift", "complex", "barbell", "squat"]


class AmbiguousPractice(Exception):
    pass


class MissingSection(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


# ---------- reading the program ----------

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


def title_year(html):
    """Year written in the page <title> (for example 'HYPR December 2026'), or None."""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    y = re.search(r"\b(20\d{2})\b", m.group(1)) if m else None
    return int(y.group(1)) if y else None


def load_program(path):
    """Return (days, year_hint) for an HTML, JSON or plain text program file."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    lower = path.lower()
    if lower.endswith(".json"):
        return json.loads(text), None
    if lower.endswith((".txt", ".md")):
        return parse_text(text), None
    return extract_days(text), title_year(text)


# ---------- dates ----------

def assign_dates(keys, hint_year=None, today=None):
    """Map 'DD-MM' keys to ISO dates.

    A program can cross a year end (for example 29-11 to 02-01). The month that follows the
    largest gap between the months present is where the program starts. With a year hint (from
    the file title) the month holding most days gets that year; without one, the year closest
    to today is used.
    """
    today = today or datetime.date.today()
    parsed = {k: tuple(int(x) for x in k.split("-")) for k in keys}  # key -> (day, month)
    counts = collections.Counter(m for _, m in parsed.values())
    months = sorted(counts)
    if len(months) == 1:
        start = months[0]
    else:
        gaps = []
        for i, m in enumerate(months):
            nxt = months[(i + 1) % len(months)]
            gaps.append(((nxt - m) % 12 or 12, nxt))
        start = max(gaps)[1]
    if hint_year is not None:
        dominant = max(counts, key=lambda m: (counts[m], -((m - start) % 12)))
        base = hint_year if dominant >= start else hint_year - 1
    else:
        base = min(
            (abs((datetime.date(y, start, 1) - today).days), y) for y in (today.year - 1, today.year, today.year + 1)
        )[1]
    return {k: f"{base + (1 if m < start else 0):04d}-{m:02d}-{d:02d}" for k, (d, m) in parsed.items()}


# ---------- building ----------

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
        if not config.get("sections", {}).get(kind):
            raise MissingSection(kind)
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


def build_all(days, config, dates, from_date):
    """Build every payload from `from_date` on. Returns (payloads, preview_lines, problems, skipped)."""
    payloads, preview, skipped = {}, [], 0
    ambiguous, missing = [], collections.defaultdict(list)
    for key in sorted(days, key=lambda k: dates[k]):
        iso = dates[key]
        if iso < from_date:
            skipped += 1
            continue
        try:
            payload, kinds = build_payload(key, days[key], config, iso)
        except AmbiguousPractice:
            ambiguous.append(key)
            continue
        except MissingSection as e:
            missing[e.kind].append(key)
            continue
        payloads[iso] = payload
        preview.append(f"##### {iso} ({days[key].get('weekday', '')}) -> " + " + ".join(kinds))
        for kind, w in zip(kinds, payload["workouts"]):
            preview += [f"--- {kind}", w["comment"]]
        preview.append("")
    problems = []
    if ambiguous:
        problems.append(
            "Practice blocks that need a decision (skill or technique): " + ", ".join(ambiguous)
            + '. Add them to "practice_overrides" in config.json, e.g. {"05-12": "skill"}, then build again.'
        )
    for kind, keys in missing.items():
        problems.append(
            f"Arbox has no '{SECTION_LABELS.get(kind, kind)}' section (days {', '.join(keys)}). "
            "Create it in Arbox, run configure.py again, then build again."
        )
    return payloads, preview, problems, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program", help="HTML, JSON or plain text program file")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--from", dest="from_date", help="first date to build (YYYY-MM-DD); default is today")
    ap.add_argument("--year", type=int, help="year of the program's main month, when it cannot be worked out")
    ap.add_argument("--out", default=HERE, help="folder for payloads/ and preview.txt")
    args = ap.parse_args()

    if not os.path.exists(args.config):
        sys.exit("No config.json yet. Run `python3 configure.py` first.")
    with open(args.config, encoding="utf-8") as f:
        config = json.load(f)
    if not config.get("box_category_id") or not config.get("workout_type_id"):
        sys.exit("config.json is incomplete (class or workout type). Run `python3 configure.py` again.")

    days, hint = load_program(args.program)
    today = datetime.date.today()
    dates = assign_dates(days, args.year or hint, today)
    from_date = args.from_date or today.isoformat()
    payloads, preview, problems, skipped = build_all(days, config, dates, from_date)

    # Always clear old payloads first so an earlier month can never be sent by mistake.
    payload_dir = os.path.join(args.out, "payloads")
    os.makedirs(payload_dir, exist_ok=True)
    for name in os.listdir(payload_dir):
        if name.endswith(".json"):
            os.remove(os.path.join(payload_dir, name))

    if problems:
        print("Nothing was written because of these problems:")
        for p in problems:
            print(" -", p)
        sys.exit(2)

    for iso, payload in payloads.items():
        with open(os.path.join(payload_dir, iso + ".json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "preview.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(preview))
    if not payloads:
        sys.exit(f"No days on or after {from_date} in this program ({skipped} earlier days skipped).")
    first, last = min(payloads), max(payloads)
    print(f"{len(payloads)} days built, {first} to {last} ({skipped} earlier days skipped)")
    print(f"Review {os.path.join(args.out, 'preview.txt')} before sending.")


if __name__ == "__main__":
    main()
