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
  - the key comes from ARBOX_API_KEY or the file saved by configure.py, and is never printed
Standard library only.
"""
import argparse
import json
import os
import sys
import time

import arbox

HERE = os.path.dirname(os.path.abspath(__file__))


def read_log(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {line.split()[0] for line in f if line.strip()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dates", nargs="*", help="dates to send (YYYY-MM-DD)")
    ap.add_argument("--all", action="store_true", help="every built payload")
    ap.add_argument("--yes", action="store_true", help="really send (default is a dry run)")
    ap.add_argument("--dir", default=HERE, help="folder that holds payloads/ and sent.log")
    args = ap.parse_args()

    payload_dir = os.path.join(args.dir, "payloads")
    log_path = os.path.join(args.dir, "sent.log")
    if not os.path.isdir(payload_dir):
        sys.exit("No payloads yet. Run build_payloads.py first.")
    available = sorted(f[:-5] for f in os.listdir(payload_dir) if f.endswith(".json"))
    dates = available if args.all else args.dates
    if not dates:
        sys.exit("give dates or --all")
    for d in dates:
        if d not in available:
            sys.exit(f"no payload for {d}")

    key = None
    if args.yes:
        key = arbox.load_key()
        if not key:
            sys.exit("No Arbox API key is saved. Run `python3 configure.py` in a terminal first.")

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
        status, text = arbox.request("POST", "workouts/publish", key, body)
        print(d, status, text)
        if status != 200:
            sys.exit("stopped at the first failure")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{d} {text}\n")
        time.sleep(1)


if __name__ == "__main__":
    main()
