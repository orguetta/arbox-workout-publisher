#!/usr/bin/env python3
"""One-time setup: save the Arbox API key and fill config.json by reading the club's Arbox catalog.

  python3 configure.py                       # asks for the key (hidden input) if none is saved yet
  python3 configure.py --box-category-id N   # pick the class when the club has several group classes
  python3 configure.py --reset-key           # replace the saved key

Read-only against Arbox (GET). The key is stored in ~/.config/arbox-workout-publisher/key
with owner-only permissions and is never printed.
Standard library only.
"""
import argparse
import getpass
import json
import os
import re
import sys

import arbox

HERE = os.path.dirname(os.path.abspath(__file__))

# Arbox section names (matched ignoring case and spaces) for each kind used by the builder.
SECTION_NAMES = {
    "strength": ["strength"],
    "skill": ["skill"],
    "technique": ["technique"],
    "metcon": ["metcon"],
    "prep": ["prep"],
}
TYPE_NAMES = ["general"]


def norm(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def find_by_name(items, names):
    wanted = {norm(n) for n in names}
    for item in items:
        if norm(item.get("name", "")) in wanted:
            return item
    return None


def map_catalog(sections, types, categories, box_category_id=None):
    """Match the club's Arbox catalog to the ids the builder needs.

    Returns (config, problems). `problems` holds plain-English lines for whatever could not be matched.
    """
    config = {"box_category_id": None, "workout_type_id": None, "sections": {}}
    problems = []

    for kind, names in SECTION_NAMES.items():
        match = find_by_name(sections, names)
        config["sections"][kind] = match["id"] if match else None
        if not match:
            problems.append(
                f"Arbox has no workout section called '{names[0].title()}'. "
                "Create it in Arbox (workout settings), then run configure.py again."
            )

    general = find_by_name(types, TYPE_NAMES)
    config["workout_type_id"] = general["id"] if general else None
    if not general:
        problems.append("Arbox has no workout type called 'General'. Create it in Arbox, then run configure.py again.")

    if box_category_id is not None:
        if any(c["box_category_id"] == box_category_id for c in categories):
            config["box_category_id"] = box_category_id
        else:
            problems.append(f"No class with box_category_id {box_category_id} exists in Arbox.")
    else:
        groups = [c for c in categories if str(c.get("type", "")).lower() == "group class"]
        wod = [c for c in groups if norm(c.get("name", "")) == "wod"]
        pick = wod[0] if len(wod) == 1 else (groups[0] if len(groups) == 1 else None)
        if pick:
            config["box_category_id"] = pick["box_category_id"]
        else:
            listing = ", ".join(f"{c['box_category_id']} = {c.get('name')}" for c in groups) or "none found"
            problems.append(
                "Which class should the workouts go to? Group classes: "
                f"{listing}. Run configure.py again with --box-category-id <number>."
            )
    return config, problems


def ensure_key(reset):
    key = None if reset else arbox.load_key()
    if key:
        return key
    if not sys.stdin.isatty():
        sys.exit(
            "No Arbox API key is saved yet. Run `python3 configure.py` in a terminal and paste the key "
            "when asked (the input is hidden). Never paste the key into a chat."
        )
    key = getpass.getpass("Arbox API key (hidden): ").strip()
    if not key:
        sys.exit("No key entered.")
    status, _ = arbox.request("GET", "workouts/sections?limit=1", key)
    if status != 200:
        sys.exit(f"Arbox rejected the key (HTTP {status}). Check it and try again.")
    path = arbox.save_key(key)
    print(f"Key saved to {path} (owner-only).")
    return key


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--box-category-id", type=int, help="class to publish to, when the club has several")
    ap.add_argument("--reset-key", action="store_true", help="ask for a new key and replace the saved one")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    args = ap.parse_args()

    key = ensure_key(args.reset_key)
    try:
        sections = arbox.get_data("workouts/sections?limit=500", key)
        types = arbox.get_data("workouts/types?limit=500", key)
        categories = arbox.get_data("schedule/boxCategories?limit=500", key)
    except RuntimeError as e:
        sys.exit(f"{e}. Check that the key is valid.")

    config, problems = map_catalog(sections, types, categories, args.box_category_id)
    old = {}
    if os.path.exists(args.config):
        with open(args.config, encoding="utf-8") as f:
            old = json.load(f)
    config["practice_overrides"] = old.get("practice_overrides", {})
    with open(args.config, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    print(f"Config written to {args.config}")
    names = {s["id"]: s["name"] for s in sections}
    for kind, sid in config["sections"].items():
        print(f"  {kind:<10} -> {names.get(sid, 'NOT FOUND')}")
    print(f"  type       -> {'General' if config['workout_type_id'] else 'NOT FOUND'}")
    cat = next((c["name"] for c in categories if c["box_category_id"] == config["box_category_id"]), "NOT CHOSEN")
    print(f"  class      -> {cat}")
    if problems:
        print("\nNeeds attention:")
        for p in problems:
            print(" -", p)
        sys.exit(3)
    print("\nConfiguration is complete.")


if __name__ == "__main__":
    main()
