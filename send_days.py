#!/usr/bin/env python3
"""Publish built workout payloads to Arbox, one date at a time.

Default is a DRY RUN: it only lists what would be sent. Add --yes to send.

  python3 send_days.py --all                     # dry run for every built date
  python3 send_days.py 2026-12-07 --yes          # send one date
  python3 send_days.py --all --yes               # send every date, in order

Safety:
  - the Arbox API has no delete or update for workouts, so send one date first and check it in Arbox
  - stops at the first failed request
  - successes go to sent.log and a date already in sent.log is never sent again
  - the key is read from ARBOX_API_KEY and is never printed
Standard library only.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://arboxserver.arboxapp.com/api/public/v3/workouts/publish"
# Cloudflare blocks the default Python User-Agent (error 1010), so send our own.
USER_AGENT = "arbox-workout-publisher/1.0"


def read_log(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {line.split()[0] for line in f if line.strip()}


def publish(body, key):
    req = urllib.request.Request(
        URL,
        data=body,
        method="POST",
        headers={"api-key": key, "Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dates", nargs="*", help="dates to send (YYYY-MM-DD)")
    ap.add_argument("--all", action="store_true", help="every built payload")
    ap.add_argument("--yes", action="store_true", help="really send (default is a dry run)")
    ap.add_argument("--dir", default=HERE, help="folder that holds payloads/ and sent.log")
    args = ap.parse_args()

    payload_dir = os.path.join(args.dir, "payloads")
    log_path = os.path.join(args.dir, "sent.log")
    available = sorted(f[:-5] for f in os.listdir(payload_dir) if f.endswith(".json"))
    dates = available if args.all else args.dates
    if not dates:
        sys.exit("give dates or --all")
    for d in dates:
        if d not in available:
            sys.exit(f"no payload for {d}")

    key = None
    if args.yes:
        key = os.environ.get("ARBOX_API_KEY")
        if not key:
            sys.exit("ARBOX_API_KEY is not set in this shell")

    sent = read_log(log_path)
    for d in dates:
        if d in sent:
            print(d, "already sent, skipping")
            continue
        with open(os.path.join(payload_dir, d + ".json"), "rb") as f:
            body = f.read()
        payload = json.loads(body)
        if not args.yes:
            print(d, "DRY RUN,", len(payload["workouts"]), "workout part(s)")
            continue
        status, text = publish(body, key)
        print(d, status, text)
        if status != 200:
            sys.exit("stopped at the first failure")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{d} {text}\n")
        time.sleep(1)


if __name__ == "__main__":
    main()
