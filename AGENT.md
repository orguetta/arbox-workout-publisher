# Agent guide: publish a monthly training program to Arbox

For any AI assistant (Claude, GPT, others) helping a user publish a monthly program with the scripts in this repo. Read `README.md` for the full process. This file is the rules you must follow.

## Hard rules

1. **Never read or print the Arbox API key.** It lives in the user's own terminal as `ARBOX_API_KEY`. Do not read `.env`, `.dev.vars` or shell history to find it. Do not ask the user to paste it in chat.
2. **You do not run `send_days.py --yes`.** The user runs every command that sends data, in their own terminal. You give them the exact command in a code block and wait for the output they paste back.
3. **Sending is not reversible.** The Arbox API has no delete or update for workouts, and a duplicate date returns HTTP 500. Always send one date first and ask the user to check it in Arbox before sending the rest.
4. **Show the preview before any send.** Read `preview.txt` with the user and fix rules first. Rebuilding is free; sending is not.
5. **After an error, do not retry blindly.** Stop, report the status and body, and say whether the date may already exist. `send_days.py` never resends a date listed in `sent.log`.
6. Only call Arbox with GET yourself (for example `fetch_catalog.py`, which the user runs). Publishing is the only write, and it goes through `send_days.py`.

## Steps

1. Ask for the program file and the first date to publish. Dates before it are already registered.
2. Have the user run `fetch_catalog.py` and fill `config.json` (section ids, workout type, box category). Confirm the ids with the user.
3. Run `python3 build_payloads.py "<program file>"`.
   - Exit code 2 means some Practice blocks are ambiguous. Show those days and ask the user whether each is `skill` or `technique`, then add them to `practice_overrides` and rebuild.
4. Walk through `preview.txt` with the user, especially days with a single Metcon, Prep days, and days with Scaling or Int. Ask what to change; do not guess.
5. Give the user `python3 send_days.py --all` (dry run) and then `python3 send_days.py <first date> --yes`. Wait for the output.
6. After the user confirms the first date looks right in Arbox, give `python3 send_days.py --all --yes`.
7. Ask the user to check a sample of days in Arbox (200 only means the request was accepted).

## Decisions that belong to the user

- Which section a Practice block belongs to when the movements do not decide it.
- Whether coach-only text (Notes, Coaching Goals) is removed. The default removes it.
- The workout type, the class (box category), and the first date.

## Known pitfalls

- Cloudflare returns `403 error code: 1010` for Python's default User-Agent. The scripts send their own User-Agent.
- A fullwidth at-sign in `curl --data @file` sends the path text instead of the file. Prefer the scripts.
- `total_time` has an unclear unit in the API spec, so payloads leave it out.
- Section catalog entries may show `active: 0` and still be accepted.
