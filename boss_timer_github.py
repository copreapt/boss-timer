"""
Boss Timer - posts boss spawn reminders to Discord via a webhook.

How to run (Windows):  python boss_timer.py
Send one test message: python boss_timer.py --test
Leave the window open; it keeps running and posts automatically.
No extra installs needed (only standard Python 3).
"""

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

# ============================ SETTINGS ============================

WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")  # set as a GitHub secret, never paste it here

BOT_NAME = "Boss Timer"

# Who to ping: "@here", "@everyone", "<@&ROLE_ID>" for a role, or "" for nobody
PING = "<@&1578014950285381682>"

# Each boss: which Romanian-time hours it spawns on ("odd", "even" or "all"),
# the minute of the hour it's anchored to, and each channel's spawn offset
# in seconds from that anchor (negative = before the anchor).
BOSSES = [
    {
        "title": "Boss xx:43",
        "hours": "all",            # change to "odd" or "even" if it's every 2h
        "anchor_minute": 43,       # e.g. 14:43:00
        "remind_minutes_before": 3,
        "color": 0x9B59B6,
        "text": "Boss will spawn soon, prepare your weapons!",
        "image": "https://en-wiki.metin2.gameforge.com/images/4/48/Northwind_Descent_Header.jpg",
        "thumbnail": "https://en-wiki.metin2.gameforge.com/images/a/a5/Northwind_Sh._War_Chief_(Ice-Lightning).png",
        "channels": {              # CH1 xx:43:20 ... CH6 xx:43:50
            "CH1": 20, "CH2": 25, "CH3": 35,
            "CH4": 40, "CH5": 45, "CH6": 50,
        },
    },
]

# ==================================================================


def last_sunday(year, month):
    d = datetime(year, month + 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if month < 12 \
        else datetime(year, 12, 31, tzinfo=timezone.utc)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def romania_offset(utc_dt):
    """Romania: UTC+3 in summer (last Sun Mar 01:00 UTC -> last Sun Oct 01:00 UTC), else UTC+2."""
    y = utc_dt.year
    start = last_sunday(y, 3).replace(hour=1)
    end = last_sunday(y, 10).replace(hour=1)
    return timedelta(hours=3) if start <= utc_dt < end else timedelta(hours=2)


def hour_matches(rule, hour):
    return rule == "all" or (rule == "odd" and hour % 2 == 1) or (rule == "even" and hour % 2 == 0)


def next_reminder(now_utc):
    """Return (send_time_utc, boss, anchor_utc) for the soonest upcoming reminder."""
    best = None
    base = now_utc.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    for h in range(0, 50):
        hour_start = base + timedelta(hours=h)
        for boss in BOSSES:
            anchor = hour_start + timedelta(minutes=boss["anchor_minute"])
            local_hour = (anchor + romania_offset(anchor)).hour
            if not hour_matches(boss["hours"], local_hour):
                continue
            first_spawn = anchor + timedelta(seconds=min(boss["channels"].values()))
            send_at = first_spawn - timedelta(minutes=boss["remind_minutes_before"])
            if send_at > now_utc and (best is None or send_at < best[0]):
                best = (send_at, boss, anchor)
    return best


def reminders_between(start_utc, end_utc):
    """All reminders whose send time falls in [start_utc, end_utc), sorted."""
    out, t = [], start_utc - timedelta(seconds=1)
    while True:
        nxt = next_reminder(t)
        if nxt[0] >= end_utc:
            return out
        out.append(nxt)
        t = nxt[0]


def build_message(boss, anchor_utc):
    embed = {"title": f"⚔️ {boss['text']}", "color": boss["color"]}
    if boss.get("image"):
        embed["image"] = {"url": boss["image"]}
    if boss.get("thumbnail"):
        embed["thumbnail"] = {"url": boss["thumbnail"]}
    return {
        "username": BOT_NAME,
        "content": PING,
        "allowed_mentions": {"parse": ["everyone", "roles"]},
        "embeds": [embed],
    }


def send(payload):
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "User-Agent": "DiscordBot (boss-timer, 1.0)"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15):
                return True
        except Exception as e:
            print(f"  send failed ({e}), retrying...")
            time.sleep(3)
    return False


def log(msg):
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def main():
    if "--test" in sys.argv:
        nxt = next_reminder(datetime.now(timezone.utc))
        payload = build_message(nxt[1], nxt[2])
        payload["content"] = ""  # no ping for the test
        payload["embeds"][0]["title"] = "🧪 TEST – " + payload["embeds"][0]["title"]
        log("Test sent OK" if send(payload) else "Test FAILED – check the webhook URL")
        return

    if "--github" in sys.argv:
        # Started hourly by GitHub Actions around xx:25 UTC. Handles every reminder
        # from xx:30 to (next hour):30, waiting until each one is due.
        now = datetime.now(timezone.utc)
        hour_start = now.replace(minute=0, second=0, microsecond=0)
        window = reminders_between(hour_start + timedelta(minutes=30),
                                   hour_start + timedelta(minutes=90))
        for send_at, boss, anchor in window:
            first_spawn = anchor + timedelta(seconds=min(boss["channels"].values()))
            wait = (send_at - datetime.now(timezone.utc)).total_seconds()
            if wait > 0:
                log(f"Waiting {int(wait)}s for {boss['title']}")
                time.sleep(wait)
            if datetime.now(timezone.utc) >= first_spawn:
                log(f"Skipped (too late): {boss['title']}")
                continue
            log(("Sent: " if send(build_message(boss, anchor)) else "FAILED: ") + boss["title"])
        return

    log("Boss Timer started. Keep this window open.")
    while True:
        now = datetime.now(timezone.utc)
        send_at, boss, anchor = next_reminder(now)
        local = send_at + romania_offset(send_at)
        log(f"Next: {boss['title']} reminder at {local:%H:%M:%S} (Romania time)")
        # sleep in short chunks so PC sleep/clock changes don't throw it off
        while (remaining := (send_at - datetime.now(timezone.utc)).total_seconds()) > 0:
            time.sleep(min(remaining, 30))
        log(("Sent: " if send(build_message(boss, anchor)) else "FAILED: ") + boss["title"])
        time.sleep(1)


if __name__ == "__main__":
    main()
