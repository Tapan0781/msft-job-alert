#!/usr/bin/env python3
"""
Microsoft Job Alert
Polls the Microsoft Careers search API and sends a phone push notification
(via ntfy.sh) for every new job posting it hasn't seen before.

Usage:
    python monitor.py            # normal check
    python monitor.py --test     # send a test notification and exit
"""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# ----------------------------------------------------------------------------
# Settings (edit these, or set them as environment variables / GitHub vars)
# ----------------------------------------------------------------------------
API_URL = "https://apply.careers.microsoft.com/api/pcsx/search"
SITE_BASE = "https://apply.careers.microsoft.com"

SEARCH_PARAMS = {
    "domain": "microsoft.com",
    "query": os.getenv("SEARCH_QUERY", ""),            # "" = every job
    "location": os.getenv("SEARCH_LOCATION", "United States"),
    "sort_by": "timestamp",                            # newest first
}

# Optional title filter, comma-separated, case-insensitive.
# Empty = alert on EVERY new posting.
# Example: "data scientist,data analyst,machine learning,software engineer"
TITLE_KEYWORDS = [
    k.strip().lower()
    for k in os.getenv("TITLE_KEYWORDS", "").split(",")
    if k.strip()
]

NTFY_TOPIC = os.getenv("NTFY_TOPIC", "").strip()
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh")

STATE_FILE = Path(os.getenv("STATE_FILE", "seen_jobs.json"))
MAX_PAGES = int(os.getenv("MAX_PAGES", "10"))          # pages checked per run
MAX_ALERTS_PER_RUN = int(os.getenv("MAX_ALERTS_PER_RUN", "20"))
MAX_SEEN_IDS = 20000                                   # cap on state size

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://apply.careers.microsoft.com/careers?domain=microsoft.com",
}


# ----------------------------------------------------------------------------
# Fetching
# ----------------------------------------------------------------------------
def fail(message):
    """Print a clear error (shown as a red annotation on GitHub) and stop."""
    print("ERROR: " + message)
    print("::error::" + message.splitlines()[0])
    sys.exit(1)


