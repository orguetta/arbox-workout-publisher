#!/usr/bin/env python3
"""Print the Arbox ids needed for config.json: workout sections, workout types and box categories.

Read-only (GET). The key is read from ARBOX_API_KEY and is never printed.
Standard library only.
"""
import json
import os
import sys
import urllib.request

BASE = "https://arboxserver.arboxapp.com/api/public/v3"
USER_AGENT = "arbox-workout-publisher/1.0"


def get(path, key):
    req = urllib.request.Request(
        f"{BASE}/{path}?limit=500", headers={"api-key": key, "User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["data"]


def main():
    key = os.environ.get("ARBOX_API_KEY")
    if not key:
        sys.exit("ARBOX_API_KEY is not set in this shell")
    print("workouts/sections  (id name active)")
    for i in get("workouts/sections", key):
        print(" ", i["id"], i["name"], i.get("active"))
    print("workouts/types  (id name active)")
    for i in get("workouts/types", key):
        print(" ", i["id"], i["name"], i.get("active"))
    print("schedule/boxCategories  (box_category_id name type)")
    for i in get("schedule/boxCategories", key):
        print(" ", i["box_category_id"], i["name"], i.get("type"))


if __name__ == "__main__":
    main()