def extract_positions(payload):
    """Find the list of jobs in the API response, wherever it is nested."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("positions", "jobs", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
        if "data" in payload:
            return extract_positions(payload["data"])
    return []


def fetch_page(start):
    """Fetch one page of results, backing off politely if rate-limited."""
    params = dict(SEARCH_PARAMS, start=start)
    for wait in (0, 30, 60, 120):
        if wait:
            print(f"  Rate limited, waiting {wait}s...")
            time.sleep(wait)
        try:
            resp = requests.get(API_URL, params=params, headers=HEADERS, timeout=30)
        except requests.RequestException as e:
            fail(f"Could not reach the careers API: {e}")
        if resp.status_code == 429:
            continue
        if resp.status_code != 200:
            fail(f"Careers API returned HTTP {resp.status_code} for {resp.url}\n"
                 f"First 500 characters of the response:\n{resp.text[:500]}")
        try:
            payload = resp.json()
        except ValueError:
            fail("Careers API did not return JSON (maybe a block page).\n"
                 f"First 500 characters:\n{resp.text[:500]}")
        positions = extract_positions(payload)
        if start == 0 and not positions:
            print("  Warning: API answered but no jobs were found in the response. "
                  "Top-level keys: " + str(list(payload)[:10] if isinstance(payload, dict) else type(payload)))
        return positions
    print("  Still rate limited after retries; skipping this run.")
    return None


# ----------------------------------------------------------------------------
# State (which job IDs we've already seen)
# ----------------------------------------------------------------------------
def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"initialized": False, "seen": []}


def save_state(state):
    state["seen"] = state["seen"][-MAX_SEEN_IDS:]
    STATE_FILE.write_text(json.dumps(state, indent=1))


# ----------------------------------------------------------------------------
# Notifications
# ----------------------------------------------------------------------------
def notify(title, message, click_url=None, priority=4):
    if not NTFY_TOPIC:
        print(f"  [no NTFY_TOPIC set] {title} | {message}")
        return
    body = {
        "topic": NTFY_TOPIC,
        "title": title,
        "message": message,
        "priority": priority,
        "tags": ["briefcase"],
    }
    if click_url:
        body["click"] = click_url
        body["actions"] = [{"action": "view", "label": "Open job", "url": click_url}]
    try:
        requests.post(NTFY_SERVER, json=body, timeout=15).raise_for_status()
    except requests.RequestException as e:
        print(f"  Notification failed: {e}")


def job_url(job):
    path = job.get("positionUrl") or f"/careers/job/{job.get('id')}"
    return path if path.startswith("http") else SITE_BASE + path


def describe(job):
    locations = job.get("locations") or []
    if isinstance(locations, list):
        loc = "; ".join(str(l) for l in locations[:2])
        if len(locations) > 2:
            loc += f" (+{len(locations) - 2} more)"
    else:
        loc = str(locations)
    parts = [
        job.get("department") or "",
        loc,
        f"Job #{job.get('displayJobId')}" if job.get("displayJobId") else "",
    ]
    ts = job.get("postedTs")
    if ts:
        posted = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        parts.append("Posted " + posted.strftime("%b %d, %H:%M UTC"))
    return "\n".join(p for p in parts if p)


def matches_filter(job):
    if not TITLE_KEYWORDS:
        return True
    title = (job.get("name") or "").lower()
    return any(k in title for k in TITLE_KEYWORDS)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    if "--test" in sys.argv:
        notify("Microsoft job alert is working",
               "You'll get a push like this for each new posting.",
               SITE_BASE + "/careers?domain=microsoft.com")
        print("Test notification sent.")
        return

    if "--fake" in sys.argv:
        # A made-up posting sent through the same formatting as a real alert.
        fake = {
            "id": "TEST",
            "displayJobId": "TEST-0001",
            "name": "[TEST] Data Scientist II",
            "department": "Data Science",
            "locations": ["United States, Washington, Redmond"],
            "postedTs": int(time.time()),
            "positionUrl": "/careers?domain=microsoft.com&sort_by=timestamp",
        }
        print(f"Fake job would {'pass' if matches_filter(fake) else 'NOT pass'} "
              f"your TITLE_KEYWORDS filter (sent anyway for testing).")
        notify(f"New: {fake['name']}", describe(fake), job_url(fake))
        print("Fake job alert sent.")
        return

    state = load_state()
    seen = set(str(i) for i in state["seen"])
    first_run = not state.get("initialized")

    replay = "--replay" in sys.argv
    if replay:
        # End-to-end test: "forget" the 3 newest real jobs so this run finds
        # them as new and alerts on them, exactly like genuine new postings.
        if first_run:
            print("Do one normal run first, then use replay.")
            return
        newest = fetch_page(0) or []
        forget = {str(j.get("id")) for j in newest[:3]}
        seen -= forget
        state["seen"] = [i for i in state["seen"] if i not in forget]
        print(f"Replay mode: treating {len(forget)} newest real jobs as new.")

    new_jobs, start = [], 0
    for page in range(MAX_PAGES):
        positions = fetch_page(start)
        if positions is None:          # rate limited: try again next run
            return
        if not positions:
            break
        fresh = [p for p in positions if str(p.get("id")) not in seen]
        new_jobs.extend(fresh)
        if len(fresh) < len(positions):  # reached jobs we've already seen
            break
        start += len(positions)
        time.sleep(2)                    # be polite between pages

    # De-duplicate within this run, keep newest first
    unique, ids = [], set()
    for j in new_jobs:
        jid = str(j.get("id"))
        if jid not in ids:
            ids.add(jid)
            unique.append(j)

    state["seen"].extend(str(j.get("id")) for j in unique)

    if first_run:
        state["initialized"] = True
        save_state(state)
        print(f"First run: recorded {len(unique)} existing jobs, no alerts sent.")
        notify("Microsoft job alert is live",
               f"Tracking started. {len(unique)} current postings recorded. "
               "You'll be alerted about new ones from now on.", priority=3)
        return

    to_alert = [j for j in unique if replay or matches_filter(j)]
    print(f"Found {len(unique)} new jobs, {len(to_alert)} match your filter.")

    for job in to_alert[:MAX_ALERTS_PER_RUN]:
        notify(f"New: {job.get('name', 'Microsoft job')}", describe(job), job_url(job))
        time.sleep(1)

    extra = len(to_alert) - MAX_ALERTS_PER_RUN
    if extra > 0:
        notify(f"+{extra} more new Microsoft jobs",
               "Too many to send one by one. Open the careers site to see them all.",
               SITE_BASE + "/careers?domain=microsoft.com&sort_by=timestamp",
               priority=3)

    save_state(state)


if __name__ == "__main__":
    main()
